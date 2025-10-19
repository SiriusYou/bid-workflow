"""SQLAlchemy declarative base and database configuration.

This module provides the base class for all SQLAlchemy models using
SQLAlchemy 2.0 declarative syntax with async support.
"""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy models.

    Uses SQLAlchemy 2.0 declarative base with support for:
    - Mapped[Type] type annotations
    - mapped_column() for column definitions
    - Async session support
    - PostgreSQL-specific types (UUID, ARRAY, JSONB)
    """

    pass
