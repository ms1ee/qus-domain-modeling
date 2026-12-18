"""SQLite database access: connection pool, transactions and schema management."""

import sqlite3
import threading
from contextlib import contextmanager

from config.settings import (
    DB_POOL_SIZE,
    DB_TIMEOUT_SECONDS,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_PASSWORD,
    FILE_PATHS,
    ensure_directories,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """A database failure whose message is safe to show to users."""


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS user (
    StudentId VARCHAR(20) PRIMARY KEY,
    Name VARCHAR(20) NOT NULL,
    Password VARCHAR(32) NOT NULL,
    IsAdmin INTEGER DEFAULT 0 CHECK (IsAdmin IN (0, 1)),
    tel VARCHAR(30),
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS book (
    BookName VARCHAR(30) NOT NULL,
    BookId CHAR(30) PRIMARY KEY,
    Auth VARCHAR(20) NOT NULL,
    Category VARCHAR(10),
    Publisher VARCHAR(30),
    PublishTime DATE,
    NumStorage INTEGER DEFAULT 0 CHECK (NumStorage >= 0),
    NumCanBorrow INTEGER DEFAULT 0 CHECK (NumCanBorrow >= 0),
    NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0),
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CHECK (NumCanBorrow <= NumStorage)
);

CREATE TABLE IF NOT EXISTS user_book (
    StudentId VARCHAR(20) NOT NULL,
    BookId CHAR(30) NOT NULL,
    BorrowTime DATE NOT NULL,
    ReturnTime DATE,
    BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
    BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (StudentId, BookId),
    FOREIGN KEY (StudentId) REFERENCES user (StudentId) ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY (BookId) REFERENCES book (BookId) ON DELETE CASCADE ON UPDATE CASCADE
);

CREATE TABLE IF NOT EXISTS borrow_history (
    HistoryId INTEGER PRIMARY KEY AUTOINCREMENT,
    StudentId VARCHAR(20) NOT NULL,
    BookId CHAR(30) NOT NULL,
    BorrowTime DATE NOT NULL,
    ReturnTime DATE NOT NULL,
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId);
CREATE INDEX IF NOT EXISTS idx_borrow_history_student ON borrow_history (StudentId);
CREATE INDEX IF NOT EXISTS idx_borrow_history_book ON borrow_history (BookId);

CREATE TRIGGER IF NOT EXISTS trg_user_update AFTER UPDATE ON user
BEGIN
    UPDATE user SET UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = NEW.StudentId;
END;

CREATE TRIGGER IF NOT EXISTS trg_book_update AFTER UPDATE ON book
BEGIN
    UPDATE book SET UpdateTime = CURRENT_TIMESTAMP WHERE BookId = NEW.BookId;
END;

CREATE TRIGGER IF NOT EXISTS trg_user_book_update AFTER UPDATE ON user_book
BEGIN
    UPDATE user_book SET UpdateTime = CURRENT_TIMESTAMP
    WHERE StudentId = NEW.StudentId AND BookId = NEW.BookId;
END;
"""

TABLE_NAMES = ("user", "book", "user_book", "borrow_history")


class DatabaseManager:
    """Thread-safe SQLite connection pool with transaction helpers."""

    def __init__(self, db_path, pool_size=DB_POOL_SIZE):
        self.db_path = db_path
        self.pool_size = pool_size
        self._lock = threading.RLock()
        self._idle = []          # list of (connection, path)
        self._checked_out = {}   # id(connection) -> path
        self._pool_path = db_path

    # ----- connection pool -------------------------------------------------
    def _connect(self, path):
        ensure_directories()
        conn = sqlite3.connect(path, timeout=DB_TIMEOUT_SECONDS, check_same_thread=False,
                               isolation_level=None)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute("PRAGMA busy_timeout = 5000")
            found = conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'user'"
            ).fetchone()
            if found is None:
                # Make sure the PRD tables exist for whichever database file is in use.
                conn.executescript(SCHEMA_SQL)
        except sqlite3.Error:
            self._close_quietly(conn)
            raise
        return conn

    @staticmethod
    def _close_quietly(conn):
        try:
            conn.close()
        except sqlite3.Error:
            pass

    def _drain_locked(self):
        for conn, _ in self._idle:
            self._close_quietly(conn)
        self._idle = []

    def get_connection(self):
        """Check out a connection from the pool (creates one if none is idle)."""
        path = self.db_path
        conn = None
        with self._lock:
            if self._pool_path != path:
                self._drain_locked()
                self._pool_path = path
            while self._idle:
                candidate, candidate_path = self._idle.pop()
                if candidate_path == path:
                    conn = candidate
                    break
                self._close_quietly(candidate)
            if conn is None:
                try:
                    conn = self._connect(path)
                except sqlite3.Error as exc:
                    log_error("connect", f"{type(exc).__name__}: {exc}")
                    raise DatabaseError("Cannot open the database. Check the data directory.") from exc
            self._checked_out[id(conn)] = path
        return conn

    def release_connection(self, conn):
        """Return a connection to the pool (or close it if it is no longer valid)."""
        if conn is None:
            return
        with self._lock:
            path = self._checked_out.pop(id(conn), None)
            keep = path is not None and path == self._pool_path and len(self._idle) < self.pool_size
            if keep:
                self._idle.append((conn, path))
        if not keep:
            self._close_quietly(conn)

    def close_all(self):
        """Close all idle pooled connections."""
        with self._lock:
            self._drain_locked()

    def _raise(self, operation, exc):
        log_error(operation, f"{type(exc).__name__}: {exc}")
        raise DatabaseError(f"A database error occurred during {operation}. Please try again.") from exc

    # ----- query helpers -----------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dict rows."""
        conn = self.get_connection()
        try:
            cursor = conn.execute(sql, tuple(params))
            rows = [dict(row) for row in cursor.fetchall()]
            cursor.close()
            return rows
        except sqlite3.Error as exc:
            self._raise("query", exc)
        finally:
            self.release_connection(conn)

    def execute_update(self, sql, params=()):
        """Run INSERT/UPDATE/DELETE in autocommit mode. Returns the affected row count."""
        conn = self.get_connection()
        try:
            cursor = conn.execute(sql, tuple(params))
            count = cursor.rowcount
            cursor.close()
            return count
        except sqlite3.Error as exc:
            self._raise("update", exc)
        finally:
            self.release_connection(conn)

    def tx_query(self, conn, sql, params=()):
        """SELECT using an existing transaction connection."""
        try:
            cursor = conn.execute(sql, tuple(params))
            rows = [dict(row) for row in cursor.fetchall()]
            cursor.close()
            return rows
        except sqlite3.Error as exc:
            self._raise("transaction", exc)

    def tx_update(self, conn, sql, params=()):
        """INSERT/UPDATE/DELETE using an existing transaction connection."""
        try:
            cursor = conn.execute(sql, tuple(params))
            count = cursor.rowcount
            cursor.close()
            return count
        except sqlite3.Error as exc:
            self._raise("transaction", exc)

    def _rollback(self, conn):
        try:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    @contextmanager
    def transaction(self):
        """Run a block inside BEGIN IMMEDIATE ... COMMIT, rolling back on any error."""
        conn = self.get_connection()
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
                conn.execute("COMMIT")
            except BaseException:
                self._rollback(conn)
                raise
        except sqlite3.Error as exc:
            self._raise("transaction", exc)
        finally:
            self.release_connection(conn)

    # ----- diagnostics -------------------------------------------------------
    def test_connection(self):
        """Open a new connection to the current db_path. Returns True on success."""
        conn = None
        try:
            ensure_directories()
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", f"{type(exc).__name__}: {exc}")
            return False
        finally:
            if conn is not None:
                self._close_quietly(conn)


db_manager = DatabaseManager(FILE_PATHS["database_file"])


def describe_tables():
    """Return {table_name: [column info rows]} for the PRD tables."""
    result = {}
    for name in TABLE_NAMES:
        result[name] = db_manager.execute_query(f"PRAGMA table_info({name})")
    return result


def init_database(db_path=None):
    """Create missing tables and the default administrator. Returns True on success."""
    if db_path:
        db_manager.db_path = db_path
    ensure_directories()
    conn = None
    try:
        conn = db_manager.get_connection()
        conn.executescript(SCHEMA_SQL)
    except (sqlite3.Error, DatabaseError) as exc:
        log_error("init_database", f"{type(exc).__name__}: {exc}")
        return False
    finally:
        db_manager.release_connection(conn)
    try:
        admins = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
        if int(admins[0]["c"]) == 0:
            db_manager.execute_update(
                "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) "
                "VALUES (?, ?, ?, 1, NULL)",
                (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
            )
            log_system_event("INIT", "default administrator created; change its password")
    except DatabaseError as exc:
        log_error("init_database", str(exc))
        return False
    log_system_event("INIT", f"database ready: {db_manager.db_path}")
    return True


try:
    init_database()
except Exception as exc:  # never crash on import
    log_error("import_database", f"{type(exc).__name__}: {exc}")
