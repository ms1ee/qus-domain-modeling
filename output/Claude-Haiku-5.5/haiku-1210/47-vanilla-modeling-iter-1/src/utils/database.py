"""SQLite database access with a connection pool, parameterized queries and transactions."""
import contextlib
import queue
import sqlite3
import threading

from config.settings import POOL_SIZE, SQLITE_DB_PATH, ensure_directories
from utils.logger import log_error, log_system_event

USER_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS user (
    StudentId VARCHAR(20) PRIMARY KEY,
    Name VARCHAR(20) NOT NULL,
    Password VARCHAR(32) NOT NULL,
    IsAdmin INTEGER DEFAULT 0,
    tel VARCHAR(30),
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
"""

BOOK_TABLE_SQL = """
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
)
"""

USER_BOOK_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS user_book (
    StudentId CHAR(20) NOT NULL REFERENCES user (StudentId),
    BookId CHAR(30) NOT NULL REFERENCES book (BookId),
    BorrowTime DATE NOT NULL,
    ReturnTime DATE,
    BorrowState INTEGER DEFAULT 0,
    BookingState INTEGER DEFAULT 0,
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (StudentId, BookId)
)
"""

TABLE_SCHEMAS = (
    ("user", USER_TABLE_SQL),
    ("book", BOOK_TABLE_SQL),
    ("user_book", USER_BOOK_TABLE_SQL),
)


class _ConnectionPool:
    """A simple thread-safe pool of idle SQLite connections."""

    def __init__(self, db_path, size):
        self.db_path = db_path
        self._idle = queue.Queue(maxsize=size)

    def _create(self):
        conn = sqlite3.connect(
            self.db_path,
            timeout=10,
            check_same_thread=False,
            isolation_level=None,  # autocommit; transactions are managed explicitly
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def acquire(self):
        try:
            return self._idle.get_nowait()
        except queue.Empty:
            return self._create()

    def release(self, conn):
        try:
            self._idle.put_nowait(conn)
        except queue.Full:
            try:
                conn.close()
            except sqlite3.Error:
                pass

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


class DatabaseManager:
    def __init__(self, db_path):
        self._db_path = db_path
        self._pool = None
        self._lock = threading.Lock()

    @property
    def db_path(self):
        return self._db_path

    @db_path.setter
    def db_path(self, value):
        with self._lock:
            old_pool = self._pool
            self._pool = None
            self._db_path = value
        if old_pool is not None:
            old_pool.close_all()

    def _get_pool(self):
        with self._lock:
            if self._pool is None:
                self._pool = _ConnectionPool(self._db_path, POOL_SIZE)
            return self._pool

    def _acquire(self):
        pool = self._get_pool()
        return pool, pool.acquire()

    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return a list of dicts keyed by column name."""
        pool, conn = self._acquire()
        try:
            cursor = conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as exc:
            log_error("execute_query", f"{exc} | sql={sql}")
            raise
        finally:
            pool.release(conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement (auto-committed). Returns the affected row count."""
        pool, conn = self._acquire()
        try:
            cursor = conn.execute(sql, tuple(params))
            return cursor.rowcount
        except sqlite3.Error as exc:
            log_error("execute_update", f"{exc} | sql={sql}")
            raise
        finally:
            pool.release(conn)

    @contextlib.contextmanager
    def transaction(self):
        """Yield a connection inside an IMMEDIATE transaction (commit on success, rollback on error)."""
        pool, conn = self._acquire()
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
        finally:
            pool.release(conn)

    def test_connection(self):
        """Open a new connection to the current database file and run a trivial query."""
        try:
            conn = sqlite3.connect(self._db_path, timeout=5)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", str(exc))
            return False

    def close_all(self):
        with self._lock:
            pool = self._pool
        if pool is not None:
            pool.close_all()


db_manager = DatabaseManager(SQLITE_DB_PATH)


def fetch_all(conn, sql, params=()):
    """Run a SELECT on an existing connection (e.g. inside a transaction) and return dicts."""
    return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]


def init_database():
    """Create the user, book and user_book tables if they are missing. Returns True on success."""
    ensure_directories()
    try:
        with db_manager.transaction() as conn:
            for _, sql in TABLE_SCHEMAS:
                conn.execute(sql)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId)")
        log_system_event("init_database", f"tables ready at {db_manager.db_path}")
        return True
    except (sqlite3.Error, OSError) as exc:
        log_error("init_database", str(exc))
        return False


def describe_tables():
    """Return {table_name: [(column, type, is_primary_key), ...] or None on error}."""
    info = {}
    for name, _ in TABLE_SCHEMAS:
        try:
            rows = db_manager.execute_query(f"PRAGMA table_info({name})")
            info[name] = [(row["name"], row["type"], bool(row["pk"])) for row in rows]
        except sqlite3.Error:
            info[name] = None
    return info


init_database()
