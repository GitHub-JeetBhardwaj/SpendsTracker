"""Automated tests for intelligent notifications, thresholds, dedup, resets, and edits/deletes."""

from __future__ import annotations

from datetime import date


def test_threshold_progression_50_75_90_100_and_above(app_ctx):
    exp_svc = app_ctx["expenses"]
    bud_svc = app_ctx["budgets"]
    disp = app_ctx["dispatcher"]
    food = exp_svc.get_category_by_name("Food")

    bud_svc.set_budget("daily", 1000)

    # 50%
    exp_svc.add_expense("Breakfast", 500, category_id=food.id, expense_date="2026-12-13", expense_time="08:00")
    assert len(disp.items) == 1
    assert "50%" in disp.items[-1].message

    # Duplicate check below 75% (60%) -> should NOT resend 50%
    exp_svc.add_expense("Coffee", 100, category_id=food.id, expense_date="2026-12-13", expense_time="10:00")
    assert len(disp.items) == 1

    # 75%
    exp_svc.add_expense("Lunch", 150, category_id=food.id, expense_date="2026-12-13", expense_time="13:00")
    assert len(disp.items) == 2
    assert "Warning" in disp.items[-1].title

    # 90%
    exp_svc.add_expense("Snacks", 150, category_id=food.id, expense_date="2026-12-13", expense_time="17:00")
    assert len(disp.items) == 3
    assert "Daily Budget Alert!" == disp.items[-1].title
    assert "Only ₹100 remains" in disp.items[-1].message

    # Above 100% (₹1,150 total -> exceeded by ₹150)
    exp_svc.add_expense("Dinner", 250, category_id=food.id, expense_date="2026-12-13", expense_time="21:00")
    assert len(disp.items) == 4
    assert disp.items[-1].title == "Budget Exceeded!"
    assert "exceeded your daily budget by ₹150" in disp.items[-1].message

    # Further spending in same period must NOT duplicate 100% notification
    exp_svc.add_expense("Dessert", 50, category_id=food.id, expense_date="2026-12-13", expense_time="22:00")
    assert len(disp.items) == 4


def test_notification_reset_on_new_period(app_ctx):
    exp_svc = app_ctx["expenses"]
    bud_svc = app_ctx["budgets"]
    disp = app_ctx["dispatcher"]
    clock = app_ctx["clock"]
    food = exp_svc.get_category_by_name("Food")

    bud_svc.set_budget("daily", 500)

    # Day 1: cross 90%
    exp_svc.add_expense("Day1 Meal", 450, category_id=food.id, expense_date="2026-12-13", expense_time="12:00")
    assert len(disp.items) == 1

    # Advance clock to next day -> daily notifications must reset
    clock.current = date(2026, 12, 14)
    exp_svc.add_expense("Day2 Meal", 450, category_id=food.id, expense_date="2026-12-14", expense_time="12:00")
    assert len(disp.items) == 2


def test_no_false_notifications_on_edit_down_or_delete(app_ctx):
    exp_svc = app_ctx["expenses"]
    bud_svc = app_ctx["budgets"]
    disp = app_ctx["dispatcher"]
    food = exp_svc.get_category_by_name("Food")

    bud_svc.set_budget("daily", 1000)
    e1 = exp_svc.add_expense("Grocery", 400, category_id=food.id, expense_date="2026-12-13", expense_time="10:00")
    e2 = exp_svc.add_expense("Dinner", 380, category_id=food.id, expense_date="2026-12-13", expense_time="19:00")
    # 780 / 1000 = 78% -> triggered 75% alert once
    assert len(disp.items) == 1

    # Edit downward (380 -> 200) must NOT fire any notification
    exp_svc.update_expense(e2.id, amount=200)
    assert len(disp.items) == 1

    # Delete e1 must NOT fire any notification
    exp_svc.delete_expense(e1.id)
    assert len(disp.items) == 1

    # Edit upward past 90% (add 750 -> total 950) SHOULD fire 90%
    exp_svc.update_expense(e2.id, amount=950)
    assert len(disp.items) == 2
    assert "Alert" in disp.items[-1].title


def test_category_alert_and_disable_toggle(app_ctx):
    exp_svc = app_ctx["expenses"]
    bud_svc = app_ctx["budgets"]
    settings = app_ctx["settings"]
    disp = app_ctx["dispatcher"]
    food = exp_svc.get_category_by_name("Food")

    bud_svc.set_budget("category_monthly", 2000, category_id=food.id)
    exp_svc.add_expense("Team Lunch", 1800, category_id=food.id, expense_date="2026-12-13", expense_time="13:00")
    assert len(disp.items) == 1
    assert "Food Budget Alert!" == disp.items[-1].title

    # Disable category alerts and verify no new alert fires
    settings.set_bool("notify_category", False)
    exp_svc.add_expense("Dinner", 500, category_id=food.id, expense_date="2026-12-13", expense_time="20:00")
    assert len(disp.items) == 1


def test_jump_across_multiple_thresholds_and_custom_thresholds(app_ctx):
    exp_svc = app_ctx["expenses"]
    bud_svc = app_ctx["budgets"]
    settings = app_ctx["settings"]
    disp = app_ctx["dispatcher"]
    food = exp_svc.get_category_by_name("Food")

    settings.set_notification_thresholds([60, 85])
    bud_svc.set_budget("daily", 1000)

    # Single jump to 90% crosses both 60% and 85% -> only highest (85%) should dispatch
    exp_svc.add_expense("Catering", 900, category_id=food.id, expense_date="2026-12-13", expense_time="12:00")
    assert len(disp.items) == 1
    assert "85%" in disp.items[0].message or "90%" in disp.items[0].message

    # Another small expense at 95% must not fire superseded 60%
    exp_svc.add_expense("Water", 50, category_id=food.id, expense_date="2026-12-13", expense_time="14:00")
    assert len(disp.items) == 1


def test_background_service_cycle_runs_cleanly(app_ctx, monkeypatch):
    from service import main as bg_main

    bud_svc = app_ctx["budgets"]
    exp_svc = app_ctx["expenses"]
    food = exp_svc.get_category_by_name("Food")
    bud_svc.set_budget("daily", 500)
    today_str = app_ctx["clock"]().isoformat()
    exp_svc.add_expense("Lunch", 450, category_id=food.id, expense_date=today_str, expense_time="12:00")

    monkeypatch.setattr(bg_main.AndroidAndPlyerDispatcher, "dispatch", lambda self, t, m, notification_id=1001: "test")
    bg_main.run_once(db=app_ctx["db"])
    history = app_ctx["notifications"].list_history()
    assert len(history) >= 1

