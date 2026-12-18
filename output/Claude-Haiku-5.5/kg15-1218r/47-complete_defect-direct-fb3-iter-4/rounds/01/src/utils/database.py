"""SQLite database access layer: connection pooling, parameterized queries, and transactions."""
import os
import queue
import sqlite3
from contextlib import contextmanager

from config.settings import DEFAULT_ADMIN, FILE_PATHS
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

TABLE_NAMES = ("user", "book", "user_book")

SCHEMA_STATEMENTS = [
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
        CHECK (NumCanBorrow <= NumStorage),
        CHECK (NumBookinged <= NumStorage)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId VARCHAR(20) NOT NULL REFERENCES user(StudentId) ON DELETE CASCADE ON UPDATE CASCADE,
        BookId CHAR(30) NOT NULL REFERENCES book(BookId) ON DELETE CASCADE ON UPDATE CASCADE,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
]


class DatabaseManager:
    def __init__(self, db_path=None, pool_size=5):
        self.db_path = db_path or FILE_PATHS["db_file"]
        self._pool = queue.Queue(maxsize=pool_size)

    def _create_connection(self):
        os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        conn = sqlite3.connect(
            self.db_path, timeout=10, check_same_thread=False, isolation_level=None
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            return self._create_connection()

    def _release(self, conn):
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            conn.close()

    @contextmanager
    def connection(self):
        """Borrow a pooled connection for a single statement or read."""
        conn = self._acquire()
        try:
            yield conn
        finally:
            self._release(conn)

    @contextmanager
    def transaction(self):
        """Run a block inside a write transaction (BEGIN IMMEDIATE acquires the write lock)."""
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
        finally:
            self._release(conn)

    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dicts. Returns [] on database errors."""
        try:
            with self.connection() as conn:
                rows = conn.execute(sql, tuple(params)).fetchall()
                return [dict(row) for row in rows]
        except (sqlite3.Error, OSError) as exc:
            log_error("execute_query", f"{exc} | sql={sql.strip()[:200]}")
            return []

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE in autocommit mode. Returns True on success."""
        try:
            with self.connection() as conn:
                conn.execute(sql, tuple(params))
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("execute_update", f"{exc} | sql={sql.strip()[:200]}")
            return False

    def fetch_scalar(self, sql, params=(), default=0):
        rows = self.execute_query(sql, params)
        if not rows:
            return default
        value = list(rows[0].values())[0]
        return default if value is None else value

    def describe_table(self, table_name):
        if table_name not in TABLE_NAMES:
            return []
        return self.execute_query(f"PRAGMA table_info({table_name})")

    def test_connection(self):
        """Open a new connection to db_path and run a trivial query."""
        conn = None
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=5)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def initialize_schema(self):
        """Create the PRD tables if they are missing."""
        try:
            with self.connection() as conn:
                for statement in SCHEMA_STATEMENTS:
                    conn.execute(statement)
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("initialize_schema", str(exc))
            return False

    def close_all(self):
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass


db_manager = DatabaseManager()
db_manager.initialize_schema()


def seed_default_admin():
    """Create the default administrator if no administrator account exists."""
    if db_manager.fetch_scalar("SELECT COUNT(*) FROM user WHERE IsAdmin = 1", default=0):
        return False
    admin = DEFAULT_ADMIN
    ok = db_manager.execute_update(
        "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, ?)",
        (admin["student_id"], admin["name"], encryptor.md5_hash(admin["password"]), admin["tel"]),
    )
    if ok:
        log_system_event("seed", "default administrator created")
        print(
            f"[INFO] No administrator found. Default administrator created: student ID "
            f"'{admin['student_id']}', password '{admin['password']}'. Please change this password."
        )
    return ok


def init_database(verbose=True):
    """Report connection status, ensure schema, show table structures, and seed the admin account."""

    def out(message):
        if verbose:
            print(message)

    out("Database mode : SQLite")
    out(f"Database file : {db_manager.db_path}")
    if not db_manager.test_connection():
        out("[ERROR] Cannot connect to the database. Check the file path and permissions.")
        return False
    out("[OK] Database connection established.")
    if not db_manager.initialize_schema():
        out("[ERROR] Failed to create database tables. See logs/system.log.")
        return False

    all_ok = True
    for table in TABLE_NAMES:
        columns = db_manager.describe_table(table)
        if not columns:
            out(f"[ERROR] Table '{table}' is not accessible.")
            all_ok = False
            continue
        out(f"[OK] Table '{table}' is accessible. Structure:")
        for col in columns:
            flags = []
            if col["pk"]:
                flags.append("PRIMARY KEY")
            if col["notnull"]:
                flags.append("NOT NULL")
            out(f"      {col['name']:<14} {str(col['type']):<12} {' '.join(flags)}")
    seed_default_admin()
    return all_ok
