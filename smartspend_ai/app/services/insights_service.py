"""Modular rule-based Smart Financial Insights engine (extensible for ML models)."""

from __future__ import annotations

import calendar
from abc import ABC, abstractmethod
from datetime import date, datetime, timedelta
from typing import Optional

from app.database.models import InsightItem
from app.services.analytics_service import AnalyticsService
from app.services.budget_service import BudgetService
from app.services.expense_service import ExpenseService
from app.services.settings_service import SettingsService
from app.utils.date_utils import get_monthly_bounds, get_weekly_bounds, normalize_to_local_date
from app.utils.validators import format_currency


class InsightAnalyzer(ABC):
    """Pluggable interface so ML-based predictors can be added seamlessly later."""

    @abstractmethod
    def analyze(self, ref_date: date) -> list[InsightItem]:
        """Generate insight items as of `ref_date`."""


class InsightsService:
    """Generates actionable, data-backed spending insights and budget projections."""

    MIN_DAYS_FOR_PROJECTION = 2
    MIN_TXNS_FOR_ANOMALY = 3

    def __init__(
        self,
        expense_service: ExpenseService,
        budget_service: BudgetService,
        analytics_service: AnalyticsService,
        settings_service: SettingsService,
    ) -> None:
        self.expense_service = expense_service
        self.budget_service = budget_service
        self.analytics_service = analytics_service
        self.settings_service = settings_service
        self._custom_analyzers: list[InsightAnalyzer] = []

    def register_analyzer(self, analyzer: InsightAnalyzer) -> None:
        self._custom_analyzers.append(analyzer)

    def generate_insights(
        self,
        ref: Optional[date | datetime | str] = None,
    ) -> list[InsightItem]:
        ref_date = normalize_to_local_date(ref)
        _, symbol = self.settings_service.get_currency()
        insights: list[InsightItem] = []

        month_bounds = get_monthly_bounds(ref_date)
        month_df = self.analytics_service.get_expenses_dataframe(
            start_date=month_bounds.start_str,
            end_date=ref_date.isoformat(),
        )

        if month_df.empty:
            insights.append(
                InsightItem(
                    title="Not Enough Data Yet",
                    description=(
                        "Insufficient expense history for this month. Record at least a few "
                        "transactions to unlock spending pace predictions and anomaly detection."
                    ),
                    severity="info",
                    metric_label="0 txns",
                )
            )
            return insights

        # 1. Average daily expenditure & monthly projection
        days_elapsed = max(1, ref_date.day)
        _, days_in_month = calendar.monthrange(ref_date.year, ref_date.month)
        total_month_spent = float(month_df["amount"].sum())
        avg_daily = total_month_spent / days_elapsed

        insights.append(
            InsightItem(
                title="Daily Spending Pace",
                description=(
                    f"Your average daily expenditure this month is "
                    f"{format_currency(avg_daily, symbol)} across {days_elapsed} day(s)."
                ),
                severity="info",
                metric_label=f"{format_currency(avg_daily, symbol)}/day",
            )
        )

        monthly_status = self.budget_service.calculate_budget_status("monthly", ref=ref_date)
        unique_days = int(month_df["expense_date"].nunique())

        if monthly_status.configured_budget > 0:
            if unique_days < self.MIN_DAYS_FOR_PROJECTION and len(month_df) < self.MIN_TXNS_FOR_ANOMALY:
                insights.append(
                    InsightItem(
                        title="Monthly Projection Pending",
                        description=(
                            "Insufficient multi-day history to project month-end spending reliably. "
                            "Keep logging expenses for 2–3 days for an accurate forecast."
                        ),
                        severity="info",
                        metric_label="Low data",
                    )
                )
            else:
                projected_month = round(avg_daily * days_in_month, 2)
                diff = round(projected_month - monthly_status.configured_budget, 2)
                if diff > 0:
                    insights.append(
                        InsightItem(
                            title="Projected Budget Overrun",
                            description=(
                                f"Based on your current spending rate, you may exceed your monthly "
                                f"budget by {format_currency(diff, symbol)} "
                                f"(projected: {format_currency(projected_month, symbol)})."
                            ),
                            severity="alert",
                            metric_label=f"+{format_currency(diff, symbol)}",
                        )
                    )
                else:
                    insights.append(
                        InsightItem(
                            title="On Track for Monthly Savings",
                            description=(
                                f"At your current pace ({format_currency(projected_month, symbol)} projected), "
                                f"you are on track to save {format_currency(abs(diff), symbol)} this month."
                            ),
                            severity="positive",
                            metric_label=f"Save {format_currency(abs(diff), symbol)}",
                        )
                    )

                # Realistic daily spending limit for remaining days
                remaining_days = max(1, days_in_month - ref_date.day + 1)
                if monthly_status.remaining_budget > 0:
                    suggested_daily = round(monthly_status.remaining_budget / remaining_days, 2)
                    insights.append(
                        InsightItem(
                            title="Recommended Daily Limit",
                            description=(
                                f"To stay within your monthly budget, keep daily spending under "
                                f"{format_currency(suggested_daily, symbol)} for the remaining "
                                f"{remaining_days} day(s)."
                            ),
                            severity="info",
                            metric_label=f"{format_currency(suggested_daily, symbol)}/day",
                        )
                    )

        # 2. Week-over-week category comparison
        week_start = self.settings_service.get_week_start_day()
        curr_week = get_weekly_bounds(ref_date, week_start=week_start)
        prev_week = get_weekly_bounds(curr_week.start_date - timedelta(days=1), week_start=week_start)

        curr_w_df = self.analytics_service.get_expenses_dataframe(
            start_date=curr_week.start_str, end_date=ref_date.isoformat()
        )
        prev_w_df = self.analytics_service.get_expenses_dataframe(
            start_date=prev_week.start_str, end_date=prev_week.end_str
        )

        if not curr_w_df.empty and not prev_w_df.empty:
            curr_cats = curr_w_df.groupby("category_name")["amount"].sum()
            prev_cats = prev_w_df.groupby("category_name")["amount"].sum()
            for cat_name, curr_val in curr_cats.items():
                prev_val = float(prev_cats.get(cat_name, 0.0))
                if prev_val > 0 and curr_val > prev_val * 1.15:
                    pct_inc = round(((curr_val - prev_val) / prev_val) * 100.0)
                    insights.append(
                        InsightItem(
                            title=f"{cat_name} Spending Spike",
                            description=(
                                f"You spent {pct_inc}% more on {str(cat_name).lower()} this week "
                                f"({format_currency(float(curr_val), symbol)}) compared to last week "
                                f"({format_currency(prev_val, symbol)})."
                            ),
                            severity="warning",
                            metric_label=f"+{pct_inc}%",
                        )
                    )

        # 3. Unusually large single expense detection
        if len(month_df) >= self.MIN_TXNS_FOR_ANOMALY:
            median_amt = float(month_df["amount"].median())
            max_row = month_df.loc[month_df["amount"].idxmax()]
            max_amt = float(max_row["amount"])
            if median_amt > 0 and max_amt >= median_amt * 2.5 and max_amt >= 500:
                insights.append(
                    InsightItem(
                        title="Unusually Large Transaction",
                        description=(
                            f"'{max_row['title']}' ({format_currency(max_amt, symbol)}) in "
                            f"{max_row['category_name']} is significantly higher than your typical "
                            f"transaction ({format_currency(median_amt, symbol)} median)."
                        ),
                        severity="warning",
                        metric_label=format_currency(max_amt, symbol),
                    )
                )

        # 4. Unusually high expenditure day detection
        daily_totals = month_df.groupby("expense_date")["amount"].sum()
        if len(daily_totals) >= 3:
            day_mean = float(daily_totals.mean())
            peak_day = str(daily_totals.idxmax())
            peak_val = float(daily_totals.max())
            if day_mean > 0 and peak_val >= day_mean * 1.75:
                insights.append(
                    InsightItem(
                        title="High-Spend Day Detected",
                        description=(
                            f"On {peak_day}, you spent {format_currency(peak_val, symbol)}, "
                            f"which is {peak_val / day_mean:.1f}x your active daily average."
                        ),
                        severity="warning",
                        metric_label=peak_day,
                    )
                )

        # 5. Savings opportunity in discretionary categories
        discretionary = {"Entertainment", "Shopping", "Food", "Travel"}
        cat_totals = month_df.groupby("category_name")["amount"].sum().sort_values(ascending=False)
        for cat_name, amt in cat_totals.items():
            if str(cat_name) in discretionary and float(amt) > total_month_spent * 0.25:
                potential_save = round(float(amt) * 0.15, 2)
                insights.append(
                    InsightItem(
                        title=f"Savings Opportunity: {cat_name}",
                        description=(
                            f"{cat_name} accounts for {float(amt) / total_month_spent * 100:.0f}% of your "
                            f"monthly spending. Trimming it by 15% could save {format_currency(potential_save, symbol)}."
                        ),
                        severity="positive",
                        metric_label=f"Save {format_currency(potential_save, symbol)}",
                    )
                )
                break

        for analyzer in self._custom_analyzers:
            insights.extend(analyzer.analyze(ref_date))

        return insights
