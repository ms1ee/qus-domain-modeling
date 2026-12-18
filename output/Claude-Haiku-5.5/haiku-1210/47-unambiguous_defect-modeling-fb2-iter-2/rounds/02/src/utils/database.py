"""SQLite data access layer with connection pooling, transactions and locking."""
import contextlib
import queue
import sqlite3
import threading

from config.settings import (
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_PASSWORD,
    FILE_PATHS,
    ensure_directories,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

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
            StudentId CHAR(10) NOT NULL,
            BookId CHAR(30) NOT NULL,
            BorrowTime DATE NOT NULL,
            ReturnTime DATE,
            BorrowState INTEGER DEFAULT 0,
            BookingState INTEGER DEFAULT 0,
            CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (StudentId, BookId),
            FOREIGN KEY (StudentId) REFERENCES user (StudentId) ON DELETE CASCADE,
            FOREIGN KEY (BookId) REFERENCES book (BookId) ON DELETE CASCADE
        )""",
}

INDEX_STATEMENTS = [
    "CREATE INDEX IF NOT EXISTS idx_user_book_book_state ON user_book (BookId, BorrowState)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId)",
]


def fetch_all(conn, sql, params=()):
    """Run a query on an existing connection and return a list of dicts."""
    return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]


def fetch_one(conn, sql, params=()):
    """Run a query on an existing connection and return one dict or None."""
    row = conn.execute(sql, tuple(params)).fetchone()
    return dict(row) if row is not None else None


def run(conn, sql, params=()):
    """Execute a statement on an existing connection and return the rowcount."""
    return conn.execute(sql, tuple(params)).rowcount


def _safe_rollback(conn):
    try:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
    except sqlite3.Error:
        pass


class DatabaseManager:
    """Thread-safe SQLite access with a small connection pool bound to the current db_path."""

    POOL_SIZE = 5
    BUSY_TIMEOUT = 10

    def __init__(self, db_path=None):
        ensure_directories()
        self.db_path = db_path or FILE_PATHS["db_file"]
        self._pool = queue.Queue(maxsize=self.POOL_SIZE)
        self._write_lock = threading.RLock()
        self._state_lock = threading.RLock()
        self._pool_path = None
        self._schema_ready = False
        self._conn_paths = {}

    @property
    def write_lock(self):
        """Reentrant lock serialising write transactions."""
        return self._write_lock

    def _sync_path(self):
        """If db_path changed, discard every pooled connection and schema state."""
        with self._state_lock:
            if self._pool_path != self.db_path:
                self.reset_pool()
                self._pool_path = self.db_path
                self._schema_ready = False

    def _new_connection(self):
        conn = sqlite3.connect(
            self.db_path,
            timeout=self.BUSY_TIMEOUT,
            check_same_thread=False,
            isolation_level=None,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        self._conn_paths[id(conn)] = self.db_path
        return conn

    def _ensure_schema(self, conn):
        if self._schema_ready:
            return
        for sql in TABLE_SCHEMAS.values():
            conn.execute(sql)
        for sql in INDEX_STATEMENTS:
            conn.execute(sql)
        self._schema_ready = True

    def _acquire(self):
        self._sync_path()
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            if self._conn_paths.get(id(conn)) == self.db_path:
                return conn
            self._close_quietly(conn)
        conn = self._new_connection()
        try:
            self._ensure_schema(conn)
        except sqlite3.Error:
            self._close_quietly(conn)
            raise
        return conn

    def _release(self, conn):
        if self._conn_paths.get(id(conn)) != self.db_path:
            self._close_quietly(conn)
            return
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            self._close_quietly(conn)

    def _close_quietly(self, conn):
        self._conn_paths.pop(id(conn), None)
        try:
            conn.close()
        except sqlite3.Error:
            pass

    @contextlib.contextmanager
    def connection(self):
        """Borrow a pooled connection for the duration of the block."""
        conn = self._acquire()
        try:
            yield conn
        finally:
            self._release(conn)

    @contextlib.contextmanager
    def transaction(self):
        """Run a block inside an IMMEDIATE transaction; rolls back on any exception."""
        with self._write_lock:
            conn = self._acquire()
            try:
                conn.execute("BEGIN IMMEDIATE")
                try:
                    yield conn
                    conn.execute("COMMIT")
                except BaseException:
                    _safe_rollback(conn)
                    raise
            finally:
                self._release(conn)

    def execute_query(self, sql, params=()):
        """Run a SELECT statement. Returns a list of dicts (empty list on failure)."""
        try:
            with self.connection() as conn:
                return fetch_all(conn, sql, params)
        except sqlite3.Error as exc:
            log_error("execute_query", f"{exc} | sql={sql.strip()[:120]}")
            return []

    def execute_update(self, sql, params=()):
        """Run a write statement in its own transaction. Returns True on success."""
        try:
            with self.transaction() as conn:
                run(conn, sql, params)
            return True
        except sqlite3.Error as exc:
            log_error("execute_update", f"{exc} | sql={sql.strip()[:120]}")
            return False

    def test_connection(self):
        """Open a brand-new connection to the database file and run a trivial query."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path, timeout=5)
            conn.execute("SELECT 1").fetchone()
            return True
        except sqlite3.Error as exc:
            log_error("test_connection", str(exc))
            return False
        finally:
            if conn is not None:
                try:
                    conn.close()
                except sqlite3.Error:
                    pass

    def create_tables(self):
        """Create the user, book and user_book tables (and indexes) if missing."""
        with self.transaction() as conn:
            for sql in TABLE_SCHEMAS.values():
                conn.execute(sql)
            for sql in INDEX_STATEMENTS:
                conn.execute(sql)

    def reset_pool(self):
        """Close all idle pooled connections (used on path change and after restoring a backup)."""
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            self._close_quietly(conn)


