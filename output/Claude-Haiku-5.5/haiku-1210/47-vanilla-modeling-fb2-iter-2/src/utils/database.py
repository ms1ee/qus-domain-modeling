"""SQLite connection pool, query helpers and schema initialisation."""
import contextlib
import queue
import sqlite3
import threading

from config import settings
from utils.logger import log_error


class DatabaseError(Exception):
    """Raised when a database operation fails. The message is safe to show users."""


TABLE_NAMES = ("user", "book", "user_book")

SCHEMA_STATEMENTS = [
    """CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,
        Name VARCHAR(20) NOT NULL,
        Password VARCHAR(32) NOT NULL,
        IsAdmin INTEGER DEFAULT 0 CHECK (IsAdmin IN (0, 1)),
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
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        CHECK (NumStorage >= 0 AND NumCanBorrow >= 0 AND NumBookinged >= 0),
        CHECK (NumCanBorrow <= NumStorage AND NumBookinged <= NumStorage)
    )""",
    """CREATE TABLE IF NOT EXISTS user_book (
        StudentId VARCHAR(20) NOT NULL,
        BookId CHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId),
        FOREIGN KEY (StudentId) REFERENCES user(StudentId),
        FOREIGN KEY (BookId) REFERENCES book(BookId)
    )""",
    """CREATE TRIGGER IF NOT EXISTS trg_user_updtime AFTER UPDATE ON user
        WHEN NEW.UpdateTime IS OLD.UpdateTime
        BEGIN
            UPDATE user SET UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = NEW.StudentId;
        END""",
    """CREATE TRIGGER IF NOT EXISTS trg_book_updtime AFTER UPDATE ON book
        WHEN NEW.UpdateTime IS OLD.UpdateTime
        BEGIN
            UPDATE book SET UpdateTime = CURRENT_TIMESTAMP WHERE BookId = NEW.BookId;
        END""",
    """CREATE TRIGGER IF NOT EXISTS trg_user_book_updtime AFTER UPDATE ON user_book
        WHEN NEW.UpdateTime IS OLD.UpdateTime
        BEGIN
            UPDATE user_book SET UpdateTime = CURRENT_TIMESTAMP
            WHERE StudentId = NEW.StudentId AND BookId = NEW.BookId;
        END""",
]


class DatabaseManager:
    """Thread-safe SQLite connection pool with transaction support."""

    def __init__(self, db_path=None, pool_size=None):
        self.db_path = db_path or settings.DB_FILE
        self.pool_size = pool_size or settings.DB_POOL_SIZE
        self._pool = None
        self._pool_path = None
        self._lock = threading.RLock()

    # ----- pool management -------------------------------------------------
    def use_sqlite(self, path):
        with self._lock:
            self.db_path = path
            self._drain_pool()

    def close_all(self):
        with self._lock:
            self._drain_pool()

    def _drain_pool(self):
        if self._pool is not None:
            while True:
                try:
                    conn = self._pool.get_nowait()
                except queue.Empty:
                    break
                self._safe_close(conn)
        self._pool = None
        self._pool_path = None

    @staticmethod
    def _safe_close(conn):
        try:
            conn.close()
        except sqlite3.Error:
            pass

    def _open_connection(self, path=None):
        conn = sqlite3.connect(path or self.db_path, timeout=10, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        with self._lock:
            if self._pool is None or self._pool_path != self.db_path:
                self._drain_pool()
                self._pool = queue.Queue(maxsize=self.pool_size)
                self._pool_path = self.db_path
            pool, path = self._pool, self._pool_path
        try:
            conn = pool.get_nowait()
        except queue.Empty:
            conn = self._open_connection(path)
        return path, conn

    def _release(self, path, conn):
        try:
            if conn.in_transaction:
                conn.rollback()
        except sqlite3.Error:
            self._safe_close(conn)
            return
        with self._lock:
            if self._pool is not None and path == self._pool_path:
                try:
                    self._pool.put_nowait(conn)
                    return
                except queue.Full:
                    pass
        self._safe_close(conn)

    def _fail(self, operation, exc):
        log_error(operation, str(exc))
        raise DatabaseError(f"Database error during {operation}.") from exc

    # ----- public API -------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT (or PRAGMA) and return rows as a list of dicts."""
        path = conn = None
        try:
            path, conn = self._acquire()
            cur = conn.execute(sql, tuple(params))
            return [dict(row) for row in cur.fetchall()]
        except sqlite3.Error as exc:
            self._fail("execute_query", exc)
        finally:
            if conn is not None:
                self._release(path, conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE, commit it and return the affected row count."""
        path = conn = None
        try:
            path, conn = self._acquire()
            cur = conn.execute(sql, tuple(params))
            conn.commit()
            return cur.rowcount
        except sqlite3.Error as exc:
            self._fail("execute_update", exc)
        finally:
            if conn is not None:
                self._release(path, conn)

    @contextlib.contextmanager
    def transaction(self):
        """Yield a connection inside an IMMEDIATE transaction (commit on success)."""
        path = conn = None
        try:
            path, conn = self._acquire()
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.commit()
        except sqlite3.Error as exc:
            _rollback_quietly(conn)
            self._fail("transaction", exc)
        except BaseException:
            _rollback_quietly(conn)
            raise
        finally:
            if conn is not None:
                self._release(path, conn)

    def initialize_schema(self):
        path = conn = None
        try:
            path, conn = self._acquire()
            for stmt in SCHEMA_STATEMENTS:
                conn.execute(stmt)
            conn.commit()
        except sqlite3.Error as exc:
            self._fail("initialize_schema", exc)
        finally:
            if conn is not None:
                self._release(path, conn)

    def get_table_structure(self, table):
        if table not in TABLE_NAMES:
            raise ValueError("Unknown table")
        return self.execute_query(f"PRAGMA table_info({table})")

    def test_connection(self):
        """Open a new connection to the current database file and run a trivial query."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path, timeout=5)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", str(exc))
            return False
        finally:
            if conn is not None:
                self._safe_close(conn)


def _rollback_quietly(conn):
    if conn is None:
        return
    try:
        conn.rollback()
    except sqlite3.Error:
        pass


def fetch_one(conn, sql, params=()):
    """Fetch one row from an open transaction connection as a dict (or None)."""
    row = conn.execute(sql, tuple(params)).fetchone()
    return dict(row) if row is not None else None


db_manager = DatabaseManager()


def init_database(verbose=True):
    """Create the PRD tables if missing and report connection status and structure."""
    if verbose:
        print(f"Connecting to database: {db_manager.db_path}")
    if not db_manager.test_connection():
        if verbose:
            print("Database connection FAILED. Check the path and permissions in config/settings.py.")
        return False
    try:
        db_manager.initialize_schema()
        structure = {t: db_manager.get_table_structure(t) for t in TABLE_NAMES}
    except DatabaseError as exc:
        if verbose:
            print(f"Database initialization failed: {exc}")
        return False
    if verbose:
        print("Database connection OK. Tables ready:")
        for table, columns in structure.items():
            print(f"  Table '{table}':")
            for col in columns:
                flags = []
                if col["pk"]:
                    flags.append("PRIMARY KEY")
                if col["notnull"]:
                    flags.append("NOT NULL")
                print(f"    - {col['name']} {col['type']} {' '.join(flags)}".rstrip())
    return True


try:
    init_database(verbose=False)
except Exception as exc:  # importing must never crash the program
    log_error("init_database", repr(exc))
