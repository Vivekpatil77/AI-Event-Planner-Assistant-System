"""Indian Rupee (INR) currency formatting utilities."""

from __future__ import annotations

import math


def _format_indian_integer(num: int) -> str:
    """Format a non-negative integer using Indian numbering commas (e.g., 12,34,567)."""
    s = str(num)
    if len(s) <= 3:
        return s
    last_three = s[-3:]
    remaining = s[:-3]
    parts: list[str] = []
    while len(remaining) > 2:
        parts.append(remaining[-2:])
        remaining = remaining[:-2]
    if remaining:
        parts.append(remaining)
    parts.reverse()
    return ",".join(parts) + "," + last_three


def format_inr(
    amount: float | int | None,
    include_symbol: bool = True,
    decimals: int = 0,
    symbol: str = "₹",
) -> str:
    """Format a numeric value as Indian Rupees (e.g. ₹1,50,000)."""
    if amount is None:
        amount = 0.0
    try:
        value = float(amount)
    except (TypeError, ValueError):
        value = 0.0

    if math.isnan(value) or math.isinf(value):
        value = 0.0

    negative = value < 0
    abs_val = abs(value)

    if decimals <= 0:
        rounded = int(round(abs_val))
        formatted_num = _format_indian_integer(rounded)
    else:
        fixed = f"{abs_val:.{decimals}f}"
        int_part, dec_part = fixed.split(".")
        formatted_num = f"{_format_indian_integer(int(int_part))}.{dec_part}"

    prefix = symbol if include_symbol else ""
    sign = "-" if negative and formatted_num != "0" else ""
    return f"{sign}{prefix}{formatted_num}"


def format_inr_compact(amount: float | int | None, symbol: str = "₹") -> str:
    """Format large INR values compactly (e.g., ₹1.5L, ₹2.4Cr, ₹45K)."""
    if amount is None:
        return f"{symbol}0"
    try:
        value = float(amount)
    except (TypeError, ValueError):
        return f"{symbol}0"

    if math.isnan(value) or math.isinf(value):
        return f"{symbol}0"

    sign = "-" if value < 0 else ""
    abs_val = abs(value)

    if abs_val >= 10_000_000:
        return f"{sign}{symbol}{abs_val / 10_000_000:.2f}Cr"
    if abs_val >= 100_000:
        return f"{sign}{symbol}{abs_val / 100_000:.2f}L"
    if abs_val >= 1_000:
        return f"{sign}{symbol}{abs_val / 1_000:.1f}K"
    return f"{sign}{symbol}{int(round(abs_val))}"


def format_inr_pdf(amount: float | int | None, supports_rupee_glyph: bool = True) -> str:
    """Format INR specifically for PDF output, falling back to 'INR ' if font lacks ₹."""
    symbol = "₹" if supports_rupee_glyph else "INR "
    return format_inr(amount, include_symbol=True, decimals=0, symbol=symbol)