db_manager = DatabaseManager()

try:
    db_manager.create_tables()
except sqlite3.Error as _exc:
    log_error("import_database", str(_exc))


def _seed_default_admin(print_fn):
    rows = db_manager.execute_query("SELECT COUNT(*) AS value FROM user WHERE IsAdmin = 1")
    if rows and int(rows[0]["value"]) == 0:
        created = db_manager.execute_update(
            "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
            (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
        )
        if created:
            print_fn(f"Default administrator created: ID '{DEFAULT_ADMIN_ID}'. Please change its password.")
            log_system_event("ADMIN_SEED", f"default administrator '{DEFAULT_ADMIN_ID}' created")


def init_database(verbose=True):
    """Check the connection, ensure tables exist, print structure, and seed the admin account."""
    ensure_directories()

    def print_fn(message):
        if verbose:
            print(message)

    print_fn(f"Database file: {db_manager.db_path}")
    if not db_manager.test_connection():
        print_fn("Database connection FAILED. Check the database path and file permissions.")
        return False
    try:
        db_manager.create_tables()
    except sqlite3.Error as exc:
        log_error("init_database", str(exc))
        print_fn(f"Could not create tables: {exc}")
        return False

    print_fn("Database connection: OK (SQLite)")
    all_ok = True
    for table in TABLE_SCHEMAS:
        columns = db_manager.execute_query(f"PRAGMA table_info({table})")
        if not columns:
            all_ok = False
            print_fn(f"Table '{table}': MISSING")
            continue
        print_fn(f"Table '{table}' structure:")
        for col in columns:
            flags = []
            if col["pk"]:
                flags.append("PRIMARY KEY")
            if col["notnull"]:
                flags.append("NOT NULL")
            print_fn(f"  - {col['name']:<14} {str(col['type']):<14} {' '.join(flags)}")

    _seed_default_admin(print_fn)
    log_system_event("DB_INIT", f"database ready at {db_manager.db_path}")
    return all_ok
