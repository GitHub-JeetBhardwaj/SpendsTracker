"""Input validation and formatting helpers."""

from __future__ import annotations

import math
from typing import Iterable, Optional

from app.utils.constants import PAYMENT_METHODS, TRANSACTION_SOURCES
from app.utils.date_utils import parse_date_str, parse_time_str


class ValidationError(ValueError):
    """Raised when user or external input fails domain validation."""


def validate_title(title: str) -> str:
    """Ensure expense or category title is non-empty and within safe length."""
    cleaned = " ".join((title or "").strip().split())
    if not cleaned:
        raise ValidationError("Title cannot be empty.")
    if len(cleaned) > 120:
        raise ValidationError("Title cannot exceed 120 characters.")
    return cleaned


def validate_amount(amount: float | int | str, allow_zero: bool = False) -> float:
    """Validate monetary amount: finite, non-negative, and > 0 unless allow_zero."""
    if isinstance(amount, bool):
        raise ValidationError("Amount must be a valid number.")
    try:
        numeric = float(str(amount).replace(",", "").strip())
    except (ValueError, TypeError) as exc:
        raise ValidationError("Amount must be a valid number.") from exc

    if not math.isfinite(numeric):
        raise ValidationError("Amount must be a finite number.")
    if allow_zero:
        if numeric < 0:
            raise ValidationError("Amount cannot be negative.")
    else:
        if numeric <= 0:
            raise ValidationError("Amount must be greater than zero.")
    if numeric > 1_000_000_000:
        raise ValidationError("Amount exceeds maximum allowed limit.")
    return round(numeric, 2)


def validate_date(date_str: str) -> str:
    """Validate and normalize date string to YYYY-MM-DD."""
    try:
        return parse_date_str(date_str).isoformat()
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc


def validate_time(time_str: str) -> str:
    """Validate and normalize time string to HH:MM:SS."""
    try:
        return parse_time_str(time_str).strftime("%H:%M:%S")
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc


def validate_payment_method(method: str) -> str:
    """Validate payment method against supported values (case-insensitive match)."""
    cleaned = (method or "").strip()
    if not cleaned:
        return "UPI"
    for allowed in PAYMENT_METHODS:
        if cleaned.lower() == allowed.lower():
            return allowed
    if len(cleaned) <= 40:
        return cleaned
    raise ValidationError("Payment method is too long.")


def validate_source(source: str) -> str:
    """Validate transaction source."""
    cleaned = (source or "manual").strip().lower()
    if cleaned not in TRANSACTION_SOURCES:
        raise ValidationError(f"Unsupported transaction source: {source!r}")
    return cleaned


def validate_description(description: Optional[str]) -> str:
    """Normalize optional description safely."""
    cleaned = (description or "").strip()
    if len(cleaned) > 500:
        raise ValidationError("Description cannot exceed 500 characters.")
    return cleaned


def validate_thresholds(thresholds: Iterable[int | str]) -> list[int]:
    """Validate notification percentage thresholds (1..500, unique, sorted)."""
    parsed: set[int] = set()
    for item in thresholds:
        try:
            val = int(str(item).strip())
        except (ValueError, TypeError) as exc:
            raise ValidationError(f"Invalid threshold value: {item!r}") from exc
        if not 1 <= val <= 500:
            raise ValidationError("Thresholds must be between 1 and 500 percent.")
        parsed.add(val)
    if not parsed:
        raise ValidationError("At least one notification threshold is required.")
    return sorted(parsed)


def format_currency(amount: float, symbol: str = "₹") -> str:
    """Format currency cleanly with sign and thousands separators (Indian-friendly fallback)."""
    negative = amount < 0
    abs_val = abs(amount)
    if abs_val.is_integer():
        formatted = f"{int(abs_val):,}"
    else:
        formatted = f"{abs_val:,.2f}"
    prefix = f"-{symbol}" if negative else symbol
    return f"{prefix}{formatted}"
