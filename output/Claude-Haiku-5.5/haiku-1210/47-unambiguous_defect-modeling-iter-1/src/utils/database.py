"""SQLite database access with a connection pool, transactions and schema setup."""
import contextlib
import queue
import sqlite3

from config.settings import (
    DB_POOL_SIZE,
    DB_TIMEOUT_SECONDS,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_PASSWORD,
    FILE_PATHS,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Raised when a database operation fails in a recoverable way."""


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
        NumCanBorrow INTEGER DEFAULT 0 CHECK (NumCanBorrow >= 0),
        NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        CHECK (NumCanBorrow <= NumStorage)
    )""",
    """CREATE TABLE IF NOT EXISTS user_book (
        StudentId CHAR(20) NOT NULL REFERENCES user(StudentId) ON DELETE CASCADE,
        BookId CHAR(30) NOT NULL REFERENCES book(BookId) ON DELETE CASCADE,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId)
    )""",
)

TABLE_NAMES = ("user", "book", "user_book")


class DatabaseManager:
    def __init__(self, db_path=None):
        self.db_path = db_path or FILE_PATHS["db_path"]
        self._pool = queue.Queue(maxsize=DB_POOL_SIZE)

    # ----- connection pool -------------------------------------------------
    def _create_connection(self):
        try:
            conn = sqlite3.connect(
                self.db_path,
                timeout=DB_TIMEOUT_SECONDS,
                check_same_thread=False,
                isolation_level=None,
            )
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            return conn
        except sqlite3.Error as exc:
            log_error("db_connect", f"cannot open {self.db_path}: {exc}")
            raise DatabaseError(f"Cannot open the database: {exc}") from exc

    @staticmethod
    def _close_quietly(conn):
        try:
            conn.close()
        except sqlite3.Error:
            pass

    def _acquire(self):
        while True:
            try:
                path, conn = self._pool.get_nowait()
            except queue.Empty:
                return self._create_connection()
            if path == self.db_path:
                return conn
            self._close_quietly(conn)

    def _release(self, conn):
        try:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
        except sqlite3.Error:
            self._close_quietly(conn)
            return
        try:
            self._pool.put_nowait((self.db_path, conn))
        except queue.Full:
            self._close_quietly(conn)

    def close_all(self):
        """Close every pooled connection."""
        while True:
            try:
                _, conn = self._pool.get_nowait()
            except queue.Empty:
                break
            self._close_quietly(conn)

    @contextlib.contextmanager
    def connection(self):
        conn = self._acquire()
        try:
            yield conn
        finally:
            self._release(conn)

    @contextlib.contextmanager
    def transaction(self):
        """Run a block inside an immediate transaction; rolls back on any error."""
        conn = self._acquire()
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
                conn.execute("COMMIT")
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
        except sqlite3.Error as exc:
            log_error("transaction", str(exc))
            raise DatabaseError(f"Transaction failed: {exc}") from exc
        finally:
            self._release(conn)

    # ----- public API ------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return rows as a list of dicts."""
        with self.connection() as conn:
            try:
                cur = conn.execute(sql, tuple(params))
                return [dict(row) for row in cur.fetchall()]
            except sqlite3.Error as exc:
                log_error("execute_query", f"{exc} | sql={sql.split()[0] if sql.split() else ''}")
                raise DatabaseError(f"Query failed: {exc}") from exc

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement. Returns the affected row count."""
        with self.connection() as conn:
            try:
                cur = conn.execute(sql, tuple(params))
                return cur.rowcount
            except sqlite3.Error as exc:
                log_error("execute_update", f"{exc} | sql={sql.split()[0] if sql.split() else ''}")
                raise DatabaseError(f"Update failed: {exc}") from exc

    def test_connection(self) -> bool:
        """Open a new connection to the current database file and run a trivial query."""
        try:
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except sqlite3.Error as exc:
            log_error("test_connection", f"{self.db_path}: {exc}")
            return False

    def get_table_structure(self):
        """Return {table_name: [column info dicts]} for the PRD tables."""
        structure = {}
        for table in TABLE_NAMES:
            structure[table] = self.execute_query(f"PRAGMA table_info({table})")
        return structure


db_manager = DatabaseManager()


def init_database() -> bool:
    """Create the user, book and user_book tables if missing and ensure the default admin exists."""
    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            admin = conn.execute(
                "SELECT StudentId FROM user WHERE StudentId = ?", (DEFAULT_ADMIN_ID,)
            ).fetchone()
            if admin is None:
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, "Administrator", encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
                log_system_event("DB_INIT", "default administrator account created")
        log_system_event("DB_INIT", f"schema ready at {db_manager.db_path}")
        return True
    except (DatabaseError, OSError) as exc:
        log_error("init_database", str(exc))
        print(f"Database initialization failed: {exc}")
        return False


_INIT_STATUS = init_database()
