"""SQLite access layer: connection pool, parameterized queries, transactions and schema."""

import contextlib
import os
import queue
import sqlite3
import threading

from config.settings import DB_PATH, DB_POOL_SIZE, DB_TIMEOUT_SECONDS
from utils.logger import log_error


class DatabaseError(Exception):
    """Database failure carrying a message that is safe to show to users."""


SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS user (
        StudentId TEXT PRIMARY KEY,
        Name TEXT NOT NULL,
        Password TEXT NOT NULL,
        IsAdmin INTEGER DEFAULT 0,
        tel TEXT,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS book (
        BookName TEXT NOT NULL,
        BookId TEXT PRIMARY KEY,
        Auth TEXT NOT NULL,
        Category TEXT,
        Publisher TEXT,
        PublishTime TEXT,
        NumStorage INTEGER DEFAULT 0 CHECK (NumStorage >= 0),
        NumCanBorrow INTEGER DEFAULT 0 CHECK (NumCanBorrow >= 0 AND NumCanBorrow <= NumStorage),
        NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId TEXT NOT NULL REFERENCES user (StudentId),
        BookId TEXT NOT NULL REFERENCES book (BookId),
        BorrowTime TEXT NOT NULL,
        ReturnTime TEXT,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId)",
)

TABLE_NAMES = ("user", "book", "user_book")


class Transaction:
    """Wraps one connection that is inside a BEGIN IMMEDIATE ... COMMIT block."""

    def __init__(self, connection):
        self._connection = connection

    def query(self, sql, params=()):
        rows = self._connection.execute(sql, tuple(params)).fetchall()
        return [dict(row) for row in rows]

    def one(self, sql, params=()):
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def update(self, sql, params=()):
        return self._connection.execute(sql, tuple(params)).rowcount


