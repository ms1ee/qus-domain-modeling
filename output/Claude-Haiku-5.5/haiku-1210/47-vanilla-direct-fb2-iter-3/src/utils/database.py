"""SQLite database access layer: connection pooling, transactions, schema and backups."""

import os
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime

from config.settings import DB_TIMEOUT_SECONDS, FILE_PATHS, POOL_SIZE
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

TABLE_NAMES = ("user", "book", "user_book")

SCHEMA_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,          -- Student ID
        Name VARCHAR(20) NOT NULL,                  -- Name
        Password VARCHAR(32) NOT NULL,              -- Password (MD5 hash)
        IsAdmin INTEGER DEFAULT 0 CHECK (IsAdmin IN (0, 1)),
        tel VARCHAR(30),                            -- Contact information
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS book (
        BookName VARCHAR(30) NOT NULL,              -- Book title
        BookId CHAR(30) PRIMARY KEY,                -- Book ID
        Auth VARCHAR(20) NOT NULL,                  -- Author
        Category VARCHAR(10),                       -- Category
        Publisher VARCHAR(30),                      -- Publisher
        PublishTime DATE,                           -- Publication time
        NumStorage INTEGER DEFAULT 0 CHECK (NumStorage >= 0),
        NumCanBorrow INTEGER DEFAULT 0 CHECK (NumCanBorrow >= 0 AND NumCanBorrow <= NumStorage),
        NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0 AND NumBookinged <= NumStorage),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        StudentId VARCHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_state ON user_book (StudentId, BorrowState)",
]


def _safe_close(conn):
    try:
        conn.close()
    except sqlite3.Error:
        pass


class DatabaseManager:
    """Thread-safe SQLite access with a small connection pool."""

    def __init__(self, db_path=None):
        self.db_path = db_path or FILE_PATHS["db_file"]
        self._lock = threading.RLock()
        self._idle = []  # list of (path, connection)

    # ----- connection management -------------------------------------------------
    def _open(self, path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        conn = sqlite3.connect(path, timeout=DB_TIMEOUT_SECONDS,
                               check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        with self._lock:
            path = self.db_path
            while self._idle:
                idle_path, conn = self._idle.pop()
                if idle_path == path:
                    return path, conn
                _safe_close(conn)
        return path, self._open(path)

    def _release(self, path, conn):
        with self._lock:
            if path == self.db_path and len(self._idle) < POOL_SIZE:
                self._idle.append((path, conn))
                return
        _safe_close(conn)

    def close_all(self):
        with self._lock:
            for _, conn in self._idle:
                _safe_close(conn)
            self._idle.clear()

    @contextmanager
    def connection(self):
        """Borrow a pooled connection; it is returned to the pool afterwards."""
        path, conn = self._acquire()
        try:
            yield conn
        finally:
            self._release(path, conn)

    @contextmanager
    def transaction(self):
        """Run a block inside BEGIN IMMEDIATE ... COMMIT, rolling back on error."""
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
            except BaseException:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
            else:
                conn.execute("COMMIT")

    # ----- simple query helpers --------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dicts keyed by column name."""
        try:
            with self.connection() as conn:
                rows = conn.execute(sql, tuple(params)).fetchall()
                return [dict(row) for row in rows]
        except (sqlite3.Error, OSError) as exc:
            log_error("database_query", f"{exc} | SQL: {sql}")
            print("  Database error: the query could not be completed. See logs/system.log.")
            return []

    def execute_update(self, sql, params=()):
        """Run a write statement. Returns True on success, False on failure."""
        try:
            with self.connection() as conn:
                conn.execute(sql, tuple(params))
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("database_update", f"{exc} | SQL: {sql}")
            print("  Database error: the change could not be saved. See logs/system.log.")
            return False

    # ----- diagnostics -----------------------------------------------------------
    def test_connection(self):
        """Open a new connection to db_path and verify it responds."""
        conn = None
        try:
            conn = self._open(self.db_path)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", str(exc))
            return False
        finally:
            if conn is not None:
                _safe_close(conn)

    def check_tables(self):
        """Return {table_name: exists_and_accessible} for the PRD tables."""
        result = {name: False for name in TABLE_NAMES}
        try:
            with self.connection() as conn:
                for name in TABLE_NAMES:
                    try:
                        conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()
                        result[name] = True
                    except sqlite3.Error:
                        result[name] = False
        except (sqlite3.Error, OSError) as exc:
            log_error("check_tables", str(exc))
        return result

    def describe_tables(self):
        """Return {table_name: [column info dicts]} for the PRD tables."""
        description = {}
        for name in TABLE_NAMES:
            description[name] = self.execute_query(f"PRAGMA table_info({name})")
        return description

    # ----- backup and restore ----------------------------------------------------
    def backup_database(self, backup_dir=None):
        """Create library_backup_YYYYmmdd_HHMMSS_ffffff.db. Returns the path or None."""
        target_dir = backup_dir or FILE_PATHS["backup_dir"]
        dest = None
        source = target = None
        try:
            os.makedirs(target_dir, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            dest = os.path.join(target_dir, f"library_backup_{stamp}.db")
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            source = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            target = sqlite3.connect(dest)
            source.backup(target)
            log_system_event("backup_created", dest)
            return dest
        except (sqlite3.Error, OSError) as exc:
            log_error("backup_database", str(exc))
            if dest and os.path.exists(dest):
                try:
                    os.remove(dest)
                except OSError:
                    pass
            return None
        finally:
            if source is not None:
                _safe_close(source)
            if target is not None:
                _safe_close(target)

    def restore_database(self, backup_path):
        """Replace the current database with the backup file. Returns True on success."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("restore_database", f"backup file not found: {backup_path}")
            return False
        source = dest = None
        try:
            source = sqlite3.connect(backup_path, timeout=DB_TIMEOUT_SECONDS)
            source.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()
            self.close_all()
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            dest = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            source.backup(dest)
            log_system_event("database_restored", f"restored from {backup_path}")
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("restore_database", str(exc))
            return False
        finally:
            if source is not None:
                _safe_close(source)
            if dest is not None:
                _safe_close(dest)


db_manager = DatabaseManager()


def init_database():
    """Create the PRD tables if missing and seed a default administrator if no users exist."""
    try:
        with db_manager.connection() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            count = conn.execute("SELECT COUNT(*) AS cnt FROM user").fetchone()["cnt"]
            if count == 0:
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                    ("admin", "System Administrator", encryptor.md5_hash("admin123"), 1, None),
                )
                log_system_event("default_admin_created", "default administrator account 'admin' created")
                print("Default administrator account created: ID 'admin', password 'admin123'. "
                      "Please change this password after logging in.")
        return True
    except (sqlite3.Error, OSError) as exc:
        log_error("init_database", str(exc))
        print("Database initialisation failed. See logs/system.log for details.")
        return False


init_database()
