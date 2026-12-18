"""SQLite access layer: connection pool, transactions and schema initialisation."""
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import DB_POOL_SIZE, FILE_PATHS
from utils.logger import log_error, log_system_event

FRIENDLY_DB_ERROR = "A database error occurred. Please try again later."


class DatabaseError(Exception):
    """Raised when a database operation fails. Details are logged, not shown."""


class BusinessRuleError(Exception):
    """Raised inside a transaction to roll back and report a rule violation."""


SCHEMA_STATEMENTS = [
    """CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,
        Name VARCHAR(20) NOT NULL,
        Password VARCHAR(32) NOT NULL,
        IsAdmin INTEGER DEFAULT 0 CHECK (IsAdmin IN (0, 1)),
        tel VARCHAR(30),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    """CREATE TABLE IF NOT EXISTS book (
        BookName VARCHAR(30) NOT NULL,
        BookId CHAR(30) PRIMARY KEY,
        Auth VARCHAR(20) NOT NULL,
        Category VARCHAR(10),
        Publisher VARCHAR(30),
        PublishTime DATE,
        NumStorage INTEGER DEFAULT 0 CHECK (NumStorage >= 0),
        NumCanBorrow INTEGER DEFAULT 0 CHECK (NumCanBorrow >= 0 AND NumCanBorrow <= NumStorage),
        NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    """CREATE TABLE IF NOT EXISTS user_book (
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId VARCHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
]


class DatabaseManager:
    """Thread-safe SQLite connection pool with transaction support.

    Assigning to db_path switches the database: the pool is drained, the
    PRD tables are created in the new file if missing, and connections that
    were opened for the previous file are never handed out again.
    """

    def __init__(self, db_path=None, pool_size=DB_POOL_SIZE):
        self._pool_size = max(1, int(pool_size))
        self._idle = queue.Queue()
        self._created = 0
        self._lock = threading.Lock()
        self._owners = {}
        self._db_path = db_path or FILE_PATHS["database"]

    @property
    def db_path(self):
        return self._db_path

    @db_path.setter
    def db_path(self, value):
        self.set_db_path(value)

    def set_db_path(self, path):
        self.close_all()
        self._db_path = path
        init_database(path)

    def _new_connection(self):
        conn = sqlite3.connect(
            self._db_path, timeout=10, check_same_thread=False, isolation_level=None
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        self._owners[id(conn)] = self._db_path
        return conn

    def _discard(self, conn):
        self._owners.pop(id(conn), None)
        try:
            conn.close()
        except sqlite3.Error:
            pass
        with self._lock:
            self._created = max(0, self._created - 1)

    def _acquire(self):
        while True:
            try:
                conn = self._idle.get_nowait()
            except queue.Empty:
                break
            if self._owners.get(id(conn)) == self._db_path:
                return conn
            self._discard(conn)
        with self._lock:
            if self._created < self._pool_size:
                try:
                    conn = self._new_connection()
                except sqlite3.Error as exc:
                    log_error("DB_CONNECT", str(exc))
                    raise DatabaseError(FRIENDLY_DB_ERROR) from exc
                self._created += 1
                return conn
        try:
            return self._idle.get(timeout=10)
        except queue.Empty:
            raise DatabaseError("The database is busy. Please try again later.")

    def _release(self, conn):
        if conn is not None:
            self._idle.put(conn)

    def close_all(self):
        """Close all idle pooled connections."""
        while True:
            try:
                conn = self._idle.get_nowait()
            except queue.Empty:
                break
            self._discard(conn)
        with self._lock:
            self._created = 0

    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return rows as a list of dicts.

        On a database failure the error is logged and an empty list is returned,
        so the program keeps running with a friendly fallback.
        """
        conn = None
        try:
            conn = self._acquire()
            cursor = conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except (sqlite3.Error, DatabaseError) as exc:
            log_error("DB_QUERY", f"{exc} | sql={sql}")
            return []
        finally:
            self._release(conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement and return the affected row count."""
        conn = None
        try:
            conn = self._acquire()
            cursor = conn.execute(sql, tuple(params))
            return cursor.rowcount
        except (sqlite3.Error, DatabaseError) as exc:
            log_error("DB_UPDATE", f"{exc} | sql={sql}")
            raise DatabaseError(FRIENDLY_DB_ERROR) from exc
        finally:
            self._release(conn)

    def scalar(self, sql, params=()):
        """Return the first column of the first row as an int (0 if no rows)."""
        rows = self.execute_query(sql, params)
        if not rows:
            return 0
        return int(list(rows[0].values())[0] or 0)

    @contextmanager
    def transaction(self):
        """Run a block inside BEGIN IMMEDIATE ... COMMIT, rolling back on error."""
        conn = None
        try:
            conn = self._acquire()
            conn.execute("BEGIN IMMEDIATE")
        except (sqlite3.Error, DatabaseError) as exc:
            log_error("DB_TRANSACTION", f"could not begin: {exc}")
            self._release(conn)
            raise DatabaseError(FRIENDLY_DB_ERROR) from exc
        try:
            yield conn
        except BaseException as exc:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            self._release(conn)
            if isinstance(exc, sqlite3.Error):
                log_error("DB_TRANSACTION", f"rolled back: {exc}")
                raise DatabaseError(FRIENDLY_DB_ERROR) from exc
            raise
        try:
            conn.execute("COMMIT")
        except sqlite3.Error as exc:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            self._release(conn)
            log_error("DB_TRANSACTION", f"commit failed: {exc}")
            raise DatabaseError(FRIENDLY_DB_ERROR) from exc
        self._release(conn)

    def test_connection(self):
        """Open a new connection to db_path and run a trivial query."""
        try:
            conn = sqlite3.connect(self._db_path, timeout=5)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_TEST", str(exc))
            return False

    def describe_tables(self):
        """Return a textual description of the PRD tables."""
        lines = []
        for table in ("user", "book", "user_book"):
            columns = self.execute_query(f"PRAGMA table_info({table})")
            if not columns:
                lines.append(f"Table '{table}': unavailable")
                continue
            lines.append(f"Table '{table}':")
            for col in columns:
                pk = " PRIMARY KEY" if col["pk"] else ""
                lines.append(f"  - {col['name']} {col['type']}{pk}")
        return "\n".join(lines)


def init_database(path=None):
    """Create the PRD tables if they are missing. Returns True on success."""
    target = path or db_manager.db_path
    try:
        conn = sqlite3.connect(target, timeout=10, isolation_level=None)
        try:
            conn.execute("PRAGMA foreign_keys = ON")
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
        finally:
            conn.close()
    except (sqlite3.Error, OSError) as exc:
        log_error("DB_INIT", str(exc))
        return False
    log_system_event("DB_INIT", f"schema verified at {target}")
    return True


db_manager = DatabaseManager()
init_database()
