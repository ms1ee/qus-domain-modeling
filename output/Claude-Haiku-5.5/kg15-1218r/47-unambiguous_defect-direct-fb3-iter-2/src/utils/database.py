"""SQLite database access: connection pool, query helpers, transactions and schema setup."""
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config import settings
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Raised when a database operation cannot be completed."""


PRD_TABLES = ("user", "book", "user_book", "circulation_history")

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
        NumStorage INTEGER DEFAULT 0,
        NumCanBorrow INTEGER DEFAULT 0,
        NumBookinged INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        StudentId TEXT NOT NULL,
        BookId TEXT NOT NULL,
        BorrowTime TEXT NOT NULL,
        ReturnTime TEXT,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId),
        FOREIGN KEY (StudentId) REFERENCES user (StudentId) ON DELETE CASCADE,
        FOREIGN KEY (BookId) REFERENCES book (BookId) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS circulation_history (
        HistoryId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId TEXT NOT NULL,
        BookId TEXT NOT NULL,
        BorrowTime TEXT NOT NULL,
        ReturnTime TEXT,
        FOREIGN KEY (StudentId) REFERENCES user (StudentId) ON DELETE CASCADE,
        FOREIGN KEY (BookId) REFERENCES book (BookId) ON DELETE CASCADE
    )
    """,
)


class DatabaseManager:
    """Thread-safe SQLite access with a small connection pool and transactions."""

    def __init__(self, db_path, pool_size=settings.DB_POOL_SIZE):
        self._db_path = db_path
        self._pool = queue.Queue(maxsize=max(1, pool_size))
        self._write_lock = threading.RLock()

    @property
    def db_path(self):
        return self._db_path

    @db_path.setter
    def db_path(self, value):
        self.reset_pool()
        self._db_path = value

    def _new_connection(self):
        directory = os.path.dirname(os.path.abspath(self._db_path))
        os.makedirs(directory, exist_ok=True)
        conn = sqlite3.connect(self._db_path, timeout=10, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            return self._new_connection()

    def _release(self, conn):
        if conn is None:
            return
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            conn.close()

    @staticmethod
    def _rollback(conn):
        if conn is None:
            return
        try:
            conn.rollback()
        except sqlite3.Error:
            pass

    def reset_pool(self):
        """Close all pooled connections (used when the database file changes)."""
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass

    def close_all(self):
        self.reset_pool()

    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return rows as a list of dictionaries."""
        conn = None
        try:
            conn = self._acquire()
            cursor = conn.execute(sql, tuple(params))
            rows = [dict(row) for row in cursor.fetchall()]
            conn.commit()
            return rows
        except (sqlite3.Error, OSError) as exc:
            self._rollback(conn)
            log_error("execute_query", f"{exc} | SQL: {sql}")
            raise DatabaseError(str(exc)) from exc
        finally:
            self._release(conn)

    def execute_update(self, sql, params=()):
        """Run a write statement inside its own transaction and return the affected row count."""
        with self._write_lock:
            conn = None
            try:
                conn = self._acquire()
                cursor = conn.execute(sql, tuple(params))
                conn.commit()
                return cursor.rowcount
            except (sqlite3.Error, OSError) as exc:
                self._rollback(conn)
                log_error("execute_update", f"{exc} | SQL: {sql}")
                raise DatabaseError(str(exc)) from exc
            finally:
                self._release(conn)

    @contextmanager
    def transaction(self):
        """Yield a connection inside a transaction; commit on success, roll back on error."""
        with self._write_lock:
            conn = None
            try:
                conn = self._acquire()
                yield conn
                conn.commit()
            except (sqlite3.Error, OSError) as exc:
                self._rollback(conn)
                log_error("transaction", str(exc))
                raise DatabaseError(str(exc)) from exc
            except BaseException:
                self._rollback(conn)
                raise
            finally:
                self._release(conn)

    def test_connection(self):
        """Open a brand-new connection to the database file and run a trivial query."""
        conn = None
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self._db_path)), exist_ok=True)
            conn = sqlite3.connect(self._db_path, timeout=5)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()


db_manager = DatabaseManager(settings.SQLITE_DB_PATH)


def init_database(verbose=True):
    """Create the PRD tables if they are missing and report the connection status."""
    if not db_manager.test_connection():
        if verbose:
            print(f"[ERROR] Cannot connect to the SQLite database at {db_manager.db_path}.")
        return False
    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
        for table in PRD_TABLES:
            db_manager.execute_query(f"SELECT COUNT(*) AS cnt FROM {table}")
        if verbose:
            print(f"[OK] Connected to SQLite database: {db_manager.db_path}")
            for table in PRD_TABLES:
                print(f"\nTable: {table}")
                for column in db_manager.execute_query(f"PRAGMA table_info({table})"):
                    pk_flag = " PRIMARY KEY" if column["pk"] else ""
                    print(f"  - {column['name']} ({column['type']}){pk_flag}")
        log_system_event("database_initialised", db_manager.db_path)
        return True
    except (DatabaseError, OSError) as exc:
        log_error("init_database", str(exc))
        if verbose:
            print("[ERROR] Database initialisation failed. Check logs/system.log for details.")
        return False


init_database(verbose=False)
