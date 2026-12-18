"""SQLite connection management, schema creation and query helpers.

Connections are pooled, every write runs inside a transaction, and all SQL
uses parameterized queries ("?" placeholders).
"""
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import FILE_PATHS, DB_POOL_SIZE
from utils.logger import log_error, log_system_event

TABLE_SCHEMAS = (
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
        LoanId INTEGER PRIMARY KEY AUTOINCREMENT,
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
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
)

TABLE_NAMES = ("user", "book", "user_book")


def fetch_all(conn, sql, params=()):
    """Run a SELECT on an open connection and return a list of dicts."""
    return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]


def fetch_one(conn, sql, params=()):
    """Run a SELECT on an open connection and return one dict or None."""
    row = conn.execute(sql, tuple(params)).fetchone()
    return dict(row) if row is not None else None


class DatabaseManager:
    def __init__(self, pool_size=DB_POOL_SIZE):
        self.db_path = FILE_PATHS["db_file"]
        self.pool_size = pool_size
        self._idle = []
        self._lock = threading.Lock()

    def _connect(self, path):
        conn = sqlite3.connect(path, timeout=10, check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    @staticmethod
    def _close_quietly(conn):
        try:
            conn.close()
        except sqlite3.Error:
            pass

    def _acquire(self):
        path = self.db_path
        conn = None
        with self._lock:
            while self._idle and conn is None:
                idle_path, idle_conn = self._idle.pop()
                if idle_path == path:
                    conn = idle_conn
                else:
                    self._close_quietly(idle_conn)
        if conn is None:
            conn = self._connect(path)
        return path, conn

    def _release(self, path, conn):
        keep = False
        with self._lock:
            if path == self.db_path and len(self._idle) < self.pool_size:
                self._idle.append((path, conn))
                keep = True
        if not keep:
            self._close_quietly(conn)

    def close_all(self):
        """Close every pooled connection."""
        with self._lock:
            idle, self._idle = self._idle, []
        for _, conn in idle:
            self._close_quietly(conn)

    def create_tables(self):
        """Create the user, book and user_book tables if they are missing."""
        path = conn = None
        try:
            path, conn = self._acquire()
            for statement in TABLE_SCHEMAS:
                conn.execute(statement)
            return True
        except sqlite3.Error as exc:
            log_error("create tables", str(exc))
            return False
        finally:
            if conn is not None:
                self._release(path, conn)

    def get_table_structure(self, table):
        """Return the column information of a known table."""
        if table not in TABLE_NAMES:
            return []
        return self.execute_query(f"PRAGMA table_info({table})")

    def test_connection(self):
        """Open a new connection to the current database file and run a trivial query."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path, timeout=5)
            conn.execute("SELECT 1").fetchone()
            return True
        except sqlite3.Error as exc:
            log_error("database connection", str(exc))
            return False
        finally:
            if conn is not None:
                self._close_quietly(conn)

    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dicts keyed by column name.

        On database errors the error is logged and an empty list is returned.
        """
        path = conn = None
        try:
            path, conn = self._acquire()
            cursor = conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as exc:
            log_error("database query", f"{exc} | SQL: {sql}")
            return []
        finally:
            if conn is not None:
                self._release(path, conn)

    def execute_update(self, sql, params=()):
        """Run a single write statement in its own transaction.

        Returns the number of affected rows, or -1 when the statement failed.
        """
        path = conn = None
        try:
            path, conn = self._acquire()
            conn.execute("BEGIN IMMEDIATE")
            try:
                cursor = conn.execute(sql, tuple(params))
                conn.execute("COMMIT")
                return cursor.rowcount
            except sqlite3.Error:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
        except sqlite3.Error as exc:
            log_error("database update", f"{exc} | SQL: {sql}")
            return -1
        finally:
            if conn is not None:
                self._release(path, conn)

    @contextmanager
    def transaction(self):
        """Yield a connection inside an immediate transaction.

        The transaction is committed when the block finishes normally and rolled
        back when an exception escapes the block. The exception is re-raised.
        """
        path, conn = self._acquire()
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
            self._release(path, conn)


db_manager = DatabaseManager()
db_manager.create_tables()


def init_database():
    """Check the connection, ensure the tables exist and print the table structures."""
    print(f"\n[Database] Database file: {db_manager.db_path}")
    if not db_manager.test_connection():
        print("[Database] Connection FAILED. Check the database file path and permissions.")
        log_system_event("database init", "connection failed")
        return False
    if not db_manager.create_tables():
        print("[Database] Could not create the database tables.")
        log_system_event("database init", "table creation failed")
        return False

    all_ok = True
    for table in TABLE_NAMES:
        rows = db_manager.execute_query(f"SELECT COUNT(*) AS cnt FROM {table}")
        if not rows:
            print(f"[Database] Table '{table}': NOT accessible")
            all_ok = False
            continue
        print(f"[Database] Table '{table}': OK ({rows[0]['cnt']} records)")
        for column in db_manager.get_table_structure(table):
            pk = " PRIMARY KEY" if column.get("pk") else ""
            print(f"           - {column['name']} {column['type']}{pk}")
    status = "OK" if all_ok else "with errors"
    print(f"[Database] Initialization status: {status}\n")
    log_system_event("database init", f"status={status}")
    return all_ok
