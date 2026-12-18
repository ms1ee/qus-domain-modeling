"""SQLite-backed database access with a connection pool, transactions and schema management."""
import contextlib
import os
import queue
import sqlite3
import threading

from config.settings import DATABASE_CONFIG, DEFAULT_ADMIN
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

REQUIRED_TABLES = ("user", "book", "user_book")

# SQLite does not support "ON UPDATE CURRENT_TIMESTAMP" or COMMENT clauses; the
# update timestamps are therefore maintained explicitly by the service layer.
SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,
        Name VARCHAR(20) NOT NULL,
        Password VARCHAR(32) NOT NULL,
        IsAdmin INT DEFAULT 0,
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
        NumStorage INT DEFAULT 0,
        NumCanBorrow INT DEFAULT 0,
        NumBookinged INT DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        StudentId CHAR(20) NOT NULL,
        BookId CHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState BIT(1) DEFAULT 0,
        BookingState INT DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId),
        FOREIGN KEY (StudentId) REFERENCES user (StudentId),
        FOREIGN KEY (BookId) REFERENCES book (BookId)
    )
    """,
)


class DatabaseError(Exception):
    """Raised when a database operation fails."""


def fetch_dicts(conn, sql, params=()):
    """Run a query on an open connection and return the rows as dictionaries."""
    return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]


def _safe_rollback(conn):
    try:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
    except sqlite3.Error:
        pass


class DatabaseManager:
    def __init__(self, db_path=None, pool_size=None, timeout=None):
        self.db_path = db_path or DATABASE_CONFIG["db_file"]
        self.pool_size = pool_size or DATABASE_CONFIG["pool_size"]
        self.timeout = timeout or DATABASE_CONFIG["timeout"]
        self._pool = queue.Queue()
        self._pool_path = None
        self._created = 0
        self._pool_lock = threading.Lock()
        self._write_lock = threading.RLock()

    # ----- connection pool -------------------------------------------------
    def _open_connection(self):
        os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        conn = sqlite3.connect(
            self.db_path,
            timeout=self.timeout,
            check_same_thread=False,
            isolation_level=None,  # autocommit; explicit BEGIN for transactions
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _close_idle_locked(self):
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass
        self._created = 0

    def _acquire(self):
        with self._pool_lock:
            if self._pool_path != self.db_path:
                self._close_idle_locked()
                self._pool_path = self.db_path
            try:
                return self._pool.get_nowait()
            except queue.Empty:
                pass
            if self._created < self.pool_size:
                conn = self._open_connection()
                self._created += 1
                return conn
        return self._pool.get(timeout=self.timeout)

    def _checkout(self):
        try:
            return self._acquire()
        except (sqlite3.Error, queue.Empty, OSError) as exc:
            log_error("database_connection", str(exc))
            raise DatabaseError(f"Cannot connect to the database: {exc}") from exc

    def _release(self, conn):
        if conn is not None:
            self._pool.put(conn)

    def close_all(self):
        with self._pool_lock:
            self._close_idle_locked()

    # ----- public API ------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return a list of dictionaries."""
        conn = self._checkout()
        try:
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            log_error("database_query", f"{exc} | sql={' '.join(sql.split())[:200]}")
            raise DatabaseError(f"Query failed: {exc}") from exc
        finally:
            self._release(conn)

    def execute_update(self, sql, params=()):
        """Run a single modifying statement (autocommit). Returns the affected row count."""
        with self._write_lock:
            conn = self._checkout()
            try:
                cursor = conn.execute(sql, tuple(params))
                return cursor.rowcount
            except sqlite3.Error as exc:
                log_error("database_update", f"{exc} | sql={' '.join(sql.split())[:200]}")
                raise DatabaseError(f"Update failed: {exc}") from exc
            finally:
                self._release(conn)

    @contextlib.contextmanager
    def transaction(self):
        """Context manager yielding a connection inside an exclusive transaction."""
        with self._write_lock:
            conn = self._checkout()
            try:
                conn.execute("BEGIN IMMEDIATE")
                try:
                    yield conn
                    conn.execute("COMMIT")
                except BaseException:
                    _safe_rollback(conn)
                    raise
            finally:
                self._release(conn)

    def get_table_info(self, table_name):
        if table_name not in REQUIRED_TABLES:
            raise ValueError(f"Unknown table: {table_name}")
        return self.execute_query(f"PRAGMA table_info({table_name})")

    def test_connection(self):
        """Open a new connection to the current database file and run a trivial query."""
        try:
            conn = sqlite3.connect(self.db_path, timeout=self.timeout)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("connection_test", str(exc))
            return False

    def backup_to(self, target_path):
        """Copy the whole database to target_path using the SQLite backup API."""
        with self._write_lock:
            os.makedirs(os.path.dirname(os.path.abspath(target_path)), exist_ok=True)
            source = sqlite3.connect(self.db_path, timeout=self.timeout)
            try:
                target = sqlite3.connect(target_path)
                try:
                    source.backup(target)
                finally:
                    target.close()
            finally:
                source.close()
        return True

    def restore_from(self, backup_path):
        """Overwrite the current database with the contents of backup_path."""
        with self._write_lock:
            source = sqlite3.connect(backup_path, timeout=self.timeout)
            try:
                target = sqlite3.connect(self.db_path, timeout=self.timeout)
                try:
                    source.backup(target)
                finally:
                    target.close()
            finally:
                source.close()
        return True


db_manager = DatabaseManager()


def init_database(report=False):
    """Create the PRD tables if they are missing and ensure a default administrator exists."""
    ok = False
    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            admin_count = conn.execute(
                "SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1"
            ).fetchone()["cnt"]
            if admin_count == 0:
                conn.execute(
                    "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin) VALUES (?, ?, ?, 1)",
                    (
                        DEFAULT_ADMIN["student_id"],
                        DEFAULT_ADMIN["name"],
                        encryptor.md5_hash(DEFAULT_ADMIN["password"]),
                    ),
                )
                log_system_event("default_admin", "default administrator account created")
        ok = True
    except (DatabaseError, sqlite3.Error, OSError) as exc:
        log_error("init_database", str(exc))
        if report:
            print(f"[Database] Initialization failed: {exc}")
    if report:
        _print_status(ok)
    return ok


def _print_status(ok):
    print("[Database] Mode: SQLite")
    print(f"[Database] File: {db_manager.db_path}")
    print(f"[Database] Connection: {'OK' if db_manager.test_connection() else 'FAILED'}")
    if not ok:
        return
    for table in REQUIRED_TABLES:
        try:
            columns = db_manager.get_table_info(table)
            count = db_manager.execute_query(f"SELECT COUNT(*) AS cnt FROM {table}")[0]["cnt"]
            print(f"[Database] Table '{table}' accessible, {count} record(s). Structure:")
            for column in columns:
                pk_flag = " PRIMARY KEY" if column["pk"] else ""
                print(f"    - {column['name']} {column['type']}{pk_flag}")
        except DatabaseError as exc:
            print(f"[Database] Table '{table}' error: {exc}")


init_database(report=False)
