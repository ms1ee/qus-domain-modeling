"""SQLite access layer: connection pool, transactions, schema creation."""
import contextlib
import os
import queue
import sqlite3
import threading

from config.settings import (DB_TIMEOUT_SECONDS, DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME,
                             DEFAULT_ADMIN_PASSWORD, FILE_PATHS, POOL_SIZE)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """A database operation failed; the message is safe to show to users."""


SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,
        Name VARCHAR(20) NOT NULL,
        Password VARCHAR(32) NOT NULL,
        IsAdmin INTEGER DEFAULT 0,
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
        NumStorage INTEGER DEFAULT 0,
        NumCanBorrow INTEGER DEFAULT 0,
        NumBookinged INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    """CREATE TABLE IF NOT EXISTS user_book (
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId VARCHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
)

TABLE_NAMES = ("user", "book", "user_book")


def _friendly_message(exc):
    if isinstance(exc, DatabaseError):
        return str(exc)
    if isinstance(exc, sqlite3.IntegrityError):
        return "The data conflicts with existing records (duplicate or missing reference)."
    if isinstance(exc, sqlite3.OperationalError) and "locked" in str(exc).lower():
        return "The database is busy. Please try again shortly."
    if isinstance(exc, OSError):
        return "The database file cannot be accessed. Check the configured path."
    return "A database error occurred. Please try again."


class DatabaseManager:
    def __init__(self, db_path, pool_size=POOL_SIZE):
        self.db_path = db_path
        self.pool_size = pool_size
        self._lock = threading.Lock()
        self._pool = None
        self._pool_path = None
        self._created = 0

    # ----- connection pool -------------------------------------------------
    def _current_pool(self):
        old_pool = None
        with self._lock:
            if self._pool is None or self._pool_path != self.db_path:
                old_pool = self._pool
                self._pool = queue.Queue()
                self._pool_path = self.db_path
                self._created = 0
            pool = self._pool
        if old_pool is not None:
            while True:
                try:
                    self._close_quietly(old_pool.get_nowait())
                except queue.Empty:
                    break
        return pool

    @staticmethod
    def _close_quietly(conn):
        try:
            conn.close()
        except Exception:
            pass

    @staticmethod
    def _ensure_schema(conn):
        """Create the PRD tables in this connection's database if they are missing."""
        for statement in SCHEMA_STATEMENTS:
            conn.execute(statement)
        conn.commit()

    def _open_connection(self):
        os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            self._ensure_schema(conn)
        except sqlite3.Error:
            self._close_quietly(conn)
            raise
        return conn

    def _checkout(self, pool):
        try:
            return pool.get_nowait()
        except queue.Empty:
            pass
        with self._lock:
            create = self._created < self.pool_size
            if create:
                self._created += 1
        if create:
            try:
                return self._open_connection()
            except (sqlite3.Error, OSError):
                with self._lock:
                    self._created -= 1
                raise
        try:
            return pool.get(timeout=DB_TIMEOUT_SECONDS * 2)
        except queue.Empty:
            raise DatabaseError("The database is busy. Please try again shortly.")

    def _discard(self, conn, pool):
        self._close_quietly(conn)
        with self._lock:
            if pool is self._pool and self._created > 0:
                self._created -= 1

    def _release(self, pool, conn):
        reusable = True
        try:
            if conn.in_transaction:
                conn.rollback()
        except sqlite3.Error:
            reusable = False
        if reusable and pool is self._pool:
            pool.put(conn)
        else:
            self._discard(conn, pool)

    @contextlib.contextmanager
    def _connection(self):
        pool = self._current_pool()
        conn = self._checkout(pool)
        try:
            yield conn
        finally:
            self._release(pool, conn)

    # ----- public API ------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dicts keyed by column name."""
        try:
            with self._connection() as conn:
                rows = conn.execute(sql, tuple(params)).fetchall()
                return [dict(row) for row in rows]
        except (sqlite3.Error, OSError, DatabaseError) as exc:
            log_error("execute_query", f"{exc} | SQL: {sql}")
            raise DatabaseError(_friendly_message(exc)) from exc

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE, commit it and return the affected row count."""
        try:
            with self._connection() as conn:
                cursor = conn.execute(sql, tuple(params))
                conn.commit()
                return cursor.rowcount
        except (sqlite3.Error, OSError, DatabaseError) as exc:
            log_error("execute_update", f"{exc} | SQL: {sql}")
            raise DatabaseError(_friendly_message(exc)) from exc

    @contextlib.contextmanager
    def transaction(self):
        """Yield a connection inside an immediate transaction.

        The transaction commits when the block finishes normally and rolls back
        on any exception. Only use the yielded connection inside the block.
        """
        try:
            with self._connection() as conn:
                conn.execute("BEGIN IMMEDIATE")
                try:
                    yield conn
                    conn.commit()
                except BaseException:
                    conn.rollback()
                    raise
        except (sqlite3.Error, OSError, DatabaseError) as exc:
            log_error("transaction", str(exc))
            raise DatabaseError(_friendly_message(exc)) from exc

    def test_connection(self):
        """Open a new connection to db_path and run a trivial query."""
        conn = None
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def describe_tables(self):
        """Return {table_name: [column info dicts]} for the PRD tables."""
        structure = {}
        for table in TABLE_NAMES:
            structure[table] = self.execute_query(f"PRAGMA table_info({table})")
        return structure


db_manager = DatabaseManager(FILE_PATHS["db_file"])


def init_database():
    """Create the PRD tables if missing and seed a default administrator."""
    with db_manager.transaction() as conn:
        for statement in SCHEMA_STATEMENTS:
            conn.execute(statement)
        admin_count = conn.execute("SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1").fetchone()["cnt"]
        if admin_count == 0:
            conn.execute(
                "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
            )
            log_system_event("INIT_DB", "default administrator account created")
    return True


try:
    init_database()
except Exception as _init_exc:  # importing must never crash the program
    log_error("init_database", repr(_init_exc))
