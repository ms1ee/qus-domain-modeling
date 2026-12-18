"""Database access layer: pooled SQLite connections, transactions and schema setup."""
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import DB_POOL_SIZE, DEFAULT_ADMIN, FILE_PATHS
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

TABLE_NAMES = ("user", "book", "user_book")

SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,
        Name VARCHAR(20) NOT NULL,
        Password VARCHAR(32) NOT NULL,
        IsAdmin INT DEFAULT 0,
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
        NumStorage INT DEFAULT 0,
        NumCanBorrow INT DEFAULT 0,
        NumBookinged INT DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    """CREATE TABLE IF NOT EXISTS user_book (
        StudentId CHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INT DEFAULT 0,
        BookingState INT DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
)


class DatabaseError(Exception):
    """Raised when a database operation cannot be completed."""


class DatabaseManager:
    """Manages a pool of SQLite connections and provides query helpers."""

    def __init__(self, db_path, pool_size=DB_POOL_SIZE):
        self.db_path = db_path
        self.pool_size = pool_size
        self._pool = queue.Queue(maxsize=pool_size)
        self._pool_path = db_path
        self._lock = threading.RLock()

    # ----- connection pool -------------------------------------------------
    def _open_connection(self, path):
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            conn = sqlite3.connect(
                path, timeout=10, check_same_thread=False, isolation_level=None
            )
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            return conn
        except (sqlite3.Error, OSError) as exc:
            log_error("db_connect", str(exc))
            raise DatabaseError(
                "Unable to connect to the database. Check the database file and permissions."
            ) from exc

    def _checkout(self):
        with self._lock:
            if self._pool_path != self.db_path:
                self._drain_pool()
                self._pool_path = self.db_path
            try:
                return self._pool.get_nowait()
            except queue.Empty:
                pass
        return self._open_connection(self.db_path)

    def _checkin(self, conn):
        with self._lock:
            try:
                self._pool.put_nowait(conn)
                return
            except queue.Full:
                pass
        self._close_quietly(conn)

    @staticmethod
    def _close_quietly(conn):
        try:
            conn.close()
        except sqlite3.Error:
            pass

    def _drain_pool(self):
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            self._close_quietly(conn)

    def close_all(self):
        """Close every pooled connection to prevent leaks."""
        with self._lock:
            self._drain_pool()

    # ----- statement helpers -----------------------------------------------
    def _fetch(self, conn, sql, params):
        try:
            cursor = conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as exc:
            log_error("sql_query", str(exc))
            raise DatabaseError("A database query failed. Please try again.") from exc

    def _write(self, conn, sql, params):
        try:
            cursor = conn.execute(sql, tuple(params))
            return cursor.rowcount
        except sqlite3.Error as exc:
            log_error("sql_update", str(exc))
            raise DatabaseError("A database update failed. Please try again.") from exc

    def execute_query(self, sql, params=()):
        """Run a SELECT statement with '?' placeholders; return a list of dicts."""
        conn = self._checkout()
        try:
            return self._fetch(conn, sql, params)
        finally:
            self._checkin(conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE in autocommit mode; return the affected row count."""
        conn = self._checkout()
        try:
            return self._write(conn, sql, params)
        finally:
            self._checkin(conn)

    def query_on(self, conn, sql, params=()):
        """Run a SELECT on a connection that belongs to an open transaction."""
        return self._fetch(conn, sql, params)

    def update_on(self, conn, sql, params=()):
        """Run a write on a connection that belongs to an open transaction."""
        return self._write(conn, sql, params)

    @staticmethod
    def _rollback(conn):
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    @contextmanager
    def transaction(self):
        """Context manager that yields a connection inside a transaction (ACID)."""
        conn = self._checkout()
        try:
            try:
                conn.execute("BEGIN IMMEDIATE")
            except sqlite3.Error as exc:
                log_error("transaction_begin", str(exc))
                raise DatabaseError("Could not start a database transaction. Please try again.") from exc
            try:
                yield conn
            except BaseException:
                self._rollback(conn)
                raise
            try:
                conn.execute("COMMIT")
            except sqlite3.Error as exc:
                self._rollback(conn)
                log_error("transaction_commit", str(exc))
                raise DatabaseError("Could not save changes. No data was modified.") from exc
        finally:
            self._checkin(conn)

    def test_connection(self):
        """Open a new connection to the current database file. Returns True on success."""
        try:
            directory = os.path.dirname(os.path.abspath(self.db_path))
            os.makedirs(directory, exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=10)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", str(exc))
            return False


db_manager = DatabaseManager(FILE_PATHS["db_file"])


def _create_tables():
    with db_manager.transaction() as conn:
        for statement in SCHEMA_STATEMENTS:
            db_manager.update_on(conn, statement)


def _seed_default_admin():
    admins = db_manager.execute_query("SELECT StudentId FROM user WHERE IsAdmin = 1 LIMIT 1")
    if admins:
        return
    db_manager.execute_update(
        "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
        (
            DEFAULT_ADMIN["student_id"],
            DEFAULT_ADMIN["name"],
            encryptor.md5_hash(DEFAULT_ADMIN["password"]),
        ),
    )
    log_system_event("default_admin_created", f"student_id={DEFAULT_ADMIN['student_id']}")


def ensure_schema():
    """Create the PRD tables if missing and seed the default administrator."""
    try:
        _create_tables()
        _seed_default_admin()
        return True
    except DatabaseError:
        return False


def init_database():
    """Check the connection, ensure tables exist and print the table structures."""
    print("Connecting to database...")
    print(f"  Database file: {db_manager.db_path}")
    if not db_manager.test_connection():
        print("  [ERROR] Could not connect to the database. Check the file path and permissions.")
        return False
    print("  [OK] Database connection established.")
    if not ensure_schema():
        print("  [ERROR] Could not create or verify the database tables. See logs/system.log.")
        return False
    for table in TABLE_NAMES:
        try:
            columns = db_manager.execute_query(f"PRAGMA table_info({table})")
        except DatabaseError as exc:
            print(f"  [ERROR] Table '{table}' is not accessible: {exc}")
            return False
        print(f"  [OK] Table '{table}' is accessible. Structure:")
        for column in columns:
            flags = []
            if column["pk"]:
                flags.append("PRIMARY KEY")
            if column["notnull"]:
                flags.append("NOT NULL")
            if column["dflt_value"] is not None:
                flags.append(f"DEFAULT {column['dflt_value']}")
            column_type = column["type"] or "TEXT"
            print(f"      {column['name']:<14} {column_type:<14} {' '.join(flags)}")
    print("Database initialized successfully.")
    return True


ensure_schema()
