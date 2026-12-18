"""SQLite connection pool, schema creation and transaction helpers."""
import contextlib
import os
import queue
import sqlite3
import threading

from config import settings
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Database failure whose message is safe to show to end users."""


class BusinessError(Exception):
    """Business rule violation raised inside a transaction; causes a rollback."""


TABLE_NAMES = ("user", "book", "user_book")

SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,
        Name VARCHAR(20) NOT NULL,
        Password VARCHAR(32) NOT NULL,
        IsAdmin INT DEFAULT 0 CHECK (IsAdmin IN (0, 1)),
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
        NumStorage INT DEFAULT 0 CHECK (NumStorage >= 0),
        NumCanBorrow INT DEFAULT 0 CHECK (NumCanBorrow >= 0),
        NumBookinged INT DEFAULT 0 CHECK (NumBookinged >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    """CREATE TABLE IF NOT EXISTS user_book (
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId CHAR(10) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(6) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INT DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
)


class Transaction:
    """Wrapper handed to code running inside DatabaseManager.transaction()."""

    def __init__(self, connection):
        self._connection = connection

    def query(self, sql, params=()):
        cursor = self._connection.execute(sql, tuple(params))
        try:
            return [dict(row) for row in cursor.fetchall()]
        finally:
            cursor.close()

    def update(self, sql, params=()):
        cursor = self._connection.execute(sql, tuple(params))
        try:
            return cursor.rowcount
        finally:
            cursor.close()


