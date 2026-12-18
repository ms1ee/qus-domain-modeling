"""SQLite connection pool, ACID transactions and schema management."""

import os
import sqlite3
import threading
from contextlib import contextmanager

from config.database import DATABASE_CONFIG
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Raised for any database failure. The message is safe to show to users."""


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
        StudentId CHAR(20) NOT NULL,
        BookId CHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId),
        FOREIGN KEY (StudentId) REFERENCES user (StudentId),
        FOREIGN KEY (BookId) REFERENCES book (BookId)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_user_book_queue ON user_book (BookId, BookingState)",
)

TABLE_NAMES = ("user", "book", "user_book")
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"


class DatabaseManager:
    """Manages a small pool of SQLite connections and transactions."""

    def __init__(self, db_path, pool_size=5, timeout=10.0):
        self.db_path = db_path
        self.pool_size = pool_size
        self.timeout = timeout
        self._mutex = threading.RLock()
        self._pool = []  # list of (path, connection)

    # ------------------------------------------------------------------ pool
    def _open_connection(self, path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        conn = sqlite3.connect(
            path,
            timeout=self.timeout,
            check_same_thread=False,
            isolation_level=None,  # autocommit; transactions are explicit
        )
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
        with self._mutex:
            while self._pool:
                item = self._pool.pop()
                if item[0] == path:
                    return item
                self._close_quietly(item[1])
        return (path, self._open_connection(path))

    def _release(self, item):
        path, conn = item
        with self._mutex:
            if path == self.db_path and len(self._pool) < self.pool_size:
                self._pool.append(item)
                return
        self._close_quietly(conn)

    @contextmanager
    def connection(self):
        """Borrow a pooled connection and always return it to the pool."""
        try:
            item = self._acquire()
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_CONNECT", str(exc))
            raise DatabaseError(
                "Cannot connect to the database. Check the database file and permissions."
            ) from exc
        try:
            yield item[1]
        finally:
            self._release(item)

    def close_all(self):
        """Close every pooled connection."""
        with self._mutex:
            for _, conn in self._pool:
                self._close_quietly(conn)
            self._pool = []

    # --------------------------------------------------------------- helpers
    @staticmethod
    def fetch(conn, sql, params=()):
        """Run a SELECT on an existing connection and return dict rows."""
        cursor = conn.execute(sql, tuple(params))
        try:
            return [dict(row) for row in cursor.fetchall()]
        finally:
            cursor.close()

    @staticmethod
    def write(conn, sql, params=()):
        """Run a write statement on an existing connection; return rowcount."""
        cursor = conn.execute(sql, tuple(params))
        try:
            return cursor.rowcount
        finally:
            cursor.close()

    @staticmethod
    def _handle_sql_error(operation, sql, exc):
        log_error(operation, f"{exc} | sql={sql}")
        raise DatabaseError("A database error occurred. The operation was not completed.") from exc

    @staticmethod
    def _rollback(conn):
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    # ------------------------------------------------------------ public API
    def execute_query(self, sql, params=()):
        """Run a SELECT with '?' placeholders and return a list of dict rows."""
        try:
            with self.connection() as conn:
                return self.fetch(conn, sql, params)
        except sqlite3.Error as exc:
            self._handle_sql_error("QUERY", sql, exc)

    def execute_update(self, sql, params=()):
        """Run a single write statement (auto-committed); return affected rows."""
        try:
            with self.connection() as conn:
                return self.write(conn, sql, params)
        except sqlite3.Error as exc:
            self._handle_sql_error("UPDATE", sql, exc)

    @contextmanager
    def transaction(self):
        """Atomic block using BEGIN IMMEDIATE to take the write lock up-front."""
        with self.connection() as conn:
            try:
                conn.execute("BEGIN IMMEDIATE")
            except sqlite3.Error as exc:
                self._handle_sql_error("TRANSACTION_BEGIN", "BEGIN IMMEDIATE", exc)
            try:
                yield conn
            except sqlite3.Error as exc:
                self._rollback(conn)
                self._handle_sql_error("TRANSACTION", "body", exc)
            except BaseException:
                self._rollback(conn)
                raise
            try:
                conn.execute("COMMIT")
            except sqlite3.Error as exc:
                self._rollback(conn)
                self._handle_sql_error("TRANSACTION_COMMIT", "COMMIT", exc)

    def test_connection(self):
        """Open a new connection to db_path and run a trivial query."""
        conn = None
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=self.timeout)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_TEST", str(exc))
            return False
        finally:
            if conn is not None:
                self._close_quietly(conn)

    def initialize_schema(self):
        """Create the PRD tables when missing and ensure a default administrator exists."""
        created = False
        try:
            with self.transaction() as conn:
                for statement in SCHEMA_STATEMENTS:
                    conn.execute(statement)
                admins = self.fetch(conn, "SELECT COUNT(*) AS total FROM user WHERE IsAdmin = 1")
                if admins[0]["total"] == 0:
                    existing = self.fetch(
                        conn, "SELECT StudentId FROM user WHERE StudentId = ?", (DEFAULT_ADMIN_ID,)
                    )
                    if not existing:
                        self.write(
                            conn,
                            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) "
                            "VALUES (?, ?, ?, 1, NULL)",
                            (DEFAULT_ADMIN_ID, "Administrator",
                             encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                        )
                        created = True
        except DatabaseError as exc:
            print(f"[DB] Initialization failed: {exc}")
            return False
        if created:
            log_system_event("DB_INIT", "default administrator account created")
            print(f"[DB] Default administrator created: ID '{DEFAULT_ADMIN_ID}', "
                  f"password '{DEFAULT_ADMIN_PASSWORD}'. Change it after the first login.")
        return True

    def report_status(self):
        """Print connection status and the structure of the PRD tables."""
        ok = self.test_connection()
        print(f"[DB] Database file : {self.db_path}")
        print(f"[DB] Connection    : {'OK' if ok else 'FAILED'}")
        if not ok:
            return False
        for table in TABLE_NAMES:
            try:
                columns = self.execute_query(f"PRAGMA table_info({table})")
                total = self.execute_query(f"SELECT COUNT(*) AS total FROM {table}")[0]["total"]
            except DatabaseError as exc:
                print(f"[DB] Table '{table}': unavailable ({exc})")
                ok = False
                continue
            print(f"[DB] Table '{table}' ({total} row(s)):")
            for column in columns:
                flags = " PRIMARY KEY" if column["pk"] else ""
                print(f"       - {column['name']:<14} {(column['type'] or 'TEXT'):<14}{flags}")
        return ok


db_manager = DatabaseManager(
    db_path=DATABASE_CONFIG["sqlite_path"],
    pool_size=DATABASE_CONFIG["pool_size"],
    timeout=DATABASE_CONFIG["timeout"],
)


def init_database():
    """Create the tables if they are missing. Returns True on success."""
    return db_manager.initialize_schema()


# Importing this module makes sure the PRD tables exist.
init_database()
