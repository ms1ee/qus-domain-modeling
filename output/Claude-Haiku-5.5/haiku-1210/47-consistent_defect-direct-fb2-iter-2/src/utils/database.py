"""SQLite access layer: connection pooling, parameterised queries and transactions."""
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import (
    DB_POOL_SIZE,
    DB_TIMEOUT_SECONDS,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_PASSWORD,
    FILE_PATHS,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

TABLE_NAMES = ("user", "book", "user_book")

SCHEMA_STATEMENTS = (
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
        PublishTime TEXT,
        NumStorage INTEGER DEFAULT 0,
        NumCanBorrow INTEGER DEFAULT 0,
        NumBookinged INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        CHECK (NumStorage >= 0),
        CHECK (NumCanBorrow >= 0 AND NumCanBorrow <= NumStorage),
        CHECK (NumBookinged >= 0 AND NumBookinged <= NumStorage)
    )""",
    """CREATE TABLE IF NOT EXISTS user_book (
        Id INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId TEXT NOT NULL,
        BookId TEXT NOT NULL,
        BorrowTime TEXT NOT NULL,
        ReturnTime TEXT,
        BorrowState INTEGER NOT NULL DEFAULT 0,
        BookingState INTEGER NOT NULL DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (StudentId) REFERENCES user (StudentId),
        FOREIGN KEY (BookId) REFERENCES book (BookId)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId, BorrowState)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId, BookingState)",
)


class DatabaseError(Exception):
    """A database failure whose message is safe to show to end users."""


def _rows_to_dicts(cursor):
    if cursor.description is None:
        return []
    columns = [column[0] for column in cursor.description]
    return [dict(zip(columns, row)) for row in cursor.fetchall()]


def _rollback(conn):
    try:
        conn.execute("ROLLBACK")
    except sqlite3.Error:
        pass


class Transaction:
    """Operations executed on a connection inside an explicit transaction."""

    def __init__(self, conn):
        self._conn = conn

    def query(self, sql, params=()):
        try:
            return _rows_to_dicts(self._conn.execute(sql, tuple(params)))
        except sqlite3.Error as exc:
            log_error("transaction_query", f"{exc} | sql={sql}")
            raise DatabaseError("A database error occurred.") from exc

    def update(self, sql, params=()):
        try:
            return self._conn.execute(sql, tuple(params)).rowcount
        except sqlite3.Error as exc:
            log_error("transaction_update", f"{exc} | sql={sql}")
            raise DatabaseError("A database error occurred.") from exc


class DatabaseManager:
    """Thread-safe SQLite connection pool with parameterised query helpers."""

    def __init__(self, db_path=FILE_PATHS["sqlite_db"], pool_size=DB_POOL_SIZE):
        self.db_path = db_path
        self._pool_size = pool_size
        self._pool = queue.Queue()
        self._created = 0
        self._pool_path = None
        self._lock = threading.Lock()

    # ----- connection management -------------------------------------------------
    def _connect(self, path=None):
        target = path or self.db_path
        os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
        conn = sqlite3.connect(
            target,
            timeout=DB_TIMEOUT_SECONDS,
            check_same_thread=False,
            isolation_level=None,  # explicit transaction control
        )
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _reset_pool_locked(self):
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            conn.close()
        self._created = 0

    def _acquire(self):
        with self._lock:
            if self._pool_path != self.db_path:
                self._reset_pool_locked()
                self._pool_path = self.db_path
            if self._created < self._pool_size and self._pool.empty():
                try:
                    conn = self._connect()
                except (sqlite3.Error, OSError) as exc:
                    log_error("db_connect", f"{exc} | path={self.db_path}")
                    raise DatabaseError(
                        "Cannot connect to the database. Check the database file and permissions."
                    ) from exc
                self._created += 1
                return conn
        try:
            return self._pool.get(timeout=DB_TIMEOUT_SECONDS)
        except queue.Empty as exc:
            raise DatabaseError("The database is busy. Please try again.") from exc

    def _release(self, conn):
        with self._lock:
            if self._pool_path == self.db_path:
                self._pool.put(conn)
                return
            self._created = max(0, self._created - 1)
        conn.close()

    @contextmanager
    def _connection(self):
        conn = self._acquire()
        try:
            yield conn
        finally:
            self._release(conn)

    # ----- public API -------------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return a list of dicts keyed by column name."""
        with self._connection() as conn:
            try:
                return _rows_to_dicts(conn.execute(sql, tuple(params)))
            except sqlite3.Error as exc:
                log_error("execute_query", f"{exc} | sql={sql}")
                raise DatabaseError("A database error occurred.") from exc

    def execute_update(self, sql, params=()):
        """Run a data-changing statement in autocommit mode and return the affected row count."""
        with self._connection() as conn:
            try:
                return conn.execute(sql, tuple(params)).rowcount
            except sqlite3.Error as exc:
                log_error("execute_update", f"{exc} | sql={sql}")
                raise DatabaseError("A database error occurred.") from exc

    @contextmanager
    def transaction(self):
        """Yield a Transaction; commit on success, roll back on any exception."""
        with self._connection() as conn:
            try:
                conn.execute("BEGIN IMMEDIATE")
            except sqlite3.Error as exc:
                log_error("begin_transaction", str(exc))
                raise DatabaseError("The database is busy. Please try again.") from exc
            tx = Transaction(conn)
            try:
                yield tx
            except BaseException:
                _rollback(conn)
                raise
            else:
                try:
                    conn.execute("COMMIT")
                except sqlite3.Error as exc:
                    log_error("commit", str(exc))
                    _rollback(conn)
                    raise DatabaseError("Could not save changes. Please try again.") from exc

    def test_connection(self):
        """Open a new connection to the current database file and check it responds."""
        conn = None
        try:
            conn = self._connect(self.db_path)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def create_tables(self):
        """Create the PRD tables if missing and ensure a default administrator exists."""
        with self.transaction() as tx:
            for statement in SCHEMA_STATEMENTS:
                tx.update(statement)
            admins = tx.query("SELECT COUNT(*) AS n FROM user WHERE IsAdmin = 1")[0]["n"]
            if admins == 0:
                tx.update(
                    "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin) VALUES (?, ?, ?, 1)",
                    (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
                tx.update("UPDATE user SET IsAdmin = 1 WHERE StudentId = ?", (DEFAULT_ADMIN_ID,))
                log_system_event(
                    "default_admin",
                    f"Ensured default administrator account '{DEFAULT_ADMIN_ID}' exists",
                )


db_manager = DatabaseManager()


def init_database():
    """Check connectivity, create tables and print their structure. Returns True on success."""
    print(f"Database file: {db_manager.db_path}")
    if not db_manager.test_connection():
        print("[Error] Cannot connect to the database. Check the file path and permissions.")
        return False
    print("[OK] Database connection established.")
    try:
        db_manager.create_tables()
    except DatabaseError as exc:
        print(f"[Error] Table initialisation failed: {exc}")
        return False
    for table in TABLE_NAMES:
        try:
            columns = db_manager.execute_query(f"PRAGMA table_info({table})")
        except DatabaseError as exc:
            print(f"[Error] Table '{table}' is not accessible: {exc}")
            return False
        print(f"[OK] Table '{table}' is accessible. Structure:")
        for column in columns:
            key = "PK" if column["pk"] else ""
            print(f"      {column['name']:<14} {column['type']:<12} {key}")
    log_system_event("database_init", f"Database initialised at {db_manager.db_path}")
    return True


try:
    db_manager.create_tables()
except DatabaseError:
    # Reported later by init_database(); importing the module must never crash.
    pass
