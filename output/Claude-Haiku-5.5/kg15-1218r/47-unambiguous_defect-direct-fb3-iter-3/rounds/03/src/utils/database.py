"""SQLite database access layer with connection pooling and transactions."""
import contextlib
import os
import sqlite3
import threading

from config.settings import DB_POOL_SIZE, DB_TIMEOUT_SECONDS, FILE_PATHS
from utils.logger import log_error


class DatabaseError(Exception):
    """Raised when a database operation fails in a controlled way."""


TABLE_ORDER = ("user", "book", "user_book")

TABLE_SCHEMAS = {
    "user": """
        CREATE TABLE IF NOT EXISTS user (
            StudentId VARCHAR(20) PRIMARY KEY,
            Name VARCHAR(20) NOT NULL,
            Password VARCHAR(32) NOT NULL,
            IsAdmin INT DEFAULT 0,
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
            NumStorage INT DEFAULT 0,
            NumCanBorrow INT DEFAULT 0,
            NumBookinged INT DEFAULT 0,
            CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""",
    "user_book": """
        CREATE TABLE IF NOT EXISTS user_book (
            StudentId CHAR(20) NOT NULL REFERENCES user(StudentId) ON DELETE CASCADE,
            BookId CHAR(30) NOT NULL REFERENCES book(BookId) ON DELETE CASCADE,
            BorrowTime DATE,
            ReturnTime DATE,
            BorrowState INTEGER DEFAULT 0,
            BookingState INTEGER DEFAULT 0,
            CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (StudentId, BookId)
        )""",
}

INDEX_STATEMENTS = [
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_user ON user_book(StudentId)",
]


class DatabaseManager:
    """Manages a pool of SQLite connections, write serialisation and transactions."""

    def __init__(self, db_path=None, pool_size=DB_POOL_SIZE):
        self.db_path = db_path or FILE_PATHS["db_file"]
        self.pool_size = pool_size
        self._idle = []
        self._pool_path = self.db_path
        self._pool_lock = threading.Lock()
        self._write_lock = threading.RLock()

    # ----- connection pool -------------------------------------------------
    def _connect(self):
        directory = os.path.dirname(os.path.abspath(self.db_path))
        os.makedirs(directory, exist_ok=True)
        conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _close_idle_locked(self):
        for conn in self._idle:
            try:
                conn.close()
            except sqlite3.Error:
                pass
        self._idle = []

    def _acquire(self):
        with self._pool_lock:
            if self._pool_path != self.db_path:
                self._close_idle_locked()
                self._pool_path = self.db_path
            if self._idle:
                return self._idle.pop()
        return self._connect()

    def _release(self, conn):
        with self._pool_lock:
            if len(self._idle) < self.pool_size and self._pool_path == self.db_path:
                self._idle.append(conn)
                return
        try:
            conn.close()
        except sqlite3.Error:
            pass

    def close_all(self):
        """Close every idle pooled connection."""
        with self._pool_lock:
            self._close_idle_locked()

    # ----- statements -------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return a list of dict rows."""
        conn = self._acquire()
        try:
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            try:
                conn.rollback()
            except sqlite3.Error:
                pass
            log_error("execute_query", f"{exc} | sql={sql}")
            raise DatabaseError(f"Query failed: {exc}") from exc
        finally:
            self._release(conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement in its own transaction. Returns the affected row count."""
        with self._write_lock:
            conn = self._acquire()
            try:
                cursor = conn.execute(sql, tuple(params))
                conn.commit()
                return cursor.rowcount
            except sqlite3.Error as exc:
                conn.rollback()
                log_error("execute_update", f"{exc} | sql={sql}")
                raise DatabaseError(f"Update failed: {exc}") from exc
            finally:
                self._release(conn)

    @contextlib.contextmanager
    def transaction(self):
        """Yield a connection inside an exclusive transaction. Commits on success, rolls back on error."""
        with self._write_lock:
            conn = self._acquire()
            try:
                if conn.in_transaction:
                    conn.commit()
                conn.execute("BEGIN IMMEDIATE")
                yield conn
                conn.commit()
            except sqlite3.Error as exc:
                conn.rollback()
                log_error("transaction", str(exc))
                raise DatabaseError(f"Transaction failed: {exc}") from exc
            except Exception:
                conn.rollback()
                raise
            finally:
                self._release(conn)

    # ----- diagnostics and schema ------------------------------------------
    def test_connection(self):
        """Open a fresh connection to the current database file and run a trivial query."""
        conn = None
        try:
            conn = self._connect()
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def create_tables(self):
        """Create the user, book and user_book tables and indexes if they are missing."""
        with self._write_lock:
            conn = self._acquire()
            try:
                conn.execute("PRAGMA journal_mode = WAL")
                for name in TABLE_ORDER:
                    conn.execute(TABLE_SCHEMAS[name])
                for statement in INDEX_STATEMENTS:
                    conn.execute(statement)
                conn.commit()
            except sqlite3.Error as exc:
                conn.rollback()
                log_error("create_tables", str(exc))
                raise DatabaseError(f"Could not create tables: {exc}") from exc
            finally:
                self._release(conn)

    def table_exists(self, name):
        rows = self.execute_query("SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?", (name,))
        return bool(rows)

    def get_table_structure(self, name):
        """Return column information (name, type, pk, ...) for a known table."""
        if name not in TABLE_SCHEMAS:
            raise ValueError(f"Unknown table: {name}")
        return self.execute_query(f"PRAGMA table_info({name})")


db_manager = DatabaseManager()


def init_database():
    """Check the connection, ensure tables exist and print table structure."""
    print(f"Connecting to SQLite database: {db_manager.db_path}")
    if not db_manager.test_connection():
        print("[ERROR] Could not connect to the database. Check the file path and permissions.")
        return False
    try:
        db_manager.create_tables()
    except DatabaseError as exc:
        print(f"[ERROR] Failed to create tables: {exc}")
        return False
    print("[OK] Database connection established.")
    for name in TABLE_ORDER:
        try:
            if not db_manager.table_exists(name):
                print(f"[ERROR] Table '{name}' is missing.")
                return False
            print(f"Table '{name}' structure:")
            for column in db_manager.get_table_structure(name):
                pk = " (PRIMARY KEY)" if column.get("pk") else ""
                print(f"  {column['name']:<14} {str(column['type']):<16}{pk}")
        except DatabaseError as exc:
            print(f"[ERROR] Could not read table '{name}': {exc}")
            return False
    return True


def _bootstrap_tables():
    try:
        db_manager.create_tables()
    except DatabaseError:
        pass  # already logged by the database layer


_bootstrap_tables()
