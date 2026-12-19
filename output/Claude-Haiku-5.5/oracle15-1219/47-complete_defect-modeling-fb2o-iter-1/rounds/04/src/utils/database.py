"""SQLite database access layer: connection pooling, parameterized queries and transactions."""
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.database import DATABASE_CONFIG
from config.settings import DEFAULT_ADMIN, ensure_directories
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """A database operation failed. The message is safe to show to users."""


class BusinessRuleError(Exception):
    """Raised inside a transaction to abort it with a user-facing business message."""


TABLE_NAMES = ("user", "book", "user_book")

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
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId VARCHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId, BorrowState)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId, BookingState)",
)


class DatabaseManager:
    """Manages a pool of SQLite connections and provides query/transaction helpers."""

    def __init__(self, db_path=None):
        self.db_path = db_path or DATABASE_CONFIG["db_file"]
        self._pool_size = int(DATABASE_CONFIG["pool_size"])
        self._timeout = float(DATABASE_CONFIG["timeout"])
        self._pool = queue.Queue()
        self._created = 0
        self._state_lock = threading.Lock()
        self._write_lock = threading.RLock()

    @property
    def write_lock(self):
        """Lock serialising write operations and transactions."""
        return self._write_lock

    def _create_connection(self):
        db_dir = os.path.dirname(self.db_path)
        if db_dir:
            os.makedirs(db_dir, exist_ok=True)
        conn = sqlite3.connect(
            self.db_path,
            timeout=self._timeout,
            check_same_thread=False,
            isolation_level=None,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            pass
        with self._state_lock:
            can_create = self._created < self._pool_size
            if can_create:
                self._created += 1
        if can_create:
            try:
                return self._create_connection()
            except (sqlite3.Error, OSError) as exc:
                with self._state_lock:
                    self._created -= 1
                log_error("connect", str(exc))
                raise DatabaseError(f"Cannot connect to the database: {exc}") from exc
        try:
            return self._pool.get(timeout=self._timeout)
        except queue.Empty as exc:
            raise DatabaseError("The database is busy. Please try again later.") from exc

    def _release(self, conn):
        if conn is not None:
            self._pool.put(conn)

    @staticmethod
    def _rollback(conn):
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return a list of dicts keyed by column name."""
        conn = self._acquire()
        try:
            cursor = conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as exc:
            log_error("execute_query", str(exc))
            raise DatabaseError(f"Query failed: {exc}") from exc
        finally:
            self._release(conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement and return the affected row count."""
        with self._write_lock:
            conn = self._acquire()
            try:
                cursor = conn.execute(sql, tuple(params))
                return cursor.rowcount
            except sqlite3.Error as exc:
                log_error("execute_update", str(exc))
                raise DatabaseError(f"Update failed: {exc}") from exc
            finally:
                self._release(conn)

    @contextmanager
    def transaction(self):
        """Yield a connection inside an IMMEDIATE transaction; commit or roll back on exit."""
        with self._write_lock:
            conn = self._acquire()
            try:
                conn.execute("BEGIN IMMEDIATE")
                try:
                    yield conn
                except BaseException:
                    self._rollback(conn)
                    raise
                conn.execute("COMMIT")
            except sqlite3.Error as exc:
                self._rollback(conn)
                log_error("transaction", str(exc))
                raise DatabaseError(f"Transaction failed: {exc}") from exc
            finally:
                self._release(conn)

    def test_connection(self) -> bool:
        """Open a new connection to the current database file and run a trivial query."""
        conn = None
        try:
            conn = self._create_connection()
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def init_schema(self):
        """Create the PRD tables if missing and seed the default administrator."""
        with self._write_lock:
            conn = self._acquire()
            try:
                for statement in SCHEMA_STATEMENTS:
                    conn.execute(statement)
                admins = conn.execute("SELECT COUNT(*) AS total FROM user WHERE IsAdmin = 1").fetchone()["total"]
                if admins == 0:
                    conn.execute(
                        "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) "
                        "VALUES (?, ?, ?, 1, ?)",
                        (
                            DEFAULT_ADMIN["student_id"],
                            DEFAULT_ADMIN["name"],
                            encryptor.md5_hash(DEFAULT_ADMIN["password"]),
                            DEFAULT_ADMIN["tel"],
                        ),
                    )
                    log_system_event(
                        "DEFAULT_ADMIN_CREATED",
                        f"student_id={DEFAULT_ADMIN['student_id']}; change the default password",
                    )
            except sqlite3.Error as exc:
                log_error("init_schema", str(exc))
                raise DatabaseError(f"Schema initialization failed: {exc}") from exc
            finally:
                self._release(conn)

    def get_table_info(self, table):
        """Return column information (name, type, pk...) for one of the PRD tables."""
        if table not in TABLE_NAMES:
            raise ValueError(f"Unknown table: {table}")
        return self.execute_query(f"PRAGMA table_info({table})")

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
        with self._state_lock:
            self._created = 0


db_manager = DatabaseManager()


def _bootstrap_schema():
    try:
        ensure_directories()
        db_manager.init_schema()
    except DatabaseError:
        pass  # already logged; the program keeps running and reports status later


_bootstrap_schema()


def init_database() -> bool:
    """Report database connection status and table structures. Returns True on success."""
    ensure_directories()
    print(f"Database file: {db_manager.db_path}")
    if not db_manager.test_connection():
        print("[ERROR] Could not connect to the database. Check the path and file permissions.")
        return False
    print("[OK] Database connection established.")
    try:
        db_manager.init_schema()
        for table in TABLE_NAMES:
            print(f"\nTable structure: {table}")
            for column in db_manager.get_table_info(table):
                pk = "PRIMARY KEY" if column["pk"] else ""
                print(f"  {column['name']:<14} {str(column['type']):<14} {pk}".rstrip())
        counts = {t: db_manager.execute_query(f"SELECT COUNT(*) AS total FROM {t}")[0]["total"]
                  for t in TABLE_NAMES}
        print(f"\nRecord counts: {counts}")
    except DatabaseError as exc:
        print(f"[ERROR] Database initialization failed: {exc}")
        return False
    log_system_event("DATABASE_INIT", f"file={db_manager.db_path}")
    return True
