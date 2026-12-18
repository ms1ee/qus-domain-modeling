"""SQLite access layer: connection pooling, transactions and schema setup."""
import contextlib
import queue
import sqlite3
import threading

from config.settings import CONNECTION_POOL_SIZE, FILE_PATHS
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Friendly database error that is safe to show to end users."""


SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(30) PRIMARY KEY,
        Name VARCHAR(20) NOT NULL,
        Password VARCHAR(32) NOT NULL,
        IsAdmin INTEGER DEFAULT 0 CHECK (IsAdmin IN (0, 1)),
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
        NumStorage INTEGER DEFAULT 0 CHECK (NumStorage >= 0),
        NumCanBorrow INTEGER DEFAULT 0 CHECK (NumCanBorrow >= 0),
        NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        CHECK (NumCanBorrow <= NumStorage),
        CHECK (NumBookinged <= NumStorage)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        LoanId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId VARCHAR(30) NOT NULL,
        BookId CHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (StudentId) REFERENCES user (StudentId),
        FOREIGN KEY (BookId) REFERENCES book (BookId)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId)",
)

TABLE_NAMES = ("user", "book", "user_book")


def _friendly_message(exc):
    """Translate a sqlite3 exception into a message without internal details."""
    text = str(exc).lower()
    if "locked" in text or "busy" in text:
        return "The database is busy. Please try again in a moment."
    if "unique" in text:
        return "This record already exists."
    if "foreign key" in text:
        return "The referenced record does not exist."
    if "constraint" in text:
        return "The data violates a business rule."
    if "no such table" in text:
        return "The database schema is missing. Restart the system to initialize it."
    if "unable to open" in text:
        return "Unable to open the database file. Check the path and permissions."
    return "A database error occurred. The operation was not completed."


class DatabaseManager:
    """Manages a pool of SQLite connections and provides safe query helpers."""

    def __init__(self, db_path=None, pool_size=CONNECTION_POOL_SIZE):
        self._db_path = db_path or FILE_PATHS["db_file"]
        self._pool_size = pool_size
        self._pool = queue.Queue(maxsize=pool_size)
        self._write_lock = threading.RLock()

    @property
    def db_path(self):
        return self._db_path

    @db_path.setter
    def db_path(self, value):
        self.close_all()
        self._db_path = value

    def _open_connection(self):
        conn = sqlite3.connect(
            self._db_path, timeout=10, check_same_thread=False, isolation_level=None
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            return self._open_connection()

    def _release(self, conn):
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            conn.close()

    def close_all(self):
        """Close every pooled connection (used on shutdown and before restores)."""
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
        """Run a SELECT statement and return rows as a list of dictionaries."""
        conn = None
        try:
            conn = self._acquire()
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            log_error("query", f"{exc} | sql={sql}")
            raise DatabaseError(_friendly_message(exc)) from exc
        finally:
            if conn is not None:
                self._release(conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement and return the affected row count."""
        conn = None
        with self._write_lock:
            try:
                conn = self._acquire()
                cursor = conn.execute(sql, tuple(params))
                return cursor.rowcount
            except sqlite3.Error as exc:
                log_error("update", f"{exc} | sql={sql}")
                raise DatabaseError(_friendly_message(exc)) from exc
            finally:
                if conn is not None:
                    self._release(conn)

    @contextlib.contextmanager
    def transaction(self):
        """Yield a connection inside a BEGIN IMMEDIATE transaction.

        The transaction is committed on success and rolled back on any error.
        Writes are serialized with a lock to avoid concurrency conflicts.
        """
        conn = None
        with self._write_lock:
            try:
                conn = self._acquire()
                conn.execute("BEGIN IMMEDIATE")
                yield conn
                conn.execute("COMMIT")
            except BaseException as exc:
                if conn is not None and conn.in_transaction:
                    try:
                        conn.execute("ROLLBACK")
                    except sqlite3.Error:
                        pass
                if isinstance(exc, sqlite3.Error):
                    log_error("transaction", str(exc))
                    raise DatabaseError(_friendly_message(exc)) from exc
                raise
            finally:
                if conn is not None:
                    self._release(conn)

    def create_schema(self):
        """Create the user, book and user_book tables if they are missing."""
        conn = None
        with self._write_lock:
            try:
                conn = self._acquire()
                for statement in SCHEMA_STATEMENTS:
                    conn.execute(statement)
            except sqlite3.Error as exc:
                log_error("schema", str(exc))
                raise DatabaseError(_friendly_message(exc)) from exc
            finally:
                if conn is not None:
                    self._release(conn)

    def get_table_info(self, table):
        """Return the column metadata of a known table."""
        if table not in TABLE_NAMES:
            raise DatabaseError("Unknown table requested.")
        return self.execute_query(f"PRAGMA table_info({table})")

    def test_connection(self):
        """Open a new connection to the current database file and verify it."""
        try:
            conn = sqlite3.connect(self._db_path, timeout=5)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except sqlite3.Error as exc:
            log_error("connection_test", str(exc))
            return False


db_manager = DatabaseManager()


def init_database():
    """Check the connection, create the schema and print the table structures."""
    print("-" * 64)
    print("Database initialization")
    print(f"Database file: {db_manager.db_path}")
    if not db_manager.test_connection():
        print("[ERROR] Could not connect to the database. Check the path and permissions.")
        return False
    print("[OK] Database connection established.")
    try:
        db_manager.create_schema()
    except DatabaseError as exc:
        print(f"[ERROR] {exc}")
        return False
    for table in TABLE_NAMES:
        try:
            columns = db_manager.get_table_info(table)
        except DatabaseError as exc:
            print(f"[ERROR] Table '{table}' is not accessible: {exc}")
            return False
        print(f"[OK] Table '{table}' is accessible. Structure:")
        for column in columns:
            flags = []
            if column["pk"]:
                flags.append("PRIMARY KEY")
            if column["notnull"]:
                flags.append("NOT NULL")
            print(f"       {column['name']:<14} {column['type'] or 'UNTYPED':<12} {' '.join(flags)}")
    print("Database initialized successfully.")
    print("-" * 64)
    log_system_event("database_init", f"path={db_manager.db_path}")
    return True


try:
    db_manager.create_schema()
except DatabaseError as _schema_exc:
    log_error("schema_import", str(_schema_exc))
