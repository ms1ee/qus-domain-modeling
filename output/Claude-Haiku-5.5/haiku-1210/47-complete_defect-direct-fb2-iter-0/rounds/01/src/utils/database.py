"""SQLite database access: connection pooling, transactions and schema management."""
import contextlib
import sqlite3
import threading

from config import settings
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

SCHEMA_STATEMENTS = [
    """CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,
        Name VARCHAR(20) NOT NULL,
        Password VARCHAR(32) NOT NULL,
        IsAdmin INTEGER DEFAULT 0 CHECK (IsAdmin IN (0, 1)),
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
        NumStorage INTEGER DEFAULT 0 CHECK (NumStorage >= 0),
        NumCanBorrow INTEGER DEFAULT 0 CHECK (NumCanBorrow >= 0),
        NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    """CREATE TABLE IF NOT EXISTS user_book (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId CHAR(20) NOT NULL,
        BookId CHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (StudentId) REFERENCES user (StudentId),
        FOREIGN KEY (BookId) REFERENCES book (BookId)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId)",
]

TABLE_NAMES = ("user", "book", "user_book")


class Transaction:
    """A connection wrapper used inside an explicit transaction."""

    def __init__(self, connection):
        self._connection = connection

    def query(self, sql, params=()):
        cursor = self._connection.execute(sql, tuple(params))
        return [dict(row) for row in cursor.fetchall()]

    def update(self, sql, params=()):
        cursor = self._connection.execute(sql, tuple(params))
        return cursor.rowcount


class DatabaseManager:
    """Manages SQLite connections with a simple pool and transaction support."""

    def __init__(self, db_path, pool_size=settings.DB_POOL_SIZE):
        self.db_path = db_path
        self._pool_size = pool_size
        self._idle = []
        self._pool_lock = threading.Lock()
        self._transaction_lock = threading.RLock()

    def _open_connection(self):
        connection = sqlite3.connect(
            self.db_path, timeout=settings.DB_TIMEOUT_SECONDS, check_same_thread=False
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def _acquire(self):
        with self._pool_lock:
            if self._idle:
                return self._idle.pop()
        return self._open_connection()

    def _release(self, connection):
        try:
            if connection.in_transaction:
                connection.rollback()
        except sqlite3.Error:
            connection.close()
            return
        with self._pool_lock:
            if len(self._idle) < self._pool_size:
                self._idle.append(connection)
                return
        connection.close()

    @contextlib.contextmanager
    def get_connection(self):
        """Borrow a pooled connection and return it afterwards."""
        connection = self._acquire()
        try:
            yield connection
        finally:
            self._release(connection)

    def close_all(self):
        """Close all idle pooled connections."""
        with self._pool_lock:
            idle, self._idle = self._idle, []
        for connection in idle:
            try:
                connection.close()
            except sqlite3.Error:
                pass

    def execute_query(self, sql, params=()):
        """Run a SELECT statement. Returns a list of dicts; empty list on error."""
        try:
            with self.get_connection() as connection:
                cursor = connection.execute(sql, tuple(params))
                return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as exc:
            log_error("DB_QUERY", f"{exc}")
            return []

    def fetch_scalar(self, sql, params=()):
        """Return the first column of the first row, or None on error or no rows."""
        rows = self.execute_query(sql, params)
        if not rows:
            return None
        return next(iter(rows[0].values()))

    def execute_update(self, sql, params=()):
        """Run a write statement with autocommit. Returns True on success."""
        try:
            with self.get_connection() as connection:
                connection.execute(sql, tuple(params))
                connection.commit()
            return True
        except sqlite3.Error as exc:
            log_error("DB_UPDATE", f"{exc}")
            return False

    @contextlib.contextmanager
    def transaction(self):
        """Run several statements atomically using an immediate (write-locking) transaction."""
        with self._transaction_lock:
            with self.get_connection() as connection:
                connection.execute("BEGIN IMMEDIATE")
                try:
                    yield Transaction(connection)
                except BaseException:
                    connection.rollback()
                    raise
                else:
                    connection.commit()

    def test_connection(self):
        """Open a new connection to db_path and run a trivial query. Returns bool."""
        connection = None
        try:
            connection = sqlite3.connect(self.db_path, timeout=settings.DB_TIMEOUT_SECONDS)
            connection.execute("SELECT 1").fetchone()
            return True
        except sqlite3.Error as exc:
            log_error("DB_CONNECTION", f"{exc}")
            return False
        finally:
            if connection is not None:
                connection.close()

    def describe_tables(self):
        """Return a dict mapping each PRD table name to its column information."""
        result = {}
        for table in TABLE_NAMES:
            result[table] = self.execute_query(f"PRAGMA table_info({table})")
        return result


db_manager = DatabaseManager(settings.DB_PATH)


def create_schema():
    """Create the PRD tables if missing and make sure a default administrator exists."""
    with db_manager.transaction() as tx:
        for statement in SCHEMA_STATEMENTS:
            tx.update(statement)
    _ensure_default_admin()


def _ensure_default_admin():
    if db_manager.fetch_scalar("SELECT COUNT(*) FROM user WHERE IsAdmin = 1"):
        return
    if db_manager.fetch_scalar("SELECT COUNT(*) FROM user WHERE StudentId = ?",
                               (settings.DEFAULT_ADMIN_ID,)):
        return
    db_manager.execute_update(
        "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
        (settings.DEFAULT_ADMIN_ID, settings.DEFAULT_ADMIN_NAME,
         encryptor.md5_hash(settings.DEFAULT_ADMIN_PASSWORD)),
    )
    log_system_event("DB_INIT", "default administrator account created")


def init_database():
    """Check the connection, create tables and print the table structures. Returns bool."""
    settings.ensure_directories()
    print(f"Connecting to SQLite database: {db_manager.db_path}")
    if not db_manager.test_connection():
        print("Database connection FAILED. Check the database path and file permissions.")
        return False
    print("Database connection OK.")
    try:
        create_schema()
    except sqlite3.Error as exc:
        log_error("DB_INIT", f"{exc}")
        print("Failed to create database tables. See logs/system.log for details.")
        return False
    for table, columns in db_manager.describe_tables().items():
        print(f"Table '{table}' structure:")
        for column in columns:
            flags = []
            if column.get("pk"):
                flags.append("PRIMARY KEY")
            if column.get("notnull"):
                flags.append("NOT NULL")
            print(f"  - {column.get('name', ''):<14} {column.get('type', ''):<14} {' '.join(flags)}")
    print("Tables 'user', 'book' and 'user_book' are accessible.")
    log_system_event("DB_INIT", f"database ready at {db_manager.db_path}")
    return True


def _bootstrap():
    try:
        settings.ensure_directories()
        create_schema()
    except Exception as exc:  # noqa: BLE001 - import must never crash the program
        log_error("DB_BOOTSTRAP", f"{exc}")


_bootstrap()
