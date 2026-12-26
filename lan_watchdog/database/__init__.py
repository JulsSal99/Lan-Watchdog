from .core import DatabaseCore, parse_timestamp, utc_now
from .checks import DatabaseChecks
from .events import DatabaseEvents
from .history import DatabaseHistory


class Database(DatabaseCore, DatabaseChecks, DatabaseHistory, DatabaseEvents):
    """SQLite persistence facade composed from focused data-access modules."""


__all__ = ["Database", "parse_timestamp", "utc_now"]
