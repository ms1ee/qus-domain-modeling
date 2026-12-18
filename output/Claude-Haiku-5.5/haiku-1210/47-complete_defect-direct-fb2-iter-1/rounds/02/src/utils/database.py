"""SQLite database access: connection pool, transactions and schema initialisation."""
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import APP_SETTINGS, FILE_PATHS, ensure_directories
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Raised when a database operation fails (sqlite errors are wrapped)."""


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
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId VARCHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
)


class DatabaseManager:
    """Manages a pool of SQLite connections and provides query/transaction helpers."""

    def __init__(self, db_path, pool_size=5):
        self.db_path = db_path
        self.pool_size = pool_size
        self.write_lock = threading.RLock()
        self._pool = queue.Queue(maxsize=pool_size)

    # ----- connection pool -------------------------------------------------
    def set_db_path(self, db_path):
        """Switch to another database file, discarding pooled connections."""
        with self.write_lock:
            self.close_all()
            self.db_path = db_path

    def _create_connection(self, path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        conn = sqlite3.connect(
            path,
            timeout=APP_SETTINGS["busy_timeout_seconds"],
            check_same_thread=False,
            isolation_level=None,  # explicit transaction control
        )
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _checkout(self):
        path = self.db_path
        while True:
            try:
                cached_path, conn = self._pool.get_nowait()
            except queue.Empty:
                break
            if cached_path == path:
                return path, conn
            conn.close()
        return path, self._create_connection(path)

    def _checkin(self, path, conn):
        try:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        if path != self.db_path:
            conn.close()
            return
        try:
            self._pool.put_nowait((path, conn))
        except queue.Full:
            conn.close()

    def close_all(self):
        """Close every pooled connection."""
        while True:
            try:
                _, conn = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass

    @contextmanager
    def get_connection(self):
        """Borrow a pooled connection and return it afterwards."""
        path, conn = self._checkout()
        try:
            yield conn
        finally:
            self._checkin(path, conn)

    @contextmanager
    def transaction(self):
        """Run a block inside BEGIN IMMEDIATE / COMMIT, rolling back on any error."""
        with self.write_lock:
            try:
                with self.get_connection() as conn:
                    conn.execute("BEGIN IMMEDIATE")
                    try:
                        yield conn
                        conn.execute("COMMIT")
                    except BaseException:
                        if conn.in_transaction:
                            conn.execute("ROLLBACK")
                        raise
            except (sqlite3.Error, OSError) as exc:
                log_error("transaction", str(exc))
                raise DatabaseError(str(exc)) from exc

    # ----- public API ------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dicts keyed by column name."""
        try:
            with self.get_connection() as conn:
                cursor = conn.execute(sql, tuple(params))
                if cursor.description is None:
                    return []
                columns = [column[0] for column in cursor.description]
                return [dict(zip(columns, row)) for row in cursor.fetchall()]
        except (sqlite3.Error, OSError) as exc:
            log_error("execute_query", f"{exc} | sql={sql}")
            raise DatabaseError(str(exc)) from exc

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE inside its own transaction; returns affected rows."""
        with self.transaction() as conn:
            cursor = conn.execute(sql, tuple(params))
            return cursor.rowcount

    def test_connection(self):
        """Open a fresh connection to the current database file and run a trivial query."""
        conn = None
        try:
            conn = self._create_connection(self.db_path)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def get_table_structure(self, table):
        """Return the column metadata of one of the PRD tables."""
        if table not in TABLE_NAMES:
            raise ValueError(f"Unknown table: {table}")
        return self.execute_query(f"PRAGMA table_info({table})")

    def init_database(self):
        """Create the PRD tables if missing and ensure a default administrator exists."""
        ensure_directories()
        with self.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            admins = conn.execute("SELECT COUNT(*) FROM user WHERE IsAdmin = 1").fetchone()[0]
            if admins == 0:
                conn.execute(
                    "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) "
                    "VALUES ('admin', 'Administrator', ?, 1, NULL)",
                    (encryptor.md5_hash("admin123"),),
                )
        log_system_event("init_database", f"schema ready at {self.db_path}")
        return True

    def restore_from_file(self, backup_path):
        """Replace the current database contents with a backup file."""
        with self.write_lock:
            self.close_all()
            source = sqlite3.connect(backup_path)
            target = self._create_connection(self.db_path)
            try:
                source.backup(target)
            finally:
                source.close()
                target.close()
        self.init_database()
        log_system_event("restore", f"database restored from {backup_path}")
        return True


db_manager = DatabaseManager(FILE_PATHS["db_path"], APP_SETTINGS["db_pool_size"])


def init_database():
    """Create the PRD tables (user, book, user_book) if they do not exist."""
    return db_manager.init_database()


try:
    db_manager.init_database()
except Exception as _exc:  # noqa: BLE001 - reported by the program at startup
    log_error("init_database", f"initialisation failed: {_exc}")
