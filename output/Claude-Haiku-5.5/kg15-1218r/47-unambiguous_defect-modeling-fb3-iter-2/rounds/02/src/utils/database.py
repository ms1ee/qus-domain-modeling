"""SQLite access layer: connection pool, transactions and schema initialisation."""
import contextlib
import os
import queue
import sqlite3
import threading

from config.settings import (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_PASSWORD, FILE_PATHS,
                             POOL_SIZE, ensure_directories)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event


class BusinessError(Exception):
    """Raised inside a transaction to abort it with a user-facing message."""


SCHEMA_STATEMENTS = [
    """CREATE TABLE IF NOT EXISTS user (
        StudentId TEXT PRIMARY KEY,
        Name TEXT NOT NULL,
        Password TEXT NOT NULL,
        IsAdmin INTEGER DEFAULT 0,
        tel TEXT,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    """CREATE TABLE IF NOT EXISTS book (
        BookName TEXT NOT NULL,
        BookId TEXT PRIMARY KEY,
        Auth TEXT NOT NULL,
        Category TEXT,
        Publisher TEXT,
        PublishTime DATE,
        NumStorage INTEGER DEFAULT 0 CHECK (NumStorage >= 0),
        NumCanBorrow INTEGER DEFAULT 0 CHECK (NumCanBorrow >= 0 AND NumCanBorrow <= NumStorage),
        NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0 AND NumBookinged <= NumStorage),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    """CREATE TABLE IF NOT EXISTS user_book (
        StudentId TEXT NOT NULL REFERENCES user(StudentId),
        BookId TEXT NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId)
    )""",
]


class DatabaseManager:
    POOL_TIMEOUT = 10

    def __init__(self, db_path=None):
        self.db_path = db_path or FILE_PATHS["db_file"]
        self._lock = threading.RLock()
        self._pool = None
        self._pool_path = None

    def _connect(self):
        os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        conn = sqlite3.connect(self.db_path, timeout=self.POOL_TIMEOUT,
                               check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 10000")
        return conn

    def _ensure_pool(self):
        with self._lock:
            if self._pool is None or self._pool_path != self.db_path:
                self.close_pool()
                pool = queue.Queue(maxsize=POOL_SIZE)
                for _ in range(POOL_SIZE):
                    pool.put(self._connect())
                self._pool = pool
                self._pool_path = self.db_path
            return self._pool

    def _acquire(self):
        pool = self._ensure_pool()
        try:
            conn = pool.get(timeout=self.POOL_TIMEOUT)
        except queue.Empty:
            raise sqlite3.OperationalError("Timed out waiting for a free database connection.")
        return pool, conn

    @staticmethod
    def _release(pool, conn):
        try:
            pool.put_nowait(conn)
        except queue.Full:
            conn.close()

    def close_pool(self):
        """Close all pooled connections (used before backup restore and at shutdown)."""
        with self._lock:
            if self._pool is None:
                return
            while True:
                try:
                    conn = self._pool.get_nowait()
                except queue.Empty:
                    break
                conn.close()
            self._pool = None
            self._pool_path = None

    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dicts keyed by column name."""
        pool, conn = self._acquire()
        try:
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            log_error("execute_query", str(exc))
            raise
        finally:
            self._release(pool, conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement and return the affected row count."""
        pool, conn = self._acquire()
        try:
            cursor = conn.execute(sql, tuple(params))
            return cursor.rowcount
        except sqlite3.Error as exc:
            log_error("execute_update", str(exc))
            raise
        finally:
            self._release(pool, conn)

    @contextlib.contextmanager
    def transaction(self):
        """Yield a connection inside BEGIN IMMEDIATE ... COMMIT/ROLLBACK."""
        pool, conn = self._acquire()
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
            except BaseException:
                conn.execute("ROLLBACK")
                raise
            else:
                conn.execute("COMMIT")
        finally:
            self._release(pool, conn)

    def test_connection(self):
        """Open a new connection to the current db_path and report success."""
        conn = None
        try:
            conn = self._connect()
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()


db_manager = DatabaseManager()


def _print_status():
    for table in ("user", "book", "user_book"):
        columns = db_manager.execute_query(f"PRAGMA table_info({table})")
        count = db_manager.execute_query(f"SELECT COUNT(*) AS c FROM {table}")[0]["c"]
        print(f"  Table '{table}': {count} row(s)")
        for column in columns:
            pk = " PRIMARY KEY" if column["pk"] else ""
            print(f"      {column['name']:<14} {column['type'] or '':<12}{pk}")


def init_database(verbose=False):
    """Create the PRD tables if missing and verify connectivity. Returns True on success."""
    try:
        ensure_directories()
    except OSError as exc:
        log_error("init_database", str(exc))
        if verbose:
            print(f"[DB] Cannot create data directories: {exc}")
        return False
    if not db_manager.test_connection():
        if verbose:
            print(f"[DB] Connection FAILED for {db_manager.db_path}")
        return False
    try:
        db_manager.execute_query("PRAGMA journal_mode = WAL")
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            conn.execute(
                "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) "
                "VALUES (?, 'Administrator', ?, 1, NULL)",
                (DEFAULT_ADMIN_ID, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
            )
    except sqlite3.Error as exc:
        log_error("init_database", str(exc))
        if verbose:
            print(f"[DB] Schema initialisation failed: {exc}")
        return False
    if verbose:
        print(f"[DB] Connection OK: {db_manager.db_path}")
        _print_status()
        print(f"[DB] Default administrator account: '{DEFAULT_ADMIN_ID}' (change its password).")
    log_system_event("DATABASE_READY", db_manager.db_path)
    return True


init_database(verbose=False)
