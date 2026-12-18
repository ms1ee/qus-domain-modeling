"""SQLite database access: connection pooling, transactions and schema setup."""
import os
import queue
import sqlite3
from contextlib import contextmanager

from config.settings import (
    DATABASE_PATH,
    DB_POOL_SIZE,
    DB_TIMEOUT_SECONDS,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_PASSWORD,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

TABLE_NAMES = ("user", "book", "user_book")
_DB_ERRORS = (sqlite3.Error, OSError)


class DatabaseError(Exception):
    """Raised when a database operation cannot be completed."""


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
        NumCanBorrow INTEGER DEFAULT 0 CHECK (NumCanBorrow >= 0),
        NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        CHECK (NumCanBorrow <= NumStorage)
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
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId)",
    """
    CREATE TRIGGER IF NOT EXISTS trg_user_update AFTER UPDATE ON user
    FOR EACH ROW WHEN NEW.UpdateTime = OLD.UpdateTime
    BEGIN
        UPDATE user SET UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = NEW.StudentId;
    END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS trg_book_update AFTER UPDATE ON book
    FOR EACH ROW WHEN NEW.UpdateTime = OLD.UpdateTime
    BEGIN
        UPDATE book SET UpdateTime = CURRENT_TIMESTAMP WHERE BookId = NEW.BookId;
    END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS trg_user_book_update AFTER UPDATE ON user_book
    FOR EACH ROW WHEN NEW.UpdateTime = OLD.UpdateTime
    BEGIN
        UPDATE user_book SET UpdateTime = CURRENT_TIMESTAMP WHERE Id = NEW.Id;
    END
    """,
)


class DatabaseManager:
    """Pooled SQLite access with parameterised queries and transactions."""

    def __init__(self, db_path=DATABASE_PATH, pool_size=DB_POOL_SIZE):
        self.pool_size = pool_size
        self._pool = queue.Queue(maxsize=pool_size)
        self._db_path = db_path

    # ----- database file (changing it discards pooled connections) ---
    @property
    def db_path(self):
        return self._db_path

    @db_path.setter
    def db_path(self, value):
        if value != getattr(self, "_db_path", None):
            self._db_path = value
            self.reset_pool()

    # ----- connection pool -------------------------------------------
    def _open_connection(self):
        os.makedirs(os.path.dirname(os.path.abspath(self._db_path)), exist_ok=True)
        conn = sqlite3.connect(
            self._db_path,
            timeout=DB_TIMEOUT_SECONDS,
            isolation_level=None,  # explicit transaction control
            check_same_thread=False,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def get_connection(self):
        """Take a connection from the pool (or open a new one)."""
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            return self._open_connection()

    def release_connection(self, conn):
        """Return a connection to the pool, closing it if the pool is full."""
        if conn is None:
            return
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            conn.close()

    def reset_pool(self):
        """Close all pooled connections (used when the database file changes)."""
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass

    # ----- helpers that work on a given connection --------------------
    @staticmethod
    def fetch_all(conn, sql, params=()):
        return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]

    @staticmethod
    def run(conn, sql, params=()):
        return conn.execute(sql, tuple(params)).rowcount

    # ----- public API ------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dict rows."""
        conn = None
        try:
            conn = self.get_connection()
            return self.fetch_all(conn, sql, params)
        except _DB_ERRORS as exc:
            log_error("database query", f"{exc} | sql={sql}")
            raise DatabaseError(f"Database query failed: {exc}") from exc
        finally:
            self.release_connection(conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement and return the affected row count."""
        conn = None
        try:
            conn = self.get_connection()
            return self.run(conn, sql, params)
        except _DB_ERRORS as exc:
            log_error("database update", f"{exc} | sql={sql}")
            raise DatabaseError(f"Database update failed: {exc}") from exc
        finally:
            self.release_connection(conn)

    @contextmanager
    def transaction(self):
        """Atomic transaction. Commits on success, rolls back on any exception."""
        conn = None
        try:
            conn = self.get_connection()
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.execute("COMMIT")
        except Exception as exc:
            if conn is not None:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
            if isinstance(exc, _DB_ERRORS):
                log_error("transaction", str(exc))
                raise DatabaseError(f"Transaction failed: {exc}") from exc
            raise
        finally:
            self.release_connection(conn)

    def test_connection(self):
        """Open a new connection to db_path and run a trivial query."""
        conn = None
        try:
            conn = sqlite3.connect(self._db_path, timeout=5)
            conn.execute("SELECT 1").fetchone()
            return True
        except Exception as exc:  # friendly failure, never a crash
            log_error("connection test", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()


db_manager = DatabaseManager()


def get_table_structure():
    """Return {table: [(column, type, not_null, is_primary_key), ...]}."""
    structure = {}
    for table in TABLE_NAMES:
        rows = db_manager.execute_query(f"PRAGMA table_info({table})")
        structure[table] = [
            (row["name"], row["type"], bool(row["notnull"]), bool(row["pk"])) for row in rows
        ]
    return structure


def print_table_structure():
    """Print the structure of the user, book and user_book tables."""
    try:
        structure = get_table_structure()
    except DatabaseError as exc:
        print(f"[Database] Unable to read table structure: {exc}")
        return
    for table, columns in structure.items():
        print(f"[Database] Table '{table}':")
        for name, col_type, not_null, is_pk in columns:
            flags = []
            if is_pk:
                flags.append("PRIMARY KEY")
            if not_null:
                flags.append("NOT NULL")
            suffix = (" " + " ".join(flags)) if flags else ""
            print(f"    - {name} ({col_type or 'ANY'}){suffix}")


def init_database(verbose=True):
    """Create the user, book and user_book tables if missing and seed the default admin.

    Returns True on success, False on failure (the program keeps running).
    """
    seeded = False
    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            admins = db_manager.fetch_all(
                conn, "SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1"
            )[0]["cnt"]
            if admins == 0:
                db_manager.run(
                    conn,
                    "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) "
                    "VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, "Administrator", encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
                seeded = True
    except (DatabaseError, sqlite3.Error, OSError) as exc:
        log_error("database initialization", str(exc))
        if verbose:
            print(f"[Database] Initialization failed: {exc}")
            print("[Database] The system will run, but database operations may fail.")
        return False

    if seeded:
        log_system_event("database", "default administrator account created")

    if verbose:
        print(f"[Database] SQLite database file: {db_manager.db_path}")
        if db_manager.test_connection():
            print("[Database] Connection status: OK")
        else:
            print("[Database] Connection status: FAILED")
        try:
            for table in TABLE_NAMES:
                count = db_manager.execute_query(f"SELECT COUNT(*) AS cnt FROM {table}")[0]["cnt"]
                print(f"[Database] Table '{table}' accessible, {count} row(s).")
            admin_rows = db_manager.execute_query(
                "SELECT StudentId FROM user WHERE StudentId = ? AND IsAdmin = 1",
                (DEFAULT_ADMIN_ID,),
            )
            if admin_rows:
                print(f"[Database] Default administrator ID '{DEFAULT_ADMIN_ID}' exists "
                      "- please change its password.")
        except DatabaseError as exc:
            print(f"[Database] Table access check failed: {exc}")
        print_table_structure()
    return True


# Create the schema when this module is imported.
init_database(verbose=False)
