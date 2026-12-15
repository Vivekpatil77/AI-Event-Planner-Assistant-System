"""Professional PDF event proposal generator powered by ReportLab."""

from __future__ import annotations

import io
from datetime import datetime
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from config import APP_NAME
from utils.currency import format_inr_pdf
from utils.helpers import format_display_date


_FONT_STATE: dict[str, Any] = {
    "initialized": False,
    "regular": "Helvetica",
    "bold": "Helvetica-Bold",
    "supports_rupee": False,
}


def _font_contains_rupee(font_path: Path) -> bool:
    """Check whether a TrueType font file contains the Indian Rupee glyph (U+20B9)."""
    try:
        from fontTools.ttLib import TTFont as FTFont

        tt = FTFont(str(font_path), fontNumber=0)
        cmap = tt.getBestCmap() or {}
        tt.close()
        return 0x20B9 in cmap
    except Exception:
        return False


def _ensure_pdf_fonts() -> tuple[str, str, bool]:
    """Register a Unicode TTF font supporting ₹ if available on the host OS."""
    if _FONT_STATE["initialized"]:
        return (
            _FONT_STATE["regular"],
            _FONT_STATE["bold"],
            bool(_FONT_STATE["supports_rupee"]),
        )

    candidates = [
        # Windows fonts with crisp ₹ glyph support
        (Path("C:/Windows/Fonts/segoeui.ttf"), Path("C:/Windows/Fonts/segoeuib.ttf"), "EventPilotUI"),
        (Path("C:/Windows/Fonts/arial.ttf"), Path("C:/Windows/Fonts/arialbd.ttf"), "EventPilotArial"),
        (Path("C:/Windows/Fonts/Nirmala.ttf"), Path("C:/Windows/Fonts/NirmalaB.ttf"), "EventPilotNirmala"),
        # Linux / macOS common Unicode fonts
        (
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
            "EventPilotDejaVu",
        ),
        (
            Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
            Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
            "EventPilotMacArial",
        ),
    ]

    for reg_path, bold_path, family_name in candidates:
        if reg_path.exists() and _font_contains_rupee(reg_path):
            try:
                reg_name = f"{family_name}-Regular"
                bold_name = f"{family_name}-Bold"
                pdfmetrics.registerFont(TTFont(reg_name, str(reg_path)))
                if bold_path.exists():
                    pdfmetrics.registerFont(TTFont(bold_name, str(bold_path)))
                else:
                    bold_name = reg_name
                _FONT_STATE.update(
                    {
                        "initialized": True,
                        "regular": reg_name,
                        "bold": bold_name,
                        "supports_rupee": True,
                    }
                )
                return reg_name, bold_name, True
            except Exception:
                continue

    _FONT_STATE["initialized"] = True
    return "Helvetica", "Helvetica-Bold", False


def _p(text: Any, style: ParagraphStyle) -> Paragraph:
    safe_text = escape(str(text if text is not None else "")).replace("\n", "<br/>")
    return Paragraph(safe_text, style)


