"""Analytics, Pandas/Matplotlib visualizations, Smart Insights, and CSV export screen."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path

from kivy.metrics import dp
from kivy.uix.scrollview import ScrollView
from kivy.utils import get_color_from_hex
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.button import MDFlatButton, MDRaisedButton
from kivymd.uix.card import MDCard
from kivymd.uix.dialog import MDDialog
from kivymd.uix.gridlayout import MDGridLayout
from kivymd.uix.label import MDIcon, MDLabel
from kivymd.uix.textfield import MDTextField

from app.screens import SmartSpendBaseScreen, show_toast
from app.utils.constants import PALETTE
from app.utils.date_utils import get_monthly_bounds, get_weekly_bounds
from app.utils.validators import format_currency, validate_date
from app.widgets.charts import ChartViewer


class AnalyticsScreen(SmartSpendBaseScreen):
    """Interactive analytics dashboard with Matplotlib charts and smart financial insights."""

    CHART_TYPES: tuple[tuple[str, str], ...] = (
        ("daily", "Daily"),
        ("weekly", "Weekly"),
        ("monthly", "Monthly"),
        ("category_pie", "Categories"),
        ("trend", "Trend"),
        ("budget_vs_actual", "Budget vs Actual"),
    )

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        today = date.today()
        m_bounds = get_monthly_bounds(today)
        self.start_date: str = m_bounds.start_str
        self.end_date: str = m_bounds.end_str
        self.range_label: str = "This Month"
        self.active_chart: str = "category_pie"

        self.scroll = ScrollView()
        self.container = MDBoxLayout(
            orientation="vertical",
            spacing=dp(12),
            padding=(dp(14), dp(14), dp(14), dp(24)),
            size_hint_y=None,
        )
        self.container.bind(minimum_height=self.container.setter("height"))
        self.scroll.add_widget(self.container)
        self.add_widget(self.scroll)

    def _set_preset_range(self, preset: str) -> None:
        today = date.today()
        if preset == "week":
            wb = get_weekly_bounds(today, week_start=self.app.settings_service.get_week_start_day())
            self.start_date, self.end_date = wb.start_str, wb.end_str
            self.range_label = "This Week"
        elif preset == "30d":
            self.start_date = (today - timedelta(days=29)).isoformat()
            self.end_date = today.isoformat()
            self.range_label = "Last 30 Days"
        else:
            mb = get_monthly_bounds(today)
            self.start_date, self.end_date = mb.start_str, mb.end_str
            self.range_label = "This Month"
        self.refresh()

    def _open_custom_range_dialog(self) -> None:
        content = MDBoxLayout(orientation="vertical", spacing=dp(8), size_hint_y=None, height=dp(120))
        start_f = MDTextField(hint_text="Start Date (YYYY-MM-DD)", text=self.start_date)
        end_f = MDTextField(hint_text="End Date (YYYY-MM-DD)", text=self.end_date)
        content.add_widget(start_f)
        content.add_widget(end_f)

        dlg_holder: list[MDDialog] = []

        def _apply(*_args):
            try:
                s = validate_date(start_f.text)
                e = validate_date(end_f.text)
                if s > e:
                    show_toast("Start date cannot be after end date.")
                    return
                self.start_date = s
                self.end_date = e
                self.range_label = f"{s} to {e}"
                dlg_holder[0].dismiss()
                self.refresh()
            except Exception as exc:
                show_toast(str(exc))

        dlg = MDDialog(
            title="Custom Analytics Date Range",
            type="custom",
            content_cls=content,
            buttons=[
                MDFlatButton(text="CANCEL", on_release=lambda *_a: dlg_holder[0].dismiss()),
                MDRaisedButton(text="APPLY", on_release=_apply),
            ],
        )
        dlg_holder.append(dlg)
        dlg.open()

    def _export_csv(self) -> None:
        try:
            export_dir = self.app.get_export_directory()
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            out_path = Path(export_dir) / f"smartspend_expenses_{stamp}.csv"
            saved = self.app.analytics_service.export_expenses_csv(
                out_path,
                start_date=self.start_date,
                end_date=self.end_date,
            )
            show_toast(f"CSV exported: {saved.name}")
        except Exception as exc:
            show_toast(f"CSV export failed: {exc}")

    def _select_chart(self, chart_key: str) -> None:
        self.active_chart = chart_key
        self.refresh()

    def _kpi_card(self, title: str, value: str, subtitle: str = "") -> MDCard:
        theme = self.theme_colors
        card = MDCard(
            orientation="vertical",
            size_hint_y=None,
            height=dp(84),
            padding=dp(12),
            spacing=dp(2),
            radius=[dp(14)],
            elevation=1,
            md_bg_color=get_color_from_hex(theme["surface"]),
        )
        card.add_widget(
            MDLabel(
                text=title,
                font_style="Caption",
                theme_text_color="Custom",
                text_color=get_color_from_hex(theme["text_secondary"]),
                adaptive_height=True,
            )
        )
        card.add_widget(
            MDLabel(
                text=value,
                bold=True,
                font_style="Subtitle1",
                shorten=True,
                theme_text_color="Custom",
                text_color=get_color_from_hex(theme["text_primary"]),
                adaptive_height=True,
            )
        )
        if subtitle:
            card.add_widget(
                MDLabel(
                    text=subtitle,
                    font_style="Caption",
                    shorten=True,
                    theme_text_color="Custom",
                    text_color=get_color_from_hex(PALETTE["secondary"]),
                    adaptive_height=True,
                )
            )
        return card

    def refresh(self) -> None:
        self.apply_background()
        self.container.clear_widgets()
        if self.app is None:
            return

        theme = self.theme_colors
        sym = self.app.currency_symbol
        summary = self.app.analytics_service.compute_summary(
            start_date=self.start_date,
            end_date=self.end_date,
        )

        # 1. Date Range Controls & CSV Export
        range_row = MDBoxLayout(orientation="horizontal", spacing=dp(6), adaptive_height=True)
        for key, lbl in (("week", "Week"), ("month", "Month"), ("30d", "30 Days")):
            range_row.add_widget(
                MDRaisedButton(
                    text=lbl,
                    size_hint_x=0.22,
                    md_bg_color=get_color_from_hex(PALETTE["primary"]),
                    on_release=lambda *_a, k=key: self._set_preset_range(k),
                )
            )
        range_row.add_widget(
            MDRaisedButton(
                text="Custom",
                size_hint_x=0.22,
                md_bg_color=get_color_from_hex(PALETTE["primary_light"]),
                on_release=lambda *_a: self._open_custom_range_dialog(),
            )
        )
        range_row.add_widget(
            MDRaisedButton(
                text="CSV",
                size_hint_x=0.12,
                md_bg_color=get_color_from_hex(PALETTE["secondary"]),
                on_release=lambda *_a: self._export_csv(),
            )
        )
        self.container.add_widget(range_row)

        self.container.add_widget(
            MDLabel(
                text=f"Range: {self.range_label} ({self.start_date} to {self.end_date})",
                font_style="Caption",
                theme_text_color="Custom",
                text_color=get_color_from_hex(theme["text_secondary"]),
                adaptive_height=True,
            )
        )

        # 2. KPI Grid
        kpi_grid = MDGridLayout(cols=2, spacing=dp(8), adaptive_height=True)
        kpi_grid.add_widget(
            self._kpi_card(
                "Total Expenditure",
                format_currency(summary.total_expenditure, sym),
                f"{summary.transaction_count} transactions",
            )
        )
        kpi_grid.add_widget(
            self._kpi_card(
                "Avg Daily Spend",
                format_currency(summary.average_daily_expenditure, sym),
                "Across selected range",
            )
        )
        kpi_grid.add_widget(
            self._kpi_card(
                "Top Category",
                summary.highest_spending_category,
                format_currency(summary.highest_category_amount, sym),
            )
        )
        kpi_grid.add_widget(
            self._kpi_card(
                "Highest Transaction",
                format_currency(summary.highest_single_amount, sym),
                summary.highest_single_title,
            )
        )
        self.container.add_widget(kpi_grid)

        # 3. Chart Type Switcher + Matplotlib Chart Viewer
        chart_btns = MDGridLayout(cols=3, spacing=dp(6), adaptive_height=True)
        for c_key, c_lbl in self.CHART_TYPES:
            is_active = c_key == self.active_chart
            chart_btns.add_widget(
                MDRaisedButton(
                    text=c_lbl,
                    size_hint_x=1,
                    md_bg_color=get_color_from_hex(
                        PALETTE["secondary"] if is_active else PALETTE["primary_light"]
                    ),
                    on_release=lambda *_a, k=c_key: self._select_chart(k),
                )
            )
        self.container.add_widget(chart_btns)

        png_bytes = self.app.analytics_service.render_chart(
            chart_type=self.active_chart,
            start_date=self.start_date,
            end_date=self.end_date,
            dark_mode=self.dark_mode,
        )
        viewer = ChartViewer(dark_mode=self.dark_mode)
        viewer.update_chart_bytes(png_bytes, dark_mode=self.dark_mode)
        self.container.add_widget(viewer)

        # 4. Weekly & Monthly Summaries
        period_sums = self.app.analytics_service.get_period_comparison_summary()
        sum_card = MDCard(
            orientation="vertical",
            size_hint_y=None,
            height=dp(96),
            padding=dp(14),
            spacing=dp(4),
            radius=[dp(14)],
            elevation=1,
            md_bg_color=get_color_from_hex(theme["surface"]),
        )
        sum_card.add_widget(
            MDLabel(
                text="Weekly & Monthly Financial Summary",
                bold=True,
                font_style="Subtitle2",
                theme_text_color="Custom",
                text_color=get_color_from_hex(theme["text_primary"]),
                adaptive_height=True,
            )
        )
        w_s = period_sums["weekly"]
        m_s = period_sums["monthly"]
        sum_card.add_widget(
            MDLabel(
                text=f"This Week: {format_currency(w_s.total_expenditure, sym)} ({w_s.transaction_count} txns) • Top: {w_s.highest_spending_category}",
                font_style="Caption",
                theme_text_color="Custom",
                text_color=get_color_from_hex(theme["text_secondary"]),
                adaptive_height=True,
            )
        )
        sum_card.add_widget(
            MDLabel(
                text=f"This Month: {format_currency(m_s.total_expenditure, sym)} ({m_s.transaction_count} txns) • Avg/day: {format_currency(m_s.average_daily_expenditure, sym)}",
                font_style="Caption",
                theme_text_color="Custom",
                text_color=get_color_from_hex(theme["text_secondary"]),
                adaptive_height=True,
            )
        )
        self.container.add_widget(sum_card)

        # 5. Smart Financial Insights
        self.container.add_widget(
            MDLabel(
                text="Smart Financial Insights",
                bold=True,
                font_style="Subtitle1",
                theme_text_color="Custom",
                text_color=get_color_from_hex(theme["text_primary"]),
                adaptive_height=True,
                padding=(0, dp(4)),
            )
        )

        insights = self.app.insights_service.generate_insights()
        severity_meta = {
            "alert": ("alert-circle", PALETTE["danger"]),
            "warning": ("alert", PALETTE["warning"]),
            "positive": ("check-circle", PALETTE["success"]),
            "info": ("lightbulb-on-outline", PALETTE["info"]),
        }
        for item in insights:
            icon_name, color_hex = severity_meta.get(item.severity, ("information", PALETTE["info"]))
            card = MDCard(
                orientation="horizontal",
                size_hint_y=None,
                height=dp(96),
                padding=dp(12),
                spacing=dp(10),
                radius=[dp(14)],
                elevation=1,
                md_bg_color=get_color_from_hex(theme["surface"]),
            )
            card.add_widget(
                MDIcon(
                    icon=icon_name,
                    theme_text_color="Custom",
                    text_color=get_color_from_hex(color_hex),
                    size_hint_x=None,
                    width=dp(28),
                    pos_hint={"center_y": 0.5},
                )
            )
            txt_col = MDBoxLayout(orientation="vertical", spacing=dp(2), pos_hint={"center_y": 0.5})
            hdr_row = MDBoxLayout(orientation="horizontal", adaptive_height=True)
            hdr_row.add_widget(
                MDLabel(
                    text=item.title,
                    bold=True,
                    font_style="Subtitle2",
                    theme_text_color="Custom",
                    text_color=get_color_from_hex(theme["text_primary"]),
                    adaptive_height=True,
                )
            )
            if item.metric_label:
                hdr_row.add_widget(
                    MDLabel(
                        text=item.metric_label,
                        bold=True,
                        font_style="Caption",
                        halign="right",
                        theme_text_color="Custom",
                        text_color=get_color_from_hex(color_hex),
                        adaptive_height=True,
                    )
                )
            txt_col.add_widget(hdr_row)
            txt_col.add_widget(
                MDLabel(
                    text=item.description,
                    font_style="Caption",
                    theme_text_color="Custom",
                    text_color=get_color_from_hex(theme["text_secondary"]),
                    adaptive_height=True,
                )
            )
            card.add_widget(txt_col)
            self.container.add_widget(card)
