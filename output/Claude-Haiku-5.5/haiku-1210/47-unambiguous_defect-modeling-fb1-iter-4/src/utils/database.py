"""SQLite access layer: connection pool, transactions and schema initialization.

The PRD tables (user, book, user_book) are created for whichever database file is
in use. The default administrator account is NOT created on import; it is created by
init_database(), which the program calls at startup.
Query rows are Record objects: dict subclasses that also allow attribute access
(for example row.studentId, row.name, row.bookName, row.author).

Inventory model:
  NumStorage   - copies currently on the shelf (stock quantity)
  NumCanBorrow - copies available for loan (kept equal to NumStorage)
  NumBookinged - reservations in the queue (must not exceed total copies = shelf + on loan)
"""
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, DEFAULT_ADMIN_PASSWORD,
                             FILE_PATHS)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

POOL_SIZE = 5

TABLE_STATEMENTS = [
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
        NumCanBorrow INTEGER DEFAULT 0 CHECK (NumCanBorrow >= 0 AND NumCanBorrow <= NumStorage),
        NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    """CREATE TABLE IF NOT EXISTS user_book (
        StudentId CHAR(20) NOT NULL,
        BookId CHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId),
        FOREIGN KEY (StudentId) REFERENCES user (StudentId) ON DELETE CASCADE,
        FOREIGN KEY (BookId) REFERENCES book (BookId) ON DELETE CASCADE
    )""",
]

INDEX_STATEMENTS = [
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId, BookingState)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId, BorrowState)",
]


class Record(dict):
    """A database row usable both as a dict (row["Name"]) and as an object (row.name)."""

    _ALIASES = {"author": "auth"}

    def _find_key(self, name):
        if name in self:
            return name
        lowered = name.lower()
        for key in self.keys():
            if key.lower() == lowered:
                return key
        alias = self._ALIASES.get(lowered)
        if alias:
            for key in self.keys():
                if key.lower() == alias:
                    return key
        return None

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        key = self._find_key(name)
        if key is None:
            raise AttributeError(f"Record has no field '{name}'")
        return self[key]


def fetch_one_in(conn, sql, params=()):
    """Run a query on an open connection and return one row as a Record (or None)."""
    row = conn.execute(sql, tuple(params)).fetchone()
    return Record(row) if row is not None else None


def fetch_all_in(conn, sql, params=()):
    """Run a query on an open connection and return all rows as Records."""
    return [Record(row) for row in conn.execute(sql, tuple(params)).fetchall()]


class DatabaseManager:
    def __init__(self, db_path=None):
        self.db_path = db_path or FILE_PATHS["database"]
        self._pool = queue.Queue(maxsize=POOL_SIZE)

    def _ensure_directory(self, path):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)

    def _create_schema(self, conn):
        """Create the PRD tables and indexes in the given (autocommit) connection."""
        for statement in TABLE_STATEMENTS + INDEX_STATEMENTS:
            conn.execute(statement)

    def _connect(self, path):
        self._ensure_directory(path)
        conn = sqlite3.connect(path, timeout=10, check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            self._create_schema(conn)
        except sqlite3.Error:
            conn.close()
            raise
        return conn

    def _acquire(self):
        """Return a (path, connection) entry from the pool or open a new one."""
        path = self.db_path
        while True:
            try:
                pooled_path, conn = self._pool.get_nowait()
            except queue.Empty:
                return path, self._connect(path)
            if pooled_path == path and os.path.exists(path):
                return pooled_path, conn
            conn.close()

    def _release(self, entry):
        path, conn = entry
        if path != self.db_path:
            conn.close()
            return
        try:
            self._pool.put_nowait((path, conn))
        except queue.Full:
            conn.close()

    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return a list of Record rows. Returns [] on error."""
        entry = None
        try:
            entry = self._acquire()
            cursor = entry[1].execute(sql, tuple(params))
            rows = [Record(row) for row in cursor.fetchall()]
            cursor.close()
            return rows
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_QUERY", str(exc))
            return []
        finally:
            if entry is not None:
                self._release(entry)

    def execute_update(self, sql, params=()):
        """Run a write statement in autocommit mode. Returns affected rows, or -1 on error."""
        entry = None
        try:
            entry = self._acquire()
            cursor = entry[1].execute(sql, tuple(params))
            return cursor.rowcount
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_UPDATE", str(exc))
            return -1
        finally:
            if entry is not None:
                self._release(entry)

    @contextmanager
    def transaction(self):
        """Yield a connection inside BEGIN IMMEDIATE ... COMMIT; rolls back on any exception."""
        entry = self._acquire()
        conn = entry[1]
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
            if conn.in_transaction:
                conn.execute("COMMIT")
        finally:
            try:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            self._release(entry)

    def test_connection(self):
        """Open a new connection to the current database file and run a trivial query."""
        try:
            self._ensure_directory(self.db_path)
            conn = sqlite3.connect(self.db_path, timeout=5)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_CONNECT", str(exc))
            return False

    def init_tables(self):
        """Create the user, book and user_book tables if they are missing."""
        conn = None
        try:
            conn = self._connect(self.db_path)
            self._create_schema(conn)
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_INIT", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def ensure_default_admin(self):
        """Create the default administrator account if no administrator exists."""
        conn = None
        try:
            conn = self._connect(self.db_path)
            admin_count = conn.execute("SELECT COUNT(*) FROM user WHERE IsAdmin = 1").fetchone()[0]
            if admin_count == 0:
                conn.execute(
                    "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) "
                    "VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
                log_system_event("DB_INIT", "default administrator account created; change its password")
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_INIT", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def close_all(self):
        while True:
            try:
                _, conn = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass


db_manager = DatabaseManager()

try:
    db_manager.init_tables()
except Exception as _exc:  # keep importing even if the database is unavailable
    log_error("DB_INIT", repr(_exc))


def init_database():
    """Report connection status, ensure the tables and default admin exist, and print the structure."""
    print(f"[DB] Database file: {db_manager.db_path}")
    if not db_manager.test_connection():
        print("[DB] ERROR: Unable to connect to the database. Check the path and permissions.")
        return False
    print("[DB] Connection OK (SQLite).")
    if not db_manager.init_tables():
        print("[DB] ERROR: Failed to create or verify the tables.")
        return False
    if not db_manager.ensure_default_admin():
        print("[DB] ERROR: Failed to verify the administrator account.")
        return False
    for table in ("user", "book", "user_book"):
        columns = db_manager.execute_query(f"PRAGMA table_info({table})")
        if not columns:
            print(f"[DB] ERROR: table '{table}' is not accessible.")
            return False
        print(f"[DB] Table '{table}':")
        for col in columns:
            flags = []
            if col["pk"]:
                flags.append("PRIMARY KEY")
            if col["notnull"]:
                flags.append("NOT NULL")
            print(f"       - {col['name']} {col['type']} {' '.join(flags)}".rstrip())
    print("[DB] Database initialized successfully.")
    return True
