"""SQLite access layer: connection pool, transactions, schema creation and diagnostics."""
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import DATABASE_PATH, DB_POOL_SIZE, DB_TIMEOUT_SECONDS, ensure_directories
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """A database operation failed; the message is safe to show to users."""


# user_book uses a surrogate RecordId instead of a composite primary key so that
# a user can hold up to two loan records of the same book and reservation rows
# can coexist with returned-loan history.
SCHEMA_STATEMENTS = [
    """CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,
        Name VARCHAR(20) NOT NULL,
        Password VARCHAR(32) NOT NULL,
        IsAdmin INTEGER DEFAULT 0,
        tel VARCHAR(30),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""",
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
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""",
    """CREATE TABLE IF NOT EXISTS user_book (
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId VARCHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""",
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
]

TABLE_NAMES = ("user", "book", "user_book")


class Transaction:
    """Wraps a connection that runs inside an explicit BEGIN/COMMIT block."""

    def __init__(self, conn):
        self._conn = conn

    def query(self, sql, params=()):
        cursor = self._conn.execute(sql, tuple(params))
        return [dict(row) for row in cursor.fetchall()]

    def update(self, sql, params=()):
        cursor = self._conn.execute(sql, tuple(params))
        return cursor.rowcount


class DatabaseManager:
    """Thread-safe SQLite manager with a small connection pool."""

    def __init__(self, db_path=DATABASE_PATH, pool_size=DB_POOL_SIZE):
        self.db_path = db_path
        self.pool_size = pool_size
        self._state_lock = threading.RLock()
        self._write_lock = threading.RLock()
        self._pool = queue.Queue(maxsize=pool_size)
        self._pool_path = None
        self._created = 0

    # ----- connection pool -------------------------------------------------
    def _connect(self):
        directory = os.path.dirname(os.path.abspath(self.db_path))
        os.makedirs(directory, exist_ok=True)
        conn = sqlite3.connect(
            self.db_path,
            timeout=DB_TIMEOUT_SECONDS,
            check_same_thread=False,
            isolation_level=None,  # autocommit; explicit BEGIN used for transactions
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _close_pool(self):
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass

    def _reset_pool_if_needed(self):
        with self._state_lock:
            if self._pool_path == self.db_path:
                return
            self._close_pool()
            self._pool = queue.Queue(maxsize=self.pool_size)
            self._pool_path = self.db_path
            self._created = 0

    def _acquire(self):
        self._reset_pool_if_needed()
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            pass
        with self._state_lock:
            if self._created < self.pool_size:
                try:
                    conn = self._connect()
                except (sqlite3.Error, OSError) as exc:
                    log_error("database connection", str(exc))
                    raise DatabaseError(
                        "Could not connect to the database. Check the configuration and file permissions."
                    ) from exc
                self._created += 1
                return conn
        try:
            return self._pool.get(timeout=DB_TIMEOUT_SECONDS)
        except queue.Empty as exc:
            raise DatabaseError("The database is busy. Please try again.") from exc

    def _discard(self, conn):
        try:
            conn.close()
        except sqlite3.Error:
            pass
        with self._state_lock:
            self._created = max(0, self._created - 1)

    def _release(self, conn):
        if conn is None:
            return
        try:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
        except sqlite3.Error:
            self._discard(conn)
            return
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            self._discard(conn)

    # ----- public API ------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dicts keyed by column name."""
        conn = self._acquire()
        try:
            cursor = conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as exc:
            log_error("database query", str(exc))
            raise DatabaseError("Database query failed.") from exc
        finally:
            self._release(conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement and return the affected row count."""
        conn = self._acquire()
        try:
            with self._write_lock:
                cursor = conn.execute(sql, tuple(params))
                return cursor.rowcount
        except sqlite3.Error as exc:
            log_error("database update", str(exc))
            raise DatabaseError("Database update failed.") from exc
        finally:
            self._release(conn)

    @contextmanager
    def transaction(self):
        """Run a block atomically. Any exception rolls back and is re-raised."""
        conn = self._acquire()
        try:
            with self._write_lock:
                conn.execute("BEGIN IMMEDIATE")
                try:
                    yield Transaction(conn)
                    conn.execute("COMMIT")
                except BaseException:
                    if conn.in_transaction:
                        conn.execute("ROLLBACK")
                    raise
        except sqlite3.Error as exc:
            log_error("transaction", str(exc))
            raise DatabaseError("The operation could not be completed. No data was changed.") from exc
        finally:
            self._release(conn)

    def create_schema(self):
        """Create the user, book and user_book tables and indexes if missing."""
        with self.transaction() as tx:
            for statement in SCHEMA_STATEMENTS:
                tx.update(statement)

    def get_table_structure(self):
        """Return {table_name: [column info dicts]}."""
        structure = {}
        for table in TABLE_NAMES:
            rows = self.execute_query(f"PRAGMA table_info({table})")
            structure[table] = [
                {"name": r["name"], "type": r["type"], "notnull": r["notnull"], "pk": r["pk"]}
                for r in rows
            ]
        return structure

    def test_connection(self):
        """Open a fresh connection to db_path and run a trivial query."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("connection test", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()


db_manager = DatabaseManager()


def init_database(verbose=True):
    """Create the schema, verify table access and optionally print a status report."""
    ensure_directories()
    if not db_manager.test_connection():
        if verbose:
            print(f"[DB] Connection FAILED for {db_manager.db_path}. Check the path and permissions.")
        return False
    try:
        db_manager.create_schema()
        structure = db_manager.get_table_structure()
    except DatabaseError as exc:
        if verbose:
            print(f"[DB] Schema setup failed: {exc}")
        return False

    if verbose:
        print(f"[DB] Connected to SQLite database: {db_manager.db_path}")
        for table, columns in structure.items():
            try:
                count = db_manager.execute_query(f"SELECT COUNT(*) AS c FROM {table}")[0]["c"]
                print(f"[DB] Table '{table}' is accessible ({count} row(s)). Structure:")
            except DatabaseError:
                print(f"[DB] Table '{table}' could NOT be accessed.")
                continue
            for col in columns:
                flags = []
                if col["notnull"]:
                    flags.append("NOT NULL")
                if col["pk"]:
                    flags.append("PRIMARY KEY")
                suffix = (" " + " ".join(flags)) if flags else ""
                print(f"       - {col['name']} {col['type'] or ''}{suffix}")
    log_system_event("database", f"Initialized database at {db_manager.db_path}")
    return True


def _auto_initialize():
    try:
        db_manager.create_schema()
    except Exception:  # reported later by init_database() / system information
        pass


_auto_initialize()
