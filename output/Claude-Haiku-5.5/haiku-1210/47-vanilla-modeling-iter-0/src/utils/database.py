"""SQLite access layer with connection pooling, transactions and schema creation."""
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import DATABASE
from utils.logger import log_error, log_system_event

TABLE_NAMES = ("user", "book", "user_book")

SCHEMA_STATEMENTS = [
    """CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,
        Name VARCHAR(20) NOT NULL,
        Password VARCHAR(32) NOT NULL,
        IsAdmin INTEGER DEFAULT 0,
        tel VARCHAR(30),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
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
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    """CREATE TABLE IF NOT EXISTS user_book (
        StudentId VARCHAR(20) NOT NULL,
        BookId CHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId),
        FOREIGN KEY (StudentId) REFERENCES user (StudentId),
        FOREIGN KEY (BookId) REFERENCES book (BookId)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId)",
]


class DatabaseError(Exception):
    """Raised when a transactional operation cannot be completed."""


class DatabaseManager:
    """Manages a pool of SQLite connections and transactions."""

    def __init__(self):
        self.db_path = DATABASE["sqlite_path"]
        self.pool_size = int(DATABASE.get("pool_size", 5))
        self._lock = threading.RLock()
        self._pool = queue.Queue()
        self._pool_path = None
        self._in_use = {}

    # ----- connection management -------------------------------------------------
    def _open(self, path):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        conn = sqlite3.connect(
            path,
            timeout=DATABASE.get("timeout_seconds", 10),
            check_same_thread=False,
            isolation_level=None,  # autocommit; explicit BEGIN for transactions
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _close_pool_locked(self):
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass

    def _acquire(self):
        with self._lock:
            if self._pool_path != self.db_path:
                self._close_pool_locked()
                self._pool_path = self.db_path
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                conn = self._open(self.db_path)
            self._in_use[id(conn)] = (conn, self.db_path)
            return conn

    def _release(self, conn):
        with self._lock:
            entry = self._in_use.pop(id(conn), None)
            path = entry[1] if entry else None
            if path == self.db_path and self._pool.qsize() < self.pool_size:
                self._pool.put(conn)
            else:
                try:
                    conn.close()
                except sqlite3.Error:
                    pass

    def reset_pool(self):
        """Close all pooled connections (used when switching or restoring databases)."""
        with self._lock:
            self._close_pool_locked()
            self._pool_path = None

    def close_all(self):
        """Close every pooled connection to prevent leaks at shutdown."""
        self.reset_pool()

    @staticmethod
    def _safe_rollback(conn):
        try:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    # ----- public API ------------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dicts. Returns [] on error."""
        conn = None
        try:
            conn = self._acquire()
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [dict(row) for row in rows]
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_QUERY", f"{exc} | sql={sql}")
            return []
        finally:
            if conn is not None:
                self._release(conn)

    def execute_update(self, sql, params=()):
        """Run a single write statement. Returns affected row count, or None on error."""
        conn = None
        try:
            conn = self._acquire()
            cursor = conn.execute(sql, tuple(params))
            return cursor.rowcount
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_UPDATE", f"{exc} | sql={sql}")
            return None
        finally:
            if conn is not None:
                self._release(conn)

    @contextmanager
    def transaction(self):
        """Yield a connection inside BEGIN IMMEDIATE ... COMMIT (rollback on any error)."""
        conn = None
        try:
            conn = self._acquire()
            conn.execute("BEGIN IMMEDIATE")
        except (sqlite3.Error, OSError) as exc:
            if conn is not None:
                self._release(conn)
            log_error("DB_TRANSACTION", str(exc))
            raise DatabaseError("The database is unavailable. Please try again later.") from exc
        try:
            yield conn
            conn.execute("COMMIT")
        except sqlite3.Error as exc:
            self._safe_rollback(conn)
            log_error("DB_TRANSACTION", str(exc))
            raise DatabaseError("A database error occurred; the operation was rolled back.") from exc
        except BaseException:
            self._safe_rollback(conn)
            raise
        finally:
            self._release(conn)

    def test_connection(self):
        """Open a new connection to db_path and run a trivial query."""
        conn = None
        try:
            conn = self._open(self.db_path)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_CONNECTION", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def create_tables(self):
        """Create the PRD tables if they do not exist. Returns True on success."""
        for statement in SCHEMA_STATEMENTS:
            if self.execute_update(statement) is None:
                return False
        return True


db_manager = DatabaseManager()

try:
    db_manager.create_tables()
except Exception:  # Never crash on import; init_database reports the problem.
    pass


def init_database(verbose=False):
    """Check the connection, ensure tables exist, and report status and structure."""
    print(f"Connecting to database: {db_manager.db_path}")
    if not db_manager.test_connection():
        print("[Error] Database connection failed. The program will continue with limited functionality.")
        return False
    if not db_manager.create_tables():
        print("[Error] Could not create the required tables.")
        return False
    print("[OK] Database connected. Tables 'user', 'book' and 'user_book' are accessible.")
    if verbose:
        for table in TABLE_NAMES:
            print(f"\nTable structure: {table}")
            for column in db_manager.execute_query(f"PRAGMA table_info({table})"):
                flag = "PK" if column["pk"] else ""
                print(f"  {column['name']:<14} {str(column['type']):<14} {flag}")
    log_system_event("DATABASE_INIT", f"initialised {db_manager.db_path}")
    return True