def generate_event_proposal_pdf(event: dict[str, Any]) -> bytes:
    """Build a complete, clean, multi-section PDF event proposal and return raw bytes."""
    regular_font, bold_font, supports_rupee = _ensure_pdf_fonts()
    inr = lambda val: format_inr_pdf(val, supports_rupee_glyph=supports_rupee)

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=f"{event.get('name', 'Event')} - {APP_NAME} Proposal",
        author=APP_NAME,
    )

    # Color palette — restrained modern SaaS slate + indigo
    brand_dark = colors.HexColor("#0F172A")
    brand_accent = colors.HexColor("#2563EB")
    slate_text = colors.HexColor("#1E293B")
    muted_text = colors.HexColor("#475569")
    border_color = colors.HexColor("#CBD5E1")
    surface_tint = colors.HexColor("#F8FAFC")
    header_bg = colors.HexColor("#1E293B")
    warn_bg = colors.HexColor("#FEF2F2")
    warn_text = colors.HexColor("#B91C1C")
    ok_bg = colors.HexColor("#ECFDF5")
    ok_text = colors.HexColor("#047857")

    base_styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "EPTitle",
        parent=base_styles["Title"],
        fontName=bold_font,
        fontSize=20,
        leading=25,
        textColor=colors.white,
        spaceAfter=4,
        alignment=0,
    )
    subtitle_style = ParagraphStyle(
        "EPSubtitle",
        parent=base_styles["Normal"],
        fontName=regular_font,
        fontSize=10,
        leading=14,
        textColor=colors.HexColor("#CBD5E1"),
    )
    section_style = ParagraphStyle(
        "EPSection",
        parent=base_styles["Heading2"],
        fontName=bold_font,
        fontSize=12.5,
        leading=16,
        textColor=brand_dark,
        spaceBefore=12,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "EPBody",
        parent=base_styles["Normal"],
        fontName=regular_font,
        fontSize=9.3,
        leading=13.5,
        textColor=slate_text,
    )
    small_muted = ParagraphStyle(
        "EPSmallMuted",
        parent=body_style,
        fontSize=8.3,
        leading=11.5,
        textColor=muted_text,
    )
    table_header_style = ParagraphStyle(
        "EPTableHeader",
        parent=body_style,
        fontName=bold_font,
        fontSize=8.8,
        leading=11,
        textColor=colors.white,
    )
    table_cell_style = ParagraphStyle(
        "EPTableCell",
        parent=body_style,
        fontSize=8.5,
        leading=11.5,
        textColor=slate_text,
    )
    table_cell_bold = ParagraphStyle(
        "EPTableCellBold",
        parent=table_cell_style,
        fontName=bold_font,
    )

    story: list[Any] = []
    usable_width = A4[0] - doc.leftMargin - doc.rightMargin

    event_name = str(event.get("name") or "Untitled Event")
    category = str(event.get("category") or "Event")
    location = str(event.get("location") or "Not specified")
    event_date = format_display_date(event.get("event_date", ""))
    guest_count = int(event.get("guest_count") or 0)
    total_budget = float(event.get("total_budget") or 0)
    event_style = str(event.get("event_style") or "Modern")
    indoor_outdoor = str(event.get("indoor_outdoor") or "Indoor")
    duration_hours = int(event.get("duration_hours") or 5)
    requirements = str(event.get("requirements") or "").strip()

    plan_summary = event.get("plan_summary") or {}
    budget_items = event.get("budget") or []
    venues = event.get("venues") or []
    vendors = event.get("vendors") or []
    schedule = event.get("schedule") or []
    ai_suggestions = event.get("ai_suggestions") or []

    estimated_total = sum(float(item.get("estimated_cost", 0) or 0) for item in budget_items)
    remaining_budget = total_budget - estimated_total
    over_budget = remaining_budget < 0

    # 1. Header Banner
    generated_on = datetime.now().strftime("%d %b %Y, %I:%M %p")
    banner_table = Table(
        [
            [
                _p(f"{APP_NAME} · Event Planning Proposal", subtitle_style),
            ],
            [
                _p(event_name, title_style),
            ],
            [
                _p(
                    f"{category}  |  {location}  |  {event_date}  |  {guest_count} Guests  |  Generated {generated_on}",
                    subtitle_style,
                )
            ],
        ],
        colWidths=[usable_width],
    )
    banner_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), brand_dark),
                ("LEFTPADDING", (0, 0), (-1, -1), 14),
                ("RIGHTPADDING", (0, 0), (-1, -1), 14),
                ("TOPPADDING", (0, 0), (0, 0), 12),
                ("BOTTOMPADDING", (0, -1), (-1, -1), 12),
                ("TOPPADDING", (0, 1), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, 1), 2),
            ]
        )
    )
    story.append(banner_table)
    story.append(Spacer(1, 10))

    # 2. Event Details & Overview
    story.append(_p("1. Event Overview & Specifications", section_style))
    meta_rows = [
        [
            _p("Event Category", table_cell_bold),
            _p(category, table_cell_style),
            _p("Event Date", table_cell_bold),
            _p(event_date, table_cell_style),
        ],
        [
            _p("Location", table_cell_bold),
            _p(location, table_cell_style),
            _p("Guest Count", table_cell_bold),
            _p(f"{guest_count} guests", table_cell_style),
        ],
        [
            _p("Preferred Style", table_cell_bold),
            _p(event_style, table_cell_style),
            _p("Venue Preference", table_cell_bold),
            _p(indoor_outdoor, table_cell_style),
        ],
        [
            _p("Planned Duration", table_cell_bold),
            _p(f"{duration_hours} hours", table_cell_style),
            _p("Target Budget", table_cell_bold),
            _p(inr(total_budget), table_cell_bold),
        ],
    ]
    meta_table = Table(
        meta_rows,
        colWidths=[usable_width * 0.19, usable_width * 0.31, usable_width * 0.19, usable_width * 0.31],
    )
    meta_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), surface_tint),
                ("GRID", (0, 0), (-1, -1), 0.5, border_color),
                ("PADDING", (0, 0), (-1, -1), 6),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    story.append(meta_table)
    story.append(Spacer(1, 6))

    overview_text = (
        plan_summary.get("executive_summary")
        or plan_summary.get("event_brief")
        or (
            f"Comprehensive event plan prepared for {event_name}, a {event_style.lower()} "
            f"{category.lower()} in {location} hosting approximately {guest_count} guests "
            f"with a target budget of {inr(total_budget)}."
        )
    )
    story.append(_p(overview_text, body_style))

    if requirements:
        story.append(Spacer(1, 4))
        story.append(_p(f"<b>Special Requirements:</b> {escape(requirements)}", body_style))

    mode_label = plan_summary.get("generation_mode_label", "EventPilot Planning Engine")
    story.append(Spacer(1, 3))
    story.append(_p(f"Planning Engine Mode: {mode_label}", small_muted))

    # 3. Budget Summary & Expense Breakdown
    story.append(_p("2. Budget Summary & Expense Breakdown", section_style))

    status_bg = warn_bg if over_budget else ok_bg
    status_fg = warn_text if over_budget else ok_text
    status_label = (
        f"Over Budget by {inr(abs(remaining_budget))}"
        if over_budget
        else f"Within Budget ({inr(remaining_budget)} buffer remaining)"
    )
    per_guest_est = estimated_total / max(guest_count, 1)

    kpi_table = Table(
        [
            [
                _p("Total Target Budget", small_muted),
                _p("Estimated Expense", small_muted),
                _p("Est. Cost / Guest", small_muted),
                _p("Budget Status", small_muted),
            ],
            [
                _p(inr(total_budget), table_cell_bold),
                _p(inr(estimated_total), table_cell_bold),
                _p(inr(per_guest_est), table_cell_bold),
                Paragraph(
                    f"<font color='{status_fg.hexval()}'><b>{escape(status_label)}</b></font>",
                    table_cell_style,
                ),
            ],
        ],
        colWidths=[usable_width * 0.23, usable_width * 0.23, usable_width * 0.20, usable_width * 0.34],
    )
    kpi_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (2, 1), surface_tint),
                ("BACKGROUND", (3, 0), (3, 1), status_bg),
                ("GRID", (0, 0), (-1, -1), 0.5, border_color),
                ("PADDING", (0, 0), (-1, -1), 6),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    story.append(kpi_table)
    story.append(Spacer(1, 8))

    if budget_items:
        budget_rows = [
            [
                _p("Category", table_header_style),
                _p("Estimated Cost", table_header_style),
                _p("% of Budget", table_header_style),
                _p("Notes & Allocation Rationale", table_header_style),
            ]
        ]
        for item in budget_items:
            cost = float(item.get("estimated_cost", 0) or 0)
            pct = (cost / total_budget * 100.0) if total_budget > 0 else 0.0
            budget_rows.append(
                [
                    _p(item.get("category", "Other"), table_cell_bold),
                    _p(inr(cost), table_cell_style),
                    _p(f"{pct:.1f}%", table_cell_style),
                    _p(item.get("notes") or "Standard planning allocation", table_cell_style),
                ]
            )
        budget_rows.append(
            [
                _p("Total Estimated", table_cell_bold),
                _p(inr(estimated_total), table_cell_bold),
                _p(f"{(estimated_total / total_budget * 100.0) if total_budget > 0 else 0:.1f}%", table_cell_bold),
                _p(status_label, table_cell_bold),
            ]
        )
        budget_table = Table(
            budget_rows,
            colWidths=[usable_width * 0.20, usable_width * 0.19, usable_width * 0.13, usable_width * 0.48],
            repeatRows=1,
        )
        budget_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), header_bg),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, surface_tint]),
                    ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#E2E8F0")),
                    ("GRID", (0, 0), (-1, -1), 0.45, border_color),
                    ("PADDING", (0, 0), (-1, -1), 5.5),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        story.append(budget_table)
    else:
        story.append(
            _p(
                "No detailed budget breakdown has been saved yet. Use the Budget Planner page to generate and customize estimates.",
                body_style,
            )
        )

    # 4. Venue Recommendations
    story.append(_p("3. Venue Recommendations", section_style))
    if venues:
        venue_rows = [
            [
                _p("Venue / Archetype", table_header_style),
                _p("Location & Source", table_header_style),
                _p("Suitability & Budget Fit", table_header_style),
            ]
        ]
        for v in venues[:6]:
            source_tag = v.get("source_type", "AI Estimate / Sample Reference")
            name_block = f"{v.get('name', 'Venue Option')}\n[{source_tag}]"
            loc_block = str(v.get("location") or location)
            url = str(v.get("source_url") or "").strip()
            if url:
                loc_block += f"\nLink: {url}"
            suit_block = " ".join(
                part
                for part in [
                    str(v.get("suitability") or ""),
                    str(v.get("estimated_budget_fit") or ""),
                ]
                if part
            )
            venue_rows.append(
                [
                    _p(name_block, table_cell_bold),
                    _p(loc_block, table_cell_style),
                    _p(suit_block or "Matches target event profile.", table_cell_style),
                ]
            )
        venue_table = Table(
            venue_rows,
            colWidths=[usable_width * 0.28, usable_width * 0.32, usable_width * 0.40],
            repeatRows=1,
        )
        venue_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), header_bg),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, surface_tint]),
                    ("GRID", (0, 0), (-1, -1), 0.45, border_color),
                    ("PADDING", (0, 0), (-1, -1), 5.5),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        story.append(venue_table)
    else:
        story.append(
            _p(
                "No venue recommendations saved yet. Visit the Venue & Vendor Research page to explore options.",
                body_style,
            )
        )

    # 5. Vendor Recommendations
    story.append(_p("4. Vendor Recommendations", section_style))
    if vendors:
        vendor_rows = [
            [
                _p("Service", table_header_style),
                _p("Recommendation & Status", table_header_style),
                _p("Why Suitable", table_header_style),
            ]
        ]
        for vnd in vendors[:10]:
            source_tag = vnd.get("source_type", "AI Estimate / Sample Reference")
            rec_text = f"{vnd.get('name', 'Vendor Option')}\n[{source_tag}]"
            reason_text = " ".join(
                part
                for part in [
                    str(vnd.get("suitability") or ""),
                    str(vnd.get("estimated_budget_fit") or ""),
                ]
                if part
            )
            vendor_rows.append(
                [
                    _p(vnd.get("category", "Vendor"), table_cell_bold),
                    _p(rec_text, table_cell_style),
                    _p(reason_text or "Recommended for this event category.", table_cell_style),
                ]
            )
        vendor_table = Table(
            vendor_rows,
            colWidths=[usable_width * 0.18, usable_width * 0.34, usable_width * 0.48],
            repeatRows=1,
        )
        vendor_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), header_bg),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, surface_tint]),
                    ("GRID", (0, 0), (-1, -1), 0.45, border_color),
                    ("PADDING", (0, 0), (-1, -1), 5.5),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        story.append(vendor_table)
    else:
        story.append(
            _p(
                "No vendor recommendations saved yet. Visit the Venue & Vendor Research page to shortlist vendors.",
                body_style,
            )
        )

    # 6. Event Schedule Timeline
    story.append(_p("5. Event Schedule & Timeline", section_style))
    if schedule:
        sched_rows = [
            [
                _p("Phase", table_header_style),
                _p("Time Slot", table_header_style),
                _p("Activity", table_header_style),
                _p("Owner / Notes", table_header_style),
            ]
        ]
        for item in schedule:
            slot = f"{item.get('start_time', '')} – {item.get('end_time', '')}"
            owner_notes = str(item.get("owner") or "Coordinator")
            if item.get("notes"):
                owner_notes += f"\n{item['notes']}"
            sched_rows.append(
                [
                    _p(item.get("phase", "Event Day"), table_cell_bold),
                    _p(slot, table_cell_style),
                    _p(item.get("activity", ""), table_cell_style),
                    _p(owner_notes, table_cell_style),
                ]
            )
        sched_table = Table(
            sched_rows,
            colWidths=[usable_width * 0.18, usable_width * 0.22, usable_width * 0.33, usable_width * 0.27],
            repeatRows=1,
        )
        sched_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), header_bg),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, surface_tint]),
                    ("GRID", (0, 0), (-1, -1), 0.45, border_color),
                    ("PADDING", (0, 0), (-1, -1), 5.5),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        story.append(sched_table)
    else:
        story.append(
            _p(
                "No schedule items saved yet. Visit the Event Schedule page to generate a timeline.",
                body_style,
            )
        )

    # 7. AI Review & Suggestions
    story.append(_p("6. AI Review & Actionable Suggestions", section_style))
    review_data = plan_summary.get("review") or {}
    combined_suggestions: list[str] = []
    for s in ai_suggestions:
        if s and str(s) not in combined_suggestions:
            combined_suggestions.append(str(s))
    for s in review_data.get("suggestions", []):
        if s and str(s) not in combined_suggestions:
            combined_suggestions.append(str(s))

    if combined_suggestions:
        for suggestion in combined_suggestions[:10]:
            story.append(_p(f"• {suggestion}", body_style))
            story.append(Spacer(1, 2.5))
    else:
        story.append(
            _p(
                "• Maintain a 5–10% contingency reserve within Miscellaneous expenses for last-minute vendor changes.",
                body_style,
            )
        )

    missing_info = review_data.get("missing_info") or []
    if missing_info:
        story.append(Spacer(1, 4))
        story.append(_p("<b>Items to Confirm Before Booking:</b>", body_style))
        for item in missing_info[:6]:
            story.append(_p(f"– {item}", small_muted))

    # 8. Important Notes & Assumptions
    story.append(Spacer(1, 8))
    story.append(HRFlowable(width="100%", thickness=0.6, color=border_color))
    story.append(_p("7. Important Notes & Assumptions", section_style))
    notes = [
        "All cost figures are planning estimates in Indian Rupees (INR) and should be validated with written vendor quotations before finalizing contracts.",
        "Venue and vendor date availability is never assumed or automatically booked; confirm dates, cancellation policies, and taxes (GST) directly.",
        "Items tagged 'Verified (Google Places API)' originate from live Google Places lookups; items tagged 'Sample Reference' are planning archetypes generated when live API credentials are not configured.",
        f"Generated by {APP_NAME} ({mode_label}).",
    ]
    for note in notes:
        story.append(_p(f"• {note}", small_muted))
        story.append(Spacer(1, 2))

    def _draw_footer(canvas_obj: Any, doc_obj: Any) -> None:
        canvas_obj.saveState()
        canvas_obj.setFont(regular_font, 8)
        canvas_obj.setFillColor(muted_text)
        canvas_obj.drawString(
            doc_obj.leftMargin,
            10 * mm,
            f"{APP_NAME} Event Proposal  |  {event_name[:50]}",
        )
        canvas_obj.drawRightString(
            A4[0] - doc_obj.rightMargin,
            10 * mm,
            f"Page {doc_obj.page}",
        )
        canvas_obj.restoreState()

    doc.build(story, onFirstPage=_draw_footer, onLaterPages=_draw_footer)
    return buffer.getvalue()
