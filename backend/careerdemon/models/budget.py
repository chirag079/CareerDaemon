"""Persistent, concurrency-safe monthly OpenAI spend guard."""

import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from careerdemon.models.errors import BudgetExceededError


@dataclass(frozen=True)
class BudgetSummary:
    month: str
    spent_inr: float
    reserved_inr: float
    budget_inr: float
    remaining_inr: float
    warning_threshold_reached: bool


class BudgetLedger:
    """SQLite-backed reservation ledger to prevent concurrent budget overspend."""

    def __init__(
        self,
        database_path: str,
        *,
        monthly_budget_inr: float,
        warning_budget_inr: float,
        timezone: str,
    ) -> None:
        self.database_path = database_path
        self.monthly_budget_inr = monthly_budget_inr
        self.warning_budget_inr = warning_budget_inr
        self.timezone = timezone
        Path(database_path).parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=30, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 30000")
        return connection

    def _initialize(self) -> None:
        connection = self._connect()
        try:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS model_usage (
                    reservation_id TEXT PRIMARY KEY,
                    month TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('reserved', 'settled', 'released')),
                    reserved_cost_inr REAL NOT NULL DEFAULT 0,
                    actual_cost_inr REAL NOT NULL DEFAULT 0,
                    input_tokens INTEGER,
                    output_tokens INTEGER,
                    created_at TEXT NOT NULL,
                    settled_at TEXT
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_model_usage_month_status "
                "ON model_usage(month, status)"
            )
        finally:
            connection.close()

    def _now(self) -> datetime:
        return datetime.now(ZoneInfo(self.timezone))

    def _current_month(self) -> str:
        return self._now().strftime("%Y-%m")

    def reserve(self, *, provider: str, model: str, maximum_cost_inr: float) -> str:
        """Reserve the worst-case estimated cost before making a billable API request."""
        if maximum_cost_inr < 0:
            raise ValueError("maximum_cost_inr cannot be negative")

        month = self._current_month()
        reservation_id = str(uuid.uuid4())
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            stale_before = (self._now() - timedelta(minutes=30)).isoformat()
            connection.execute(
                """
                UPDATE model_usage
                SET status = 'released', settled_at = ?
                WHERE month = ? AND status = 'reserved' AND created_at < ?
                """,
                (self._now().isoformat(), month, stale_before),
            )
            row = connection.execute(
                """
                SELECT COALESCE(SUM(
                    CASE
                        WHEN status = 'settled' THEN actual_cost_inr
                        WHEN status = 'reserved' THEN reserved_cost_inr
                        ELSE 0
                    END
                ), 0) AS committed
                FROM model_usage
                WHERE month = ?
                """,
                (month,),
            ).fetchone()
            committed = float(row["committed"])
            if committed + maximum_cost_inr > self.monthly_budget_inr + 1e-9:
                raise BudgetExceededError(
                    "OpenAI request blocked: its maximum estimated cost would exceed "
                    f"the monthly budget of ₹{self.monthly_budget_inr:.2f}."
                )

            connection.execute(
                """
                INSERT INTO model_usage (
                    reservation_id, month, provider, model, status,
                    reserved_cost_inr, created_at
                ) VALUES (?, ?, ?, ?, 'reserved', ?, ?)
                """,
                (
                    reservation_id,
                    month,
                    provider,
                    model,
                    maximum_cost_inr,
                    self._now().isoformat(),
                ),
            )
            connection.commit()
            return reservation_id
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()

    def settle(
        self,
        reservation_id: str,
        *,
        actual_cost_inr: float,
        input_tokens: int,
        output_tokens: int,
    ) -> None:
        """Replace a reservation with the provider-reported actual token cost."""
        if actual_cost_inr < 0:
            raise ValueError("actual_cost_inr cannot be negative")
        connection = self._connect()
        try:
            cursor = connection.execute(
                """
                UPDATE model_usage
                SET status = 'settled',
                    actual_cost_inr = ?,
                    input_tokens = ?,
                    output_tokens = ?,
                    settled_at = ?
                WHERE reservation_id = ? AND status = 'reserved'
                """,
                (
                    actual_cost_inr,
                    input_tokens,
                    output_tokens,
                    self._now().isoformat(),
                    reservation_id,
                ),
            )
            if cursor.rowcount != 1:
                raise RuntimeError("Budget reservation was not found or was already settled.")
        finally:
            connection.close()

    def release(self, reservation_id: str) -> None:
        """Release a reservation after a request fails before a successful response."""
        connection = self._connect()
        try:
            connection.execute(
                """
                UPDATE model_usage
                SET status = 'released', settled_at = ?
                WHERE reservation_id = ? AND status = 'reserved'
                """,
                (self._now().isoformat(), reservation_id),
            )
        finally:
            connection.close()

    def summary(self) -> BudgetSummary:
        """Return current-month actual spend and in-flight reservations."""
        month = self._current_month()
        connection = self._connect()
        try:
            row = connection.execute(
                """
                SELECT
                    COALESCE(SUM(CASE WHEN status = 'settled'
                        THEN actual_cost_inr ELSE 0 END), 0) AS spent,
                    COALESCE(SUM(CASE WHEN status = 'reserved'
                        THEN reserved_cost_inr ELSE 0 END), 0) AS reserved
                FROM model_usage
                WHERE month = ?
                """,
                (month,),
            ).fetchone()
        finally:
            connection.close()

        spent = float(row["spent"])
        reserved = float(row["reserved"])
        committed = spent + reserved
        return BudgetSummary(
            month=month,
            spent_inr=spent,
            reserved_inr=reserved,
            budget_inr=self.monthly_budget_inr,
            remaining_inr=max(0.0, self.monthly_budget_inr - committed),
            warning_threshold_reached=committed >= self.warning_budget_inr,
        )