class DatabaseManager:
    """Manages a pool of SQLite connections with parameterized query helpers."""

    def __init__(self, db_path):
        self.db_path = db_path
        self._pool = queue.Queue(maxsize=settings.POOL_SIZE)
        self._write_lock = threading.RLock()

    # ----- connection handling -------------------------------------------
    def _open_connection(self):
        directory = os.path.dirname(os.path.abspath(self.db_path))
        os.makedirs(directory, exist_ok=True)
        connection = sqlite3.connect(
            self.db_path,
            timeout=settings.DB_TIMEOUT_SECONDS,
            check_same_thread=False,
            isolation_level=None,  # explicit transaction control
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def get_connection(self):
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            pass
        try:
            return self._open_connection()
        except (sqlite3.Error, OSError) as exc:
            log_error("connect", f"Cannot open database {self.db_path}: {exc}")
            raise DatabaseError(
                "Cannot connect to the database. Check the database file and its permissions."
            ) from exc

    def release_connection(self, connection):
        if connection is None:
            return
        try:
            self._pool.put_nowait(connection)
        except queue.Full:
            connection.close()

    def reset_pool(self):
        """Close all pooled connections (used when the database path changes)."""
        while True:
            try:
                connection = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                connection.close()
            except sqlite3.Error:
                pass

    def test_connection(self):
        """Open a brand-new connection to db_path and run a trivial query."""
        connection = None
        try:
            connection = self._open_connection()
            connection.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", f"{self.db_path}: {exc}")
            return False
        finally:
            if connection is not None:
                connection.close()

    @staticmethod
    def _friendly_message(exc):
        if isinstance(exc, sqlite3.IntegrityError):
            return "The operation violates a data constraint (duplicate or missing reference)."
        if isinstance(exc, sqlite3.OperationalError) and "locked" in str(exc).lower():
            return "The database is busy. Please try again shortly."
        return "A database error occurred. Please try again later."

    @staticmethod
    def _rollback(connection):
        if connection is None:
            return
        try:
            connection.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    # ----- public query API ----------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dict rows."""
        connection = None
        try:
            connection = self.get_connection()
            cursor = connection.execute(sql, tuple(params))
            try:
                return [dict(row) for row in cursor.fetchall()]
            finally:
                cursor.close()
        except sqlite3.Error as exc:
            log_error("execute_query", f"{exc} | sql={sql}")
            raise DatabaseError(self._friendly_message(exc)) from exc
        finally:
            self.release_connection(connection)

    def execute_update(self, sql, params=()):
        """Run a single INSERT/UPDATE/DELETE in autocommit mode. Returns the affected row count."""
        connection = None
        try:
            with self._write_lock:
                connection = self.get_connection()
                cursor = connection.execute(sql, tuple(params))
                try:
                    return cursor.rowcount
                finally:
                    cursor.close()
        except sqlite3.Error as exc:
            log_error("execute_update", f"{exc} | sql={sql}")
            raise DatabaseError(self._friendly_message(exc)) from exc
        finally:
            self.release_connection(connection)

    @contextlib.contextmanager
    def transaction(self):
        """Atomic block. Commits on success, rolls back on any exception."""
        with self._write_lock:
            connection = None
            try:
                connection = self.get_connection()
                connection.execute("BEGIN IMMEDIATE")
                try:
                    yield Transaction(connection)
                except BaseException:
                    self._rollback(connection)
                    raise
                connection.execute("COMMIT")
            except sqlite3.Error as exc:
                self._rollback(connection)
                log_error("transaction", str(exc))
                raise DatabaseError(self._friendly_message(exc)) from exc
            finally:
                self.release_connection(connection)

    # ----- schema and inspection -----------------------------------------
    def init_schema(self):
        connection = None
        try:
            connection = self.get_connection()
            with self._write_lock:
                for statement in SCHEMA_STATEMENTS:
                    connection.execute(statement)
        except sqlite3.Error as exc:
            log_error("init_schema", str(exc))
            raise DatabaseError("Could not create the database tables.") from exc
        finally:
            self.release_connection(connection)

    def describe_table(self, table_name):
        if table_name not in TABLE_NAMES:
            raise ValueError(f"Unknown table: {table_name}")
        return self.execute_query(f"PRAGMA table_info({table_name})")

    # ----- backup and restore --------------------------------------------
    def copy_to(self, target_path):
        """Create a consistent copy of the live database at target_path."""
        with self._write_lock:
            source = None
            target = None
            try:
                source = sqlite3.connect(self.db_path, timeout=settings.DB_TIMEOUT_SECONDS)
                target = sqlite3.connect(target_path)
                source.backup(target)
            except sqlite3.Error as exc:
                log_error("backup", str(exc))
                raise DatabaseError("The backup could not be created.") from exc
            finally:
                if target is not None:
                    target.close()
                if source is not None:
                    source.close()

    def restore_from(self, source_path):
        """Replace the live database with the contents of a backup file."""
        with self._write_lock:
            source = None
            target = None
            try:
                source = sqlite3.connect(source_path, timeout=settings.DB_TIMEOUT_SECONDS)
                tables = {row[0] for row in source.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'")}
                if not {"user", "book"}.issubset(tables):
                    raise DatabaseError("The selected file is not a library database backup.")
                target = sqlite3.connect(self.db_path, timeout=settings.DB_TIMEOUT_SECONDS)
                source.backup(target)
            except sqlite3.Error as exc:
                log_error("restore", str(exc))
                raise DatabaseError("The selected file could not be read as a SQLite database.") from exc
            finally:
                if target is not None:
                    target.close()
                if source is not None:
                    source.close()


db_manager = DatabaseManager(settings.DB_PATH)


def init_database(verbose=True):
    """Create the PRD tables if missing and seed the default administrator when no users exist."""
    try:
        db_manager.init_schema()
        total = db_manager.execute_query("SELECT COUNT(*) AS total FROM user")[0]["total"]
        if int(total) == 0:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                (settings.DEFAULT_ADMIN_ID, settings.DEFAULT_ADMIN_NAME,
                 encryptor.md5_hash(settings.DEFAULT_ADMIN_PASSWORD)),
            )
            log_system_event("ADMIN_SEED", "Default administrator account created")
            if verbose:
                print(f"Default administrator created: ID '{settings.DEFAULT_ADMIN_ID}'. "
                      "Please change the password after first login.")
        log_system_event("DATABASE_INIT", f"Database ready at {db_manager.db_path}")
        if verbose:
            print("Database tables verified: user, book, user_book.")
        return True
    except Exception as exc:
        log_error("init_database", repr(exc))
        if verbose:
            print(f"Database initialization failed: {exc}")
        return False


init_database(verbose=False)
