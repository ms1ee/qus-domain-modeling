"""SQLite database access: connection pooling, transactions and schema management."""
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import (DB_POOL_SIZE, DB_TIMEOUT_SECONDS, DEFAULT_ADMIN,
                             FILE_PATHS, ensure_directories)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

DB_ERRORS = (sqlite3.Error, OSError)

TABLE_NAMES = ("user", "book", "user_book")

SCHEMA_STATEMENTS = (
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
        StudentId VARCHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId)
    )""",
)


class DatabaseManager:
    """Thread-safe SQLite access with a small connection pool.

    Inside a transaction() block, use the yielded connection only; calling
    execute_update() from inside the block would open a second writer connection.
    """

    def __init__(self, db_path=None, pool_size=DB_POOL_SIZE):
        self.db_path = db_path or FILE_PATHS["db_file"]
        self.pool_size = pool_size
        self._pool = queue.Queue(maxsize=pool_size)
        self._write_lock = threading.RLock()

    def set_db_path(self, db_path):
        """Switch to another database file, closing pooled connections first."""
        self.close_all()
        self.db_path = db_path

    def _create_connection(self):
        os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS,
                               check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            return self._create_connection()

    def _release(self, conn):
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            conn.close()

    def close_all(self):
        """Close every pooled connection."""
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass

    def execute_query(self, sql, params=()):
        """Run a SELECT and return rows as dictionaries. Returns [] on failure."""
        conn = None
        try:
            conn = self._acquire()
            cursor = conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except DB_ERRORS as exc:
            log_error("QUERY", f"{exc}")
            return []
        finally:
            if conn is not None:
                self._release(conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement in autocommit mode. Returns True on success."""
        with self._write_lock:
            conn = None
            try:
                conn = self._acquire()
                conn.execute(sql, tuple(params))
                return True
            except DB_ERRORS as exc:
                log_error("UPDATE", f"{exc}")
                return False
            finally:
                if conn is not None:
                    self._release(conn)

    @contextmanager
    def transaction(self):
        """Run a block atomically: COMMIT on success, ROLLBACK on any exception."""
        with self._write_lock:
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
            finally:
                self._release(conn)

    def test_connection(self):
        """Open a new connection to the current database file and run a trivial query."""
        conn = None
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=5)
            conn.execute("SELECT 1").fetchone()
            return True
        except DB_ERRORS as exc:
            log_error("CONNECTION", f"{exc}")
            return False
        finally:
            if conn is not None:
                conn.close()


db_manager = DatabaseManager()


def init_database(verbose=True):
    """Create the PRD tables if missing, seed a default administrator and report the status."""
    ensure_directories()
    if not db_manager.test_connection():
        if verbose:
            print(f"[DB] Connection FAILED: {db_manager.db_path}")
        return False
    if verbose:
        print(f"[DB] Connection OK: {db_manager.db_path}")
    try:
        created_admin = False
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            admin_count = conn.execute("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1").fetchone()["c"]
            if admin_count == 0:
                conn.execute(
                    "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN["student_id"], DEFAULT_ADMIN["name"],
                     encryptor.md5_hash(DEFAULT_ADMIN["password"])))
                created_admin = True
        if created_admin:
            log_system_event("INIT", "Default administrator account created; change its password.")
        if verbose:
            if created_admin:
                print(f"[DB] Default administrator created: {DEFAULT_ADMIN['student_id']} / "
                      f"{DEFAULT_ADMIN['password']} (please change it)")
            print("[DB] Table structure:")
            for table in TABLE_NAMES:
                count = db_manager.execute_query(f"SELECT COUNT(*) AS c FROM {table}")
                total = count[0]["c"] if count else 0
                print(f"  Table '{table}' ({total} rows):")
                for column in db_manager.execute_query(f"PRAGMA table_info({table})"):
                    flag = " PRIMARY KEY" if column["pk"] else ""
                    print(f"     - {column['name']:<14} {str(column['type']):<14}{flag}")
        return True
    except DB_ERRORS as exc:
        log_error("INIT_DATABASE", f"{exc}")
        if verbose:
            print(f"[DB] Initialization failed: {exc}")
        return False


try:
    init_database(verbose=False)
except Exception:  # Import must never fail because of the database.
    pass
