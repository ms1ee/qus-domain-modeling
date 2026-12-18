"""SQLite data access layer with connection pooling, transactions and write locking."""
import os
import queue
import sqlite3
import threading

from config.settings import (
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_PASSWORD,
    FILE_PATHS,
    ensure_directories,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation

POOL_SIZE = 5
TABLE_NAMES = ("user", "book", "user_book")

SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,
        Name VARCHAR(20) NOT NULL,
        Password VARCHAR(32) NOT NULL,
        IsAdmin INTEGER DEFAULT 0,
        tel VARCHAR(30),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS book (
        BookName VARCHAR(30) NOT NULL,
        BookId CHAR(30) PRIMARY KEY,
        Auth VARCHAR(20) NOT NULL,
        Category VARCHAR(10),
        Publisher VARCHAR(30),
        PublishTime DATE,
        NumStorage INTEGER DEFAULT 0,
        NumCanBorrow INTEGER DEFAULT 0,
        NumBookinged INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        StudentId CHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId)
    )
    """,
)

# Alternative attribute names (normalised: lower case, no underscores) -> column name.
ATTRIBUTE_ALIASES = {
    "passwordhash": "Password",
    "contact": "tel",
    "title": "BookName",
    "author": "Auth",
    "stockquantity": "NumStorage",
    "availablequantity": "NumCanBorrow",
    "reservationcount": "NumBookinged",
    "reservationqueue": "BookingState",
    "borrowstate": "BorrowState",
    "bookingstate": "BookingState",
}


class Record(dict):
    """A query result row: a plain dict that also allows attribute access.

    Attribute names may be the column name, its snake_case form (student_id),
    the camelCase domain-model name (studentId) or a known alias (title, contact).
    """

    @staticmethod
    def _normalise(name):
        return name.replace("_", "").lower()

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        if name in self:
            return self[name]
        target = self._normalise(name)
        for key in self.keys():
            if self._normalise(key) == target:
                return self[key]
        alias = ATTRIBUTE_ALIASES.get(target)
        if alias is not None and alias in self:
            return self[alias]
        raise AttributeError(f"'Record' object has no attribute '{name}'")


def _prepare_schema(conn):
    """Create missing tables and ensure a default administrator exists on this connection."""
    for statement in SCHEMA_STATEMENTS:
        conn.execute(statement)
    row = conn.execute("SELECT StudentId FROM user WHERE IsAdmin = 1 LIMIT 1").fetchone()
    if row is None:
        conn.execute(
            "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
            (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
        )
    conn.commit()


class DatabaseManager:
    """Thread-safe SQLite access with a small connection pool."""

    def __init__(self, db_path=None):
        self.db_path = db_path or FILE_PATHS["db_file"]
        self.last_error = None
        self._pool = queue.LifoQueue(maxsize=POOL_SIZE)
        self._pool_path = None
        self._pool_lock = threading.Lock()
        self._write_lock = threading.RLock()
        self._schema_path = None

    # ----- connection management -------------------------------------------
    def _connect(self):
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        except OSError:
            pass
        conn = sqlite3.connect(self.db_path, timeout=10, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA foreign_keys = ON")
            if self._schema_path != self.db_path:
                _prepare_schema(conn)
                self._schema_path = self.db_path
        except sqlite3.Error:
            conn.close()
            raise
        return conn

    def _drain_locked(self):
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            conn.close()

    def _acquire(self):
        with self._pool_lock:
            if self._pool_path != self.db_path:
                self._drain_locked()
                self._pool_path = self.db_path
            try:
                return self._pool.get_nowait()
            except queue.Empty:
                pass
        return self._connect()

    def _release(self, conn):
        try:
            if conn.in_transaction:
                conn.rollback()
        except sqlite3.Error:
            conn.close()
            return
        with self._pool_lock:
            if self._pool_path == self.db_path:
                try:
                    self._pool.put_nowait(conn)
                    return
                except queue.Full:
                    pass
        conn.close()

    def close_all(self):
        """Close every pooled connection."""
        with self._pool_lock:
            self._drain_locked()
            self._pool_path = None

    def _handle_error(self, operation, error):
        self.last_error = str(error)
        log_error(f"database:{operation}", str(error))

    # ----- public API ----------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of Record (dict-like) rows. Returns [] on error."""
        conn = None
        try:
            conn = self._acquire()
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [Record(dict(row)) for row in rows]
        except sqlite3.Error as exc:
            self._handle_error("query", exc)
            return []
        finally:
            if conn is not None:
                self._release(conn)

    def run_in_transaction(self, func):
        """Run func(cursor) inside one transaction holding the write lock.

        The result of func is returned after commit. Any exception rolls back
        the transaction and is re-raised to the caller.
        """
        with self._write_lock:
            conn = self._acquire()
            try:
                cursor = conn.cursor()
                result = func(cursor)
                conn.commit()
                return result
            except Exception:
                try:
                    conn.rollback()
                except sqlite3.Error:
                    pass
                raise
            finally:
                self._release(conn)

    def execute_update(self, sql, params=()):
        """Run a single INSERT/UPDATE/DELETE in a transaction.

        Returns the affected row count, or None on failure.
        """
        def _run(cursor):
            cursor.execute(sql, tuple(params))
            return cursor.rowcount

        try:
            return self.run_in_transaction(_run)
        except sqlite3.Error as exc:
            self._handle_error("update", exc)
            return None

    def test_connection(self):
        """Open a new connection to the current database file and check it responds."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path, timeout=5)
            conn.execute("SELECT 1").fetchone()
            return True
        except sqlite3.Error as exc:
            self._handle_error("connection_test", exc)
            return False
        finally:
            if conn is not None:
                conn.close()

    def get_table_info(self, table):
        if table not in TABLE_NAMES:
            return []
        return self.execute_query(f"PRAGMA table_info({table})")

    def describe_schema(self):
        """Return a human-readable description of the PRD tables."""
        lines = []
        for table in TABLE_NAMES:
            columns = self.get_table_info(table)
            if not columns:
                lines.append(f"  Table '{table}': missing or unreadable")
                continue
            count_rows = self.execute_query(f"SELECT COUNT(*) AS cnt FROM {table}")
            count = count_rows[0]["cnt"] if count_rows else "unknown"
            lines.append(f"  Table '{table}' ({count} rows):")
            for col in columns:
                flags = ""
                if col["pk"]:
                    flags += " PRIMARY KEY"
                if col["notnull"]:
                    flags += " NOT NULL"
                lines.append(f"    - {col['name']} {col['type']}{flags}")
        return "\n".join(lines)


def _create_schema(cursor):
    for statement in SCHEMA_STATEMENTS:
        cursor.execute(statement)
    return True


def init_database():
    """Create the PRD tables if missing and ensure a default administrator exists."""
    ensure_directories()
    try:
        db_manager.run_in_transaction(_create_schema)
        admins = db_manager.execute_query("SELECT StudentId FROM user WHERE IsAdmin = 1 LIMIT 1")
        if not admins:
            db_manager.execute_update(
                "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
            )
            log_operation("init_database", "system", "default administrator account created")
        return True
    except sqlite3.Error as exc:
        log_error("init_database", str(exc))
        return False


db_manager = DatabaseManager()
init_database()
