import pytest

from careerdemon.models.budget import (
    BudgetExceededError,
    OpenAIBudgetLedger,
    estimate_cost_inr,
)


def test_cost_estimate_uses_configured_token_rates():
    cost = estimate_cost_inr(
        input_tokens=1_000_000,
        output_tokens=1_000_000,
        input_price_per_million_usd=0.10,
        output_price_per_million_usd=0.50,
        usd_to_inr=90,
    )
    assert cost == pytest.approx(54.0)


def test_budget_reservation_and_settlement(tmp_path):
    ledger = OpenAIBudgetLedger(str(tmp_path / "usage.sqlite3"))
    reservation = ledger.reserve(
        estimated_cost_inr=20,
        monthly_budget_inr=100,
        model="gpt-6-luna",
    )
    assert ledger.monthly_summary()["reserved_inr"] == pytest.approx(20)
    ledger.settle(reservation, actual_cost_inr=7.5)
    summary = ledger.monthly_summary()
    assert summary["spent_inr"] == pytest.approx(7.5)
    assert summary["reserved_inr"] == pytest.approx(0)


def test_budget_cap_blocks_before_provider_call(tmp_path):
    ledger = OpenAIBudgetLedger(str(tmp_path / "usage.sqlite3"))
    ledger.reserve(estimated_cost_inr=80, monthly_budget_inr=100, model="gpt-6-luna")
    with pytest.raises(BudgetExceededError):
        ledger.reserve(estimated_cost_inr=30, monthly_budget_inr=100, model="gpt-6-luna")


def test_released_reservation_does_not_count(tmp_path):
    ledger = OpenAIBudgetLedger(str(tmp_path / "usage.sqlite3"))
    reservation = ledger.reserve(
        estimated_cost_inr=80, monthly_budget_inr=100, model="gpt-6-luna"
    )
    ledger.release(reservation)
    assert ledger.monthly_summary()["reserved_inr"] == 0
