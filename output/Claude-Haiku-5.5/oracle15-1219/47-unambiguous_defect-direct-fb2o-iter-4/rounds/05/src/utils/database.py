"""SQLite database access layer: connection pool, parameterized queries and transactions."""
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.database_mode import db_mode_manager
from config.settings import (
    CONNECTION_POOL_SIZE,
    DB_PATH,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_PASSWORD,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

TABLE_NAMES = ("user", "book", "user_book")

SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,      -- Student ID
        Name VARCHAR(20) NOT NULL,              -- Name
        Password VARCHAR(32) NOT NULL,          -- Password (MD5 encrypted)
        IsAdmin INT DEFAULT 0,                  -- 0: Regular User, 1: Administrator
        tel VARCHAR(30),                        -- Contact Information
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    """CREATE TABLE IF NOT EXISTS book (
        BookName VARCHAR(30) NOT NULL,          -- Book Title
        BookId CHAR(30) PRIMARY KEY,            -- Book ID
        Auth VARCHAR(20) NOT NULL,              -- Author
        Category VARCHAR(10),                   -- Category
        Publisher VARCHAR(30),                  -- Publisher
        PublishTime DATE,                       -- Publication Time
        NumStorage INT DEFAULT 0,               -- Stock Quantity
        NumCanBorrow INT DEFAULT 0,             -- Available for Loan
        NumBookinged INT DEFAULT 0,             -- Number of Reservations
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    """CREATE TABLE IF NOT EXISTS user_book (
        StudentId CHAR(10) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,               -- Borrow Time
        ReturnTime DATE,                        -- Return Time
        BorrowState INT DEFAULT 0,              -- 0: Returned, 1: Borrowed
        BookingState INT DEFAULT 0,             -- 0: Not Reserved, >0: Queue Position
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId)",
)


class DatabaseError(Exception):
    """Raised when a database operation fails. Details are logged, not shown to users."""


