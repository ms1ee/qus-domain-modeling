"""SQLite database access layer with connection pooling and transactions."""
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import DB_PATH, DB_POOL_SIZE, ensure_directories
from utils.logger import log_error, log_system_event

TABLE_NAMES = ("user", "book", "user_book")

SCHEMA_STATEMENTS = [
    """CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(30) PRIMARY KEY,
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
        LoanId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId VARCHAR(30) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INT DEFAULT 0,
        BookingState INT DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
]

# Domain-model attribute names mapped to database column names (normalized, lower case).
_ATTRIBUTE_ALIASES = {
    "title": "bookname",
    "author": "auth",
    "publishdate": "publishtime",
    "stockquantity": "numstorage",
    "availablequantity": "numcanborrow",
    "reservationcount": "numbookinged",
    "contact": "tel",
    "passwordhash": "password",
    "borrowdate": "borrowtime",
    "returndate": "returntime",
    "borrowstatus": "borrowstate",
    "reservationqueueposition": "bookingstate",
    "reservationstate": "bookingstate",
}


def _normalize_key(key):
    return str(key).lower().replace("_", "")


class Record(dict):
    """A query row: a plain dict that also allows attribute access (e.g. row.Name or row.name)."""

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        target = _normalize_key(name)
        target = _ATTRIBUTE_ALIASES.get(target, target)
        for key in self.keys():
            if _normalize_key(key) == target:
                return self[key]
        raise AttributeError(name)


def _file_identity(path):
    """Return (device, inode) of the database file, or None if it does not exist."""
    try:
        st = os.stat(path)
        return (st.st_dev, st.st_ino)
    except OSError:
        return None


class DatabaseManager:
    def __init__(self, db_path=DB_PATH, pool_size=DB_POOL_SIZE):
        self._lock = threading.RLock()
        self._db_path = db_path
        self._pool = queue.LifoQueue(maxsize=pool_size)  # items: (connection, file identity)

    # ----- database location ----------------------------------------------
    @property
    def db_path(self):
        return self._db_path

    @db_path.setter
    def db_path(self, value):
        """Switching the database file discards pooled connections and ensures the schema exists."""
        with self._lock:
            self.close_all()
            self._db_path = value
            try:
                self.create_tables()
            except (sqlite3.Error, OSError) as exc:
                log_error("set_db_path", str(exc))

    # ----- connection pool -------------------------------------------------
    def _create_connection(self):
        directory = os.path.dirname(self._db_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        conn = sqlite3.connect(self._db_path, timeout=10, isolation_level=None,
                               check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 10000")
        for statement in SCHEMA_STATEMENTS:  # idempotent; covers a freshly created file
            conn.execute(statement)
        return conn

    def _acquire(self):
        """Return a pooled connection only if it still points at the current database file."""
        while True:
            try:
                conn, identity = self._pool.get_nowait()
            except queue.Empty:
                break
            if identity is not None and identity == _file_identity(self._db_path):
                return conn
            try:
                conn.close()
            except sqlite3.Error:
                pass
        return self._create_connection()

    def _release(self, conn):
        try:
            self._pool.put_nowait((conn, _file_identity(self._db_path)))
        except queue.Full:
            try:
                conn.close()
            except sqlite3.Error:
                pass

    @contextmanager
    def connection(self):
        """Borrow a pooled connection and return it afterwards."""
        conn = self._acquire()
        try:
            yield conn
        finally:
            self._release(conn)

    def close_all(self):
        """Close every pooled connection (used when switching or restoring databases)."""
        while True:
            try:
                conn, _ = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass

    # ----- query helpers ---------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return rows as a list of Record (dict) objects."""
        try:
            with self.connection() as conn:
                cursor = conn.execute(sql, tuple(params))
                return [Record(dict(row)) for row in cursor.fetchall()]
        except (sqlite3.Error, OSError) as exc:
            log_error("execute_query", f"{exc} | sql={sql}")
            return []

    def execute_update(self, sql, params=()):
        """Run a single write statement; return affected row count or -1 on error."""
        try:
            with self._lock:
                with self.connection() as conn:
                    cursor = conn.execute(sql, tuple(params))
                    return cursor.rowcount
        except (sqlite3.Error, OSError) as exc:
            log_error("execute_update", f"{exc} | sql={sql}")
            return -1

    def _rollback(self, conn):
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    @contextmanager
    def transaction(self):
        """Atomic transaction. Yields a connection; commits on success, rolls back on error."""
        with self._lock:
            with self.connection() as conn:
                conn.execute("BEGIN IMMEDIATE")
                try:
                    yield conn
                except BaseException:
                    self._rollback(conn)
                    raise
                conn.execute("COMMIT")

    # ----- health / schema -------------------------------------------------
    def test_connection(self):
        """Open a new connection to the current db_path (no directories are created) and query it."""
        try:
            conn = sqlite3.connect(self._db_path, timeout=5)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", str(exc))
            return False

    def create_tables(self):
        with self.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)

    def describe_tables(self):
        """Return {table_name: [column info dicts]}."""
        result = {}
        for name in TABLE_NAMES:
            result[name] = self.execute_query(f"PRAGMA table_info({name})")
        return result


db_manager = DatabaseManager()


def query_in(conn, sql, params=()):
    """Run a SELECT on an existing transaction connection and return dict rows."""
    return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]


def init_database(verbose=True):
    """Check the connection, create PRD tables if missing, and report the structure."""
    ensure_directories()
    if not db_manager.test_connection():
        print("Database connection: FAILED. Check the database file path and permissions.")
        return False
    try:
        db_manager.create_tables()
    except sqlite3.Error as exc:
        log_error("init_database", str(exc))
        print(f"Database initialization failed: {exc}")
        return False

    if verbose:
        print(f"Database connection: OK ({db_manager.db_path})")
        structure = db_manager.describe_tables()
        for name in TABLE_NAMES:
            rows = db_manager.execute_query(f"SELECT COUNT(*) AS c FROM {name}")
            count = rows[0]["c"] if rows else "?"
            print(f"  Table '{name}' accessible, {count} record(s). Columns:")
            for column in structure[name]:
                pk = " PRIMARY KEY" if column.get("pk") else ""
                print(f"    {column['name']:<14} {column['type']:<16}{pk}")
    log_system_event("database_init", f"path={db_manager.db_path}")
    return True


def _ensure_schema_on_import():
    try:
        db_manager.create_tables()
    except sqlite3.Error as exc:
        log_error("import_schema", str(exc))


_ensure_schema_on_import()
