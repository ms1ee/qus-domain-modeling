"""SQLite database access layer with a path-aware connection pool and transactions."""
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import DB_POOL_SIZE, FILE_PATHS
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

FRIENDLY_DB_ERROR = "A database error occurred. Please try again later."
TABLE_NAMES = ("user", "book", "user_book")

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS user (
    StudentId VARCHAR(20) PRIMARY KEY,
    Name VARCHAR(20) NOT NULL,
    Password VARCHAR(32) NOT NULL,
    IsAdmin INTEGER DEFAULT 0,
    tel VARCHAR(30),
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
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
);
CREATE TABLE IF NOT EXISTS user_book (
    RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
    StudentId VARCHAR(20) NOT NULL REFERENCES user(StudentId),
    BookId CHAR(30) NOT NULL REFERENCES book(BookId),
    BorrowTime DATE NOT NULL,
    ReturnTime DATE,
    BorrowState INTEGER DEFAULT 0,
    BookingState INTEGER DEFAULT 0,
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId, BorrowState);
CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId, BookingState);
"""


class DatabaseError(Exception):
    """Raised when a database operation fails. The message is safe to show users."""


class DatabaseManager:
    """Thread-safe SQLite access with pooled connections and explicit transactions.

    Pool items are (path, connection) tuples. A pooled connection is only reused
    when its path equals the current db_path; otherwise it is closed.
    """

    def __init__(self, db_path, pool_size=DB_POOL_SIZE):
        self.db_path = db_path
        self._pool_size = max(1, int(pool_size))
        self._pool = queue.Queue(maxsize=self._pool_size)
        self._lock = threading.Lock()

    # ----- connection management -------------------------------------
    def _connect(self, path):
        conn = sqlite3.connect(
            path,
            timeout=10,
            check_same_thread=False,
            isolation_level=None,  # explicit transaction control
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript(SCHEMA_SQL)
        return conn

    @staticmethod
    def _close_conn(conn):
        try:
            conn.close()
        except sqlite3.Error:
            pass

    def _acquire(self):
        """Return a (path, connection) item for the current db_path."""
        path = self.db_path
        while True:
            try:
                item = self._pool.get_nowait()
            except queue.Empty:
                break
            if item[0] == path:
                return item
            self._close_conn(item[1])
        return (path, self._connect(path))

    def _release(self, item):
        try:
            self._pool.put_nowait(item)
        except queue.Full:
            self._close_conn(item[1])

    def _rollback(self, conn):
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    def close_all(self):
        """Close all pooled connections."""
        while True:
            try:
                item = self._pool.get_nowait()
            except queue.Empty:
                break
            self._close_conn(item[1])

    def reconfigure(self, db_path):
        """Point the manager at a different database file, resetting the pool."""
        with self._lock:
            self.close_all()
            self.db_path = db_path

    # ----- query helpers ---------------------------------------------
    def _run(self, sql, params, fetch):
        item = None
        try:
            item = self._acquire()
            cursor = item[1].execute(sql, tuple(params))
            if fetch:
                return [dict(row) for row in cursor.fetchall()]
            return cursor.rowcount
        except sqlite3.Error as exc:
            log_error("sql", f"{exc} | sql={sql.strip()[:120]}")
            raise DatabaseError(FRIENDLY_DB_ERROR) from exc
        finally:
            if item is not None:
                self._release(item)

    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return a list of dict rows."""
        return self._run(sql, params, True)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement and return the affected row count."""
        return self._run(sql, params, False)

    @contextmanager
    def transaction(self):
        """Run a block inside a write transaction (BEGIN IMMEDIATE ... COMMIT/ROLLBACK).

        The yielded object is a sqlite3 connection for use within the block.
        """
        item = None
        try:
            item = self._acquire()
            conn = item[1]
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
                conn.execute("COMMIT")
            except BaseException:
                self._rollback(conn)
                raise
        except sqlite3.Error as exc:
            log_error("transaction", str(exc))
            raise DatabaseError(FRIENDLY_DB_ERROR) from exc
        finally:
            if item is not None:
                self._release(item)

    # ----- diagnostics and schema ------------------------------------
    def test_connection(self):
        """Open a new connection to db_path and run a trivial query."""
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

    def ensure_schema(self):
        """Create the user, book and user_book tables if missing. Returns bool."""
        conn = None
        try:
            conn = self._connect(self.db_path)
            admins = conn.execute("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1").fetchone()["c"]
            if admins == 0:
                conn.execute(
                    "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) "
                    "VALUES (?, ?, ?, 1, NULL)",
                    ("admin", "Administrator", encryptor.md5_hash("admin123")),
                )
                log_system_event("DB_INIT", "default administrator 'admin' created")
            return True
        except sqlite3.Error as exc:
            log_error("ensure_schema", str(exc))
            return False
        finally:
            if conn is not None:
                self._close_conn(conn)

    def describe_tables(self):
        """Return {table_name: [column info dicts]} for the PRD tables."""
        result = {}
        conn = None
        try:
            conn = self._connect(self.db_path)
            for table in TABLE_NAMES:
                columns = conn.execute(f"PRAGMA table_info({table})").fetchall()
                result[table] = [dict(col) for col in columns]
        except sqlite3.Error as exc:
            log_error("describe_tables", str(exc))
        finally:
            if conn is not None:
                self._close_conn(conn)
        return result


db_manager = DatabaseManager(FILE_PATHS["database"])
db_manager.ensure_schema()


def init_database():
    """Report connection status, ensure tables exist, and display their structure."""
    print("=== Database initialization ===")
    print(f"Database file: {db_manager.db_path}")
    if not db_manager.test_connection():
        print("Error: could not connect to the database. Check the file path and permissions.")
        return False
    print("Connection status: OK")
    if not db_manager.ensure_schema():
        print("Error: could not create the database tables.")
        return False
    structure = db_manager.describe_tables()
    if not structure:
        print("Error: could not read the table structure.")
        return False
    for table, columns in structure.items():
        print(f"\nTable '{table}':")
        for col in columns:
            flags = []
            if col["pk"]:
                flags.append("PRIMARY KEY")
            if col["notnull"]:
                flags.append("NOT NULL")
            print(f"    {col['name']:<14} {col['type'] or 'ANY':<14} {' '.join(flags)}")
    print("\nInitialization complete.")
    return True
