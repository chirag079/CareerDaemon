"""Persistent SQLite ledger that prevents OpenAI spend exceeding the configured cap."""

from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from collections.abc import Iterator


class BudgetExceededError(RuntimeError):
    """Raised before a paid request when its reservation would exceed the monthly cap."""


def estimate_cost_inr(
    *,
    input_tokens: int,
    output_tokens: int,
    input_price_per_million_usd: float,
    output_price_per_million_usd: float,
    usd_to_inr: float,
) -> float:
    """Estimate standard token charges in INR; excludes taxes and optional surcharges."""
    usd = (
        input_tokens * input_price_per_million_usd
        + output_tokens * output_price_per_million_usd
    ) / 1_000_000
    return round(usd * usd_to_inr, 8)


class OpenAIBudgetLedger:
    """Cross-process-safe budget reservations backed by SQLite transactions."""

    def __init__(self, path: str) -> None:
        self.path = Path(path).expanduser()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=15)
        connection.row_factory = sqlite3.Row
        return connection

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection = self._connect()
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connection() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS openai_usage (
                    reservation_id TEXT PRIMARY KEY,
                    model TEXT NOT NULL,
                    status TEXT NOT NULL,
                    reserved_inr REAL NOT NULL DEFAULT 0,
                    actual_inr REAL NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    settled_at TEXT
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_openai_usage_created "
                "ON openai_usage(created_at, status)"
            )

    @staticmethod
    def _month_start(now: datetime) -> str:
        return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat()

    def reserve(self, *, estimated_cost_inr: float, monthly_budget_inr: float, model: str) -> str:
        if estimated_cost_inr < 0:
            raise ValueError("Estimated cost cannot be negative")
        now = datetime.now(UTC)
        now_text = now.isoformat()
        reservation_id = str(uuid.uuid4())
        month_start = self._month_start(now)

        with self._lock, self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            # A crashed process must not leave a reservation blocking the budget forever.
            stale_before = (now - timedelta(hours=24)).isoformat()
            connection.execute(
                """
                UPDATE openai_usage
                SET status = 'expired', reserved_inr = 0
                WHERE status = 'reserved' AND created_at < ?
                """,
                (stale_before,),
            )
            row = connection.execute(
                """
                SELECT COALESCE(SUM(actual_inr + reserved_inr), 0) AS committed
                FROM openai_usage
                WHERE created_at >= ? AND status IN ('reserved', 'settled')
                """,
                (month_start,),
            ).fetchone()
            committed = float(row["committed"])
            if committed + estimated_cost_inr > monthly_budget_inr + 1e-9:
                raise BudgetExceededError(
                    f"OpenAI monthly budget would be exceeded: "
                    f"₹{committed:.2f} committed + ₹{estimated_cost_inr:.2f} estimated "
                    f"> ₹{monthly_budget_inr:.2f} limit"
                )
            connection.execute(
                """
                INSERT INTO openai_usage
                    (reservation_id, model, status, reserved_inr, created_at)
                VALUES (?, ?, 'reserved', ?, ?)
                """,
                (reservation_id, model, estimated_cost_inr, now_text),
            )
        return reservation_id

    def settle(self, reservation_id: str, *, actual_cost_inr: float) -> None:
        if actual_cost_inr < 0:
            raise ValueError("Actual cost cannot be negative")
        with self._lock, self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE openai_usage
                SET status = 'settled', reserved_inr = 0, actual_inr = ?, settled_at = ?
                WHERE reservation_id = ? AND status = 'reserved'
                """,
                (actual_cost_inr, datetime.now(UTC).isoformat(), reservation_id),
            )
            if cursor.rowcount != 1:
                raise RuntimeError("Budget reservation was not found or is no longer active")

    def release(self, reservation_id: str) -> None:
        with self._lock, self._connect() as connection:
            connection.execute(
                """
                UPDATE openai_usage
                SET status = 'released', reserved_inr = 0
                WHERE reservation_id = ? AND status = 'reserved'
                """,
                (reservation_id,),
            )

    def monthly_summary(self) -> dict[str, float]:
        now = datetime.now(UTC)
        month_start = self._month_start(now)
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT
                    COALESCE(SUM(actual_inr), 0) AS spent,
                    COALESCE(SUM(reserved_inr), 0) AS reserved
                FROM openai_usage
                WHERE created_at >= ? AND status IN ('reserved', 'settled')
                """,
                (month_start,),
            ).fetchone()
        return {
            "spent_inr": round(float(row["spent"]), 4),
            "reserved_inr": round(float(row["reserved"]), 4),
        }
