"""Automated tests for Pandas analytics, Matplotlib charts, Insights, CSV export, and Backup/Restore."""

from __future__ import annotations

import pandas as pd


def test_analytics_empty_database(app_ctx, tmp_path):
    analytics = app_ctx["analytics"]
    insights = app_ctx["insights"]

    summary = analytics.compute_summary(start_date="2026-12-01", end_date="2026-12-31")
    assert summary.total_expenditure == 0.0
    assert summary.transaction_count == 0
    assert summary.highest_spending_category == "None"

    for c_type in ("daily", "weekly", "monthly", "category_pie", "trend", "budget_vs_actual"):
        png = analytics.render_chart(c_type, start_date="2026-12-01", end_date="2026-12-31")
        assert png[:8] == b"\x89PNG\r\n\x1a\n"

    csv_file = analytics.export_expenses_csv(tmp_path / "empty.csv")
    assert csv_file.exists()

    ins = insights.generate_insights(ref="2026-12-13")
    assert any("Not Enough Data" in item.title for item in ins)


def test_analytics_totals_custom_range_charts_and_insights(app_ctx, tmp_path):
    exp_svc = app_ctx["expenses"]
    bud_svc = app_ctx["budgets"]
    analytics = app_ctx["analytics"]
    insights = app_ctx["insights"]

    food = exp_svc.get_category_by_name("Food")
    shop = exp_svc.get_category_by_name("Shopping")

    bud_svc.set_budget("monthly", 5000)

    # Previous week food = 400
    exp_svc.add_expense("Prev Lunch", 400, category_id=food.id, expense_date="2026-12-04", expense_time="12:00")
    # Current week food = 1200 (+200% spike), Shopping = 3500 (large anomaly)
    exp_svc.add_expense("Cafe", 300, category_id=food.id, expense_date="2026-12-09", expense_time="10:00")
    exp_svc.add_expense("Dinner", 900, category_id=food.id, expense_date="2026-12-11", expense_time="20:00")
    exp_svc.add_expense("Jacket", 3500, category_id=shop.id, expense_date="2026-12-13", expense_time="15:00")

    full = analytics.compute_summary(start_date="2026-12-01", end_date="2026-12-31")
    assert full.total_expenditure == 5100.0
    assert full.category_totals["Shopping"] == 3500.0
    assert full.category_totals["Food"] == 1600.0
    assert full.highest_spending_category == "Shopping"
    assert full.highest_single_title == "Jacket"
    assert full.highest_single_amount == 3500.0
    assert full.daily_totals["2026-12-13"] == 3500.0

    # Custom range excludes Dec 4
    custom = analytics.compute_summary(start_date="2026-12-09", end_date="2026-12-13")
    assert custom.total_expenditure == 4700.0
    assert custom.transaction_count == 3

    # All chart types render valid PNGs in both themes
    for dark in (False, True):
        for c_type in ("daily", "weekly", "monthly", "category_pie", "trend", "budget_vs_actual"):
            png = analytics.render_chart(c_type, start_date="2026-12-01", end_date="2026-12-31", dark_mode=dark)
            assert png[:8] == b"\x89PNG\r\n\x1a\n"

    # CSV Export verification
    csv_path = analytics.export_expenses_csv(tmp_path / "expenses.csv", start_date="2026-12-09", end_date="2026-12-13")
    df = pd.read_csv(csv_path)
    assert len(df) == 3
    assert df["amount"].sum() == 4700.0

    # Smart insights detection
    ins = insights.generate_insights(ref="2026-12-13")
    titles = [i.title for i in ins]
    assert any("Projected Budget Overrun" in t for t in titles)
    assert any("Food Spending Spike" in t for t in titles)
    assert any("Unusually Large Transaction" in t for t in titles)


def test_backup_and_restore_roundtrip(app_ctx, tmp_path):
    exp_svc = app_ctx["expenses"]
    bud_svc = app_ctx["budgets"]
    backup = app_ctx["backup"]

    food = exp_svc.get_category_by_name("Food")
    bud_svc.set_budget("daily", 600)
    e = exp_svc.add_expense("Tea & Snacks", 85, category_id=food.id, expense_date="2026-12-13", expense_time="16:00")

    snap_file = tmp_path / "backup.json"
    backup.export_json_backup(snap_file)

    # Mutate database then restore
    exp_svc.delete_expense(e.id)
    bud_svc.delete_budget("daily")
    assert len(exp_svc.list_expenses()) == 0

    counts = backup.restore_json_backup(snap_file)
    assert counts["expenses"] == 1
    assert counts["budgets"] == 1
    assert len(exp_svc.list_expenses()) == 1
    assert bud_svc.get_budget("daily").amount == 600.0
