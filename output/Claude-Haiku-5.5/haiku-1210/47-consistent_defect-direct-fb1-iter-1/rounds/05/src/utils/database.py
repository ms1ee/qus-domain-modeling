"""SQLite access layer: pooled connections, parameterized queries and transactions."""
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.database import DATABASE_CONFIG
from config.settings import DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, DEFAULT_ADMIN_PASSWORD
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

TABLES = ("user", "book", "user_book")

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
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId CHAR(20) NOT NULL REFERENCES user (StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book (BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId, BookId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId, BookingState)",
)


class DatabaseError(Exception):
    """Database failure; the message is safe to show to users."""


class BusinessError(Exception):
    """Raised inside a transaction to abort it with a user-facing message."""


def _rollback_quietly(conn):
    try:
        conn.rollback()
    except sqlite3.Error:
        pass


def _close_quietly(conn):
    try:
        conn.close()
    except sqlite3.Error:
        pass


class DatabaseManager:
    """Manages SQLite connections with a small reusable pool."""

    def __init__(self):
        self.db_path = DATABASE_CONFIG["sqlite_path"]
        self._write_lock = threading.RLock()
        self._idle = queue.Queue(maxsize=DATABASE_CONFIG["pool_size"])
        self._schema_ready = set()

    # ----- connection pool -------------------------------------------------
    def _connect(self, path):
        try:
            conn = sqlite3.connect(
                path,
                timeout=DATABASE_CONFIG["busy_timeout_seconds"],
                check_same_thread=False,
            )
        except OSError as exc:
            log_error("connect", f"{path}: {exc}")
            raise DatabaseError(
                "Cannot access the database file. Check file permissions and the data directory."
            ) from exc
        except sqlite3.Error as exc:
            log_error("connect", str(exc))
            raise DatabaseError("Cannot connect to the database.") from exc
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA foreign_keys = ON")
        except sqlite3.Error:
            pass
        if path not in self._schema_ready:
            try:
                for statement in SCHEMA_STATEMENTS:
                    conn.execute(statement)
                conn.commit()
                self._schema_ready.add(path)
            except sqlite3.Error as exc:
                _rollback_quietly(conn)
                _close_quietly(conn)
                log_error("schema", str(exc))
                raise DatabaseError("Cannot create the database tables.") from exc
        return conn

    def _acquire(self):
        path = self.db_path
        while True:
            try:
                cached_path, conn = self._idle.get_nowait()
            except queue.Empty:
                return path, self._connect(path)
            if cached_path == path:
                return path, conn
            _close_quietly(conn)

    def _release(self, path, conn):
        if path == self.db_path:
            try:
                self._idle.put_nowait((path, conn))
                return
            except queue.Full:
                pass
        _close_quietly(conn)

    def _to_error(self, operation, exc):
        log_error(operation, str(exc))
        if isinstance(exc, sqlite3.IntegrityError):
            return DatabaseError("The operation violates a data constraint (duplicate or missing reference).")
        if "locked" in str(exc).lower() or "busy" in str(exc).lower():
            return DatabaseError("The database is busy. Please try again shortly.")
        return DatabaseError("A database error occurred. Please try again or check logs/system.log.")

    # ----- public API ------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return a list of dict rows."""
        path, conn = None, None
        try:
            path, conn = self._acquire()
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            raise self._to_error("query", exc) from exc
        finally:
            if conn is not None:
                self._release(path, conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement, commit, and return rowcount."""
        with self._write_lock:
            path, conn = None, None
            try:
                path, conn = self._acquire()
                cursor = conn.execute(sql, tuple(params))
                conn.commit()
                return cursor.rowcount
            except sqlite3.Error as exc:
                if conn is not None:
                    _rollback_quietly(conn)
                raise self._to_error("update", exc) from exc
            finally:
                if conn is not None:
                    self._release(path, conn)

    @contextmanager
    def transaction(self):
        """Yield a connection inside an IMMEDIATE transaction.

        Commits on success, rolls back on any exception. Inside the block use
        conn.execute(...) directly; do not call execute_update (it would deadlock).
        """
        with self._write_lock:
            path, conn = self._acquire()
            try:
                conn.execute("BEGIN IMMEDIATE")
                yield conn
                conn.commit()
            except sqlite3.Error as exc:
                _rollback_quietly(conn)
                raise self._to_error("transaction", exc) from exc
            except BaseException:
                _rollback_quietly(conn)
                raise
            finally:
                self._release(path, conn)

    def test_connection(self):
        """Open a new connection to db_path and run a trivial query."""
        conn = None
        try:
            conn = self._connect(self.db_path)
            conn.execute("SELECT 1").fetchone()
            return True
        except (DatabaseError, sqlite3.Error):
            return False
        finally:
            if conn is not None:
                _close_quietly(conn)

    def init_schema(self):
        """Create the PRD tables if they do not exist."""
        with self.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)

    def describe_tables(self):
        """Return {table_name: [column info dicts]}."""
        return {table: self.execute_query(f"PRAGMA table_info({table})") for table in TABLES}


try:
    os.makedirs(os.path.dirname(os.path.abspath(DATABASE_CONFIG["sqlite_path"])), exist_ok=True)
except OSError as _dir_exc:
    print(f"Warning: cannot create database directory: {_dir_exc}")

db_manager = DatabaseManager()


def ensure_default_admin():
    """Create the default administrator if no administrator exists. Returns True if created."""
    rows = db_manager.execute_query("SELECT StudentId FROM user WHERE IsAdmin = 1 LIMIT 1")
    if rows:
        return False
    with db_manager.transaction() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
            (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
        )
    log_system_event(
        "default_admin",
        f"Default administrator '{DEFAULT_ADMIN_ID}' created; change its password",
    )
    return True


def init_database(verbose=True):
    """Check the connection, create tables and report status. Returns True on success."""

    def say(text):
        if verbose:
            print(text)

    if not db_manager.test_connection():
        say(f"[DB] Connection FAILED for {db_manager.db_path}")
        return False
    try:
        db_manager.init_schema()
        created_admin = ensure_default_admin()
        for table in TABLES:
            count = db_manager.execute_query(f"SELECT COUNT(*) AS total FROM {table}")[0]["total"]
            say(f"[DB] Table '{table}' accessible ({count} row(s))")
        structure = db_manager.describe_tables()
    except DatabaseError as exc:
        say(f"[DB] Initialization failed: {exc}")
        return False
    say(f"[DB] Connected to SQLite database: {db_manager.db_path}")
    if created_admin:
        say(f"[DB] Default administrator created: ID '{DEFAULT_ADMIN_ID}', password '{DEFAULT_ADMIN_PASSWORD}' (change it)")
    if verbose:
        for table, columns in structure.items():
            say(f"[DB] Structure of '{table}':")
            for col in columns:
                say(f"       {col['name']:<14} {(col['type'] or ''):<14} {'PRIMARY KEY' if col['pk'] else ''}")
    log_system_event("database_init", f"Connected to {db_manager.db_path}")
    return True


try:
    db_manager.init_schema()
    ensure_default_admin()
except DatabaseError as _exc:
    print(f"Warning: database initialization failed at import: {_exc}")