class DatabaseManager:
    """Connection pool and transaction handler for the SQLite database."""

    def __init__(self, db_path=DB_PATH, pool_size=DB_POOL_SIZE):
        self.db_path = db_path
        self.pool_size = pool_size
        self._idle = queue.Queue()
        self._pool_lock = threading.Lock()
        self._write_lock = threading.Lock()
        self._open_connections = 0

    # ----- connection management -------------------------------------------------
    def _new_connection(self):
        directory = os.path.dirname(os.path.abspath(self.db_path))
        os.makedirs(directory, exist_ok=True)
        connection = sqlite3.connect(
            self.db_path,
            timeout=DB_TIMEOUT_SECONDS,
            check_same_thread=False,
            isolation_level=None,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def _acquire(self):
        try:
            with self._pool_lock:
                try:
                    return self._idle.get_nowait()
                except queue.Empty:
                    pass
                if self._open_connections < self.pool_size:
                    connection = self._new_connection()
                    self._open_connections += 1
                    return connection
            return self._idle.get(timeout=DB_TIMEOUT_SECONDS)
        except queue.Empty:
            raise DatabaseError("All database connections are busy. Please try again.")
        except (sqlite3.Error, OSError) as exc:
            self._fail("connect", exc)

    def _release(self, connection):
        self._idle.put(connection)

    def _rollback(self, connection):
        try:
            connection.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    def _fail(self, operation, exc):
        log_error(operation, f"{type(exc).__name__}: {exc}")
        text = str(exc).lower()
        if isinstance(exc, sqlite3.IntegrityError):
            message = "The data violates a database constraint (for example, a duplicate record)."
        elif "locked" in text or "busy" in text:
            message = "The database is busy. Please try again."
        elif isinstance(exc, OSError):
            message = "The database file could not be accessed. Check the path and permissions."
        else:
            message = "A database error occurred. Please try again."
        raise DatabaseError(message) from exc

    def reset_pool(self):
        """Close idle connections; the next operation opens fresh ones for db_path."""
        with self._pool_lock:
            while True:
                try:
                    connection = self._idle.get_nowait()
                except queue.Empty:
                    break
                try:
                    connection.close()
                except sqlite3.Error:
                    pass
            self._open_connections = 0

    def close_all(self):
        self.reset_pool()

    # ----- public API -------------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT with '?' placeholders and return a list of dict rows."""
        connection = self._acquire()
        try:
            rows = connection.execute(sql, tuple(params)).fetchall()
            return [dict(row) for row in rows]
        except (sqlite3.Error, OSError) as exc:
            self._fail("query", exc)
        finally:
            self._release(connection)

    def execute_update(self, sql, params=()):
        """Run a single INSERT/UPDATE/DELETE statement; returns the affected row count."""
        connection = self._acquire()
        try:
            with self._write_lock:
                return connection.execute(sql, tuple(params)).rowcount
        except (sqlite3.Error, OSError) as exc:
            self._fail("update", exc)
        finally:
            self._release(connection)

    @contextlib.contextmanager
    def transaction(self):
        """Atomic block: commits on success, rolls back on any exception."""
        connection = self._acquire()
        try:
            with self._write_lock:
                try:
                    connection.execute("BEGIN IMMEDIATE")
                    yield Transaction(connection)
                    connection.execute("COMMIT")
                except BaseException as exc:
                    self._rollback(connection)
                    if isinstance(exc, (sqlite3.Error, OSError)):
                        self._fail("transaction", exc)
                    raise
        finally:
            self._release(connection)

    def test_connection(self):
        """Open a brand-new connection to db_path and run a trivial query."""
        connection = None
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            connection = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            connection.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("connection_test", str(exc))
            return False
        finally:
            if connection is not None:
                connection.close()

    def describe_tables(self):
        """Return {table_name: [column info dicts]} for the PRD tables."""
        structure = {}
        for table in TABLE_NAMES:
            structure[table] = self.execute_query(f"PRAGMA table_info({table})")
        return structure

    def backup_to(self, target_path):
        """Copy the live database into target_path using the SQLite backup API."""
        with self._write_lock:
            source = None
            target = None
            try:
                source = self._new_connection()
                target = sqlite3.connect(target_path)
                source.backup(target)
            except (sqlite3.Error, OSError) as exc:
                self._fail("backup", exc)
            finally:
                for handle in (target, source):
                    if handle is not None:
                        handle.close()

    def restore_from(self, source_path):
        """Overwrite the live database with the contents of a backup file."""
        if not os.path.isfile(source_path):
            raise DatabaseError("The backup file was not found.")
        with self._write_lock:
            source = None
            target = None
            try:
                source = sqlite3.connect(source_path)
                target = self._new_connection()
                source.backup(target)
            except (sqlite3.Error, OSError) as exc:
                self._fail("restore", exc)
            finally:
                for handle in (source, target):
                    if handle is not None:
                        handle.close()


db_manager = DatabaseManager()


def ensure_schema():
    """Create the PRD tables if they are missing."""
    with db_manager.transaction() as tx:
        for statement in SCHEMA_STATEMENTS:
            tx.update(statement)


def init_database():
    """Report connection status, ensure tables exist and print table structures."""
    print("Checking database connection...")
    if not db_manager.test_connection():
        print(f"  [ERROR] Cannot connect to database: {db_manager.db_path}")
        return False
    print(f"  [OK] Connected to SQLite database: {db_manager.db_path}")
    try:
        ensure_schema()
        structure = db_manager.describe_tables()
    except DatabaseError as exc:
        print(f"  [ERROR] {exc}")
        return False
    print("Table status:")
    for table, columns in structure.items():
        print(f"  Table '{table}' ({len(columns)} columns):")
        for column in columns:
            key_text = "PRIMARY KEY" if column["pk"] else ""
            print(f"      - {column['name']:<14} {(column['type'] or 'TEXT'):<12} {key_text}")
    return True


try:
    ensure_schema()
except Exception as exc:  # keep the program alive even if the database is unavailable
    log_error("schema_bootstrap", str(exc))
