"""Automated tests for daily, weekly, monthly, zero, and category-specific budgets."""

from __future__ import annotations

import pytest

from app.utils.validators import ValidationError


def test_budget_below_exact_and_above(app_ctx):
    exp_svc = app_ctx["expenses"]
    bud_svc = app_ctx["budgets"]
    food = exp_svc.get_category_by_name("Food")

    bud_svc.set_budget("daily", 500)

    # Below budget
    e1 = exp_svc.add_expense("Snack", 300, category_id=food.id, expense_date="2026-12-13", expense_time="10:00")
    st1 = bud_svc.calculate_budget_status("daily", ref="2026-12-13")
    assert st1.spent_amount == 300.0
    assert st1.remaining_budget == 200.0
    assert st1.utilization_pct == 60.0
    assert st1.exceeded_amount == 0.0
    assert st1.status_level == "info"

    # Exactly at budget
    e2 = exp_svc.add_expense("Lunch", 200, category_id=food.id, expense_date="2026-12-13", expense_time="13:00")
    st2 = bud_svc.calculate_budget_status("daily", ref="2026-12-13")
    assert st2.spent_amount == 500.0
    assert st2.remaining_budget == 0.0
    assert st2.utilization_pct == 100.0
    assert st2.exceeded_amount == 0.0
    assert st2.status_level == "exceeded"

    # Above budget (negative remaining)
    exp_svc.add_expense("Dinner", 150, category_id=food.id, expense_date="2026-12-13", expense_time="20:00")
    st3 = bud_svc.calculate_budget_status("daily", ref="2026-12-13")
    assert st3.spent_amount == 650.0
    assert st3.remaining_budget == -150.0
    assert st3.exceeded_amount == 150.0
    assert st3.utilization_pct == 130.0
    assert st3.status_level == "exceeded"

    # Clean edit check
    exp_svc.delete_expense(e1.id)
    exp_svc.delete_expense(e2.id)
    st4 = bud_svc.calculate_budget_status("daily", ref="2026-12-13")
    assert st4.spent_amount == 150.0
    assert st4.remaining_budget == 350.0


def test_zero_budget_handling(app_ctx):
    exp_svc = app_ctx["expenses"]
    bud_svc = app_ctx["budgets"]
    food = exp_svc.get_category_by_name("Food")

    bud_svc.set_budget("daily", 0)
    st_empty = bud_svc.calculate_budget_status("daily", ref="2026-12-13")
    assert st_empty.is_zero_budget is True
    assert st_empty.utilization_pct == 0.0
    assert st_empty.remaining_budget == 0.0

    exp_svc.add_expense("Tea", 20, category_id=food.id, expense_date="2026-12-13", expense_time="11:00")
    st_over = bud_svc.calculate_budget_status("daily", ref="2026-12-13")
    assert st_over.spent_amount == 20.0
    assert st_over.remaining_budget == -20.0
    assert st_over.exceeded_amount == 20.0
    assert st_over.status_level == "exceeded"


def test_weekly_monthly_and_category_budgets(app_ctx):
    exp_svc = app_ctx["expenses"]
    bud_svc = app_ctx["budgets"]
    food = exp_svc.get_category_by_name("Food")
    travel = exp_svc.get_category_by_name("Travel")

    bud_svc.set_budget("weekly", 3000)
    bud_svc.set_budget("monthly", 10000)
    bud_svc.set_budget("category_monthly", 4000, category_id=food.id)

    # 2026-12-13 is Sunday (ISO week 2026-W50: Dec 7 - Dec 13)
    exp_svc.add_expense("Groceries/Meal", 1500, category_id=food.id, expense_date="2026-12-08", expense_time="12:00")
    exp_svc.add_expense("Flight", 4500, category_id=travel.id, expense_date="2026-12-02", expense_time="09:00")
    exp_svc.add_expense("Dinner", 1000, category_id=food.id, expense_date="2026-12-13", expense_time="21:00")

    weekly = bud_svc.calculate_budget_status("weekly", ref="2026-12-13")
    assert weekly.spent_amount == 2500.0  # Dec 8 + Dec 13 (Dec 2 excluded)
    assert weekly.remaining_budget == 500.0

    monthly = bud_svc.calculate_budget_status("monthly", ref="2026-12-13")
    assert monthly.spent_amount == 7000.0
    assert monthly.remaining_budget == 3000.0

    food_cat = bud_svc.calculate_budget_status("category_monthly", ref="2026-12-13", category_id=food.id)
    assert food_cat.spent_amount == 2500.0
    assert food_cat.remaining_budget == 1500.0

    dash = bud_svc.get_dashboard_summary(ref="2026-12-13")
    assert dash.today_spent == 1000.0
    assert dash.monthly_savings == 3000.0
    assert len(dash.recent_expenses) == 3


def test_negative_budget_rejected(app_ctx):
    with pytest.raises(ValidationError):
        app_ctx["budgets"].set_budget("daily", -100)
