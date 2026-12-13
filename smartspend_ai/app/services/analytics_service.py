"""Pandas + Matplotlib analytics and CSV export service."""

from __future__ import annotations

import io
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional

import matplotlib
matplotlib.use("Agg")
from matplotlib.figure import Figure
import pandas as pd

from app.database.db_manager import DatabaseManager
from app.services.budget_service import BudgetService
from app.services.expense_service import ExpenseService
from app.services.settings_service import SettingsService
from app.utils.constants import PALETTE
from app.utils.date_utils import get_monthly_bounds, get_weekly_bounds, normalize_to_local_date


@dataclass
class AnalyticsSummary:
    """Computed financial metrics over a selected date range."""

    start_date: str
    end_date: str
    total_expenditure: float
    transaction_count: int
    average_daily_expenditure: float
    highest_spending_category: str
    highest_category_amount: float
    highest_single_title: str
    highest_single_amount: float
    budget_configured: float
    budget_variance: float
    category_totals: dict[str, float]
    daily_totals: dict[str, float]
    weekly_totals: dict[str, float]
    monthly_totals: dict[str, float]


class AnalyticsService:
    """Performs Pandas aggregations, Matplotlib chart rendering, and CSV export."""

    def __init__(
        self,
        db: DatabaseManager,
        expense_service: ExpenseService,
        budget_service: BudgetService,
        settings_service: SettingsService,
    ) -> None:
        self.db = db
        self.expense_service = expense_service
        self.budget_service = budget_service
        self.settings_service = settings_service

    def get_expenses_dataframe(
        self,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        category_id: Optional[int] = None,
    ) -> pd.DataFrame:
        """Load filtered expenses into a Pandas DataFrame with normalized types."""
        expenses = self.expense_service.list_expenses(
            category_id=category_id,
            start_date=start_date,
            end_date=end_date,
            sort_by="date_asc",
        )
        if not expenses:
            return pd.DataFrame(
                columns=[
                    "id",
                    "transaction_uid",
                    "title",
                    "amount",
                    "category_id",
                    "category_name",
                    "category_color",
                    "expense_date",
                    "expense_time",
                    "payment_method",
                    "description",
                    "source",
                ]
            )
        rows = [
            {
                "id": e.id,
                "transaction_uid": e.transaction_uid,
                "title": e.title,
                "amount": float(e.amount),
                "category_id": e.category_id,
                "category_name": e.category_name,
                "category_color": e.category_color,
                "expense_date": e.expense_date,
                "expense_time": e.expense_time,
                "payment_method": e.payment_method,
                "description": e.description,
                "source": e.source,
            }
            for e in expenses
        ]
        df = pd.DataFrame(rows)
        df["dt"] = pd.to_datetime(df["expense_date"])
        return df

    def compute_summary(
        self,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        ref_date: Optional[date | datetime | str] = None,
    ) -> AnalyticsSummary:
        """Calculate comprehensive spending KPIs and time-series breakdowns."""
        ref = normalize_to_local_date(ref_date)
        if start_date is None or end_date is None:
            m_bounds = get_monthly_bounds(ref)
            start_date = start_date or m_bounds.start_str
            end_date = end_date or m_bounds.end_str

        df = self.get_expenses_dataframe(start_date=start_date, end_date=end_date)
        start_d = normalize_to_local_date(start_date)
        end_d = normalize_to_local_date(end_date)
        total_days = max(1, (end_d - start_d).days + 1)

        monthly_budget = self.budget_service.get_budget("monthly")
        budget_amount = monthly_budget.amount if (monthly_budget and monthly_budget.is_active) else 0.0

        if df.empty:
            return AnalyticsSummary(
                start_date=start_date,
                end_date=end_date,
                total_expenditure=0.0,
                transaction_count=0,
                average_daily_expenditure=0.0,
                highest_spending_category="None",
                highest_category_amount=0.0,
                highest_single_title="None",
                highest_single_amount=0.0,
                budget_configured=budget_amount,
                budget_variance=round(budget_amount, 2),
                category_totals={},
                daily_totals={},
                weekly_totals={},
                monthly_totals={},
            )

        total_spent = round(float(df["amount"].sum()), 2)
        avg_daily = round(total_spent / total_days, 2)

        cat_series = df.groupby("category_name")["amount"].sum().sort_values(ascending=False)
        category_totals = {str(k): round(float(v), 2) for k, v in cat_series.items()}
        top_cat = str(cat_series.index[0])
        top_cat_amt = round(float(cat_series.iloc[0]), 2)

        top_row = df.loc[df["amount"].idxmax()]
        highest_single_title = str(top_row["title"])
        highest_single_amount = round(float(top_row["amount"]), 2)

        daily_series = df.groupby("expense_date")["amount"].sum().sort_index()
        daily_totals = {str(k): round(float(v), 2) for k, v in daily_series.items()}

        df["week_key"] = df["dt"].apply(lambda x: get_weekly_bounds(x.date()).period_key)
        weekly_series = df.groupby("week_key")["amount"].sum()
        weekly_totals = {str(k): round(float(v), 2) for k, v in weekly_series.items()}

        df["month_key"] = df["dt"].dt.strftime("%Y-%m")
        monthly_series = df.groupby("month_key")["amount"].sum().sort_index()
        monthly_totals = {str(k): round(float(v), 2) for k, v in monthly_series.items()}

        return AnalyticsSummary(
            start_date=start_date,
            end_date=end_date,
            total_expenditure=total_spent,
            transaction_count=int(len(df)),
            average_daily_expenditure=avg_daily,
            highest_spending_category=top_cat,
            highest_category_amount=top_cat_amt,
            highest_single_title=highest_single_title,
            highest_single_amount=highest_single_amount,
            budget_configured=round(budget_amount, 2),
            budget_variance=round(budget_amount - total_spent, 2) if budget_amount > 0 else 0.0,
            category_totals=category_totals,
            daily_totals=daily_totals,
            weekly_totals=weekly_totals,
            monthly_totals=monthly_totals,
        )

    def get_period_comparison_summary(
        self,
        ref_date: Optional[date | datetime | str] = None,
    ) -> dict[str, AnalyticsSummary]:
        """Return weekly and monthly summaries for quick reporting."""
        ref = normalize_to_local_date(ref_date)
        week_start = self.settings_service.get_week_start_day()
        w_bounds = get_weekly_bounds(ref, week_start=week_start)
        m_bounds = get_monthly_bounds(ref)
        return {
            "weekly": self.compute_summary(w_bounds.start_str, w_bounds.end_str, ref_date=ref),
            "monthly": self.compute_summary(m_bounds.start_str, m_bounds.end_str, ref_date=ref),
        }

    # ------------------------------------------------------------------
    # Matplotlib Chart Rendering (PNG Bytes for crisp Kivy Image rendering)
    # ------------------------------------------------------------------

    @staticmethod
    def _theme_colors(dark_mode: bool) -> dict[str, str]:
        theme = PALETTE["dark"] if dark_mode else PALETTE["light"]
        return {
            "bg": theme["surface"],
            "text": theme["text_primary"],
            "muted": theme["text_secondary"],
            "grid": theme["divider"],
            "primary": PALETTE["secondary"] if dark_mode else PALETTE["primary"],
            "accent": PALETTE["secondary"],
            "danger": PALETTE["danger"],
        }

    @staticmethod
    def _figure_to_png_bytes(fig: Figure) -> bytes:
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=150, bbox_inches="tight", facecolor=fig.get_facecolor())
        buf.seek(0)
        return buf.getvalue()

    def _empty_chart(self, title: str, dark_mode: bool = False) -> bytes:
        colors = self._theme_colors(dark_mode)
        fig = Figure(figsize=(6.4, 3.6), facecolor=colors["bg"])
        ax = fig.add_subplot(111)
        ax.set_facecolor(colors["bg"])
        ax.text(
            0.5,
            0.5,
            "No expenses recorded for this period",
            ha="center",
            va="center",
            fontsize=11,
            color=colors["muted"],
            transform=ax.transAxes,
        )
        ax.set_title(title, fontsize=12, fontweight="bold", color=colors["text"], pad=10)
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_visible(False)
        return self._figure_to_png_bytes(fig)

    def render_chart(
        self,
        chart_type: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        dark_mode: bool = False,
    ) -> bytes:
        """Render requested chart ('daily', 'weekly', 'monthly', 'category_pie', 'trend', 'budget_vs_actual')."""
        summary = self.compute_summary(start_date=start_date, end_date=end_date)
        _, symbol = self.settings_service.get_currency()
        colors = self._theme_colors(dark_mode)

        if summary.transaction_count == 0 and chart_type != "budget_vs_actual":
            titles = {
                "daily": "Daily Expenditure",
                "weekly": "Weekly Expenditure",
                "monthly": "Monthly Expenditure",
                "category_pie": "Category Breakdown",
                "trend": "Cumulative Monthly Spending Trend",
            }
            return self._empty_chart(titles.get(chart_type, "Spending Analytics"), dark_mode=dark_mode)

        fig = Figure(figsize=(6.5, 3.8), facecolor=colors["bg"])
        ax = fig.add_subplot(111)
        ax.set_facecolor(colors["bg"])
        ax.tick_params(colors=colors["muted"], labelsize=8.5)
        for spine in ("top", "right"):
            ax.spines[spine].set_visible(False)
        for spine in ("left", "bottom"):
            ax.spines[spine].set_color(colors["grid"])

        if chart_type == "daily":
            labels = [d[-5:] for d in summary.daily_totals.keys()]
            values = list(summary.daily_totals.values())
            ax.bar(labels, values, color=colors["primary"], width=0.6, zorder=3)
            ax.grid(axis="y", color=colors["grid"], linestyle="--", alpha=0.6, zorder=0)
            ax.set_title(f"Daily Expenditure ({symbol})", color=colors["text"], fontsize=12, fontweight="bold")
            if len(labels) > 7:
                ax.tick_params(axis="x", rotation=35)

        elif chart_type == "weekly":
            labels = list(summary.weekly_totals.keys())
            values = list(summary.weekly_totals.values())
            ax.bar(labels, values, color=colors["accent"], width=0.55, zorder=3)
            ax.grid(axis="y", color=colors["grid"], linestyle="--", alpha=0.6, zorder=0)
            ax.set_title(f"Weekly Expenditure ({symbol})", color=colors["text"], fontsize=12, fontweight="bold")

        elif chart_type == "monthly":
            # Pull wider 6-month context if single month selected
            end_d = normalize_to_local_date(summary.end_date)
            six_months_ago = (end_d.replace(day=1) - timedelta(days=150)).replace(day=1).isoformat()
            wide = self.compute_summary(start_date=six_months_ago, end_date=summary.end_date)
            labels = list(wide.monthly_totals.keys()) or list(summary.monthly_totals.keys())
            values = list(wide.monthly_totals.values()) or list(summary.monthly_totals.values())
            ax.bar(labels, values, color=colors["primary"], width=0.5, zorder=3)
            ax.grid(axis="y", color=colors["grid"], linestyle="--", alpha=0.6, zorder=0)
            ax.set_title(f"Monthly Expenditure ({symbol})", color=colors["text"], fontsize=12, fontweight="bold")

        elif chart_type == "category_pie":
            labels = list(summary.category_totals.keys())
            values = list(summary.category_totals.values())
            cat_colors = [
                "#EF6C00", "#1565C0", "#8E24AA", "#D81B60", "#00838F",
                "#C62828", "#F9A825", "#2E7D32", "#0277BD", "#546E7A",
            ]
            wedges, texts, autotexts = ax.pie(
                values,
                labels=labels,
                autopct="%1.1f%%",
                startangle=140,
                colors=cat_colors[: len(values)],
                pctdistance=0.76,
                wedgeprops={"width": 0.48, "edgecolor": colors["bg"]},
                textprops={"color": colors["text"], "fontsize": 8.5},
            )
            for at in autotexts:
                at.set_color("#FFFFFF")
                at.set_fontsize(8)
                at.set_fontweight("bold")
            ax.set_title("Category-wise Expenditure", color=colors["text"], fontsize=12, fontweight="bold")

        elif chart_type == "trend":
            dates = list(summary.daily_totals.keys())
            values = list(summary.daily_totals.values())
            cumulative = pd.Series(values).cumsum().tolist()
            short_dates = [d[-5:] for d in dates]
            ax.plot(short_dates, cumulative, marker="o", linewidth=2.2, color=colors["accent"], label="Cumulative Spend")
            ax.fill_between(range(len(short_dates)), cumulative, color=colors["accent"], alpha=0.14)
            if summary.budget_configured > 0:
                ax.axhline(
                    summary.budget_configured,
                    color=colors["danger"],
                    linestyle="--",
                    linewidth=1.5,
                    label=f"Monthly Budget ({symbol}{summary.budget_configured:,.0f})",
                )
                ax.legend(frameon=False, fontsize=8.5, labelcolor=colors["text"])
            ax.grid(axis="y", color=colors["grid"], linestyle="--", alpha=0.6)
            ax.set_title(f"Monthly Spending Trend ({symbol})", color=colors["text"], fontsize=12, fontweight="bold")
            if len(short_dates) > 7:
                ax.tick_params(axis="x", rotation=35)

        else:  # budget_vs_actual
            scopes = ["daily", "weekly", "monthly"]
            labels = ["Daily", "Weekly", "Monthly"]
            budgets = []
            actuals = []
            for sc in scopes:
                st = self.budget_service.calculate_budget_status(sc, ref=summary.end_date)
                budgets.append(st.configured_budget)
                actuals.append(st.spent_amount)

            if sum(budgets) == 0 and sum(actuals) == 0:
                return self._empty_chart("Budget vs Actual Spending", dark_mode=dark_mode)

            x = range(len(labels))
            width = 0.34
            ax.bar([i - width / 2 for i in x], budgets, width=width, label="Budget", color=colors["primary"], zorder=3)
            ax.bar([i + width / 2 for i in x], actuals, width=width, label="Actual", color=colors["accent"], zorder=3)
            ax.set_xticks(list(x))
            ax.set_xticklabels(labels)
            ax.grid(axis="y", color=colors["grid"], linestyle="--", alpha=0.6, zorder=0)
            ax.legend(frameon=False, fontsize=8.5, labelcolor=colors["text"])
            ax.set_title(f"Budget vs Actual Spending ({symbol})", color=colors["text"], fontsize=12, fontweight="bold")

        fig.tight_layout()
        return self._figure_to_png_bytes(fig)

    # ------------------------------------------------------------------
    # CSV Export
    # ------------------------------------------------------------------

    def export_expenses_csv(
        self,
        output_path: str | Path,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        category_id: Optional[int] = None,
    ) -> Path:
        """Export filtered expense history to a UTF-8 CSV file."""
        target = Path(output_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        df = self.get_expenses_dataframe(
            start_date=start_date,
            end_date=end_date,
            category_id=category_id,
        )
        export_cols = [
            "transaction_uid",
            "title",
            "amount",
            "category_name",
            "expense_date",
            "expense_time",
            "payment_method",
            "description",
            "source",
        ]
        if df.empty:
            pd.DataFrame(columns=export_cols).to_csv(target, index=False, encoding="utf-8-sig")
        else:
            df[export_cols].to_csv(target, index=False, encoding="utf-8-sig")
        return target
