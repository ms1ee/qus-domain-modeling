"""SQLite database access: connection pool, query helpers, transactions and schema setup."""
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.database_mode import db_mode_manager
from config.settings import (
    DB_POOL_SIZE,
    DB_TIMEOUT_SECONDS,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_PASSWORD,
    FILE_PATHS,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """A database operation failed. The message is safe to show to users."""


class BusinessRuleError(Exception):
    """A business rule was violated. Raised inside transactions to trigger a rollback."""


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
        Id INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId VARCHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
)


class DatabaseManager:
    """Thread-safe SQLite connection pool with query and transaction helpers."""

    def __init__(self, db_path=None, pool_size=DB_POOL_SIZE):
        self.db_path = db_path or FILE_PATHS["database"]
        self.pool_size = max(1, int(pool_size))
        self.write_lock = threading.RLock()
        self._idle = queue.Queue()
        self._created = 0
        self._pool_lock = threading.Lock()

    def _open_connection(self):
        conn = sqlite3.connect(
            self.db_path,
            timeout=DB_TIMEOUT_SECONDS,
            check_same_thread=False,
            isolation_level=None,  # explicit transaction control
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        try:
            return self._idle.get_nowait()
        except queue.Empty:
            pass
        with self._pool_lock:
            create = self._created < self.pool_size
            if create:
                self._created += 1
        if create:
            try:
                return self._open_connection()
            except sqlite3.Error:
                with self._pool_lock:
                    self._created -= 1
                raise
        return self._idle.get(timeout=DB_TIMEOUT_SECONDS)

    def _release(self, conn):
        if conn is not None:
            self._idle.put(conn)

    def _fail(self, operation, exc):
        log_error(f"database {operation}", str(exc))
        raise DatabaseError("Database error. Please check the database connection and try again.") from exc

    def _rollback(self, conn):
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return a list of dictionaries."""
        conn = None
        try:
            conn = self._acquire()
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [dict(row) for row in rows]
        except (sqlite3.Error, queue.Empty) as exc:
            self._fail("query", exc)
        finally:
            self._release(conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement (auto-committed) and return the row count."""
        with self.write_lock:
            conn = None
            try:
                conn = self._acquire()
                return conn.execute(sql, tuple(params)).rowcount
            except (sqlite3.Error, queue.Empty) as exc:
                self._fail("update", exc)
            finally:
                self._release(conn)

    @contextmanager
    def transaction(self):
        """Yield a connection inside an IMMEDIATE transaction; commit on success, roll back on error.

        Inside the block, use the yielded connection for all statements.
        BusinessRuleError and other non-database exceptions are re-raised unchanged after rollback.
        """
        with self.write_lock:
            conn = None
            try:
                conn = self._acquire()
                conn.execute("BEGIN IMMEDIATE")
            except (sqlite3.Error, queue.Empty) as exc:
                self._release(conn)
                self._fail("transaction start", exc)
            try:
                yield conn
                conn.execute("COMMIT")
            except BaseException as exc:
                self._rollback(conn)
                if isinstance(exc, sqlite3.Error):
                    self._fail("transaction", exc)
                raise
            finally:
                self._release(conn)

    def test_connection(self):
        """Open a new connection to the database file and run a trivial query."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            conn.execute("SELECT 1").fetchone()
            return True
        except sqlite3.Error as exc:
            log_error("connection test", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def close_all(self):
        """Close all idle pooled connections."""
        while True:
            try:
                conn = self._idle.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass
        with self._pool_lock:
            self._created = 0


db_manager = DatabaseManager()


def init_database():
    """Create the user, book and user_book tables if missing and ensure a default administrator exists.

    Returns True when the database is ready, False otherwise.
    """
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    if not db_manager.test_connection():
        log_system_event("DB_INIT_FAILED", f"cannot connect to {db_manager.db_path}")
        return False
    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            admin_count = conn.execute("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1").fetchone()["c"]
            if admin_count == 0:
                conn.execute(
                    "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
                log_system_event("DEFAULT_ADMIN", f"default administrator '{DEFAULT_ADMIN_ID}' ensured")
    except DatabaseError:
        return False
    log_system_event("DB_INIT", f"database ready at {db_manager.db_path}")
    return True


def report_database_status():
    """Print the connection status and the structure of the main tables."""
    print("=" * 60)
    print("DATABASE STATUS")
    print(f"  Mode       : {db_mode_manager.current_mode or db_mode_manager.SQLITE}")
    print(f"  Database   : {db_manager.db_path}")
    connected = db_manager.test_connection()
    print(f"  Connection : {'OK' if connected else 'FAILED'}")
    if not connected:
        print("=" * 60)
        return False
    try:
        for table in ("user", "book", "user_book"):
            columns = db_manager.execute_query(f"PRAGMA table_info({table})")
            print(f"  Table '{table}' ({len(columns)} columns):")
            for column in columns:
                flags = ""
                if column["pk"]:
                    flags += " PRIMARY KEY"
                if column["notnull"]:
                    flags += " NOT NULL"
                print(f"    - {column['name']} {column['type']}{flags}")
        print(f"  Default administrator ID: {'admin'} (change its password via User management)")
    except DatabaseError as exc:
        print(f"  Table inspection failed: {exc}")
        print("=" * 60)
        return False
    print("=" * 60)
    return True


init_database()
