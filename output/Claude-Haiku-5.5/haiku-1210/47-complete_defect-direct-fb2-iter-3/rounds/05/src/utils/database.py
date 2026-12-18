"""Database access layer: SQLite connection pool, transactions and schema."""
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import (
    ADMIN_DEFAULT_ID,
    ADMIN_DEFAULT_NAME,
    ADMIN_DEFAULT_PASSWORD,
    DB_FILE,
    DB_POOL_SIZE,
    ensure_directories,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Raised when a database operation fails (message is user friendly)."""


class BusinessRuleError(Exception):
    """Raised inside a transaction to abort it with a user-facing message."""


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
        StudentId CHAR(20) NOT NULL,
        BookId CHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (StudentId) REFERENCES user(StudentId),
        FOREIGN KEY (BookId) REFERENCES book(BookId)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId, BorrowState, BookingState)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId, BorrowState)",
)

TABLE_NAMES = ("user", "book", "user_book")


def query_on(conn, sql, params=()):
    """Run a SELECT on an existing connection (used inside transactions)."""
    return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]


def update_on(conn, sql, params=()):
    """Run a write statement on an existing connection. Returns rowcount."""
    return conn.execute(sql, tuple(params)).rowcount


def reorder_reservation_queue(conn, book_id):
    """Renumber the reservation queue of a book as 1..n and sync NumBookinged."""
    rows = query_on(
        conn,
        "SELECT rowid AS rid FROM user_book WHERE BookId = ? AND BorrowState = 0 "
        "AND BookingState > 0 ORDER BY BookingState, rowid",
        (book_id,),
    )
    for position, row in enumerate(rows, start=1):
        update_on(conn, "UPDATE user_book SET BookingState = ? WHERE rowid = ?", (position, row["rid"]))
    update_on(conn, "UPDATE book SET NumBookinged = ? WHERE BookId = ?", (len(rows), book_id))


class DatabaseManager:
    """SQLite connection pool with query helpers and transactions."""

    POOL_TIMEOUT = 30

    def __init__(self, db_path=None, pool_size=DB_POOL_SIZE):
        self.db_path = str(db_path or DB_FILE)
        self.pool_size = pool_size
        self._lock = threading.Lock()
        self._pool = None
        self._pool_path = None
        self._created = 0

    # ----- pool management -------------------------------------------------
    def _open(self, path):
        parent = os.path.dirname(os.path.abspath(path))
        os.makedirs(parent, exist_ok=True)
        conn = sqlite3.connect(path, timeout=10, check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 10000")
        return conn

    def _reset_pool_locked(self):
        old = self._pool
        if old is not None:
            while True:
                try:
                    old.get_nowait().close()
                except queue.Empty:
                    break
                except Exception:  # noqa: BLE001
                    pass
        self._pool = queue.Queue(maxsize=self.pool_size)
        self._pool_path = self.db_path
        self._created = 0

    def _acquire(self):
        """Return (connection, pool) taken from the pool or newly created."""
        with self._lock:
            if self._pool is None or self._pool_path != self.db_path:
                self._reset_pool_locked()
            pool = self._pool
            path = self._pool_path
            try:
                return pool.get_nowait(), pool
            except queue.Empty:
                pass
            can_create = self._created < self.pool_size
            if can_create:
                self._created += 1
        if can_create:
            try:
                return self._open(path), pool
            except (sqlite3.Error, OSError) as exc:
                with self._lock:
                    if pool is self._pool and self._created > 0:
                        self._created -= 1
                log_error("db_connect", str(exc))
                raise DatabaseError("Cannot connect to the database. Check the database file.") from exc
        try:
            return pool.get(timeout=self.POOL_TIMEOUT), pool
        except queue.Empty:
            raise DatabaseError("The database is busy. Please try again later.")

    def _release(self, conn, pool):
        with self._lock:
            current = self._pool
        if pool is current:
            try:
                pool.put_nowait(conn)
                return
            except queue.Full:
                pass
        try:
            conn.close()
        except Exception:  # noqa: BLE001
            pass

    def _fail(self, operation, sql, exc):
        log_error(operation, f"{exc} | sql={sql}")
        raise DatabaseError(f"Database error during {operation}. Please try again.") from exc

    # ----- public API ------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dicts (column name -> value)."""
        conn, pool = self._acquire()
        try:
            return query_on(conn, sql, params)
        except sqlite3.Error as exc:
            self._fail("query", sql, exc)
        finally:
            self._release(conn, pool)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE in autocommit mode. Returns rowcount."""
        conn, pool = self._acquire()
        try:
            return update_on(conn, sql, params)
        except sqlite3.Error as exc:
            self._fail("update", sql, exc)
        finally:
            self._release(conn, pool)

    @contextmanager
    def transaction(self):
        """Yield a connection inside BEGIN IMMEDIATE ... COMMIT/ROLLBACK."""
        conn, pool = self._acquire()
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
                conn.execute("COMMIT")
            except BaseException:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
        except BusinessRuleError:
            raise
        except sqlite3.Error as exc:
            self._fail("transaction", "", exc)
        finally:
            self._release(conn, pool)

    def test_connection(self):
        """Open a new connection to the current database file and check it."""
        try:
            parent = os.path.dirname(os.path.abspath(self.db_path))
            os.makedirs(parent, exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=5)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", str(exc))
            return False

    def get_table_info(self):
        """Return {table_name: [column info rows]} for the PRD tables."""
        info = {}
        for name in TABLE_NAMES:
            info[name] = self.execute_query(f"PRAGMA table_info({name})")
        return info


db_manager = DatabaseManager()


def describe_tables():
    """Return a printable description of the PRD tables."""
    lines = []
    try:
        info = db_manager.get_table_info()
    except DatabaseError:
        return "  (table structure unavailable)"
    for name in TABLE_NAMES:
        columns = info.get(name, [])
        lines.append(f"  [{name}] {len(columns)} columns")
        for col in columns:
            pk = " PRIMARY KEY" if col.get("pk") else ""
            nn = " NOT NULL" if col.get("notnull") else ""
            lines.append(f"      - {col['name']}: {col['type']}{pk}{nn}")
    return "\n".join(lines)


def init_database():
    """Create the PRD tables if missing and ensure a default administrator exists."""
    ensure_directories()
    with db_manager.transaction() as conn:
        for statement in SCHEMA_STATEMENTS:
            conn.execute(statement)
        admins = query_on(conn, "SELECT StudentId FROM user WHERE IsAdmin = 1 LIMIT 1")
        if not admins:
            update_on(
                conn,
                "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                (ADMIN_DEFAULT_ID, ADMIN_DEFAULT_NAME, encryptor.md5_hash(ADMIN_DEFAULT_PASSWORD)),
            )
            log_system_event("init_database", "default administrator account created")
    log_system_event("init_database", "schema verified")
    return True


try:
    init_database()
except Exception as _exc:  # noqa: BLE001 - reported by main at startup
    log_error("init_database", str(_exc))
