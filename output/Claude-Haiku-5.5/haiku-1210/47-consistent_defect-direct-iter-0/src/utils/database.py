"""SQLite access layer: connection pooling, parameterised queries and transactions."""
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import (DB_POOL_SIZE, DEFAULT_ADMIN_ID, DEFAULT_ADMIN_PASSWORD,
                             FILE_PATHS, ensure_directories)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

TABLE_NAMES = ("user", "book", "user_book")

# user_book uses an autoincrement RecordId so that the same student may hold
# several loan records (up to two copies) of the same book over time.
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
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId CHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
)


def fetch_all(conn, sql, params=()):
    """Run a SELECT on an open connection and return a list of dicts."""
    return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]


def fetch_one(conn, sql, params=()):
    """Run a SELECT on an open connection and return the first row as a dict or None."""
    rows = fetch_all(conn, sql, params)
    return rows[0] if rows else None


def fetch_count(conn, sql, params=()):
    """Run a COUNT query (column aliased as c) and return an int."""
    row = fetch_one(conn, sql, params)
    if row is None or row.get("c") is None:
        return 0
    return int(row["c"])


class DatabaseManager:
    """Manages a pool of SQLite connections and provides query/transaction helpers."""

    def __init__(self, db_path, pool_size=DB_POOL_SIZE):
        self.db_path = db_path
        self._pool_size = pool_size
        self._pool = queue.Queue(maxsize=pool_size)
        self._write_lock = threading.RLock()
        self._state_lock = threading.Lock()

    # ----- connection pool -------------------------------------------------
    def _create_connection(self):
        conn = sqlite3.connect(self.db_path, timeout=10, check_same_thread=False)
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
            try:
                conn.close()
            except sqlite3.Error:
                pass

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

    def set_db_path(self, path):
        """Point the manager at another database file, closing pooled connections first."""
        with self._state_lock:
            self.close_all()
            self.db_path = path

    # ----- public API ------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Execute a SELECT statement and return rows as a list of dicts ([] on error)."""
        conn = None
        try:
            conn = self._acquire()
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            log_error("execute_query", f"{exc} | SQL: {sql}")
            return []
        finally:
            if conn is not None:
                self._release(conn)

    def execute_update(self, sql, params=()):
        """Execute a write statement in its own transaction. Returns affected rows or -1 on error."""
        conn = None
        try:
            with self._write_lock:
                conn = self._acquire()
                try:
                    cursor = conn.execute(sql, tuple(params))
                    conn.commit()
                    return cursor.rowcount
                except sqlite3.Error:
                    conn.rollback()
                    raise
        except sqlite3.Error as exc:
            log_error("execute_update", f"{exc} | SQL: {sql}")
            return -1
        finally:
            if conn is not None:
                self._release(conn)

    @contextmanager
    def transaction(self):
        """Context manager yielding a connection inside an IMMEDIATE transaction.

        Commits on normal exit and rolls back on any exception. Writes are serialised
        with a lock to avoid concurrency conflicts.
        """
        with self._write_lock:
            conn = self._acquire()
            try:
                conn.execute("BEGIN IMMEDIATE")
                yield conn
                conn.commit()
            except BaseException:
                try:
                    conn.rollback()
                except sqlite3.Error:
                    pass
                raise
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


db_manager = DatabaseManager(FILE_PATHS["db_file"])


def init_database():
    """Create the PRD tables if they are missing and ensure a default administrator exists."""
    ensure_directories()
    if not db_manager.test_connection():
        print("Error: cannot connect to the database. Check the database path and permissions.")
        return False
    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            admin = fetch_one(conn, "SELECT StudentId FROM user WHERE IsAdmin = 1 LIMIT 1")
            if admin is None:
                conn.execute(
                    "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) "
                    "VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, "Administrator", encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
                print(f"Default administrator created: ID '{DEFAULT_ADMIN_ID}' "
                      f"(please change the default password).")
    except sqlite3.Error as exc:
        log_error("init_database", str(exc))
        print("Error: database initialisation failed. See logs/system.log for details.")
        return False
    log_system_event("database_init", f"tables ready in {db_manager.db_path}")
    return True


def check_tables_accessible():
    """Return a dict mapping each PRD table name to True when it can be queried."""
    result = {}
    for table in TABLE_NAMES:
        result[table] = bool(db_manager.execute_query(f"SELECT COUNT(*) AS c FROM {table}"))
    return result


def describe_tables():
    """Return human-readable lines describing the structure of the PRD tables."""
    lines = []
    for table in TABLE_NAMES:
        lines.append(f"Table '{table}':")
        columns = db_manager.execute_query(f"PRAGMA table_info({table})")
        if not columns:
            lines.append("    (structure unavailable)")
            continue
        for col in columns:
            flags = []
            if col.get("pk"):
                flags.append("PRIMARY KEY")
            if col.get("notnull"):
                flags.append("NOT NULL")
            if col.get("dflt_value") is not None:
                flags.append(f"DEFAULT {col['dflt_value']}")
            lines.append(f"    {col['name']:<14} {str(col['type']):<14} {' '.join(flags)}".rstrip())
    return lines


try:
    init_database()
except Exception as _exc:  # noqa: BLE001
    log_error("init_database", str(_exc))
