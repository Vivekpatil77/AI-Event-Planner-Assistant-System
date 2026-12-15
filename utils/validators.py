"""Pydantic validation models and helper validators for EventPilot inputs."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator

from config import (
    BUDGET_CATEGORIES,
    EVENT_CATEGORIES,
    EVENT_STYLES,
    VENUE_PREFERENCES,
)
from utils.helpers import parse_time_to_minutes


class EventCreateInput(BaseModel):
    """Validated input schema for creating or updating an event."""

    name: str = Field(..., min_length=2, max_length=120)
    category: str = Field(...)
    location: str = Field(..., min_length=2, max_length=120)
    event_date: date = Field(...)
    guest_count: int = Field(..., gt=0, le=50000)
    total_budget: float = Field(..., gt=0, le=1_000_000_000)
    event_style: str = Field(...)
    indoor_outdoor: str = Field(...)
    duration_hours: int = Field(default=5, ge=1, le=72)
    requirements: str = Field(default="", max_length=2000)

    @field_validator("name", "location", "requirements", mode="before")
    @classmethod
    def strip_text(cls, value: Any) -> str:
        if value is None:
            return ""
        return str(value).strip()

    @field_validator("category")
    @classmethod
    def validate_category(cls, value: str) -> str:
        if value not in EVENT_CATEGORIES:
            raise ValueError(f"Category must be one of: {', '.join(EVENT_CATEGORIES)}")
        return value

    @field_validator("event_style")
    @classmethod
    def validate_style(cls, value: str) -> str:
        if value not in EVENT_STYLES:
            raise ValueError(f"Event style must be one of: {', '.join(EVENT_STYLES)}")
        return value

    @field_validator("indoor_outdoor")
    @classmethod
    def validate_indoor_outdoor(cls, value: str) -> str:
        if value not in VENUE_PREFERENCES:
            raise ValueError(
                f"Venue preference must be one of: {', '.join(VENUE_PREFERENCES)}"
            )
        return value

    @field_validator("event_date", mode="before")
    @classmethod
    def parse_event_date(cls, value: Any) -> date:
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        if isinstance(value, str):
            try:
                return date.fromisoformat(value.strip())
            except ValueError as exc:
                raise ValueError("Event date must be a valid date (YYYY-MM-DD).") from exc
        raise ValueError("Event date must be a valid date.")


class BudgetItemModel(BaseModel):
    """Structured expense line item for one of the 8 standard budget categories."""

    category: str
    estimated_cost: float = Field(..., ge=0)
    percentage: float = Field(default=0.0, ge=0.0, le=1000.0)
    notes: str = Field(default="")

    @field_validator("category")
    @classmethod
    def validate_budget_category(cls, value: str) -> str:
        if value not in BUDGET_CATEGORIES:
            raise ValueError(
                f"Budget category must be one of: {', '.join(BUDGET_CATEGORIES)}"
            )
        return value


class ScheduleItemModel(BaseModel):
    """Structured schedule item for preparation or event-day timeline."""

    phase: str = Field(default="Event Day")
    start_time: str = Field(..., min_length=4, max_length=20)
    end_time: str = Field(..., min_length=4, max_length=20)
    activity: str = Field(..., min_length=2, max_length=200)
    owner: str = Field(default="Event Coordinator", max_length=100)
    notes: str = Field(default="", max_length=500)

    @field_validator("phase", "start_time", "end_time", "activity", "owner", "notes", mode="before")
    @classmethod
    def clean_strings(cls, value: Any) -> str:
        return "" if value is None else str(value).strip()

    @model_validator(mode="after")
    def validate_times(self) -> "ScheduleItemModel":
        start_min = parse_time_to_minutes(self.start_time)
        end_min = parse_time_to_minutes(self.end_time)
        if start_min is None:
            raise ValueError(f"Invalid start time format: '{self.start_time}'. Use e.g. '10:00 AM'.")
        if end_min is None:
            raise ValueError(f"Invalid end time format: '{self.end_time}'. Use e.g. '11:00 AM'.")
        if end_min <= start_min:
            raise ValueError(
                f"End time ({self.end_time}) must be after start time ({self.start_time})."
            )
        return self


def validate_event_input(
    data: dict[str, Any],
    allow_past_date: bool = False,
) -> tuple[bool, list[str], EventCreateInput | None]:
    """Validate raw form data and return (is_valid, error_messages, validated_model)."""
    errors: list[str] = []
    try:
        model = EventCreateInput(**data)
    except ValidationError as exc:
        for err in exc.errors():
            field_loc = ".".join(str(p) for p in err.get("loc", []))
            msg = err.get("msg", "Invalid input")
            # Clean Pydantic's "Value error, " prefix for friendlier UI text
            msg = msg.replace("Value error, ", "")
            errors.append(f"{field_loc.replace('_', ' ').title()}: {msg}" if field_loc else msg)
        return False, errors, None

    if not allow_past_date and model.event_date < date.today():
        errors.append("Event Date: Event date cannot be in the past. Please choose today or a future date.")
        return False, errors, None

    if model.total_budget < 1000:
        errors.append("Total Budget: Please enter a realistic budget of at least ₹1,000.")
        return False, errors, None

    return True, [], model


def validate_budget_items(
    items: list[dict[str, Any]],
) -> tuple[bool, list[str], list[BudgetItemModel]]:
    """Validate a list of budget items ensuring non-negative values and valid categories."""
    errors: list[str] = []
    validated: list[BudgetItemModel] = []
    for idx, item in enumerate(items, start=1):
        try:
            validated.append(BudgetItemModel(**item))
        except ValidationError as exc:
            for err in exc.errors():
                msg = err.get("msg", "Invalid budget item").replace("Value error, ", "")
                errors.append(f"Row {idx}: {msg}")
    return len(errors) == 0, errors, validated


def validate_schedule_items(
    items: list[dict[str, Any]],
) -> tuple[bool, list[str], list[ScheduleItemModel]]:
    """Validate a list of schedule items."""
    errors: list[str] = []
    validated: list[ScheduleItemModel] = []
    for idx, item in enumerate(items, start=1):
        try:
            validated.append(ScheduleItemModel(**item))
        except ValidationError as exc:
            for err in exc.errors():
                msg = err.get("msg", "Invalid schedule item").replace("Value error, ", "")
                errors.append(f"Item {idx}: {msg}")
    return len(errors) == 0, errors, validated
