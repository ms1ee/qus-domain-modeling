"""SQLite data access layer: connection pool, transactions and schema setup."""
import contextlib
import os
import queue
import sqlite3
import threading

from config.database_mode import db_mode_manager
from config.settings import (
    DB_LOCK_TIMEOUT_SECONDS,
    DB_POOL_SIZE,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_PASSWORD,
    FILE_PATHS,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."

TABLE_NAMES = ("user", "book", "user_book")

SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,
        Name VARCHAR(20) NOT NULL,
        Password VARCHAR(32) NOT NULL,
        IsAdmin INTEGER DEFAULT 0 CHECK (IsAdmin IN (0, 1)),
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
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        CHECK (NumStorage >= 0),
        CHECK (NumCanBorrow BETWEEN 0 AND NumStorage),
        CHECK (NumBookinged BETWEEN 0 AND NumStorage)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        StudentId CHAR(10) NOT NULL,
        BookId CHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId),
        FOREIGN KEY (StudentId) REFERENCES user (StudentId),
        FOREIGN KEY (BookId) REFERENCES book (BookId)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId)",
)


class DatabaseManager:
    """Thread-safe SQLite connection pool with transaction support.

    The pool is bound to the path it was opened for. If db_path changes,
    pooled connections are discarded, the schema is created on the new file
    if missing, and new connections are opened on the new path.
    """

    def __init__(self, db_path=None, pool_size=DB_POOL_SIZE):
        self.db_path = db_path or FILE_PATHS["db_file"]
        self.pool_size = max(1, int(pool_size))
        self._pool = queue.Queue()
        self._created = 0
        self._pool_path = self.db_path
        self._lock = threading.Lock()

    def _ensure_dir(self):
        os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)

    def _new_connection(self):
        self._ensure_dir()
        conn = sqlite3.connect(
            self.db_path,
            timeout=DB_LOCK_TIMEOUT_SECONDS,
            check_same_thread=False,
            isolation_level=None,  # explicit transaction control
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _prepare_schema(self):
        """Create the PRD tables and default administrator on db_path if missing."""
        conn = None
        try:
            self._ensure_dir()
            conn = sqlite3.connect(self.db_path, timeout=DB_LOCK_TIMEOUT_SECONDS)
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            row = conn.execute("SELECT 1 FROM user WHERE IsAdmin = 1 LIMIT 1").fetchone()
            if row is None:
                conn.execute(
                    "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, "System Administrator", encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
            conn.commit()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_SCHEMA", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def _drain_locked(self):
        """Close all idle pooled connections. Caller must hold self._lock."""
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass
        self._created = 0

    def _acquire(self):
        if self._pool_path != self.db_path:
            needs_schema = False
            with self._lock:
                if self._pool_path != self.db_path:
                    self._drain_locked()
                    self._pool_path = self.db_path
                    needs_schema = True
            if needs_schema:
                self._prepare_schema()
        with self._lock:
            if not self._pool.empty():
                return self._pool.get_nowait()
            if self._created < self.pool_size:
                conn = self._new_connection()
                self._created += 1
                return conn
        try:
            return self._pool.get(timeout=DB_LOCK_TIMEOUT_SECONDS)
        except queue.Empty as exc:
            raise sqlite3.OperationalError("connection pool is busy") from exc

    def _release(self, conn):
        if conn is not None:
            self._pool.put(conn)

    def close_all(self):
        """Close all pooled connections (used before restores and at shutdown)."""
        with self._lock:
            self._drain_locked()

    def execute_query(self, sql, params=()):
        """Run a SELECT with '?' placeholders and return a list of dicts."""
        conn = None
        try:
            conn = self._acquire()
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [dict(row) for row in rows]
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_QUERY", str(exc))
            return []
        finally:
            self._release(conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE/DDL statement. Returns True on success."""
        conn = None
        try:
            conn = self._acquire()
            conn.execute(sql, tuple(params))
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_UPDATE", str(exc))
            return False
        finally:
            self._release(conn)

    @contextlib.contextmanager
    def transaction(self):
        """Yield a connection inside an IMMEDIATE transaction.

        Commits on normal exit, rolls back and re-raises on any exception.
        Only use the yielded connection inside the block.
        """
        conn = self._acquire()
        try:
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.execute("COMMIT")
        except Exception:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            raise
        finally:
            self._release(conn)

    def test_connection(self):
        """Open a new connection to db_path and run a trivial query."""
        conn = None
        try:
            self._ensure_dir()
            conn = sqlite3.connect(self.db_path, timeout=DB_LOCK_TIMEOUT_SECONDS)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_CONNECTION", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def describe_table_structure(self):
        """Return {table_name: [column info dicts]} for the PRD tables."""
        return {table: self.execute_query(f"PRAGMA table_info({table})") for table in TABLE_NAMES}


db_manager = DatabaseManager()


def init_database():
    """Create the PRD tables if missing and ensure a default administrator exists."""
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    try:
        db_manager._ensure_dir()
        for statement in SCHEMA_STATEMENTS:
            if not db_manager.execute_update(statement):
                return False
        admins = db_manager.execute_query("SELECT StudentId FROM user WHERE IsAdmin = 1 LIMIT 1")
        if not admins:
            db_manager.execute_update(
                "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                (DEFAULT_ADMIN_ID, "System Administrator", encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
            )
            log_system_event("DEFAULT_ADMIN_CREATED", f"student_id={DEFAULT_ADMIN_ID}")
        log_system_event("DATABASE_INIT", f"mode={mode} path={db_manager.db_path}")
        return True
    except (sqlite3.Error, OSError) as exc:
        log_error("DB_INIT", str(exc))
        return False


init_database()
