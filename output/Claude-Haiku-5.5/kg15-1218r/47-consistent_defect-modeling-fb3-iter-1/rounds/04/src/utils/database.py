"""SQLite database access layer with connection pooling, transactions and schema creation."""
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import DB_POOL_SIZE, DB_TIMEOUT_SECONDS, FILE_PATHS, ensure_directories
from utils.logger import log_error


class DatabaseError(Exception):
    """Raised when a database operation fails unexpectedly."""


class OperationError(Exception):
    """A business-rule failure inside a transaction. The message is shown to the user."""


TABLE_DDL = {
    "user": """
        CREATE TABLE IF NOT EXISTS user (
            StudentId VARCHAR(20) PRIMARY KEY,
            Name VARCHAR(20) NOT NULL,
            Password VARCHAR(32) NOT NULL,
            IsAdmin INTEGER DEFAULT 0,
            tel VARCHAR(30),
            CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""",
    "book": """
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
        )""",
    "user_book": """
        CREATE TABLE IF NOT EXISTS user_book (
            RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
            StudentId VARCHAR(30) NOT NULL,
            BookId CHAR(30) NOT NULL,
            BorrowTime DATE NOT NULL,
            ReturnTime DATE,
            BorrowState INTEGER DEFAULT 0,
            BookingState INTEGER DEFAULT 0,
            CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (StudentId) REFERENCES user(StudentId),
            FOREIGN KEY (BookId) REFERENCES book(BookId)
        )""",
}

INDEX_DDL = [
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
]


def _rows_to_dicts(cursor) -> list:
    if cursor.description is None:
        return []
    columns = [column[0] for column in cursor.description]
    return [dict(zip(columns, row)) for row in cursor.fetchall()]


class Transaction:
    """Wraps a connection that is inside an explicit BEGIN/COMMIT block."""

    def __init__(self, connection: sqlite3.Connection):
        self._connection = connection

    def query(self, sql: str, params=()) -> list:
        cursor = self._connection.execute(sql, tuple(params))
        return _rows_to_dicts(cursor)

    def update(self, sql: str, params=()) -> int:
        cursor = self._connection.execute(sql, tuple(params))
        return cursor.rowcount


class DatabaseManager:
    """Manages a pool of SQLite connections and provides query, update and transaction helpers."""

    def __init__(self, db_path: str | None = None, pool_size: int = DB_POOL_SIZE):
        self.db_path = db_path or FILE_PATHS["db_file"]
        self._pool = queue.Queue(maxsize=pool_size)
        self._write_lock = threading.RLock()

    # ----- connection pool -------------------------------------------------
    def set_db_path(self, path: str) -> None:
        self.close_all()
        self.db_path = path

    def _open_connection(self) -> sqlite3.Connection:
        os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        connection = sqlite3.connect(
            self.db_path,
            timeout=DB_TIMEOUT_SECONDS,
            check_same_thread=False,
            isolation_level=None,  # explicit transaction control
        )
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def _acquire(self) -> sqlite3.Connection:
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            return self._open_connection()

    def _release(self, connection) -> None:
        if connection is None:
            return
        try:
            self._pool.put_nowait(connection)
        except queue.Full:
            connection.close()

    def close_all(self) -> None:
        """Close every pooled connection (used on shutdown and when switching databases)."""
        while True:
            try:
                connection = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                connection.close()
            except sqlite3.Error:
                pass

    # ----- simple statements ----------------------------------------------
    def execute_query(self, sql: str, params=()) -> list:
        """Run a SELECT and return rows as dicts. Returns [] and logs on failure."""
        connection = None
        try:
            connection = self._acquire()
            cursor = connection.execute(sql, tuple(params))
            return _rows_to_dicts(cursor)
        except (sqlite3.Error, OSError) as exc:
            log_error("database_query", f"{exc} | SQL: {sql}")
            return []
        finally:
            self._release(connection)

    def execute_update(self, sql: str, params=()) -> bool:
        """Run a single write statement in autocommit mode. Returns True on success."""
        connection = None
        try:
            with self._write_lock:
                connection = self._acquire()
                connection.execute(sql, tuple(params))
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("database_update", f"{exc} | SQL: {sql}")
            return False
        finally:
            self._release(connection)

    # ----- transactions ----------------------------------------------------
    @staticmethod
    def _rollback(connection) -> None:
        if connection is None:
            return
        try:
            connection.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    @contextmanager
    def transaction(self):
        """Yield a Transaction inside BEGIN IMMEDIATE ... COMMIT. Rolls back on any error.

        OperationError propagates unchanged (business rule failure).
        Any other exception is converted into DatabaseError.
        """
        with self._write_lock:
            connection = None
            try:
                connection = self._acquire()
                connection.execute("BEGIN IMMEDIATE")
                yield Transaction(connection)
                connection.execute("COMMIT")
            except OperationError:
                self._rollback(connection)
                raise
            except Exception as exc:
                self._rollback(connection)
                log_error("transaction", f"{type(exc).__name__}: {exc}")
                raise DatabaseError(str(exc)) from exc
            finally:
                self._release(connection)

    # ----- diagnostics and schema -----------------------------------------
    def test_connection(self) -> bool:
        """Open a new connection to db_path and run a trivial query."""
        connection = None
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            connection = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            connection.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", str(exc))
            return False
        finally:
            if connection is not None:
                connection.close()

    def describe_table(self, table: str) -> list:
        return self.execute_query(f"PRAGMA table_info({table})")

    def create_schema(self) -> None:
        """Create the user, book and user_book tables and indexes if they are missing."""
        with self.transaction() as tx:
            for ddl in TABLE_DDL.values():
                tx.update(ddl)
            for ddl in INDEX_DDL:
                tx.update(ddl)


db_manager = DatabaseManager()


def _bootstrap_schema() -> None:
    try:
        db_manager.create_schema()
    except Exception as exc:  # never crash on import
        log_error("schema_bootstrap", str(exc))


def init_database() -> bool:
    """Create tables if needed, report connection status and print each table's structure."""
    ensure_directories()
    print("Initializing database...")
    print(f"Database file: {db_manager.db_path}")
    try:
        db_manager.create_schema()
    except DatabaseError as exc:
        print(f"[ERROR] Could not create tables: {exc}")
        return False
    if not db_manager.test_connection():
        print("[ERROR] Database connection failed. Check the data directory permissions.")
        return False
    print("[OK] Database connection established.")
    for table in TABLE_DDL:
        columns = db_manager.describe_table(table)
        count_rows = db_manager.execute_query(f"SELECT COUNT(*) AS c FROM {table}")
        count = count_rows[0]["c"] if count_rows else "unavailable"
        print(f"[OK] Table '{table}' accessible, {count} record(s). Structure:")
        for column in columns:
            print(f"       - {column['name']} {column['type']}"
                  f"{' PRIMARY KEY' if column['pk'] else ''}")
    return True


_bootstrap_schema()
