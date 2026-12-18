"""SQLite database access layer with a simple thread-safe connection pool."""
import queue
import sqlite3
import threading

from config.database_mode import db_mode_manager
from config.settings import (
    DB_POOL_SIZE,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_PASSWORD,
    FILE_PATHS,
    ensure_directories,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Raised when a database write or transaction fails (the message is user-safe)."""


# Column types follow the PRD. SQLite stores BIT(1) as INTEGER, and key lengths
# are widened to match the validation rules (student IDs up to 10 chars, book IDs up to 30).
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
        PRIMARY KEY (StudentId, BookId),
        FOREIGN KEY (StudentId) REFERENCES user(StudentId),
        FOREIGN KEY (BookId) REFERENCES book(BookId)
    )
    """,
)

REQUIRED_TABLES = ("user", "book", "user_book")


class DatabaseManager:
    """Provides pooled connections, parameterized queries and transactions."""

    def __init__(self, db_path: str, pool_size: int = DB_POOL_SIZE) -> None:
        self.db_path = db_path
        self.pool_size = max(1, int(pool_size))
        self._pool = queue.Queue(maxsize=self.pool_size)
        self._guard = threading.Lock()
        self._created = 0
        self._pool_path = db_path

    # ----- connection pool -------------------------------------------------
    def _create_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10, check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _sync_path(self) -> None:
        """Discard pooled connections if db_path was changed since they were opened."""
        with self._guard:
            if self._pool_path == self.db_path:
                return
            self._pool_path = self.db_path
        self.close_all()

    def _acquire(self) -> sqlite3.Connection:
        self._sync_path()
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            pass
        with self._guard:
            can_create = self._created < self.pool_size
            if can_create:
                self._created += 1
        if can_create:
            try:
                return self._create_connection()
            except sqlite3.Error as exc:
                with self._guard:
                    self._created -= 1
                raise DatabaseError(f"Cannot connect to the database: {exc}") from exc
        try:
            return self._pool.get(timeout=10)
        except queue.Empty as exc:
            raise DatabaseError("Timed out waiting for a database connection.") from exc

    def _release(self, conn: sqlite3.Connection) -> None:
        with self._guard:
            stale = self._pool_path != self.db_path
        if not stale:
            try:
                self._pool.put_nowait(conn)
                return
            except queue.Full:
                pass
        try:
            conn.close()
        except sqlite3.Error:
            pass
        finally:
            with self._guard:
                self._created -= 1

    def close_all(self) -> None:
        """Close every pooled connection (used on shutdown, path change and before restores)."""
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass
            with self._guard:
                self._created -= 1

    # ----- query helpers ---------------------------------------------------
    def execute_query(self, sql: str, params=()) -> list:
        """Run a SELECT with '?' placeholders and return rows as dicts.

        On a database error the error is logged and an empty list is returned."""
        try:
            conn = self._acquire()
        except DatabaseError as exc:
            log_error("SQL_QUERY", str(exc))
            return []
        try:
            cursor = conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as exc:
            log_error("SQL_QUERY", str(exc))
            return []
        finally:
            self._release(conn)

    def execute_update(self, sql: str, params=()) -> int:
        """Run an INSERT/UPDATE/DELETE/DDL statement. Returns the affected row count."""
        conn = self._acquire()
        try:
            cursor = conn.execute(sql, tuple(params))
            return cursor.rowcount
        except sqlite3.Error as exc:
            log_error("SQL_UPDATE", str(exc))
            raise DatabaseError(f"Database update failed: {exc}") from exc
        finally:
            self._release(conn)

    def execute_transaction(self, statements) -> bool:
        """Execute (sql, params) pairs atomically. Rolls back on any failure."""
        conn = self._acquire()
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                for sql, params in statements:
                    conn.execute(sql, tuple(params))
                conn.execute("COMMIT")
            except sqlite3.Error:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
            return True
        except sqlite3.Error as exc:
            log_error("TRANSACTION", f"rolled back: {exc}")
            raise DatabaseError(f"The operation failed and was rolled back: {exc}") from exc
        finally:
            self._release(conn)

    def test_connection(self) -> bool:
        """Open a fresh connection to the current db_path and run a trivial query."""
        try:
            conn = sqlite3.connect(self.db_path, timeout=5)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except sqlite3.Error as exc:
            log_error("TEST_CONNECTION", str(exc))
            return False

    def init_tables(self) -> None:
        """Create the PRD tables if missing and ensure the default administrator exists."""
        ensure_directories()
        for statement in SCHEMA_STATEMENTS:
            self.execute_update(statement)
        existing = self.execute_query("SELECT StudentId FROM user WHERE StudentId = ?", (DEFAULT_ADMIN_ID,))
        if not existing:
            self.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
            )
            log_system_event("INIT", "default administrator account created")


db_manager = DatabaseManager(FILE_PATHS["db_file"])


def _report_status(ok: bool, error) -> None:
    print("--- Database status ---")
    print(f"Mode       : {db_mode_manager.current_mode}")
    print(f"File       : {db_manager.db_path}")
    if not ok:
        print(f"Connection : FAILED ({error})")
        return
    print("Connection : OK")
    for table in REQUIRED_TABLES:
        try:
            count = db_manager.execute_query(f"SELECT COUNT(*) AS c FROM {table}")[0]["c"]
            print(f"  Table '{table}': accessible, {count} row(s)")
        except (IndexError, KeyError, TypeError):
            print(f"  Table '{table}': NOT accessible")
    print("Table structure:")
    for table in REQUIRED_TABLES:
        columns = db_manager.execute_query(f"PRAGMA table_info({table})")
        if not columns:
            print(f"  {table}: unavailable")
            continue
        described = ", ".join(
            f"{c['name']} {c['type']}{' PK' if c['pk'] else ''}" for c in columns
        )
        print(f"  {table}: {described}")
    print("-----------------------")


def init_database(verbose: bool = False) -> bool:
    """Create tables if missing. Returns True on success; never raises."""
    ok = True
    error = None
    try:
        db_manager.init_tables()
    except (DatabaseError, OSError) as exc:
        ok = False
        error = str(exc)
        log_error("INIT_DATABASE", error)
    if verbose:
        _report_status(ok, error)
    return ok


try:
    init_database(verbose=False)
except Exception as _exc:  # importing the module must never crash
    log_error("IMPORT_BOOTSTRAP", str(_exc))
