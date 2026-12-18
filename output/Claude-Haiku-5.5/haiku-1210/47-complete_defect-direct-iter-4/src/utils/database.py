"""SQLite connection management with a simple connection pool and transactions."""
import os
import sqlite3
import threading
from contextlib import contextmanager

from config import settings
from config.database import SQLITE_PATH
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """A database operation failed. The message is safe to show to users."""


class BusinessRuleError(Exception):
    """Raised inside a transaction when a business rule blocks the operation."""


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
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId CHAR(20) NOT NULL,
        BookId CHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (StudentId) REFERENCES user(StudentId) ON DELETE CASCADE,
        FOREIGN KEY (BookId) REFERENCES book(BookId) ON DELETE CASCADE
    )""",
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
)

TABLE_NAMES = ("user", "book", "user_book")
FRIENDLY_DB_ERROR = "The database is unavailable or busy. Please try again later."


class DatabaseManager:
    """Manages SQLite connections through a small pool and provides transactions."""

    def __init__(self, db_path=SQLITE_PATH):
        self.db_path = db_path
        self.pool_size = settings.DB_POOL_SIZE
        self._pool_lock = threading.RLock()
        self._pool = []
        self._pool_path = None
        self._write_lock = threading.RLock()
        try:
            os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
            self.create_tables()
        except (OSError, DatabaseError) as exc:
            print(f"Warning: database initialization failed: {exc}")
            log_error("db_init", str(exc))

    # ----- connection pool -------------------------------------------------
    def _open_connection(self, path):
        conn = sqlite3.connect(path, timeout=settings.DB_TIMEOUT_SECONDS, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _close_pool_locked(self):
        for conn in self._pool:
            try:
                conn.close()
            except sqlite3.Error:
                pass
        self._pool.clear()

    def _acquire(self):
        with self._pool_lock:
            if self._pool_path != self.db_path:
                self._close_pool_locked()
                self._pool_path = self.db_path
            conn = self._pool.pop() if self._pool else None
        if conn is None:
            conn = self._open_connection(self.db_path)
        return conn

    def _release(self, conn):
        try:
            conn.rollback()
        except sqlite3.Error:
            pass
        with self._pool_lock:
            if self._pool_path == self.db_path and len(self._pool) < self.pool_size:
                self._pool.append(conn)
                return
        try:
            conn.close()
        except sqlite3.Error:
            pass

    def close_all(self):
        """Close every pooled connection."""
        with self._pool_lock:
            self._close_pool_locked()

    @contextmanager
    def connection(self):
        """Borrow a connection from the pool and always return it."""
        try:
            conn = self._acquire()
        except sqlite3.Error as exc:
            log_error("connection", str(exc))
            raise DatabaseError(FRIENDLY_DB_ERROR) from exc
        try:
            yield conn
        finally:
            self._release(conn)

    # ----- public API ------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dict rows."""
        try:
            with self.connection() as conn:
                rows = conn.execute(sql, tuple(params)).fetchall()
                return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            log_error("query", f"{exc} | sql={sql}")
            raise DatabaseError(FRIENDLY_DB_ERROR) from exc

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE in its own transaction. Returns rowcount."""
        with self._write_lock:
            try:
                with self.connection() as conn:
                    try:
                        cursor = conn.execute(sql, tuple(params))
                        conn.commit()
                        return cursor.rowcount
                    except sqlite3.Error:
                        conn.rollback()
                        raise
            except sqlite3.Error as exc:
                log_error("update", f"{exc} | sql={sql}")
                raise DatabaseError(FRIENDLY_DB_ERROR) from exc

    def run_in_transaction(self, func):
        """Run func(conn) inside BEGIN IMMEDIATE ... COMMIT. Rolls back on any error."""
        with self._write_lock:
            try:
                with self.connection() as conn:
                    try:
                        conn.execute("BEGIN IMMEDIATE")
                        result = func(conn)
                        conn.commit()
                        return result
                    except BaseException:
                        conn.rollback()
                        raise
            except sqlite3.Error as exc:
                log_error("transaction", str(exc))
                raise DatabaseError(FRIENDLY_DB_ERROR) from exc

    def test_connection(self):
        """Open a fresh connection to db_path and run a trivial query."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path, timeout=settings.DB_TIMEOUT_SECONDS)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("connection_test", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def create_tables(self):
        """Create the user, book and user_book tables if they are missing."""
        try:
            with self.connection() as conn:
                for statement in SCHEMA_STATEMENTS:
                    conn.execute(statement)
                conn.commit()
        except sqlite3.Error as exc:
            log_error("create_tables", str(exc))
            raise DatabaseError(FRIENDLY_DB_ERROR) from exc

    def get_table_structure(self):
        """Return {table_name: [column info dicts]} for the PRD tables."""
        structure = {}
        for table in TABLE_NAMES:
            structure[table] = self.execute_query(f"PRAGMA table_info({table})")
        return structure


db_manager = DatabaseManager()


def ensure_default_admin():
    """Create the default administrator if no administrator exists."""
    rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
    if rows[0]["c"]:
        return
    existing = db_manager.execute_query(
        "SELECT StudentId FROM user WHERE StudentId = ?", (settings.DEFAULT_ADMIN_ID,))
    if existing:
        db_manager.execute_update("UPDATE user SET IsAdmin = 1 WHERE StudentId = ?",
                                  (settings.DEFAULT_ADMIN_ID,))
    else:
        db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
            (settings.DEFAULT_ADMIN_ID, settings.DEFAULT_ADMIN_NAME,
             encryptor.md5_hash(settings.DEFAULT_ADMIN_PASSWORD)))
    print(f"Default administrator created: ID '{settings.DEFAULT_ADMIN_ID}', "
          f"password '{settings.DEFAULT_ADMIN_PASSWORD}'. Please change it after first login.")
    log_system_event("default_admin", "Default administrator account ensured")


def init_database():
    """Report connection status, ensure tables exist and print table structures."""
    print("=" * 60)
    print("Database mode : SQLite")
    print(f"Database file : {db_manager.db_path}")
    if db_manager.test_connection():
        print("Connection    : OK")
    else:
        print("Connection    : FAILED (check the database path and permissions)")
        return False
    try:
        db_manager.create_tables()
        ensure_default_admin()
        structure = db_manager.get_table_structure()
    except DatabaseError as exc:
        print(f"Initialization error: {exc}")
        return False
    for table, columns in structure.items():
        print(f"\nTable '{table}':")
        for col in columns:
            flags = []
            if col.get("pk"):
                flags.append("PRIMARY KEY")
            if col.get("notnull"):
                flags.append("NOT NULL")
            print(f"  - {col['name']:<14} {col['type'] or 'TEXT':<14} {' '.join(flags)}")
    print("\nAll PRD tables are accessible.")
    print("=" * 60)
    log_system_event("init_database", "Database initialized and verified")
    return True
