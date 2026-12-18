"""SQLite database access: connection pool, transactions and schema creation."""
import contextlib
import os
import queue
import sqlite3

from config.settings import DB_POOL_SIZE, FILE_PATHS, ensure_directories
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Raised when a database operation cannot be completed."""


class BusinessRuleError(Exception):
    """Raised inside a transaction to reject an operation with a user-facing message."""


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS user (
    StudentId VARCHAR(20) PRIMARY KEY,
    Name VARCHAR(20) NOT NULL,
    Password VARCHAR(32) NOT NULL,
    IsAdmin INTEGER DEFAULT 0,
    tel VARCHAR(30),
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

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
);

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
);
"""


class DatabaseManager:
    """Thread-safe SQLite access with a small connection pool."""

    def __init__(self, db_path=None, pool_size=DB_POOL_SIZE):
        self.db_path = db_path or FILE_PATHS["db_file"]
        self._pool = queue.Queue(maxsize=pool_size)

    # ----- connection handling -------------------------------------------
    @staticmethod
    def _create_connection(path):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        conn = sqlite3.connect(path, timeout=10, check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    @staticmethod
    def _close_quietly(conn):
        try:
            conn.close()
        except sqlite3.Error:
            pass

    @staticmethod
    def _rollback(conn):
        try:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    def _checkout(self):
        path = self.db_path
        while True:
            try:
                item_path, conn = self._pool.get_nowait()
            except queue.Empty:
                break
            if item_path == path:
                return path, conn
            self._close_quietly(conn)
        return path, self._create_connection(path)

    def _checkin(self, path, conn):
        self._rollback(conn)
        if path == self.db_path:
            try:
                self._pool.put_nowait((path, conn))
                return
            except queue.Full:
                pass
        self._close_quietly(conn)

    @contextlib.contextmanager
    def connection(self):
        """Borrow a pooled connection and return it afterwards."""
        try:
            path, conn = self._checkout()
        except (sqlite3.Error, OSError) as exc:
            log_error("db_connect", str(exc))
            raise DatabaseError(f"Cannot connect to the database: {exc}") from exc
        try:
            yield conn
        finally:
            self._checkin(path, conn)

    @contextlib.contextmanager
    def transaction(self):
        """Run a block inside an immediate (write-locked) transaction."""
        with self.connection() as conn:
            try:
                conn.execute("BEGIN IMMEDIATE")
            except sqlite3.Error as exc:
                log_error("transaction_begin", str(exc))
                raise DatabaseError(f"Cannot start transaction: {exc}") from exc
            try:
                yield conn
                conn.execute("COMMIT")
            except sqlite3.Error as exc:
                self._rollback(conn)
                log_error("transaction", str(exc))
                raise DatabaseError(f"Transaction failed: {exc}") from exc
            except BaseException:
                self._rollback(conn)
                raise

    # ----- public API -----------------------------------------------------
    def execute_query(self, sql, params=()) -> list:
        """Run a SELECT statement and return rows as dictionaries."""
        try:
            with self.connection() as conn:
                rows = conn.execute(sql, tuple(params)).fetchall()
                return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            log_error("query", f"{exc} | sql={sql}")
            raise DatabaseError(f"Query failed: {exc}") from exc

    def execute_update(self, sql, params=()):
        """Run a data-changing statement in autocommit mode; returns the affected row count."""
        try:
            with self.connection() as conn:
                cursor = conn.execute(sql, tuple(params))
                return cursor.rowcount
        except sqlite3.Error as exc:
            log_error("update", f"{exc} | sql={sql}")
            raise DatabaseError(f"Update failed: {exc}") from exc

    def test_connection(self) -> bool:
        """Open a new connection to the current database file and run a trivial query."""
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
                self._close_quietly(conn)

    def init_schema(self) -> None:
        """Create the user, book and user_book tables if they do not exist."""
        try:
            with self.connection() as conn:
                conn.executescript(SCHEMA_SQL)
        except sqlite3.Error as exc:
            log_error("init_schema", str(exc))
            raise DatabaseError(f"Schema creation failed: {exc}") from exc

    def get_table_structure(self) -> dict:
        """Return the column definitions of the three PRD tables."""
        structure = {}
        for table in ("user", "book", "user_book"):
            structure[table] = self.execute_query(f"PRAGMA table_info({table})")
        return structure

    def close_all(self) -> None:
        """Close every pooled connection."""
        while True:
            try:
                _, conn = self._pool.get_nowait()
            except queue.Empty:
                break
            self._close_quietly(conn)


db_manager = DatabaseManager()


def init_database(db_path=None) -> bool:
    """Create the PRD tables if they are missing. Returns True on success."""
    try:
        ensure_directories()
        if db_path:
            db_manager.db_path = db_path
        db_manager.init_schema()
        log_system_event("database_init", f"schema ready at {db_manager.db_path}")
        return True
    except (DatabaseError, OSError) as exc:
        log_error("database_init", str(exc))
        print(f"Database initialization failed: {exc}")
        return False


init_database()
