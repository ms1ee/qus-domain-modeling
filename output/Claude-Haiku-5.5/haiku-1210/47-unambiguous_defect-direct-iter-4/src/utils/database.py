"""SQLite database access with a simple connection pool and transactions."""
import os
import sqlite3
import threading
from contextlib import contextmanager

from config import settings
from utils.errors import DatabaseError
from utils.logger import log_error, log_system_event

TABLES = ("user", "book", "user_book")

# Schema follows the PRD tables. MySQL-only COMMENT and ON UPDATE clauses are
# replaced by SQLite equivalents; UpdateTime is maintained by the services.
SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,
        Name VARCHAR(20) NOT NULL,
        Password VARCHAR(32) NOT NULL,
        IsAdmin INTEGER DEFAULT 0 CHECK (IsAdmin IN (0, 1)),
        tel VARCHAR(30),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    """CREATE TABLE IF NOT EXISTS book (
        BookName VARCHAR(30) NOT NULL,
        BookId VARCHAR(30) PRIMARY KEY,
        Auth VARCHAR(20) NOT NULL,
        Category VARCHAR(10),
        Publisher VARCHAR(30),
        PublishTime DATE,
        NumStorage INTEGER DEFAULT 0 CHECK (NumStorage >= 0),
        NumCanBorrow INTEGER DEFAULT 0 CHECK (NumCanBorrow >= 0),
        NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0),
        TotalBorrows INTEGER DEFAULT 0 CHECK (TotalBorrows >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        CHECK (NumCanBorrow <= NumStorage),
        CHECK (NumBookinged <= NumStorage)
    )""",
    """CREATE TABLE IF NOT EXISTS user_book (
        StudentId VARCHAR(20) NOT NULL,
        BookId VARCHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId),
        FOREIGN KEY (StudentId) REFERENCES user (StudentId),
        FOREIGN KEY (BookId) REFERENCES book (BookId)
    )""",
)


class DatabaseManager:
    """Manages pooled SQLite connections, queries, updates and transactions."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        self._lock = threading.RLock()
        self._idle = []  # list of (path, connection)
        self._pool_path = db_path
        self._max_idle = settings.DB_POOL_SIZE

    # ----- connection pool -------------------------------------------------
    def _open(self, path):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        conn = sqlite3.connect(
            path,
            timeout=settings.DB_TIMEOUT_SECONDS,
            check_same_thread=False,
            isolation_level=None,  # autocommit; transactions are explicit
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _close_idle_locked(self):
        for _, conn in self._idle:
            try:
                conn.close()
            except sqlite3.Error:
                pass
        self._idle = []

    def _acquire(self):
        with self._lock:
            if self._pool_path != self.db_path:
                self._close_idle_locked()
                self._pool_path = self.db_path
            while self._idle:
                path, conn = self._idle.pop()
                if path == self.db_path:
                    return path, conn
                conn.close()
            path = self.db_path
        return path, self._open(path)

    def _release(self, path, conn):
        with self._lock:
            if path == self._pool_path == self.db_path and len(self._idle) < self._max_idle:
                self._idle.append((path, conn))
                return
        try:
            conn.close()
        except sqlite3.Error:
            pass

    def close_all(self):
        """Close all pooled connections."""
        with self._lock:
            self._close_idle_locked()

    @contextmanager
    def connection(self):
        """Borrow a connection from the pool and return it afterwards."""
        try:
            path, conn = self._acquire()
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_CONNECT", str(exc))
            raise DatabaseError(
                "Cannot connect to the database. Check the database file and its permissions."
            ) from exc
        try:
            yield conn
        finally:
            self._release(path, conn)

    @contextmanager
    def transaction(self):
        """Run a block inside an IMMEDIATE transaction (locks the database for writes)."""
        with self.connection() as conn:
            try:
                conn.execute("BEGIN IMMEDIATE")
            except sqlite3.Error as exc:
                log_error("DB_TRANSACTION", f"BEGIN failed: {exc}")
                raise DatabaseError("The database is busy. Please try again.") from exc
            try:
                yield conn
                conn.execute("COMMIT")
            except sqlite3.Error as exc:
                self._rollback(conn)
                log_error("DB_TRANSACTION", str(exc))
                raise DatabaseError("The operation could not be completed; no changes were saved.") from exc
            except BaseException:
                self._rollback(conn)
                raise

    @staticmethod
    def _rollback(conn):
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    # ----- public API ------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT with '?' placeholders and return a list of dict rows."""
        try:
            with self.connection() as conn:
                rows = conn.execute(sql, tuple(params)).fetchall()
                return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            log_error("DB_QUERY", f"{exc} | SQL: {sql}")
            raise DatabaseError("A database query failed.") from exc

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement in autocommit mode."""
        try:
            with self.connection() as conn:
                conn.execute(sql, tuple(params))
        except sqlite3.Error as exc:
            log_error("DB_UPDATE", f"{exc} | SQL: {sql}")
            raise DatabaseError("A database update failed.") from exc

    def test_connection(self) -> bool:
        """Open a new connection to db_path and run a trivial query."""
        conn = None
        try:
            conn = self._open(self.db_path)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_CONNECT", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def create_tables(self) -> bool:
        """Create the user, book and user_book tables when they are missing."""
        try:
            with self.connection() as conn:
                for statement in SCHEMA_STATEMENTS:
                    conn.execute(statement)
            return True
        except DatabaseError as exc:
            log_error("DB_INIT", str(exc))
            return False
        except sqlite3.Error as exc:
            log_error("DB_INIT", str(exc))
            return False

    def table_structure(self, table):
        """Return the column description rows for a table."""
        return self.execute_query(f"PRAGMA table_info({table})")


db_manager = DatabaseManager(str(settings.DB_FILE))


def print_table_structure() -> None:
    """Print the column layout of every application table."""
    for table in TABLES:
        try:
            columns = db_manager.table_structure(table)
        except DatabaseError:
            print(f"  Table '{table}': could not read structure")
            continue
        print(f"  Table '{table}':")
        for col in columns:
            flags = []
            if col["pk"]:
                flags.append("PRIMARY KEY")
            if col["notnull"]:
                flags.append("NOT NULL")
            print(f"    - {col['name']:<14} {col['type'] or 'UNTYPED':<14} {' '.join(flags)}")


def init_database() -> bool:
    """Check the connection, create tables if needed, and report the status."""
    print(f"Database mode : SQLite")
    print(f"Database file : {db_manager.db_path}")
    if not db_manager.test_connection():
        print("Connection    : FAILED - cannot open the database file.")
        log_error("DB_INIT", "Connection test failed")
        return False
    print("Connection    : OK")
    if not db_manager.create_tables():
        print("Table setup   : FAILED")
        return False
    print("Table setup   : OK")
    all_ok = True
    for table in TABLES:
        try:
            count = db_manager.execute_query(f"SELECT COUNT(*) AS c FROM {table}")[0]["c"]
            print(f"  Table '{table}' accessible, {count} row(s)")
        except DatabaseError:
            print(f"  Table '{table}' NOT accessible")
            all_ok = False
    print_table_structure()
    log_system_event("DB_INIT", f"Database initialised (ok={all_ok})")
    return all_ok


db_manager.create_tables()
