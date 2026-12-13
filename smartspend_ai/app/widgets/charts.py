"""Matplotlib PNG-to-Kivy texture chart widget."""

from __future__ import annotations

import io

from kivy.core.image import Image as CoreImage
from kivy.metrics import dp
from kivy.uix.image import Image
from kivy.utils import get_color_from_hex
from kivymd.uix.card import MDCard

from app.utils.constants import PALETTE


class ChartViewer(MDCard):
    """Renders Matplotlib PNG bytes as a crisp responsive Kivy texture."""

    def __init__(self, dark_mode: bool = False, **kwargs) -> None:
        theme = PALETTE["dark"] if dark_mode else PALETTE["light"]
        super().__init__(
            orientation="vertical",
            size_hint_y=None,
            height=dp(260),
            padding=dp(8),
            radius=[dp(14)],
            elevation=1,
            md_bg_color=get_color_from_hex(theme["surface"]),
            **kwargs,
        )
        self.image_widget = Image(fit_mode="contain")
        self.add_widget(self.image_widget)

    def update_chart_bytes(self, png_bytes: bytes, dark_mode: bool = False) -> None:
        theme = PALETTE["dark"] if dark_mode else PALETTE["light"]
        self.md_bg_color = get_color_from_hex(theme["surface"])
        buf = io.BytesIO(png_bytes)
        core_img = CoreImage(buf, ext="png")
        self.image_widget.texture = core_img.texture
