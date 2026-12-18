"""SQLite access layer: connection pool, parameterised queries, transactions and schema setup."""

import contextlib
import queue
import sqlite3
import threading

from config.settings import DB_POOL_SIZE, FILE_PATHS, ensure_directories
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Raised when a database operation fails."""


class BusinessRuleError(Exception):
    """Raised inside a transaction to roll it back and report a rule violation."""


REQUIRED_TABLES = ("user", "book", "user_book")

SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,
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
        NumCanBorrow INTEGER DEFAULT 0 CHECK (NumCanBorrow >= 0 AND NumCanBorrow <= NumStorage),
        NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0 AND NumBookinged <= NumStorage),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        Id INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId CHAR(20) NOT NULL REFERENCES user (StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book (BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId, BookId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId)",
)


class DatabaseManager:
    """Thread-safe SQLite access with a small connection pool."""

    def __init__(self, db_path, pool_size=DB_POOL_SIZE):
        self._db_path = db_path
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

    def _connect(self):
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
            return self._connect()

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
        """Run a SELECT with '?' placeholders. Returns a list of dicts keyed by column name."""
        conn = None
        try:
            conn = self._acquire()
            rows = conn.execute(sql, tuple(params)).fetchall()
            result = [dict(row) for row in rows]
            self._release(conn)
            conn = None
            return result
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_QUERY", f"{exc} | SQL: {' '.join(sql.split())}")
            raise DatabaseError(f"Database query failed: {exc}") from exc
        finally:
            if conn is not None:
                conn.close()

    def execute_update(self, sql, params=()):
        """Run a single INSERT/UPDATE/DELETE/DDL statement (autocommit). Returns the row count."""
        with self._write_lock:
            conn = None
            try:
                conn = self._acquire()
                cursor = conn.execute(sql, tuple(params))
                rowcount = cursor.rowcount
                self._release(conn)
                conn = None
                return rowcount
            except (sqlite3.Error, OSError) as exc:
                log_error("DB_UPDATE", f"{exc} | SQL: {' '.join(sql.split())}")
                raise DatabaseError(f"Database update failed: {exc}") from exc
            finally:
                if conn is not None:
                    conn.close()

    @contextlib.contextmanager
    def transaction(self):
        """Atomic write block. Yields a raw connection; commits on success, rolls back on error."""
        with self._write_lock:
            conn = self._acquire()
            ok = False
            try:
                conn.execute("BEGIN IMMEDIATE")
                yield conn
                conn.execute("COMMIT")
                ok = True
            except BaseException:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
            finally:
                if ok:
                    self._release(conn)
                else:
                    conn.close()

    def test_connection(self):
        """Open a new connection to db_path and run a trivial query. Returns True on success."""
        conn = None
        try:
            conn = sqlite3.connect(self._db_path, timeout=10)
            conn.execute("SELECT 1").fetchone()
            log_system_event("DB_CONNECT", f"Connection OK: {self._db_path}")
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_CONNECT", f"Connection failed: {exc}")
            return False
        finally:
            if conn is not None:
                conn.close()


db_manager = DatabaseManager(FILE_PATHS["database_file"])


def _create_schema(path):
    conn = sqlite3.connect(path, timeout=10)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        for statement in SCHEMA_STATEMENTS:
            conn.execute(statement)
        conn.commit()
    finally:
        conn.close()


def describe_tables():
    """Return a human-readable description of the PRD tables."""
    lines = ["  Table structures:"]
    for table in REQUIRED_TABLES:
        try:
            columns = db_manager.execute_query(f"PRAGMA table_info({table})")
        except DatabaseError as exc:
            lines.append(f"  [{table}] unavailable: {exc}")
            continue
        lines.append(f"  [{table}]")
        for col in columns:
            col_type = col["type"] or ""
            flags = []
            if col["notnull"]:
                flags.append("NOT NULL")
            if col["pk"]:
                flags.append("PRIMARY KEY")
            lines.append(f"    - {col['name']:<14} {col_type:<14} {' '.join(flags)}".rstrip())
    return "\n".join(lines)


def init_database():
    """Create directories and tables, verify access and print status. Returns True on success."""
    ensure_directories()
    if not db_manager.test_connection():
        print(f"[DB] Connection FAILED for database file: {db_manager.db_path}")
        return False
    try:
        _create_schema(db_manager.db_path)
        for table in REQUIRED_TABLES:
            db_manager.execute_query(f"SELECT COUNT(*) AS total FROM {table}")
    except (sqlite3.Error, DatabaseError, OSError) as exc:
        log_error("DB_INIT", str(exc))
        print(f"[DB] Initialisation FAILED: {exc}")
        return False
    print(f"[DB] Connection OK (SQLite): {db_manager.db_path}")
    print("[DB] User, book and circulation tables are accessible.")
    print(describe_tables())
    return True


def _bootstrap():
    try:
        ensure_directories()
        _create_schema(db_manager.db_path)
    except (sqlite3.Error, OSError) as exc:
        log_error("DB_BOOTSTRAP", str(exc))


_bootstrap()