class TransactionAbort(Exception):
    """Raised inside a transaction block to roll back and report a business-rule failure."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message


def fetch_one(conn, sql, params=()):
    row = conn.execute(sql, tuple(params)).fetchone()
    return dict(row) if row is not None else None


def fetch_all(conn, sql, params=()):
    return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]


def renumber_reservation_queue(conn, book_id):
    """Re-assign queue positions 1..n for a book, keeping the first-come order."""
    rows = fetch_all(
        conn,
        "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
        "ORDER BY BookingState, CreateTime, StudentId",
        (book_id,),
    )
    for position, row in enumerate(rows, start=1):
        conn.execute(
            "UPDATE user_book SET BookingState = ?, UpdateTime = CURRENT_TIMESTAMP "
            "WHERE StudentId = ? AND BookId = ?",
            (position, row["StudentId"], book_id),
        )


class ConnectionPool:
    """A small pool of SQLite connections bounded by a maximum size."""

    def __init__(self, path, size):
        self.path = path
        self.size = max(1, int(size))
        self._idle = queue.Queue()
        self._created = 0
        self._lock = threading.Lock()

    def _open(self):
        conn = sqlite3.connect(
            self.path,
            timeout=10,
            check_same_thread=False,
            isolation_level=None,  # autocommit; transactions are managed explicitly
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def acquire(self):
        try:
            return self._idle.get_nowait()
        except queue.Empty:
            pass
        with self._lock:
            can_create = self._created < self.size
            if can_create:
                self._created += 1
        if can_create:
            try:
                return self._open()
            except Exception:
                with self._lock:
                    self._created -= 1
                raise
        return self._idle.get(timeout=10)

    def release(self, conn):
        self._idle.put(conn)

    def close_all(self):
        while True:
            try:
                conn = self._idle.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass
        with self._lock:
            self._created = 0


class DatabaseManager:
    """Central access point for all database operations."""

    def __init__(self, db_path=DB_PATH):
        self.db_path = db_path
        self.write_lock = threading.RLock()
        self._pool = None
        self._pool_lock = threading.Lock()

    def _ensure_parent_dir(self):
        parent = os.path.dirname(os.path.abspath(self.db_path))
        os.makedirs(parent, exist_ok=True)

    def _get_pool(self):
        """Return the pool for the current db_path.

        When the path changes (or no pool exists yet), a new pool is created and the
        schema plus the default administrator are initialized in the new database file.
        """
        need_init = False
        with self._pool_lock:
            if self._pool is None or self._pool.path != self.db_path:
                if self._pool is not None:
                    self._pool.close_all()
                self._ensure_parent_dir()
                self._pool = ConnectionPool(self.db_path, CONNECTION_POOL_SIZE)
                need_init = True
            pool = self._pool
        if need_init:
            self._initialize_new_database()
        return pool

    def _initialize_new_database(self):
        try:
            self.create_tables()
            _seed_default_admin()
        except Exception as exc:
            log_error("initialize_database", str(exc))

    @contextmanager
    def _connection(self):
        pool = self._get_pool()
        conn = pool.acquire()
        try:
            yield conn
        finally:
            pool.release(conn)

    def execute_query(self, sql, params=()):
        """Run a SELECT with '?' placeholders and return rows as dictionaries.

        On failure the error is logged and an empty list is returned.
        """
        try:
            with self._connection() as conn:
                return fetch_all(conn, sql, params)
        except Exception as exc:
            log_error("execute_query", f"{exc} | SQL: {sql}")
            return []

    def execute_update(self, sql, params=()):
        """Run a single INSERT/UPDATE/DELETE statement (autocommitted).

        Returns the number of affected rows. Raises DatabaseError on failure.
        """
        with self.write_lock:
            try:
                with self._connection() as conn:
                    cursor = conn.execute(sql, tuple(params))
                    return cursor.rowcount
            except Exception as exc:
                log_error("execute_update", f"{exc} | SQL: {sql}")
                raise DatabaseError("Database update failed.") from exc

    def _rollback(self, conn):
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    @contextmanager
    def transaction(self):
        """Yield a connection inside BEGIN IMMEDIATE ... COMMIT/ROLLBACK.

        Raising TransactionAbort inside the block rolls back and re-raises it.
        Any other exception rolls back and is raised as DatabaseError.
        """
        with self.write_lock:
            try:
                pool = self._get_pool()
                conn = pool.acquire()
            except Exception as exc:
                log_error("transaction", f"cannot acquire connection: {exc}")
                raise DatabaseError("Could not obtain a database connection.") from exc
            try:
                try:
                    conn.execute("BEGIN IMMEDIATE")
                    yield conn
                    conn.execute("COMMIT")
                except TransactionAbort:
                    self._rollback(conn)
                    raise
                except BaseException as exc:
                    self._rollback(conn)
                    if isinstance(exc, Exception):
                        log_error("transaction", str(exc))
                        raise DatabaseError("Transaction failed and was rolled back.") from exc
                    raise
            finally:
                pool.release(conn)

    def create_tables(self):
        with self.write_lock:
            with self._connection() as conn:
                for statement in SCHEMA_STATEMENTS:
                    conn.execute(statement)

    def test_connection(self):
        """Open a brand-new connection to db_path and run a trivial query."""
        conn = None
        try:
            self._ensure_parent_dir()
            conn = sqlite3.connect(self.db_path, timeout=5)
            conn.execute("SELECT 1").fetchone()
            return True
        except Exception as exc:
            log_error("test_connection", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def table_exists(self, table):
        rows = self.execute_query(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)
        )
        return bool(rows)

    def get_table_structure(self, table):
        return self.execute_query(f"PRAGMA table_info({table})")

    def close_all(self):
        with self._pool_lock:
            if self._pool is not None:
                self._pool.close_all()
                self._pool = None


db_manager = DatabaseManager(DB_PATH)


def _seed_default_admin():
    """Create the default administrator when no administrator account exists."""
    admins = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")
    if admins and admins[0]["cnt"] > 0:
        return False
    existing = db_manager.execute_query(
        "SELECT StudentId FROM user WHERE StudentId = ?", (DEFAULT_ADMIN_ID,)
    )
    if existing:
        return False
    try:
        db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
            (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
        )
    except DatabaseError:
        return False
    log_system_event("default_admin_created", f"student_id={DEFAULT_ADMIN_ID}")
    return True


def init_database(verbose=True):
    """Create the PRD tables if missing, report status and return True when all is healthy."""
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    if verbose:
        print(f"[DB] Database mode: {mode.upper()} | file: {db_manager.db_path}")
    try:
        db_manager.create_tables()
    except Exception as exc:
        log_error("init_database", str(exc))
        if verbose:
            print("[DB] ERROR: could not initialize the database. "
                  "Check the file location and permissions.")
        return False

    connected = db_manager.test_connection()
    all_ok = connected
    if verbose:
        print(f"[DB] Connection status: {'OK' if connected else 'FAILED'}")
    for table in TABLE_NAMES:
        exists = db_manager.table_exists(table)
        all_ok = all_ok and exists
        if verbose:
            print(f"[DB] Table '{table}': {'accessible' if exists else 'MISSING'}")
            if exists:
                for column in db_manager.get_table_structure(table):
                    flag = "PK" if column.get("pk") else ""
                    print(f"       {column.get('name', ''):<14} {column.get('type', ''):<14} {flag}")

    created = _seed_default_admin() if connected else False
    if verbose and created:
        print(f"[DB] Default administrator created: ID '{DEFAULT_ADMIN_ID}', "
              f"password '{DEFAULT_ADMIN_PASSWORD}'. Please change it after logging in.")
    log_system_event("database_init", f"connected={connected} all_ok={all_ok}")
    return all_ok


try:
    init_database(verbose=False)
except Exception as exc:  # never crash on import
    log_error("import_database", str(exc))
