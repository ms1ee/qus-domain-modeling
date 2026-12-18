"""SQLite database access layer: connection pool, transactions, schema setup."""

import contextlib
import os
import queue
import sqlite3
import threading

from config.database_mode import db_mode_manager
from config.settings import DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, DEFAULT_ADMIN_PASSWORD
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

FRIENDLY_DB_ERROR = (
    "A database error occurred. Please try again later. "
    "Details have been written to the system log."
)

TABLE_NAMES = ("user", "book", "user_book", "circulation_log")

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
        NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        StudentId CHAR(10) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS circulation_log (
        LogId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId CHAR(10) NOT NULL,
        BookId CHAR(30) NOT NULL,
        Action VARCHAR(10) NOT NULL,
        EventTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
)


class DatabaseError(Exception):
    """Raised for any database failure. The message is safe to show to users."""


def _rows_to_dicts(rows):
    return [dict(row) for row in rows]


class DatabaseManager:
    POOL_SIZE = 5

    def __init__(self, db_path=None):
        self._pool = queue.Queue(maxsize=self.POOL_SIZE)
        self._write_lock = threading.RLock()
        self._db_path = db_path or db_mode_manager.get_db_file()

    # ----- database path ---------------------------------------------------
    @property
    def db_path(self):
        return self._db_path

    @db_path.setter
    def db_path(self, path):
        # Pooled connections point at the old file, so discard them whenever the path changes.
        if path != getattr(self, "_db_path", None):
            self.close_all()
        self._db_path = path

    # ----- connection pool -------------------------------------------------
    def _file_identity(self):
        """(device, inode) of the database file, or None if it does not exist."""
        try:
            st = os.stat(self._db_path)
            return (st.st_dev, st.st_ino)
        except OSError:
            return None

    def _create_connection(self):
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(
                self.db_path, timeout=10, check_same_thread=False, isolation_level=None
            )
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            return conn
        except (sqlite3.Error, OSError) as exc:
            log_error("connect", f"cannot open database {self.db_path}: {exc}")
            raise DatabaseError(FRIENDLY_DB_ERROR) from exc

    @staticmethod
    def _close_quietly(conn):
        try:
            conn.close()
        except sqlite3.Error:
            pass

    def _acquire(self):
        """Return (connection, file identity). Pooled connections for a replaced or
        deleted database file are discarded so no stale data is ever read or written."""
        current = self._file_identity()
        while True:
            try:
                conn, ident = self._pool.get_nowait()
            except queue.Empty:
                break
            if current is not None and ident == current:
                return conn, ident
            self._close_quietly(conn)
        conn = self._create_connection()
        return conn, self._file_identity()

    def _release(self, conn, ident):
        try:
            self._pool.put_nowait((conn, ident))
        except queue.Full:
            self._close_quietly(conn)

    @contextlib.contextmanager
    def connection(self):
        conn, ident = self._acquire()
        try:
            yield conn
        finally:
            self._release(conn, ident)

    def close_all(self):
        while True:
            try:
                conn, _ = self._pool.get_nowait()
            except queue.Empty:
                break
            self._close_quietly(conn)

    def set_db_path(self, path):
        self.db_path = path

    # ----- simple statements ----------------------------------------------
    def execute_query(self, sql, params=()):
        with self.connection() as conn:
            try:
                return _rows_to_dicts(conn.execute(sql, tuple(params)).fetchall())
            except sqlite3.Error as exc:
                log_error("query", f"{exc} | sql={sql}")
                raise DatabaseError(FRIENDLY_DB_ERROR) from exc

    def execute_update(self, sql, params=()):
        with self._write_lock:
            with self.connection() as conn:
                try:
                    return conn.execute(sql, tuple(params)).rowcount
                except sqlite3.Error as exc:
                    log_error("update", f"{exc} | sql={sql}")
                    raise DatabaseError(FRIENDLY_DB_ERROR) from exc

    # ----- transactions ----------------------------------------------------
    @staticmethod
    def _rollback(conn):
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    @contextlib.contextmanager
    def transaction(self):
        """Serialised write transaction. Commits on success, rolls back on any exception."""
        with self._write_lock:
            with self.connection() as conn:
                try:
                    conn.execute("BEGIN IMMEDIATE")
                except sqlite3.Error as exc:
                    log_error("transaction", f"BEGIN failed: {exc}")
                    raise DatabaseError(FRIENDLY_DB_ERROR) from exc
                try:
                    yield conn
                    conn.execute("COMMIT")
                except sqlite3.Error as exc:
                    self._rollback(conn)
                    log_error("transaction", f"rolled back: {exc}")
                    raise DatabaseError(FRIENDLY_DB_ERROR) from exc
                except BaseException:
                    self._rollback(conn)
                    raise

    @staticmethod
    def tx_query(conn, sql, params=()):
        try:
            return _rows_to_dicts(conn.execute(sql, tuple(params)).fetchall())
        except sqlite3.Error as exc:
            log_error("tx_query", f"{exc} | sql={sql}")
            raise DatabaseError(FRIENDLY_DB_ERROR) from exc

    @staticmethod
    def tx_update(conn, sql, params=()):
        try:
            return conn.execute(sql, tuple(params)).rowcount
        except sqlite3.Error as exc:
            log_error("tx_update", f"{exc} | sql={sql}")
            raise DatabaseError(FRIENDLY_DB_ERROR) from exc

    # ----- diagnostics and schema -----------------------------------------
    def test_connection(self):
        """Open a new connection to db_path and run a trivial query."""
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=5)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", str(exc))
            return False

    def initialize_schema(self):
        with self.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            exists = conn.execute(
                "SELECT 1 FROM user WHERE StudentId = ?", (DEFAULT_ADMIN_ID,)
            ).fetchone()
            if exists is None:
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
                log_system_event("INIT", "default administrator account created")

    def describe_table(self, table):
        if table not in TABLE_NAMES:
            raise ValueError("Unknown table name")
        return self.execute_query(f"PRAGMA table_info({table})")


db_manager = DatabaseManager()

try:
    db_manager.initialize_schema()
except DatabaseError:
    pass  # The problem is reported again by init_database().


def init_database():
    """Check the connection, create missing tables and print the table structures."""
    print("Checking database connection...")
    print(f"Database mode : {db_mode_manager.current_mode}")
    print(f"Database file : {db_manager.db_path}")
    if not db_manager.test_connection():
        print("Database connection: FAILED. Check the file location and permissions.")
        return False
    try:
        db_manager.initialize_schema()
        for table in TABLE_NAMES:
            columns = db_manager.describe_table(table)
            print(f"\nTable '{table}' ({len(columns)} columns):")
            for col in columns:
                flags = []
                if col["pk"]:
                    flags.append("PRIMARY KEY")
                if col["notnull"]:
                    flags.append("NOT NULL")
                print(f"  - {col['name']:<14} {(col['type'] or 'TEXT'):<14} {' '.join(flags)}")
    except DatabaseError as exc:
        print(f"Database initialisation failed: {exc}")
        return False
    print("\nDatabase connection: OK. User, book and circulation tables are accessible.")
    log_system_event("DB_INIT", f"database ready at {db_manager.db_path}")
    return True
