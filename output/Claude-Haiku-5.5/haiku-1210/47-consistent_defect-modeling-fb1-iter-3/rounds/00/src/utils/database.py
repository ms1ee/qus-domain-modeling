"""SQLite access layer: connection pooling, parameterised queries and transactions."""
import contextlib
import queue
import sqlite3
import threading

from config.settings import (ADMIN_DEFAULT_ID, ADMIN_DEFAULT_PASSWORD, DB_POOL_SIZE,
                             DB_TIMEOUT_SECONDS, SQLITE_DB_PATH, ensure_directories)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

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
        StudentId CHAR(20) NOT NULL REFERENCES user(StudentId),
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
    """Manages a pool of SQLite connections and exposes query/transaction helpers."""

    def __init__(self, db_path=SQLITE_DB_PATH, pool_size=DB_POOL_SIZE):
        self.db_path = db_path
        self._pool = queue.Queue(maxsize=pool_size)

    def _connect(self):
        conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS,
                               check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            return self._connect()

    def _release(self, conn):
        try:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            self._pool.put_nowait(conn)
        except (sqlite3.Error, queue.Full):
            conn.close()

    def reset_pool(self):
        """Close all pooled connections (used when the database file changes)."""
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass

    @contextlib.contextmanager
    def connection(self):
        conn = self._acquire()
        try:
            yield conn
        finally:
            self._release(conn)

    @contextlib.contextmanager
    def transaction(self):
        """Run a block inside BEGIN IMMEDIATE ... COMMIT; rolls back on any exception."""
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
                conn.execute("COMMIT")
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise

    def execute_query(self, sql, params=()) -> list:
        """Run a SELECT and return a list of dicts keyed by column name. Returns [] on error."""
        try:
            with self.connection() as conn:
                return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]
        except sqlite3.Error as exc:
            log_error("DB_QUERY", f"{exc} | sql={sql}")
            print("Database error: the request could not be completed. See logs/system.log for details.")
            return []

    def execute_update(self, sql, params=()) -> int:
        """Run an INSERT/UPDATE/DELETE statement. Returns affected rows, or -1 on error."""
        try:
            with self.connection() as conn:
                return conn.execute(sql, tuple(params)).rowcount
        except sqlite3.Error as exc:
            log_error("DB_UPDATE", f"{exc} | sql={sql}")
            print("Database error: the update could not be applied. See logs/system.log for details.")
            return -1

    def execute_scalar(self, sql, params=(), default=0):
        rows = self.execute_query(sql, params)
        if not rows:
            return default
        value = next(iter(rows[0].values()), default)
        return default if value is None else value

    def describe_tables(self) -> dict:
        """Return the column structure of each PRD table."""
        return {table: self.execute_query(f"PRAGMA table_info({table})") for table in TABLE_NAMES}

    def check_tables(self) -> dict:
        rows = self.execute_query("SELECT name FROM sqlite_master WHERE type = 'table'")
        existing = {row["name"] for row in rows}
        return {table: table in existing for table in TABLE_NAMES}

    def test_connection(self) -> bool:
        """Open a brand-new connection to the current database file and run a trivial query."""
        try:
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            try:
                conn.execute("SELECT 1").fetchone()
                return True
            finally:
                conn.close()
        except sqlite3.Error as exc:
            log_error("DB_CONNECTION", str(exc))
            return False


db_manager = DatabaseManager(SQLITE_DB_PATH)


def init_database() -> bool:
    """Create the PRD tables if missing and seed a default administrator if none exists."""
    ensure_directories()
    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            admin_count = conn.execute("SELECT COUNT(*) FROM user WHERE IsAdmin = 1").fetchone()[0]
            if admin_count == 0:
                conn.execute(
                    "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin) VALUES (?, ?, ?, 1)",
                    (ADMIN_DEFAULT_ID, "Administrator", encryptor.md5_hash(ADMIN_DEFAULT_PASSWORD)),
                )
        log_system_event("DB_INIT", f"schema verified at {db_manager.db_path}")
        return True
    except sqlite3.Error as exc:
        log_error("DB_INIT", str(exc))
        print(f"Database initialization failed: {exc}")
        return False


init_database()
