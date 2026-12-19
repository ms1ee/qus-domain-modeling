"""SQLite database access layer with a connection pool, transactions and schema setup."""
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import DB_POOL_SIZE, DB_TIMEOUT_SECONDS, FILE_PATHS
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,
        Name VARCHAR(20) NOT NULL,
        Password VARCHAR(32) NOT NULL,
        IsAdmin INTEGER DEFAULT 0,
        tel VARCHAR(30),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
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
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        StudentId VARCHAR(20) NOT NULL,
        BookId CHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (StudentId) REFERENCES user (StudentId),
        FOREIGN KEY (BookId) REFERENCES book (BookId)
    )
    """,
)

TABLE_NAMES = ("user", "book", "user_book")
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_NAME = "Administrator"
DEFAULT_ADMIN_PASSWORD = "admin123"


class DatabaseManager:
    """Manages a pool of SQLite connections and provides query helpers."""

    def __init__(self, db_path=None, pool_size=DB_POOL_SIZE):
        self.db_path = db_path or FILE_PATHS["db_file"]
        self._pool_size = pool_size
        self._pool = queue.Queue(maxsize=pool_size)
        self._pool_lock = threading.Lock()
        self._pool_path = self.db_path
        self._tx_lock = threading.RLock()

    # ----- connection pool -------------------------------------------------
    def _open_connection(self):
        os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        conn = sqlite3.connect(
            self.db_path,
            timeout=DB_TIMEOUT_SECONDS,
            check_same_thread=False,
            isolation_level=None,  # autocommit; explicit transactions via transaction()
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _drain_pool(self):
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
        with self._pool_lock:
            if self._pool_path != self.db_path:
                self._drain_pool()
                self._pool_path = self.db_path
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            return self._open_connection()

    def _release(self, conn):
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            try:
                conn.close()
            except sqlite3.Error:
                pass

    def close_all(self):
        """Close every pooled connection."""
        with self._pool_lock:
            self._drain_pool()

    @contextmanager
    def connection(self):
        """Borrow a connection from the pool and always return it."""
        conn = self._acquire()
        try:
            yield conn
        finally:
            self._release(conn)

    @contextmanager
    def transaction(self):
        """Run a block inside BEGIN IMMEDIATE / COMMIT, rolling back on any error."""
        with self._tx_lock:
            with self.connection() as conn:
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

    # ----- public API -------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT and return rows as a list of dicts. Returns [] on error."""
        try:
            with self.connection() as conn:
                cursor = conn.execute(sql, tuple(params))
                rows = cursor.fetchall()
                return [dict(row) for row in rows]
        except (sqlite3.Error, OSError) as exc:
            log_error("database_query", f"{exc} | sql={sql}")
            return []

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE. Returns the affected row count (0 on error)."""
        try:
            with self.connection() as conn:
                cursor = conn.execute(sql, tuple(params))
                return cursor.rowcount
        except (sqlite3.Error, OSError) as exc:
            log_error("database_update", f"{exc} | sql={sql}")
            return 0

    def scalar(self, sql, params=(), default=0):
        """Return the first column of the first row, or default."""
        rows = self.execute_query(sql, params)
        if not rows:
            return default
        return list(rows[0].values())[0]

    def test_connection(self):
        """Open a fresh connection to db_path and run a trivial query."""
        conn = None
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()


db_manager = DatabaseManager()


def init_database(verbose=True):
    """Create PRD tables when missing, seed a default administrator and report status."""
    try:
        if verbose:
            print(f"[DB] Connecting to SQLite database: {db_manager.db_path}")
        if not db_manager.test_connection():
            if verbose:
                print("[DB] ERROR: Could not connect to the database. Check the file permissions.")
            return False

        with db_manager.connection() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)

            admin_count = conn.execute("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1").fetchone()["c"]
            if admin_count == 0:
                conn.execute(
                    "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
                if verbose:
                    print(f"[DB] No administrator found. Default admin created: ID '{DEFAULT_ADMIN_ID}', "
                          f"password '{DEFAULT_ADMIN_PASSWORD}'. Please change it after login.")

            for table in TABLE_NAMES:
                columns = conn.execute(f"PRAGMA table_info({table})").fetchall()
                if not columns:
                    if verbose:
                        print(f"[DB] ERROR: table '{table}' is missing.")
                    return False
                if verbose:
                    print(f"[DB] Table '{table}' is accessible. Structure:")
                    for col in columns:
                        flags = []
                        if col["pk"]:
                            flags.append("PRIMARY KEY")
                        if col["notnull"]:
                            flags.append("NOT NULL")
                        if col["dflt_value"] is not None:
                            flags.append(f"DEFAULT {col['dflt_value']}")
                        print(f"       {col['name']:<14} {col['type'] or '':<12} {' '.join(flags)}")

        log_system_event("database_init", db_manager.db_path)
        if verbose:
            print("[DB] Database initialized successfully.")
        return True
    except (sqlite3.Error, OSError) as exc:
        log_error("database_init", str(exc))
        if verbose:
            print(f"[DB] ERROR: {exc}")
        return False


init_database(verbose=False)
