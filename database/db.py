"""SQLite database access layer for EventPilot."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from config import get_db_path
from utils.helpers import is_upcoming_event


class DatabaseError(RuntimeError):
    """Raised when a SQLite operation fails."""


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _safe_json_loads(raw: str | None, default: Any) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return default


class DatabaseManager:
    """Manages SQLite connections and CRUD operations for EventPilot."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else get_db_path()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.schema_path = Path(__file__).resolve().parent / "schema.sql"
        self.initialize()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn: sqlite3.Connection | None = None
        try:
            conn = sqlite3.connect(str(self.db_path), timeout=15.0)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON;")
            yield conn
            conn.commit()
        except sqlite3.Error as exc:
            if conn is not None:
                conn.rollback()
            raise DatabaseError(f"Database operation failed: {exc}") from exc
        finally:
            if conn is not None:
                conn.close()

    def initialize(self) -> None:
        """Create database tables and indexes if they do not exist."""
        schema_sql = self.schema_path.read_text(encoding="utf-8")
        with self._connect() as conn:
            conn.executescript(schema_sql)

    def _row_to_event(self, row: sqlite3.Row) -> dict[str, Any]:
        """Deserialize a SQLite event row into a clean dictionary."""
        budget = _safe_json_loads(row["budget_json"], [])
        estimated_total = sum(float(item.get("estimated_cost", 0) or 0) for item in budget)
        total_budget = float(row["total_budget"] or 0)

        return {
            "id": int(row["id"]),
            "name": row["name"],
            "category": row["category"],
            "location": row["location"],
            "event_date": row["event_date"],
            "guest_count": int(row["guest_count"]),
            "total_budget": total_budget,
            "event_style": row["event_style"],
            "indoor_outdoor": row["indoor_outdoor"],
            "duration_hours": int(row["duration_hours"]),
            "requirements": row["requirements"],
            "plan_summary": _safe_json_loads(row["plan_summary_json"], {}),
            "budget": budget,
            "venues": _safe_json_loads(row["venues_json"], []),
            "vendors": _safe_json_loads(row["vendors_json"], []),
            "schedule": _safe_json_loads(row["schedule_json"], []),
            "ai_suggestions": _safe_json_loads(row["ai_suggestions_json"], []),
            "estimated_total": round(estimated_total, 2),
            "remaining_budget": round(total_budget - estimated_total, 2),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    # ------------------------------------------------------------------
    # Event CRUD
    # ------------------------------------------------------------------
    def create_event(
        self,
        event_data: dict[str, Any],
        plan_data: dict[str, Any] | None = None,
    ) -> int:
        """Insert a new event and optional AI-generated plan, returning the event ID."""
        now = _utc_now_iso()
        plan = plan_data or {}

        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO events (
                    name, category, location, event_date, guest_count,
                    total_budget, event_style, indoor_outdoor, duration_hours,
                    requirements, plan_summary_json, budget_json, venues_json,
                    vendors_json, schedule_json, ai_suggestions_json,
                    created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(event_data["name"]).strip(),
                    str(event_data["category"]).strip(),
                    str(event_data["location"]).strip(),
                    str(event_data["event_date"]),
                    int(event_data["guest_count"]),
                    float(event_data["total_budget"]),
                    str(event_data["event_style"]).strip(),
                    str(event_data["indoor_outdoor"]).strip(),
                    int(event_data.get("duration_hours", 5)),
                    str(event_data.get("requirements", "")).strip(),
                    json.dumps(plan.get("plan_summary", {}), ensure_ascii=False),
                    json.dumps(plan.get("budget", []), ensure_ascii=False),
                    json.dumps(plan.get("venues", []), ensure_ascii=False),
                    json.dumps(plan.get("vendors", []), ensure_ascii=False),
                    json.dumps(plan.get("schedule", []), ensure_ascii=False),
                    json.dumps(plan.get("ai_suggestions", []), ensure_ascii=False),
                    now,
                    now,
                ),
            )
            return int(cursor.lastrowid)

    def get_event(self, event_id: int) -> dict[str, Any] | None:
        """Retrieve a single event by ID."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM events WHERE id = ?",
                (int(event_id),),
            ).fetchone()
        return self._row_to_event(row) if row is not None else None

    def list_events(self, order_by: str = "created_at DESC") -> list[dict[str, Any]]:
        """List all saved events."""
        allowed_orders = {
            "created_at DESC": "created_at DESC, id DESC",
            "event_date ASC": "event_date ASC, id DESC",
            "total_budget DESC": "total_budget DESC, id DESC",
            "updated_at DESC": "updated_at DESC, id DESC",
        }
        order_clause = allowed_orders.get(order_by, "created_at DESC, id DESC")
        with self._connect() as conn:
            rows = conn.execute(f"SELECT * FROM events ORDER BY {order_clause}").fetchall()
        return [self._row_to_event(row) for row in rows]

    def update_event_details(self, event_id: int, updates: dict[str, Any]) -> bool:
        """Update core event metadata fields."""
        allowed_fields = {
            "name",
            "category",
            "location",
            "event_date",
            "guest_count",
            "total_budget",
            "event_style",
            "indoor_outdoor",
            "duration_hours",
            "requirements",
        }
        filtered = {k: v for k, v in updates.items() if k in allowed_fields}
        if not filtered:
            return False

        filtered["updated_at"] = _utc_now_iso()
        set_clause = ", ".join(f"{col} = ?" for col in filtered)
        values = list(filtered.values()) + [int(event_id)]

        with self._connect() as conn:
            cursor = conn.execute(
                f"UPDATE events SET {set_clause} WHERE id = ?",
                values,
            )
            return cursor.rowcount > 0

    def update_event_plan(self, event_id: int, plan_data: dict[str, Any]) -> bool:
        """Replace the AI-generated plan fields for an event."""
        now = _utc_now_iso()
        with self._connect() as conn:
            cursor = conn.execute(
                """
                UPDATE events
                SET plan_summary_json = ?,
                    budget_json = ?,
                    venues_json = ?,
                    vendors_json = ?,
                    schedule_json = ?,
                    ai_suggestions_json = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    json.dumps(plan_data.get("plan_summary", {}), ensure_ascii=False),
                    json.dumps(plan_data.get("budget", []), ensure_ascii=False),
                    json.dumps(plan_data.get("venues", []), ensure_ascii=False),
                    json.dumps(plan_data.get("vendors", []), ensure_ascii=False),
                    json.dumps(plan_data.get("schedule", []), ensure_ascii=False),
                    json.dumps(plan_data.get("ai_suggestions", []), ensure_ascii=False),
                    now,
                    int(event_id),
                ),
            )
            return cursor.rowcount > 0

    def update_event_budget(
        self,
        event_id: int,
        budget_items: list[dict[str, Any]],
        ai_suggestions: list[str] | None = None,
    ) -> bool:
        """Update only the budget breakdown (and optionally suggestions) for an event."""
        now = _utc_now_iso()
        with self._connect() as conn:
            if ai_suggestions is not None:
                cursor = conn.execute(
                    """
                    UPDATE events
                    SET budget_json = ?, ai_suggestions_json = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        json.dumps(budget_items, ensure_ascii=False),
                        json.dumps(ai_suggestions, ensure_ascii=False),
                        now,
                        int(event_id),
                    ),
                )
            else:
                cursor = conn.execute(
                    """
                    UPDATE events
                    SET budget_json = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        json.dumps(budget_items, ensure_ascii=False),
                        now,
                        int(event_id),
                    ),
                )
            return cursor.rowcount > 0

    def update_event_schedule(
        self,
        event_id: int,
        schedule_items: list[dict[str, Any]],
    ) -> bool:
        """Update the saved schedule timeline for an event."""
        now = _utc_now_iso()
        with self._connect() as conn:
            cursor = conn.execute(
                """
                UPDATE events
                SET schedule_json = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    json.dumps(schedule_items, ensure_ascii=False),
                    now,
                    int(event_id),
                ),
            )
            return cursor.rowcount > 0

    def update_event_venues_vendors(
        self,
        event_id: int,
        venues: list[dict[str, Any]] | None = None,
        vendors: list[dict[str, Any]] | None = None,
    ) -> bool:
        """Update saved venue and/or vendor recommendations for an event."""
        updates: list[str] = []
        values: list[Any] = []
        if venues is not None:
            updates.append("venues_json = ?")
            values.append(json.dumps(venues, ensure_ascii=False))
        if vendors is not None:
            updates.append("vendors_json = ?")
            values.append(json.dumps(vendors, ensure_ascii=False))
        if not updates:
            return False

        updates.append("updated_at = ?")
        values.append(_utc_now_iso())
        values.append(int(event_id))

        with self._connect() as conn:
            cursor = conn.execute(
                f"UPDATE events SET {', '.join(updates)} WHERE id = ?",
                values,
            )
            return cursor.rowcount > 0

    def delete_event(self, event_id: int) -> bool:
        """Delete an event and cascade-delete its chat history."""
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM events WHERE id = ?", (int(event_id),))
            return cursor.rowcount > 0

    def clear_all_events(self) -> None:
        """Delete all events and chat history (used for explicit user reset)."""
        with self._connect() as conn:
            conn.execute("DELETE FROM chat_messages")
            conn.execute("DELETE FROM events")

    # ------------------------------------------------------------------
    # Chat History
    # ------------------------------------------------------------------
    def add_chat_message(self, event_id: int, role: str, content: str) -> int:
        """Persist a chat message for an event."""
        now = _utc_now_iso()
        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO chat_messages (event_id, role, content, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (int(event_id), role, content, now),
            )
            return int(cursor.lastrowid)

    def get_chat_messages(self, event_id: int) -> list[dict[str, Any]]:
        """Retrieve ordered chat messages for an event."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, event_id, role, content, created_at
                FROM chat_messages
                WHERE event_id = ?
                ORDER BY id ASC
                """,
                (int(event_id),),
            ).fetchall()
        return [dict(row) for row in rows]

    def clear_chat_messages(self, event_id: int) -> None:
        """Clear saved chat messages for a given event."""
        with self._connect() as conn:
            conn.execute("DELETE FROM chat_messages WHERE event_id = ?", (int(event_id),))

    # ------------------------------------------------------------------
    # App Settings
    # ------------------------------------------------------------------
    def get_setting(self, key: str, default: str | None = None) -> str | None:
        """Read a single persisted app setting."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT value FROM app_settings WHERE key = ?",
                (key,),
            ).fetchone()
        return str(row["value"]) if row is not None else default

    def set_setting(self, key: str, value: str) -> None:
        """Insert or update a persisted app setting."""
        now = _utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO app_settings (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value = excluded.value,
                    updated_at = excluded.updated_at
                """,
                (key, str(value), now),
            )

    def get_all_settings(self) -> dict[str, str]:
        """Return all persisted app settings."""
        with self._connect() as conn:
            rows = conn.execute("SELECT key, value FROM app_settings").fetchall()
        return {str(row["key"]): str(row["value"]) for row in rows}

    # ------------------------------------------------------------------
    # Dashboard Analytics (computed directly from SQLite)
    # ------------------------------------------------------------------
    def get_dashboard_metrics(self) -> dict[str, Any]:
        """Compute live dashboard KPIs and chart datasets from saved events."""
        events = self.list_events(order_by="created_at DESC")
        total_events = len(events)
        upcoming_events = sum(1 for ev in events if is_upcoming_event(ev["event_date"]))
        total_planned_budget = sum(float(ev["total_budget"]) for ev in events)
        total_estimated_cost = sum(float(ev["estimated_total"]) for ev in events)
        avg_budget = (total_planned_budget / total_events) if total_events > 0 else 0.0

        category_counts: dict[str, int] = {}
        category_budgets: dict[str, float] = {}
        for ev in events:
            cat = ev["category"]
            category_counts[cat] = category_counts.get(cat, 0) + 1
            category_budgets[cat] = category_budgets.get(cat, 0.0) + float(ev["total_budget"])

        return {
            "total_events": total_events,
            "upcoming_events": upcoming_events,
            "total_planned_budget": round(total_planned_budget, 2),
            "total_estimated_cost": round(total_estimated_cost, 2),
            "avg_budget_per_event": round(avg_budget, 2),
            "category_counts": category_counts,
            "category_budgets": category_budgets,
            "recent_events": events[:6],
            "all_events": events,
        }
