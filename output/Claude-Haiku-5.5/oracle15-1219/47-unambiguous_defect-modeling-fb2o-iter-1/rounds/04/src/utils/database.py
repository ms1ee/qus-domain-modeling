"""SQLite connection pool, transaction helpers and schema initialisation."""
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import DATABASE_CONFIG, DEFAULT_ADMIN, ensure_directories
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

TABLE_NAMES = ("user", "book", "user_book")

USER_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS user (
    StudentId TEXT PRIMARY KEY,
    Name TEXT NOT NULL,
    Password TEXT NOT NULL,
    IsAdmin INTEGER DEFAULT 0,
    tel TEXT,
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)"""

BOOK_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS book (
    BookName TEXT NOT NULL,
    BookId TEXT PRIMARY KEY,
    Auth TEXT NOT NULL,
    Category TEXT,
    Publisher TEXT,
    PublishTime DATE,
    NumStorage INTEGER DEFAULT 0,
    NumCanBorrow INTEGER DEFAULT 0,
    NumBookinged INTEGER DEFAULT 0,
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)"""

USER_BOOK_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS user_book (
    StudentId TEXT NOT NULL REFERENCES user(StudentId),
    BookId TEXT NOT NULL REFERENCES book(BookId),
    BorrowTime DATE NOT NULL,
    ReturnTime DATE,
    BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
    BookingState INTEGER DEFAULT 0,
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (StudentId, BookId)
)"""

SCHEMA_STATEMENTS = (USER_TABLE_SQL, BOOK_TABLE_SQL, USER_BOOK_TABLE_SQL)


class DatabaseError(Exception):
    """Raised when a database operation fails. The message is user-friendly."""


class DatabaseManager:
    """Thread-safe SQLite connection pool with transaction support."""

    def __init__(self, db_path=None, pool_size=None, timeout=None):
        self.db_path = db_path or DATABASE_CONFIG["db_file"]
        self.pool_size = pool_size or DATABASE_CONFIG["pool_size"]
        self.timeout = timeout or DATABASE_CONFIG["timeout"]
        self._lock = threading.RLock()
        self._pool = queue.Queue(maxsize=self.pool_size)
        self._created = 0

    # ----- pool management -------------------------------------------------
    def _drain_pool(self):
        drained = 0
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            drained += 1
            try:
                conn.close()
            except sqlite3.Error:
                pass
        self._created = max(0, self._created - drained)

    def reconfigure(self, db_path):
        with self._lock:
            self._drain_pool()
            self.db_path = db_path
            self._pool = queue.Queue(maxsize=self.pool_size)

    def close_all(self):
        with self._lock:
            self._drain_pool()

    def _new_connection(self):
        ensure_directories()
        conn = sqlite3.connect(self.db_path, timeout=self.timeout, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def acquire(self):
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            pass
        with self._lock:
            if self._created < self.pool_size:
                conn = self._new_connection()
                self._created += 1
                return conn
        try:
            return self._pool.get(timeout=self.timeout)
        except queue.Empty as exc:
            raise DatabaseError("The database is busy. Please try again shortly.") from exc

    def release(self, conn):
        if conn is None:
            return
        try:
            if conn.in_transaction:
                conn.rollback()
            self._pool.put_nowait(conn)
            return
        except (queue.Full, sqlite3.Error):
            pass
        try:
            conn.close()
        except sqlite3.Error:
            pass
        with self._lock:
            self._created = max(0, self._created - 1)

    # ----- error handling --------------------------------------------------
    def _fail(self, operation, exc):
        log_error(operation, f"{type(exc).__name__}: {exc}")
        return DatabaseError("A database error occurred. Please try again.")

    # ----- public API ------------------------------------------------------
    def execute_query(self, sql, params=()):
        conn = self.acquire()
        try:
            cursor = conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as exc:
            raise self._fail("query", exc) from exc
        finally:
            self.release(conn)

    def execute_update(self, sql, params=()):
        conn = self.acquire()
        try:
            cursor = conn.execute(sql, tuple(params))
            conn.commit()
            return cursor.rowcount
        except sqlite3.Error as exc:
            try:
                conn.rollback()
            except sqlite3.Error:
                pass
            raise self._fail("update", exc) from exc
        finally:
            self.release(conn)

    @contextmanager
    def transaction(self):
        """Run a block inside BEGIN IMMEDIATE ... COMMIT; rolls back on any exception."""
        conn = self.acquire()
        try:
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.commit()
        except sqlite3.Error as exc:
            self._rollback_quietly(conn)
            raise self._fail("transaction", exc) from exc
        except BaseException:
            self._rollback_quietly(conn)
            raise
        finally:
            self.release(conn)

    @staticmethod
    def _rollback_quietly(conn):
        try:
            if conn.in_transaction:
                conn.rollback()
        except sqlite3.Error:
            pass

    def test_connection(self):
        """Open a brand-new connection to db_path and run a trivial query."""
        try:
            ensure_directories()
            conn = sqlite3.connect(self.db_path, timeout=self.timeout)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("connection", str(exc))
            return False


db_manager = DatabaseManager()


def fetch_all(conn, sql, params=()):
    """Run a SELECT on an open transaction connection and return a list of dicts."""
    return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]


def fetch_scalar(conn, sql, params=()):
    row = conn.execute(sql, tuple(params)).fetchone()
    return row[0] if row else 0


def init_database():
    """Create the user, book and user_book tables if missing and seed the default admin."""
    created_admin = False
    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            if fetch_scalar(conn, "SELECT COUNT(*) FROM user WHERE IsAdmin = 1") == 0:
                conn.execute(
                    "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) "
                    "VALUES (?, ?, ?, 1, NULL)",
                    (
                        DEFAULT_ADMIN["student_id"],
                        DEFAULT_ADMIN["name"],
                        encryptor.md5_hash(DEFAULT_ADMIN["password"]),
                    ),
                )
                created_admin = True
        log_system_event("DB_INIT", f"database={db_manager.db_path}")
        if created_admin:
            print(
                f"Default administrator created: ID '{DEFAULT_ADMIN['student_id']}', "
                f"password '{DEFAULT_ADMIN['password']}'. Keep it safe."
            )
        return True
    except DatabaseError as exc:
        print(f"Database initialization failed: {exc}")
        return False


def report_database_status():
    """Print the connection status and the structure of each PRD table."""
    connected = db_manager.test_connection()
    print(f"Database connection: {'OK' if connected else 'FAILED'} ({db_manager.db_path})")
    if not connected:
        return False
    all_ok = True
    for table in TABLE_NAMES:
        try:
            columns = db_manager.execute_query(f"PRAGMA table_info({table})")
            count = db_manager.execute_query(f"SELECT COUNT(*) AS cnt FROM {table}")[0]["cnt"]
            print(f"Table '{table}' is accessible ({count} record(s)). Structure:")
            for col in columns:
                flags = []
                if col["pk"]:
                    flags.append("PRIMARY KEY")
                if col["notnull"]:
                    flags.append("NOT NULL")
                print(f"    {col['name']:<14} {col['type']:<12} {' '.join(flags)}")
        except DatabaseError:
            all_ok = False
            print(f"Table '{table}' is NOT accessible.")
    return all_ok


init_database()
