"""SQLite connection pool, transactions and schema management."""
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import DATABASE, FILE_PATHS, ensure_directories
from utils.logger import log_error, log_system_event

TABLES = ("user", "book", "user_book")

SCHEMA_STATEMENTS = (
    # Account table (passwords are MD5 hashes)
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
    # Book catalogue. NumStorage = total copies, NumCanBorrow = copies on shelf.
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
    # Loans, returns and reservation queue. BorrowState: 0 returned, 1 borrowed.
    # BookingState: 0 not reserved, >0 queue position.
    """
    CREATE TABLE IF NOT EXISTS user_book (
        StudentId CHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId)
    )
    """,
)


class DatabaseError(Exception):
    """A database operation failed. The message is safe to show to users."""


class DatabaseManager:
    """Thread-safe SQLite access with a small connection pool."""

    def __init__(self):
        self.db_path = FILE_PATHS["db_file"]
        self._lock = threading.RLock()
        self._idle = []
        self._pool_path = None

    # ----- connection pool -------------------------------------------------
    def _open(self, path):
        conn = sqlite3.connect(
            path,
            timeout=DATABASE["timeout"],
            check_same_thread=False,
            isolation_level=None,  # explicit transaction control
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        try:
            with self._lock:
                path = self.db_path
                if self._pool_path != path:
                    self._close_idle_locked()
                    self._pool_path = path
                if self._idle:
                    return self._idle.pop(), path
            return self._open(path), path
        except sqlite3.Error as exc:
            log_error("DB_CONNECT", str(exc))
            raise DatabaseError(
                "Cannot connect to the database. Check the database file and permissions."
            ) from exc

    def _release(self, conn, path):
        with self._lock:
            if path == self.db_path and path == self._pool_path and len(self._idle) < DATABASE["pool_size"]:
                self._idle.append(conn)
                return
        try:
            conn.close()
        except sqlite3.Error:
            pass

    def _close_idle_locked(self):
        for conn in self._idle:
            try:
                conn.close()
            except sqlite3.Error:
                pass
        self._idle = []

    def close_all(self):
        """Close every pooled connection (used before restores and at exit)."""
        with self._lock:
            self._close_idle_locked()

    @contextmanager
    def connection(self):
        """Borrow a pooled connection and return it afterwards."""
        conn, path = self._acquire()
        try:
            yield conn
        finally:
            self._release(conn, path)

    # ----- statements ------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT with '?' placeholders. Returns a list of dicts."""
        try:
            with self.connection() as conn:
                return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]
        except sqlite3.Error as exc:
            log_error("DB_QUERY", f"{exc} | SQL: {sql}")
            raise DatabaseError("Database query failed. Please try again later.") from exc

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement (autocommit). Returns row count."""
        try:
            with self.connection() as conn:
                return conn.execute(sql, tuple(params)).rowcount
        except sqlite3.Error as exc:
            log_error("DB_UPDATE", f"{exc} | SQL: {sql}")
            raise DatabaseError("Database update failed. No changes were saved.") from exc

    @contextmanager
    def transaction(self):
        """Run a block inside BEGIN IMMEDIATE ... COMMIT; rolls back on any error."""
        conn, path = self._acquire()
        try:
            try:
                conn.execute("BEGIN IMMEDIATE")
                yield conn
                conn.execute("COMMIT")
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
        except sqlite3.Error as exc:
            log_error("DB_TRANSACTION", str(exc))
            raise DatabaseError("The operation failed and was rolled back.") from exc
        finally:
            self._release(conn, path)

    @staticmethod
    def query_on(conn, sql, params=()):
        """SELECT inside an open transaction."""
        return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]

    @staticmethod
    def update_on(conn, sql, params=()):
        """INSERT/UPDATE/DELETE inside an open transaction. Returns row count."""
        return conn.execute(sql, tuple(params)).rowcount

    # ----- health and schema -----------------------------------------------
    def test_connection(self):
        """Open a new connection to the current database file and run a probe query."""
        conn = None
        try:
            conn = self._open(self.db_path)
            conn.execute("SELECT 1").fetchone()
            return True
        except sqlite3.Error as exc:
            log_error("DB_CONNECTION", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def create_schema(self):
        """Create the user, book and user_book tables if they do not exist."""
        try:
            with self.transaction() as conn:
                for statement in SCHEMA_STATEMENTS:
                    conn.execute(statement)
            return True
        except DatabaseError:
            return False

    def describe_tables(self):
        """Return {table_name: [column info dicts]} (None if unreadable)."""
        info = {}
        for table in TABLES:
            try:
                info[table] = self.execute_query(f"PRAGMA table_info({table})")
            except DatabaseError:
                info[table] = None
        return info


db_manager = DatabaseManager()


def init_database():
    """Connect to the database, create the PRD tables and print the status."""
    ensure_directories()
    print("[DB] Database mode : SQLite")
    print(f"[DB] Database file : {db_manager.db_path}")
    if not db_manager.test_connection():
        print("[DB] Connection    : FAILED - check the database path and permissions (see logs/system.log).")
        return False
    print("[DB] Connection    : OK")
    if not db_manager.create_schema():
        print("[DB] Schema        : FAILED to create tables.")
        return False
    structure = db_manager.describe_tables()
    all_ok = True
    for table in TABLES:
        columns = structure.get(table)
        if not columns:
            print(f"[DB] Table '{table}': MISSING or unreadable")
            all_ok = False
            continue
        print(f"[DB] Table '{table}' ({len(columns)} columns):")
        for col in columns:
            flag = "PK" if col.get("pk") else ""
            print(f"       - {col['name']:<14} {str(col.get('type') or ''):<14} {flag}")
    log_system_event("DB_INIT", f"tables_ok={all_ok}")
    return all_ok


def _auto_initialize():
    try:
        ensure_directories()
        db_manager.create_schema()
    except Exception as exc:  # never fail the import
        log_error("DB_AUTO_INIT", str(exc))


_auto_initialize()
