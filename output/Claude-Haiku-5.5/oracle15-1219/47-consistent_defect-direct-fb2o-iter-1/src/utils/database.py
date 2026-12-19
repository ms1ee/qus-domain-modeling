"""SQLite database access: connection pool, transactions, schema creation and diagnostics.

Foreign-key enforcement is not enabled: per the PRD, borrowing is identified by the student
ID entered and does not require a registered account, so loans may reference student IDs
that are not in the user table. Consistency is enforced by the service-layer checks.

Pooled connections are tied to the database file they were opened for. If db_path changes
or the file is replaced, stale connections are discarded automatically.
"""
import contextlib
import os
import queue
import sqlite3
import threading

from config.settings import DB_POOL_SIZE, DEFAULT_ADMIN_ID, DEFAULT_ADMIN_PASSWORD, FILE_PATHS
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

PRD_TABLES = ("user", "book", "user_book")


class DatabaseError(Exception):
    """A database failure carrying a user-friendly message."""


SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,
        Name VARCHAR(20) NOT NULL,
        Password VARCHAR(32) NOT NULL,
        IsAdmin INT DEFAULT 0 CHECK (IsAdmin IN (0, 1)),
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
        NumStorage INT DEFAULT 0 CHECK (NumStorage >= 0),
        NumCanBorrow INT DEFAULT 0 CHECK (NumCanBorrow >= 0 AND NumCanBorrow <= NumStorage),
        NumBookinged INT DEFAULT 0 CHECK (NumBookinged >= 0 AND NumBookinged <= NumStorage),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        LoanId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId CHAR(20) NOT NULL,
        BookId CHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INT DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INT DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
    """
    CREATE TRIGGER IF NOT EXISTS trg_user_update AFTER UPDATE ON user
    BEGIN
        UPDATE user SET UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = NEW.StudentId;
    END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS trg_book_update AFTER UPDATE ON book
    BEGIN
        UPDATE book SET UpdateTime = CURRENT_TIMESTAMP WHERE BookId = NEW.BookId;
    END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS trg_user_book_update AFTER UPDATE ON user_book
    BEGIN
        UPDATE user_book SET UpdateTime = CURRENT_TIMESTAMP WHERE LoanId = NEW.LoanId;
    END
    """,
)


def _file_identity(path):
    """Identity of the database file (path and inode) used to validate pooled connections."""
    try:
        return path, os.stat(path).st_ino
    except OSError:
        return path, None


def _safe_close(conn):
    try:
        conn.close()
    except sqlite3.Error:
        pass


