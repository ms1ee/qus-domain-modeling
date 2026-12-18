"""SQLite access layer: connection pool, parameterised queries, transactions and schema setup."""
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import DB_POOL_SIZE, DB_TIMEOUT_SECONDS, FILE_PATHS, ensure_directories
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Database failure whose message is safe to show to users."""


TABLE_SCHEMAS = {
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
            StudentId CHAR(20) NOT NULL REFERENCES user(StudentId),
            BookId CHAR(30) NOT NULL REFERENCES book(BookId),
            BorrowTime DATE NOT NULL,
            ReturnTime DATE,
            BorrowState INTEGER DEFAULT 0,
            BookingState INTEGER DEFAULT 0,
            CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""",
}

INDEX_STATEMENTS = [
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
]


class ConnectionPool:
    """A small thread-safe pool of SQLite connections."""

    def __init__(self, db_path, size):
        self.db_path = db_path
        self.size = size
        self._idle = queue.Queue()
        self._created = 0
        self._lock = threading.Lock()

    def _open(self):
        conn = sqlite3.connect(
            self.db_path,
            timeout=DB_TIMEOUT_SECONDS,
            check_same_thread=False,
            isolation_level=None,  # autocommit; explicit BEGIN for transactions
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def acquire(self):
        with self._lock:
            if self._idle.empty() and self._created < self.size:
                conn = self._open()
                self._created += 1
                return conn
        return self._idle.get(timeout=DB_TIMEOUT_SECONDS * 3)

    def release(self, conn):
        try:
            if conn.in_transaction:
                conn.rollback()
            self._idle.put(conn)
            return
        except sqlite3.Error:
            pass
        try:
            conn.close()
        except sqlite3.Error:
            pass
        with self._lock:
            self._created -= 1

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
    """Public database access object used by all services."""

    def __init__(self):
        ensure_directories()
        self.db_path = FILE_PATHS["db_file"]
        self._pool = None
        self._pool_path = None
        self._lock = threading.RLock()

    def _current_pool(self):
        with self._lock:
            if self._pool is None or self._pool_path != self.db_path:
                if self._pool is not None:
                    self._pool.close_all()
                self._pool = ConnectionPool(self.db_path, DB_POOL_SIZE)
                self._pool_path = self.db_path
            return self._pool

    @contextmanager
    def connection(self):
        """Borrow a pooled connection and always return it to the pool."""
        pool = self._current_pool()
        try:
            conn = pool.acquire()
        except (sqlite3.Error, queue.Empty, OSError) as exc:
            log_error("connection", f"Failed to acquire connection: {exc}")
            raise DatabaseError(
                "Cannot connect to the database. Check the database file and try again."
            ) from exc
        try:
            yield conn
        finally:
            pool.release(conn)

    def execute_query(self, sql, params=()):
        """Run a SELECT with '?' placeholders and return rows as dictionaries."""
        try:
            with self.connection() as conn:
                cursor = conn.execute(sql, tuple(params))
                try:
                    return [dict(row) for row in cursor.fetchall()]
                finally:
                    cursor.close()
        except sqlite3.Error as exc:
            log_error("execute_query", f"{exc} | sql={sql}")
            raise DatabaseError("A database error occurred while reading data.") from exc

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement and return the affected row count."""
        try:
            with self.connection() as conn:
                cursor = conn.execute(sql, tuple(params))
                try:
                    return cursor.rowcount
                finally:
                    cursor.close()
        except sqlite3.IntegrityError as exc:
            log_error("execute_update", f"Integrity error: {exc}")
            raise DatabaseError("The data conflicts with existing records.") from exc
        except sqlite3.Error as exc:
            log_error("execute_update", f"{exc} | sql={sql}")
            raise DatabaseError("A database error occurred while saving data.") from exc

    @staticmethod
    def _rollback(conn):
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    @contextmanager
    def transaction(self):
        """Run a block inside BEGIN IMMEDIATE ... COMMIT, rolling back on any failure.

        The yielded object is a sqlite3 connection; use conn.execute(...) inside the block.
        """
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
                conn.execute("COMMIT")
            except sqlite3.Error as exc:
                self._rollback(conn)
                log_error("transaction", str(exc))
                raise DatabaseError("The operation failed and was rolled back.") from exc
            except BaseException:
                self._rollback(conn)
                raise

    def test_connection(self):
        """Open a new connection to the current database file and run a trivial query."""
        try:
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except sqlite3.Error as exc:
            log_error("test_connection", str(exc))
            return False

    def get_table_structure(self, table_name):
        """Return the column definitions of one of the PRD tables."""
        if table_name not in TABLE_SCHEMAS:
            raise DatabaseError("Unknown table requested.")
        return self.execute_query(f"PRAGMA table_info({table_name})")

    def backup_to_file(self, target_path):
        """Copy the live database into target_path using the SQLite backup API."""
        try:
            with self.connection() as conn:
                destination = sqlite3.connect(target_path)
                try:
                    conn.backup(destination)
                finally:
                    destination.close()
            return True
        except (sqlite3.Error, OSError, DatabaseError) as exc:
            log_error("backup_to_file", str(exc))
            return False

    def restore_from_file(self, source_path):
        """Overwrite the live database with the contents of a backup file."""
        try:
            source = sqlite3.connect(source_path)
            try:
                with self.connection() as conn:
                    source.backup(conn)
            finally:
                source.close()
            return True
        except (sqlite3.Error, OSError, DatabaseError) as exc:
            log_error("restore_from_file", str(exc))
            return False


db_manager = DatabaseManager()


def init_database():
    """Create the user, book and user_book tables (and indexes) when they are missing."""
    ensure_directories()
    try:
        conn = sqlite3.connect(db_manager.db_path, timeout=DB_TIMEOUT_SECONDS, isolation_level=None)
        try:
            conn.execute("PRAGMA foreign_keys = ON")
            for ddl in TABLE_SCHEMAS.values():
                conn.execute(ddl)
            for ddl in INDEX_STATEMENTS:
                conn.execute(ddl)
        finally:
            conn.close()
        log_system_event("DB_INIT", f"Schema verified at {db_manager.db_path}")
        return True
    except sqlite3.Error as exc:
        log_error("init_database", str(exc))
        return False


init_database()
