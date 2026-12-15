"""Database persistence layer for EventPilot."""

from database.db import DatabaseError, DatabaseManager

__all__ = ["DatabaseManager", "DatabaseError"]
