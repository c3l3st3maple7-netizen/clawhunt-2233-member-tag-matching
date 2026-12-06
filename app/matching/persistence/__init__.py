"""PostgreSQL-backed stores for the matching module (SQLAlchemy 2 / Alembic).

Importing this package requires SQLAlchemy and psycopg; the matching core itself stays
standard-library only, so local runs and the pure unit suite need neither.
"""

from .models import Base, MatchManualExclusion
from .store import SqlExclusionStore

__all__ = ["Base", "MatchManualExclusion", "SqlExclusionStore"]
