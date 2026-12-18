"""SQLite database access layer with a connection pool, transactions and schema setup."""
import contextlib
import os
import queue
import sqlite3
import threading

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


class DatabaseError(Exception):
    """Raised when a database operation fails."""


class BusinessError(Exception):
    """Raised inside a transaction to abort it with a user-facing message."""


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
        NumStorage INTEGER DEFAULT 0 CHECK (NumStorage >= 0),
        NumCanBorrow INTEGER DEFAULT 0 CHECK (NumCanBorrow >= 0),
        NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        StudentId CHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId)
    )
    """,
)


class Transaction:
    """Helper handed out by DatabaseManager.transaction()."""

    def __init__(self, conn):
        self._conn = conn

    def query(self, sql, params=()):
        return [dict(row) for row in self._conn.execute(sql, tuple(params)).fetchall()]

    def one(self, sql, params=()):
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def update(self, sql, params=()):
        return self._conn.execute(sql, tuple(params)).rowcount


class DatabaseManager:
    """Connection pool and query helpers for the SQLite database."""

    def __init__(self, db_path=None):
        self.db_path = db_path or FILE_PATHS["db_file"]
        self._lock = threading.Lock()
        self._pool = queue.Queue()
        self._created = 0
        self._max_size = DB_POOL_SIZE

    # ----- pool management -------------------------------------------------
    def _new_connection(self):
        conn = sqlite3.connect(
            self.db_path,
            timeout=DB_TIMEOUT_SECONDS,
            check_same_thread=False,
            isolation_level=None,  # explicit transaction control
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            pass
        with self._lock:
            if self._created < self._max_size:
                conn = self._new_connection()
                self._created += 1
                return conn
        try:
            return self._pool.get(timeout=DB_TIMEOUT_SECONDS)
        except queue.Empty as exc:
            raise DatabaseError("Timed out waiting for a database connection.") from exc

    def _release(self, conn, broken=False):
        if conn is None:
            return
        if broken:
            try:
                conn.close()
            except sqlite3.Error:
                pass
            with self._lock:
                self._created -= 1
        else:
            self._pool.put(conn)

    def close_all(self):
        """Close all pooled connections (used before restoring a backup and at exit)."""
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            with self._lock:
                self._created -= 1
            try:
                conn.close()
            except sqlite3.Error:
                pass

    # ----- public API ------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return a list of dicts (column name -> value)."""
        conn = None
        try:
            conn = self._acquire()
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            log_error("query", f"{type(exc).__name__}: {exc}")
            raise DatabaseError(str(exc)) from exc
        finally:
            self._release(conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement (auto-committed). Returns affected row count."""
        conn = None
        try:
            conn = self._acquire()
            return conn.execute(sql, tuple(params)).rowcount
        except sqlite3.Error as exc:
            log_error("update", f"{type(exc).__name__}: {exc}")
            raise DatabaseError(str(exc)) from exc
        finally:
            self._release(conn)

    @staticmethod
    def _rollback(conn):
        try:
            conn.execute("ROLLBACK")
            return True
        except sqlite3.Error:
            return False

    @contextlib.contextmanager
    def transaction(self):
        """Atomic transaction. Yields a Transaction helper; commits on success, rolls back on error."""
        conn = None
        broken = False
        try:
            conn = self._acquire()
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield Transaction(conn)
                conn.execute("COMMIT")
            except BaseException:
                broken = not self._rollback(conn)
                raise
        except sqlite3.Error as exc:
            log_error("transaction", f"{type(exc).__name__}: {exc}")
            raise DatabaseError(str(exc)) from exc
        finally:
            self._release(conn, broken)

    def test_connection(self):
        """Open a new connection to the current db_path and check it responds."""
        try:
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except sqlite3.Error as exc:
            log_error("test_connection", str(exc))
            return False

    def check_tables(self, tables=("user", "book", "user_book")):
        """Return {table_name: bool} indicating whether each table is accessible."""
        status = {}
        for table in tables:
            try:
                self.execute_query(f"SELECT COUNT(*) AS c FROM {table}")
                status[table] = True
            except DatabaseError:
                status[table] = False
        return status

    def describe_table(self, table):
        """Return column descriptions (PRAGMA table_info) for a table."""
        try:
            return self.execute_query(f"PRAGMA table_info({table})")
        except DatabaseError:
            return []


db_manager = DatabaseManager()


def init_database():
    """Create the user, book and user_book tables if missing and seed the default administrator."""
    seeded = False
    try:
        os.makedirs(os.path.dirname(db_manager.db_path) or ".", exist_ok=True)
        with db_manager.transaction() as tx:
            for statement in SCHEMA_STATEMENTS:
                tx.update(statement)
            count = tx.one("SELECT COUNT(*) AS c FROM user")["c"]
            if count == 0:
                tx.update(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
                seeded = True
        log_system_event("init_database", "schema verified")
        if seeded:
            print(f"Default administrator created: ID '{DEFAULT_ADMIN_ID}', password "
                  f"'{DEFAULT_ADMIN_PASSWORD}'. Please change it after the first login.")
        return True
    except (OSError, DatabaseError) as exc:
        log_error("init_database", str(exc))
        print(f"Database initialization failed: {exc}")
        return False


init_database()
