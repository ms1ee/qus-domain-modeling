"""Database access layer: connection pool, transactions, schema creation."""
import contextlib
import queue
import sqlite3
import threading

from config.settings import DB_POOL_SIZE, SQLITE_DB_PATH, ensure_directories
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
        StudentId CHAR(10) NOT NULL,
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
]

TRIGGER_STATEMENTS = [
    """CREATE TRIGGER IF NOT EXISTS trg_user_update AFTER UPDATE ON user FOR EACH ROW
       BEGIN UPDATE user SET UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = NEW.StudentId; END""",
    """CREATE TRIGGER IF NOT EXISTS trg_book_update AFTER UPDATE ON book FOR EACH ROW
       BEGIN UPDATE book SET UpdateTime = CURRENT_TIMESTAMP WHERE BookId = NEW.BookId; END""",
    """CREATE TRIGGER IF NOT EXISTS trg_user_book_update AFTER UPDATE ON user_book FOR EACH ROW
       BEGIN UPDATE user_book SET UpdateTime = CURRENT_TIMESTAMP
       WHERE StudentId = NEW.StudentId AND BookId = NEW.BookId; END""",
]


class DatabaseManager:
    """Thread-safe SQLite access with a small connection pool."""

    def __init__(self, db_path=SQLITE_DB_PATH, pool_size=DB_POOL_SIZE):
        self.db_path = db_path
        self._pool_size = max(1, int(pool_size))
        self._lock = threading.RLock()
        self._pool = None
        self._pool_path = None

    def set_db_path(self, path):
        with self._lock:
            self.close_all()
            self.db_path = path

    def _create_connection(self):
        conn = sqlite3.connect(self.db_path, timeout=10, check_same_thread=False,
                               isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _current_pool(self):
        with self._lock:
            if self._pool is None or self._pool_path != self.db_path:
                self.close_all()
                self._pool = queue.Queue(maxsize=self._pool_size)
                self._pool_path = self.db_path
            return self._pool

    @contextlib.contextmanager
    def _connection(self):
        pool = self._current_pool()
        try:
            conn = pool.get_nowait()
        except queue.Empty:
            conn = self._create_connection()
        try:
            yield conn
        finally:
            if conn.in_transaction:
                conn.rollback()
            keep = False
            with self._lock:
                if self._pool is pool and not pool.full():
                    pool.put_nowait(conn)
                    keep = True
            if not keep:
                conn.close()

    def close_all(self):
        """Close every pooled connection."""
        with self._lock:
            pool = self._pool
            self._pool = None
            self._pool_path = None
        if pool is None:
            return
        while True:
            try:
                pool.get_nowait().close()
            except queue.Empty:
                break
            except sqlite3.Error:
                continue

    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dicts. Returns [] on error."""
        try:
            with self._connection() as conn:
                rows = conn.execute(sql, tuple(params)).fetchall()
                return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            log_error("DB_QUERY", str(exc))
            return []

    def execute_update(self, sql, params=()):
        """Run a single write statement in autocommit mode. Returns True on success."""
        try:
            with self._connection() as conn:
                conn.execute(sql, tuple(params))
            return True
        except sqlite3.Error as exc:
            log_error("DB_UPDATE", str(exc))
            return False

    @contextlib.contextmanager
    def transaction(self):
        """Yield a cursor inside an IMMEDIATE transaction (commit on success, rollback on error)."""
        with self._connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn.cursor()
            except BaseException:
                conn.execute("ROLLBACK")
                raise
            else:
                conn.execute("COMMIT")

    def test_connection(self):
        """Open a fresh connection to db_path and run a trivial query."""
        try:
            conn = sqlite3.connect(self.db_path, timeout=5)
            try:
                conn.execute("SELECT 1")
            finally:
                conn.close()
            return True
        except sqlite3.Error as exc:
            log_error("DB_CONNECT", str(exc))
            return False


db_manager = DatabaseManager()


def describe_tables():
    """Return {table: [(column, type, is_primary_key), ...]}."""
    result = {}
    for table in TABLE_NAMES:
        rows = db_manager.execute_query(f"PRAGMA table_info({table})")
        result[table] = [(r["name"], r["type"], bool(r["pk"])) for r in rows]
    return result


def init_database(verbose=False):
    """Create the user, book and user_book tables when missing. Returns True on success."""
    ensure_directories()
    if not db_manager.test_connection():
        message = f"Database connection failed for {db_manager.db_path}."
        if verbose:
            print(f"[DB] {message}")
        return False
    try:
        with db_manager.transaction() as cur:
            for sql in SCHEMA_STATEMENTS:
                cur.execute(sql)
            for sql in TRIGGER_STATEMENTS:
                cur.execute(sql)
    except sqlite3.Error as exc:
        log_error("DB_INIT", str(exc))
        if verbose:
            print("[DB] Could not initialise the database schema. See logs for details.")
        return False

    accessible = {}
    for table in TABLE_NAMES:
        rows = db_manager.execute_query(f"SELECT COUNT(*) AS cnt FROM {table}")
        accessible[table] = bool(rows)
    ok = all(accessible.values())
    if verbose:
        print(f"[DB] Connected to database: {db_manager.db_path}")
        for table, columns in describe_tables().items():
            status = "accessible" if accessible.get(table) else "NOT accessible"
            print(f"[DB] Table '{table}' ({status}):")
            for name, col_type, is_pk in columns:
                marker = " PK" if is_pk else ""
                print(f"       - {name} {col_type}{marker}")
    if ok:
        log_system_event("DB_INIT", "schema verified")
    return ok


init_database(verbose=False)
