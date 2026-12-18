"""SQLite database access: connection pool, transactions and schema management."""

import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import DB_POOL_SIZE, FILE_PATHS
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Raised when a database operation cannot be completed."""


SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS user (
        StudentId TEXT PRIMARY KEY,
        Name TEXT NOT NULL,
        Password TEXT NOT NULL,
        IsAdmin INTEGER NOT NULL DEFAULT 0,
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
        PublishTime DATE,
        NumStorage INTEGER NOT NULL DEFAULT 0,
        NumCanBorrow INTEGER NOT NULL DEFAULT 0,
        NumBookinged INTEGER NOT NULL DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId TEXT NOT NULL REFERENCES user(StudentId),
        BookId TEXT NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER NOT NULL DEFAULT 0,
        BookingState INTEGER NOT NULL DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
)

TABLE_NAMES = ("user", "book", "user_book")


class DatabaseManager:
    def __init__(self, db_path=None, pool_size=DB_POOL_SIZE):
        self.db_path = db_path or FILE_PATHS["db_file"]
        self.pool_size = max(1, int(pool_size))
        self._pool = queue.Queue(maxsize=self.pool_size)
        self._created = 0
        self._lock = threading.Lock()

    # ----- connection pool -------------------------------------------------
    def _ensure_directory(self):
        directory = os.path.dirname(os.path.abspath(self.db_path))
        os.makedirs(directory, exist_ok=True)

    def _new_connection(self):
        self._ensure_directory()
        conn = sqlite3.connect(
            self.db_path, timeout=10, check_same_thread=False, isolation_level=None
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            pass
        with self._lock:
            if self._created < self.pool_size:
                try:
                    conn = self._new_connection()
                except (sqlite3.Error, OSError) as exc:
                    log_error("connection", str(exc))
                    raise DatabaseError(f"Cannot open the database: {exc}") from exc
                self._created += 1
                return conn
        try:
            return self._pool.get(timeout=10)
        except queue.Empty as exc:
            raise DatabaseError("The database is busy. Please try again.") from exc

    def _release(self, conn):
        if conn is None:
            return
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            conn.close()
            with self._lock:
                self._created -= 1

    def close_all(self):
        """Close all pooled connections (called at shutdown)."""
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass
        with self._lock:
            self._created = 0

    # ----- public API ------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dicts keyed by column name."""
        conn = self._acquire()
        try:
            cursor = conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as exc:
            log_error("query", f"{exc} | sql={sql.strip()[:120]}")
            raise DatabaseError(f"Database query failed: {exc}") from exc
        finally:
            self._release(conn)

    def execute_update(self, sql, params=()):
        """Run a data-changing statement (auto-committed) and return the row count."""
        conn = self._acquire()
        try:
            return conn.execute(sql, tuple(params)).rowcount
        except sqlite3.Error as exc:
            log_error("update", f"{exc} | sql={sql.strip()[:120]}")
            raise DatabaseError(f"Database update failed: {exc}") from exc
        finally:
            self._release(conn)

    @contextmanager
    def transaction(self):
        """Run a block inside an exclusive transaction (BEGIN IMMEDIATE).

        The yielded connection must be used with ``fetch`` and ``run``.
        Any exception rolls back the transaction and is re-raised.
        """
        conn = self._acquire()
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
                conn.execute("COMMIT")
            except BaseException:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
        except sqlite3.Error as exc:
            log_error("transaction", str(exc))
            raise DatabaseError(f"Database transaction failed: {exc}") from exc
        finally:
            self._release(conn)

    @staticmethod
    def fetch(conn, sql, params=()):
        """Run a SELECT on a transaction connection and return list of dicts."""
        return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]

    @staticmethod
    def run(conn, sql, params=()):
        """Run a data-changing statement on a transaction connection."""
        return conn.execute(sql, tuple(params)).rowcount

    def test_connection(self):
        """Open a new connection to the current database file and check it works."""
        conn = None
        try:
            self._ensure_directory()
            conn = sqlite3.connect(self.db_path, timeout=5)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("connection", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def create_tables(self):
        """Create the user, book and user_book tables if they are missing."""
        conn = self._acquire()
        try:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
        except sqlite3.Error as exc:
            log_error("schema", str(exc))
            raise DatabaseError(f"Could not create tables: {exc}") from exc
        finally:
            self._release(conn)

    def describe_table(self, table):
        """Return the column description rows of a table (empty if missing)."""
        if table not in TABLE_NAMES:
            raise ValueError(f"Unknown table: {table}")
        return self.execute_query(f"PRAGMA table_info({table})")


db_manager = DatabaseManager()


def init_database(verbose=True):
    """Check the connection, create the PRD tables and optionally print their structure."""
    if verbose:
        print(f"Database engine : SQLite")
        print(f"Database file   : {db_manager.db_path}")
    if not db_manager.test_connection():
        if verbose:
            print("[X] Database connection FAILED. Check the file path and permissions.")
        return False
    try:
        db_manager.create_tables()
    except DatabaseError as exc:
        if verbose:
            print(f"[X] {exc}")
        return False

    all_ok = True
    for table in TABLE_NAMES:
        try:
            columns = db_manager.describe_table(table)
        except DatabaseError:
            columns = []
        if not columns:
            all_ok = False
            if verbose:
                print(f"[X] Table '{table}' is missing or unreadable.")
            continue
        if verbose:
            print(f"[OK] Table '{table}' is accessible. Structure:")
            for column in columns:
                print(
                    f"      - {column['name']:<14} {column['type'] or '':<10} "
                    f"NOT NULL={column['notnull']} PRIMARY KEY={column['pk']}"
                )
    if verbose and all_ok:
        print("[OK] Database initialised successfully.")
    log_system_event("database_init", f"path={db_manager.db_path} ok={all_ok}")
    return all_ok


try:
    init_database(verbose=False)
except Exception as _exc:  # importing must never crash the program
    log_error("database_init", str(_exc))