class DatabaseManager:
    """Thread-safe SQLite access with a small connection pool.

    Connections run in autocommit mode; transaction() issues explicit BEGIN/COMMIT.
    """

    def __init__(self, db_path=None, pool_size=DB_POOL_SIZE):
        self.db_path = db_path or FILE_PATHS["sqlite_db"]
        self._pool = queue.Queue(maxsize=max(1, pool_size))
        self.write_lock = threading.RLock()

    # ----- connection pool -----
    def _open_connection(self):
        conn = sqlite3.connect(self.db_path, timeout=10, check_same_thread=False,
                               isolation_level=None)
        conn.row_factory = sqlite3.Row
        return conn

    def _acquire(self):
        """Return (connection, identity). Pooled connections for another file are discarded."""
        identity = _file_identity(self.db_path)
        while True:
            try:
                stored, conn = self._pool.get_nowait()
            except queue.Empty:
                break
            if stored == identity:
                return conn, identity
            _safe_close(conn)
        return self._open_connection(), identity

    def _release(self, conn, identity):
        try:
            if conn.in_transaction:
                conn.rollback()
        except sqlite3.Error:
            _safe_close(conn)
            return
        if identity != _file_identity(self.db_path):
            _safe_close(conn)
            return
        try:
            self._pool.put_nowait((identity, conn))
        except queue.Full:
            _safe_close(conn)

    @contextlib.contextmanager
    def connection(self):
        """Borrow a pooled connection and return it afterwards."""
        try:
            conn, identity = self._acquire()
        except sqlite3.Error as exc:
            log_error("connection", str(exc))
            raise DatabaseError("Cannot connect to the database. Please check the database configuration.") from exc
        try:
            yield conn
        finally:
            self._release(conn, identity)

    def close_all(self):
        """Close every pooled connection (used before file replacement and at shutdown)."""
        while True:
            try:
                _, conn = self._pool.get_nowait()
            except queue.Empty:
                break
            _safe_close(conn)

    # ----- public API -----
    def execute_query(self, sql, params=()):
        """Run a SELECT with '?' placeholders and return a list of dicts."""
        try:
            with self.connection() as conn:
                rows = conn.execute(sql, tuple(params)).fetchall()
                return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            log_error("execute_query", f"{exc} | sql={sql}")
            raise DatabaseError("A database error occurred. Please try again.") from exc

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement. Returns the affected row count."""
        with self.write_lock:
            try:
                with self.connection() as conn:
                    return conn.execute(sql, tuple(params)).rowcount
            except sqlite3.Error as exc:
                log_error("execute_update", f"{exc} | sql={sql}")
                raise DatabaseError("A database error occurred. The change was not saved.") from exc

    @contextlib.contextmanager
    def transaction(self):
        """Atomic transaction. Yields a connection; commits on success, rolls back on error."""
        with self.write_lock:
            with self.connection() as conn:
                try:
                    conn.execute("BEGIN IMMEDIATE")
                    yield conn
                    conn.execute("COMMIT")
                except DatabaseError:
                    self._rollback(conn)
                    raise
                except sqlite3.Error as exc:
                    self._rollback(conn)
                    log_error("transaction", str(exc))
                    raise DatabaseError("A database error occurred. The change was not saved.") from exc
                except BaseException:
                    self._rollback(conn)
                    raise

    @staticmethod
    def _rollback(conn):
        try:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    def test_connection(self):
        """Open a new connection to db_path and run a trivial query."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path, timeout=5)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", f"{self.db_path}: {exc}")
            return False
        finally:
            if conn is not None:
                conn.close()

    def initialize_schema(self):
        """Create the PRD tables when missing and ensure a default administrator exists."""
        try:
            os.makedirs(os.path.dirname(self.db_path) or ".", exist_ok=True)
        except OSError as exc:
            raise DatabaseError(f"Cannot create the database directory: {exc}") from exc
        with self.write_lock:
            try:
                with self.connection() as conn:
                    for statement in SCHEMA_STATEMENTS:
                        conn.execute(statement)
                    count = conn.execute("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1").fetchone()["c"]
                    if count == 0:
                        conn.execute(
                            "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) "
                            "VALUES (?, ?, ?, 1, NULL)",
                            (DEFAULT_ADMIN_ID, "Administrator", encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                        )
                        log_system_event("DEFAULT_ADMIN",
                                         f"default administrator '{DEFAULT_ADMIN_ID}' created; change its password")
            except sqlite3.Error as exc:
                log_error("initialize_schema", str(exc))
                raise DatabaseError("Failed to create or verify the database tables.") from exc

    def get_table_structure(self, table_name):
        """Return the column description of a PRD table."""
        if table_name not in PRD_TABLES:
            raise ValueError(f"Unknown table: {table_name}")
        return self.execute_query(f"PRAGMA table_info({table_name})")


db_manager = DatabaseManager()

try:
    db_manager.initialize_schema()
except DatabaseError:
    pass  # The failure is logged and reported again by init_database().


def init_database():
    """Report the connection status and table structure. Returns True when everything is usable."""
    print("\n[Database initialization]")
    print("  Mode        : SQLite (Python sqlite3)")
    print(f"  Database    : {db_manager.db_path}")
    if not db_manager.test_connection():
        print("  Connection  : FAILED - cannot open the database file.")
        return False
    print("  Connection  : OK")
    try:
        db_manager.initialize_schema()
    except DatabaseError as exc:
        print(f"  Schema      : FAILED - {exc}")
        return False
    all_ok = True
    for table in PRD_TABLES:
        try:
            columns = db_manager.get_table_structure(table)
            count = db_manager.execute_query(f"SELECT COUNT(*) AS c FROM {table}")[0]["c"]
        except DatabaseError as exc:
            print(f"  Table '{table}': FAILED - {exc}")
            all_ok = False
            continue
        print(f"  Table '{table}' accessible, {count} record(s). Structure:")
        for col in columns:
            key = "PK" if col["pk"] else ""
            print(f"      {col['name']:<14} {(col['type'] or ''):<14} {key}")
    return all_ok
