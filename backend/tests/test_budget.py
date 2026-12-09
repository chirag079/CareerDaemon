import pytest
from careerdemon.models.budget import BudgetLedger
from careerdemon.models.errors import BudgetExceededError


def make_ledger(tmp_path, budget=1_000.0):
    return BudgetLedger(
        str(tmp_path / "usage.sqlite3"),
        monthly_budget_inr=budget,
        warning_budget_inr=budget * 0.7,
        timezone="Asia/Kathmandu",
    )


def test_reservation_and_settlement_are_persisted(tmp_path):
    ledger = make_ledger(tmp_path)
    reservation = ledger.reserve(
        provider="openai", model="gpt-6-luna", maximum_cost_inr=100
    )
    summary = ledger.summary()
    assert summary.reserved_inr == pytest.approx(100)
    assert summary.spent_inr == pytest.approx(0)

    ledger.settle(
        reservation,
        actual_cost_inr=12.5,
        input_tokens=100_000,
        output_tokens=50_000,
    )
    summary = ledger.summary()
    assert summary.reserved_inr == pytest.approx(0)
    assert summary.spent_inr == pytest.approx(12.5)


def test_budget_blocks_reservation_that_would_exceed_limit(tmp_path):
    ledger = make_ledger(tmp_path, budget=10)
    ledger.reserve(provider="openai", model="gpt-6-luna", maximum_cost_inr=8)
    with pytest.raises(BudgetExceededError):
        ledger.reserve(provider="openai", model="gpt-6-luna", maximum_cost_inr=3)


def test_release_does_not_count_as_spend(tmp_path):
    ledger = make_ledger(tmp_path)
    reservation = ledger.reserve(
        provider="openai", model="gpt-6-luna", maximum_cost_inr=100
    )
    ledger.release(reservation)
    summary = ledger.summary()
    assert summary.reserved_inr == pytest.approx(0)
    assert summary.spent_inr == pytest.approx(0)


def test_stale_reservations_are_released_before_new_reservation(tmp_path):
    import sqlite3
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo

    ledger = make_ledger(tmp_path)
    reservation = ledger.reserve(
        provider="openai", model="gpt-6-luna", maximum_cost_inr=100
    )
    old_timestamp = (
        datetime.now(ZoneInfo("Asia/Kathmandu")) - timedelta(hours=1)
    ).isoformat()
    with sqlite3.connect(ledger.database_path) as connection:
        connection.execute(
            "UPDATE model_usage SET created_at = ? WHERE reservation_id = ?",
            (old_timestamp, reservation),
        )

    next_reservation = ledger.reserve(
        provider="openai", model="gpt-6-luna", maximum_cost_inr=100
    )
    summary = ledger.summary()
    assert summary.reserved_inr == pytest.approx(100)
    assert next_reservation != reservation
