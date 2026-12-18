"""SQLite access layer: connection pool, transactions, schema creation."""
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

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

TABLE_NAMES = ("user", "book", "user_book")

# Note: user_book.BookId is widened from CHAR(6) to CHAR(30) so it can hold
# the same identifiers as book.BookId (foreign key target).
SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,
        Name VARCHAR(20) NOT NULL,
        Password VARCHAR(32) NOT NULL,
        IsAdmin INTEGER DEFAULT 0 CHECK (IsAdmin IN (0, 1)),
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
        NumStorage INTEGER DEFAULT 0 CHECK (NumStorage >= 0),
        NumCanBorrow INTEGER DEFAULT 0 CHECK (NumCanBorrow >= 0 AND NumCanBorrow <= NumStorage),
        NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0 AND NumBookinged <= NumStorage),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    """CREATE TABLE IF NOT EXISTS user_book (
        StudentId VARCHAR(20) NOT NULL,
        BookId CHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId),
        FOREIGN KEY (StudentId) REFERENCES user (StudentId),
        FOREIGN KEY (BookId) REFERENCES book (BookId)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId)",
    """CREATE TRIGGER IF NOT EXISTS trg_user_update AFTER UPDATE ON user
       BEGIN UPDATE user SET UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = NEW.StudentId; END""",
    """CREATE TRIGGER IF NOT EXISTS trg_book_update AFTER UPDATE ON book
       BEGIN UPDATE book SET UpdateTime = CURRENT_TIMESTAMP WHERE BookId = NEW.BookId; END""",
    """CREATE TRIGGER IF NOT EXISTS trg_user_book_update AFTER UPDATE ON user_book
       BEGIN UPDATE user_book SET UpdateTime = CURRENT_TIMESTAMP
             WHERE StudentId = NEW.StudentId AND BookId = NEW.BookId; END""",
)


class Transaction:
    """Wrapper passed to code running inside db_manager.transaction()."""

    def __init__(self, connection):
        self._connection = connection

    def query(self, sql, params=()):
        cursor = self._connection.execute(sql, tuple(params))
        return [dict(row) for row in cursor.fetchall()]

    def one(self, sql, params=()):
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def update(self, sql, params=()):
        return self._connection.execute(sql, tuple(params)).rowcount


class DatabaseManager:
    """Thread-safe SQLite connection pool with simple transaction support."""

    def __init__(self, db_path=None, pool_size=DB_POOL_SIZE):
        self._db_path = str(db_path or FILE_PATHS["database"])
        self._pool_size = max(1, int(pool_size))
        self._idle = queue.LifoQueue()
        self._slots = threading.BoundedSemaphore(self._pool_size)
        self._state_lock = threading.Lock()
        self._generation = 0

    # ----- configuration -------------------------------------------------
    @property
    def db_path(self):
        return self._db_path

    @db_path.setter
    def db_path(self, value):
        with self._state_lock:
            self._db_path = str(value)
            self._generation += 1
        self.close_all()

    def close_all(self):
        """Close all idle pooled connections."""
        while True:
            try:
                _, conn = self._idle.get_nowait()
            except queue.Empty:
                break
            self._close_quietly(conn)

    @staticmethod
    def _close_quietly(conn):
        try:
            conn.close()
        except sqlite3.Error:
            pass

    # ----- pool internals --------------------------------------------------
    def _connect(self, path):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        conn = sqlite3.connect(
            path,
            timeout=DB_TIMEOUT_SECONDS,
            check_same_thread=False,
            isolation_level=None,  # explicit transaction control
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _checkout(self):
        if not self._slots.acquire(timeout=DB_TIMEOUT_SECONDS * 3):
            raise sqlite3.OperationalError("Connection pool exhausted; please try again.")
        try:
            with self._state_lock:
                generation = self._generation
                path = self._db_path
            try:
                gen_conn = self._idle.get_nowait()
            except queue.Empty:
                gen_conn = None
            if gen_conn is not None:
                if gen_conn[0] == generation:
                    return gen_conn
                self._close_quietly(gen_conn[1])
            return generation, self._connect(path)
        except BaseException:
            self._slots.release()
            raise

    def _checkin(self, generation, conn, discard=False):
        try:
            with self._state_lock:
                current = self._generation
            if discard or generation != current:
                self._close_quietly(conn)
            else:
                self._idle.put((generation, conn))
        finally:
            self._slots.release()

    @contextmanager
    def connection(self):
        """Borrow a pooled connection (autocommit mode)."""
        generation, conn = self._checkout()
        try:
            yield conn
        except BaseException:
            self._checkin(generation, conn, discard=True)
            raise
        else:
            self._checkin(generation, conn)

    # ----- public API ------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dicts. Returns [] on error."""
        try:
            with self.connection() as conn:
                rows = conn.execute(sql, tuple(params)).fetchall()
                return [dict(row) for row in rows]
        except (sqlite3.Error, OSError) as exc:
            log_error("DATABASE_QUERY", f"{type(exc).__name__}: {exc}")
            return []

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE and return the affected row count.

        Raises sqlite3.Error on failure so callers can react.
        """
        with self.connection() as conn:
            return conn.execute(sql, tuple(params)).rowcount

    @contextmanager
    def transaction(self):
        """Run a block atomically. Yields a Transaction; commits or rolls back."""
        generation, conn = self._checkout()
        discard = False
        try:
            conn.execute("BEGIN IMMEDIATE")
            yield Transaction(conn)
            conn.execute("COMMIT")
        except BaseException:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                discard = True
            raise
        finally:
            self._checkin(generation, conn, discard=discard)

    def test_connection(self):
        """Open a new connection to db_path and run a trivial query."""
        conn = None
        try:
            conn = self._connect(self._db_path)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("DATABASE_CONNECTION", f"{type(exc).__name__}: {exc}")
            return False
        finally:
            if conn is not None:
                self._close_quietly(conn)

    def get_table_info(self, table):
        """Return PRAGMA table_info rows for a known table name."""
        return self.execute_query(f"PRAGMA table_info({table})")


db_manager = DatabaseManager()


def _report(verbose, message):
    if verbose:
        print(message)


def _ensure_default_admin():
    rows = db_manager.execute_query("SELECT StudentId FROM user WHERE IsAdmin = 1 LIMIT 1")
    if not rows:
        db_manager.execute_update(
            "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin) VALUES (?, ?, ?, 1)",
            (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
        )
        log_system_event("DEFAULT_ADMIN", f"bootstrap administrator '{DEFAULT_ADMIN_ID}' ensured")


def init_database(verbose=False):
    """Create PRD tables if missing and verify access. Returns True on success."""
    if not db_manager.test_connection():
        _report(verbose, f"[DB] Connection FAILED for database file: {db_manager.db_path}")
        return False
    try:
        with db_manager.connection() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
        _ensure_default_admin()
    except (sqlite3.Error, OSError) as exc:
        log_error("INIT_DATABASE", f"{type(exc).__name__}: {exc}")
        _report(verbose, f"[DB] Initialisation failed: {exc}")
        return False

    if verbose:
        print(f"[DB] Connected to SQLite database: {db_manager.db_path}")
        for table in TABLE_NAMES:
            columns = db_manager.get_table_info(table)
            print(f"[DB] Table '{table}' is accessible. Structure:")
            for column in columns:
                flags = []
                if column["pk"]:
                    flags.append("PRIMARY KEY")
                if column["notnull"]:
                    flags.append("NOT NULL")
                print(f"      {column['name']:<14} {column['type']:<14} {' '.join(flags)}")
            count = db_manager.execute_query(f"SELECT COUNT(*) AS c FROM {table}")
            if count:
                print(f"      rows: {count[0]['c']}")
    log_system_event("DATABASE_INIT", f"path={db_manager.db_path}")
    return True


# Create the PRD tables when this module is imported.
init_database(verbose=False)
