"""SQLite access layer: connection pooling, parameterised queries and transactions."""
import queue
import sqlite3
import threading

from config.database import SQLITE_DB_PATH
from config.settings import DEFAULT_ADMIN_ID, DEFAULT_ADMIN_PASSWORD, POOL_SIZE
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

USER_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS user (
    StudentId VARCHAR(20) PRIMARY KEY,
    Name VARCHAR(20) NOT NULL,
    Password VARCHAR(32) NOT NULL,
    IsAdmin INTEGER DEFAULT 0 CHECK (IsAdmin IN (0, 1)),
    tel VARCHAR(30),
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
"""

BOOK_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS book (
    BookName VARCHAR(30) NOT NULL,
    BookId CHAR(30) PRIMARY KEY,
    Auth VARCHAR(20) NOT NULL,
    Category VARCHAR(10),
    Publisher VARCHAR(30),
    PublishTime DATE,
    NumStorage INTEGER DEFAULT 0 CHECK (NumStorage >= 0),
    NumCanBorrow INTEGER DEFAULT 0 CHECK (NumCanBorrow >= 0),
    NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0),
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CHECK (NumCanBorrow <= NumStorage),
    CHECK (NumBookinged <= NumStorage)
);
"""

USER_BOOK_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS user_book (
    StudentId VARCHAR(20) NOT NULL,
    BookId CHAR(30) NOT NULL,
    BorrowTime DATE NOT NULL,
    ReturnTime DATE,
    BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
    BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (StudentId, BookId),
    FOREIGN KEY (StudentId) REFERENCES user (StudentId),
    FOREIGN KEY (BookId) REFERENCES book (BookId)
);
"""

TABLE_NAMES = ("user", "book", "user_book")


class BusinessRuleError(Exception):
    """Raised inside a transaction callback to abort it with a user-facing message."""


class TransactionContext:
    """Thin wrapper passed to transaction callbacks (all statements share one connection)."""

    def __init__(self, conn):
        self._conn = conn

    def query(self, sql, params=()):
        cursor = self._conn.execute(sql, tuple(params))
        return [dict(row) for row in cursor.fetchall()]

    def execute(self, sql, params=()):
        cursor = self._conn.execute(sql, tuple(params))
        return cursor.rowcount


class DatabaseManager:
    """Pooled SQLite connections. Writes are serialised with a lock; transactions are atomic."""

    def __init__(self, db_path=SQLITE_DB_PATH):
        self.db_path = db_path
        self._pool = queue.Queue(maxsize=POOL_SIZE)
        self._pool_path = db_path
        self._pool_lock = threading.Lock()
        self._write_lock = threading.Lock()

    # ----- connection pool -------------------------------------------------
    def _open_connection(self):
        conn = sqlite3.connect(self.db_path, timeout=10, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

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
        if conn is None:
            return
        with self._pool_lock:
            if self._pool_path != self.db_path:
                conn.close()
                return
            try:
                self._pool.put_nowait(conn)
            except queue.Full:
                conn.close()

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

    def close_all(self):
        """Close every pooled connection (used before restoring a backup)."""
        with self._pool_lock:
            self._drain_pool()

    @staticmethod
    def _rollback(conn):
        if conn is None:
            return
        try:
            conn.rollback()
        except sqlite3.Error:
            pass

    # ----- public API ------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dict rows. Returns [] on failure."""
        conn = None
        try:
            conn = self._acquire()
            cursor = conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as exc:
            log_error("execute_query", f"{exc} | sql={' '.join(sql.split())[:120]}")
            return []
        finally:
            self._release(conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE and commit. Returns the affected row count (0 on failure)."""
        conn = None
        with self._write_lock:
            try:
                conn = self._acquire()
                cursor = conn.execute(sql, tuple(params))
                conn.commit()
                return cursor.rowcount
            except sqlite3.Error as exc:
                self._rollback(conn)
                log_error("execute_update", f"{exc} | sql={' '.join(sql.split())[:120]}")
                return 0
            finally:
                self._release(conn)

    def execute_script(self, sql):
        """Run a DDL script. Returns True on success."""
        conn = None
        with self._write_lock:
            try:
                conn = self._acquire()
                conn.executescript(sql)
                return True
            except sqlite3.Error as exc:
                log_error("execute_script", str(exc))
                return False
            finally:
                self._release(conn)

    def run_transaction(self, callback):
        """Run callback(tx) atomically.

        Returns (True, callback_result) on success, or (False, message) when the callback
        raises BusinessRuleError or a database error occurs. All changes are rolled back on failure.
        """
        conn = None
        with self._write_lock:
            try:
                conn = self._acquire()
                conn.execute("BEGIN IMMEDIATE")
                result = callback(TransactionContext(conn))
                conn.commit()
                return True, result
            except BusinessRuleError as exc:
                self._rollback(conn)
                return False, str(exc)
            except sqlite3.Error as exc:
                self._rollback(conn)
                log_error("run_transaction", str(exc))
                return False, "A database error occurred. The operation was cancelled."
            except Exception as exc:  # noqa: BLE001 - keep the program running
                self._rollback(conn)
                log_error("run_transaction", f"unexpected error: {exc}")
                return False, "An unexpected error occurred. The operation was cancelled."
            finally:
                self._release(conn)

    def test_connection(self):
        """Open a new connection to the current database file and run a trivial query."""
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
                conn.close()


db_manager = DatabaseManager(SQLITE_DB_PATH)


def report_database_status():
    """Print connection status and the structure of the user, book and user_book tables."""
    connected = db_manager.test_connection()
    print("Database engine : SQLite (Python sqlite3)")
    print(f"Database file   : {db_manager.db_path}")
    print(f"Connection      : {'OK' if connected else 'FAILED'}")
    if not connected:
        return False
    for table in TABLE_NAMES:
        columns = db_manager.execute_query(f"PRAGMA table_info('{table}')")
        count_rows = db_manager.execute_query(f"SELECT COUNT(*) AS cnt FROM {table}")
        if not columns:
            print(f"Table '{table}': NOT ACCESSIBLE")
            continue
        count = count_rows[0]["cnt"] if count_rows else 0
        print(f"Table '{table}' ({count} row(s)):")
        for col in columns:
            flags = []
            if col["pk"]:
                flags.append("PRIMARY KEY")
            if col["notnull"]:
                flags.append("NOT NULL")
            print(f"    {col['name']:<14} {(col['type'] or 'TEXT'):<14} {' '.join(flags)}")
    return True


def init_database(verbose=True):
    """Create the PRD tables if they are missing. Returns True on success."""
    for sql in (USER_TABLE_SQL, BOOK_TABLE_SQL, USER_BOOK_TABLE_SQL):
        if not db_manager.execute_script(sql):
            if verbose:
                print("Database initialization failed. See logs/system.log for details.")
            return False
    log_system_event("DATABASE_INIT", "tables verified")
    if verbose:
        report_database_status()
    return True


def ensure_default_admin(verbose=True):
    """Create the default administrator account if no administrator exists.

    Called by the application at startup (not by init_database), so that importing
    the database layer never adds rows on its own.
    Returns True if the default administrator was created.
    """
    admins = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")
    if not admins or admins[0]["cnt"] != 0:
        return False
    inserted = db_manager.execute_update(
        "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
        (DEFAULT_ADMIN_ID, "Administrator", encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
    )
    if inserted:
        log_system_event("DEFAULT_ADMIN", f"default administrator '{DEFAULT_ADMIN_ID}' created")
        if verbose:
            print(f"Default administrator created: ID '{DEFAULT_ADMIN_ID}', "
                  f"password '{DEFAULT_ADMIN_PASSWORD}'. Please change it after first login.")
        return True
    return False


try:
    init_database(verbose=False)
except Exception as _init_exc:  # noqa: BLE001 - import must not crash
    log_error("init_database", str(_init_exc))
