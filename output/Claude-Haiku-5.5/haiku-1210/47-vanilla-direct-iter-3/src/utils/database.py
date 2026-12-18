"""SQLite database access: connection pooling, parameterized queries and transactions."""
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import (
    DATABASE_PATH,
    DB_POOL_SIZE,
    DB_TIMEOUT_SECONDS,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_PASSWORD,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

TABLES = ("user", "book", "user_book")

SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,
        Name VARCHAR(20) NOT NULL,
        Password VARCHAR(32) NOT NULL,
        IsAdmin INTEGER DEFAULT 0 CHECK (IsAdmin IN (0, 1)),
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
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        CHECK (NumStorage >= 0),
        CHECK (NumCanBorrow >= 0 AND NumCanBorrow <= NumStorage),
        CHECK (NumBookinged >= 0 AND NumBookinged <= NumStorage)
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
)

TRIGGER_STATEMENTS = (
    "CREATE TRIGGER IF NOT EXISTS trg_user_update AFTER UPDATE ON user FOR EACH ROW "
    "BEGIN UPDATE user SET UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = NEW.StudentId; END",
    "CREATE TRIGGER IF NOT EXISTS trg_book_update AFTER UPDATE ON book FOR EACH ROW "
    "BEGIN UPDATE book SET UpdateTime = CURRENT_TIMESTAMP WHERE BookId = NEW.BookId; END",
    "CREATE TRIGGER IF NOT EXISTS trg_user_book_update AFTER UPDATE ON user_book FOR EACH ROW "
    "BEGIN UPDATE user_book SET UpdateTime = CURRENT_TIMESTAMP "
    "WHERE StudentId = NEW.StudentId AND BookId = NEW.BookId; END",
)


class DatabaseError(Exception):
    """Raised when a database operation fails. The message is safe to show users."""


def fetch_one(cursor, sql, params=()):
    """Execute a SELECT on an open cursor and return the first row as a dict, or None."""
    cursor.execute(sql, tuple(params))
    row = cursor.fetchone()
    if row is None:
        return None
    names = [column[0] for column in cursor.description]
    return dict(zip(names, row))


class DatabaseManager:
    """Connection pool and query helpers for the SQLite database."""

    def __init__(self, db_path=DATABASE_PATH):
        self.db_path = db_path
        self._lock = threading.RLock()
        self._pool = queue.Queue(maxsize=DB_POOL_SIZE)
        self._pool_path = None

    # ----- connection management -------------------------------------------------
    def _open_connection(self):
        directory = os.path.dirname(os.path.abspath(self.db_path))
        os.makedirs(directory, exist_ok=True)
        conn = sqlite3.connect(
            self.db_path,
            timeout=DB_TIMEOUT_SECONDS,
            check_same_thread=False,
            isolation_level=None,  # autocommit; explicit BEGIN for transactions
        )
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        with self._lock:
            if self._pool_path != self.db_path:
                self._close_pooled()
                self._pool_path = self.db_path
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            return self._open_connection()

    def _release(self, conn):
        with self._lock:
            if self._pool_path == self.db_path:
                try:
                    self._pool.put_nowait(conn)
                    return
                except queue.Full:
                    pass
        self._safe_close(conn)

    @staticmethod
    def _safe_close(conn):
        try:
            conn.close()
        except sqlite3.Error:
            pass

    def _close_pooled(self):
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                return
            self._safe_close(conn)

    def close_all(self):
        """Close every pooled connection (used before restores and at shutdown)."""
        with self._lock:
            self._close_pooled()

    @staticmethod
    def _log_failure(kind, sql, exc):
        log_error(f"DATABASE {kind}", f"{exc} | sql={' '.join(sql.split())[:160]}")

    # ----- query helpers ----------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dicts keyed by column name."""
        conn = None
        try:
            conn = self._acquire()
            cursor = conn.execute(sql, tuple(params))
            try:
                names = [column[0] for column in cursor.description or []]
                return [dict(zip(names, row)) for row in cursor.fetchall()]
            finally:
                cursor.close()
        except (sqlite3.Error, OSError) as exc:
            self._log_failure("query", sql, exc)
            raise DatabaseError("Database query failed.") from exc
        finally:
            if conn is not None:
                self._release(conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement and return the affected row count."""
        conn = None
        try:
            conn = self._acquire()
            cursor = conn.execute(sql, tuple(params))
            rowcount = cursor.rowcount
            cursor.close()
            return rowcount
        except (sqlite3.Error, OSError) as exc:
            self._log_failure("update", sql, exc)
            raise DatabaseError("Database update failed.") from exc
        finally:
            if conn is not None:
                self._release(conn)

    @contextmanager
    def transaction(self):
        """Yield a cursor inside a write transaction. Commits on success, rolls back on error."""
        conn = None
        try:
            conn = self._acquire()
            conn.execute("BEGIN IMMEDIATE")
            cursor = conn.cursor()
            try:
                yield cursor
                conn.execute("COMMIT")
            except BaseException:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
            finally:
                cursor.close()
        except (sqlite3.Error, OSError) as exc:
            log_error("DATABASE transaction", str(exc))
            raise DatabaseError("Database transaction failed.") from exc
        finally:
            if conn is not None:
                self._release(conn)

    def test_connection(self):
        """Open a fresh connection to db_path and run a trivial query."""
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_CONNECTION", str(exc))
            return False

    def create_tables(self):
        for statement in SCHEMA_STATEMENTS + TRIGGER_STATEMENTS:
            self.execute_update(statement)

    def describe_table(self, table):
        if table not in TABLES:
            raise ValueError(f"Unknown table: {table}")
        return self.execute_query(f"PRAGMA table_info({table})")


db_manager = DatabaseManager(DATABASE_PATH)


def _seed_default_admin():
    """Create the default administrator when no administrator account exists."""
    rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
    if rows and rows[0]["c"] > 0:
        return False
    existing = db_manager.execute_query("SELECT StudentId FROM user WHERE StudentId = ?", (DEFAULT_ADMIN_ID,))
    if existing:
        return False
    db_manager.execute_update(
        "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
        (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
    )
    log_system_event("DEFAULT_ADMIN_CREATED", f"administrator '{DEFAULT_ADMIN_ID}' created")
    return True


def init_database():
    """Check the connection, create the schema, and print the table structures.

    Returns True when the database is ready, False otherwise.
    """
    print("Checking database connection...")
    if not db_manager.test_connection():
        print(f"Error: cannot connect to the database at '{db_manager.db_path}'. "
              "Check the path and file permissions.")
        return False
    print(f"Database connection OK: {db_manager.db_path}")
    try:
        db_manager.create_tables()
        created = _seed_default_admin()
    except DatabaseError as exc:
        print(f"Error: failed to initialize the database schema: {exc}")
        return False
    for table in TABLES:
        try:
            columns = db_manager.describe_table(table)
        except DatabaseError as exc:
            print(f"Error: cannot read table '{table}': {exc}")
            return False
        print(f"Table '{table}':")
        for column in columns:
            flag = "PRIMARY KEY" if column["pk"] else ""
            print(f"  {column['name']:<14} {column['type']:<14} {flag}")
    if created:
        print(f"Default administrator created: ID '{DEFAULT_ADMIN_ID}', password "
              f"'{DEFAULT_ADMIN_PASSWORD}'. Change it after the first login.")
    return True


def _bootstrap():
    """Create the PRD tables on import if they are missing."""
    try:
        db_manager.create_tables()
        _seed_default_admin()
    except DatabaseError:
        pass  # Already logged; the menus report unavailability.


_bootstrap()
