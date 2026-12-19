"""SQLite persistence layer: players, battles, moves and operation logs."""
import datetime
import os
import sqlite3
import threading
import time
from contextlib import contextmanager

VALID_GAME_TYPES = ("gomoku", "xiangqi")

SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS players (
        player_id TEXT PRIMARY KEY,
        name TEXT NOT NULL UNIQUE,
        created_at INTEGER NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS games (
        game_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL,
        player1_id TEXT NOT NULL,
        player2_id TEXT NOT NULL,
        start_time INTEGER NOT NULL,
        end_time INTEGER,
        winner_id TEXT,
        total_moves INTEGER NOT NULL DEFAULT 0,
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'ongoing',
        created_at INTEGER NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS moves (
        game_id INTEGER NOT NULL,
        move_no INTEGER NOT NULL,
        coordinate TEXT NOT NULL,
        color TEXT NOT NULL,
        timestamp INTEGER NOT NULL,
        PRIMARY KEY (game_id, move_no))""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER,
        action TEXT NOT NULL,
        timestamp INTEGER NOT NULL)""",
)

TABLES = ("operation_logs", "moves", "games", "players")


def _to_id(value):
    """Normalises player identifiers to strings so comparisons are consistent."""
    if value is None:
        return None
    return str(value)


def _to_timestamp(value):
    """Accepts Unix timestamps, datetime objects or None (meaning now)."""
    if value is None:
        return int(time.time())
    if isinstance(value, datetime.datetime):
        return int(value.timestamp())
    return int(value)


def _to_sequence(value):
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return " ".join(str(item) for item in value)
    return str(value)


class DatabaseManager:
    """Manages the SQLite connection, schema creation and transactions."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            parent = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(parent, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self.is_initialized = False
        self._init_schema()

    def _init_schema(self):
        with self.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
        self.is_initialized = True

    @contextmanager
    def transaction(self):
        with self._lock:
            try:
                yield self._conn
                self._conn.commit()
            except BaseException:
                self._conn.rollback()
                raise

    def close(self):
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None
            self.is_initialized = False

    def query(self, sql, params=()):
        with self._lock:
            cursor = self._conn.execute(sql, params)
            return [dict(row) for row in cursor.fetchall()]

    # ----- game records -------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in VALID_GAME_TYPES:
            raise ValueError(f"Unsupported game type: {game_type}")
        now = int(time.time())
        with self.transaction() as conn:
            cursor = conn.execute(
                "INSERT INTO games (game_type, player1_id, player2_id, start_time, "
                "status, created_at) VALUES (?, ?, ?, ?, 'ongoing', ?)",
                (game_type, _to_id(player1_id), _to_id(player2_id),
                 _to_timestamp(start_time), now),
            )
            return cursor.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        with self.transaction() as conn:
            cursor = conn.execute(
                "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
                "move_sequence = ?, status = 'finished' WHERE game_id = ?",
                (_to_id(winner_id), _to_timestamp(end_time),
                 int(total_moves) if total_moves is not None else 0,
                 _to_sequence(move_sequence), game_id),
            )
            return cursor.rowcount > 0

    def get_game(self, game_id):
        rows = self.query("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def list_games(self):
        return self.query("SELECT * FROM games ORDER BY game_id")

    def get_unfinished_games(self):
        return self.query("SELECT * FROM games WHERE status = 'ongoing' ORDER BY game_id")

    def get_finished_games(self, game_type=None):
        if game_type:
            return self.query(
                "SELECT * FROM games WHERE status = 'finished' AND game_type = ? ORDER BY game_id",
                (game_type,),
            )
        return self.query("SELECT * FROM games WHERE status = 'finished' ORDER BY game_id")

    # ----- moves --------------------------------------------------------
    def _refresh_game_summary(self, conn, game_id):
        rows = conn.execute(
            "SELECT coordinate FROM moves WHERE game_id = ? ORDER BY move_no", (game_id,)
        ).fetchall()
        coordinates = [row[0] for row in rows]
        conn.execute(
            "UPDATE games SET total_moves = ?, move_sequence = ? WHERE game_id = ?",
            (len(coordinates), " ".join(coordinates), game_id),
        )

    def add_moves(self, game_id, moves):
        """moves: iterable of (move_no, coordinate, color, timestamp)."""
        with self.transaction() as conn:
            conn.executemany(
                "INSERT OR REPLACE INTO moves (game_id, move_no, coordinate, color, timestamp) "
                "VALUES (?, ?, ?, ?, ?)",
                [(game_id, m[0], m[1], m[2], m[3]) for m in moves],
            )
            self._refresh_game_summary(conn, game_id)

    def delete_last_move(self, game_id):
        with self.transaction() as conn:
            row = conn.execute(
                "SELECT MAX(move_no) FROM moves WHERE game_id = ?", (game_id,)
            ).fetchone()
            if row is None or row[0] is None:
                return False
            conn.execute(
                "DELETE FROM moves WHERE game_id = ? AND move_no = ?", (game_id, row[0])
            )
            self._refresh_game_summary(conn, game_id)
            return True

    def get_moves(self, game_id):
        return self.query(
            "SELECT move_no, coordinate, color, timestamp FROM moves "
            "WHERE game_id = ? ORDER BY move_no",
            (game_id,),
        )

    # ----- operation logs -----------------------------------------------
    def add_operation_log(self, game_id, action, timestamp):
        with self.transaction() as conn:
            cursor = conn.execute(
                "INSERT INTO operation_logs (game_id, action, timestamp) VALUES (?, ?, ?)",
                (game_id, action, int(timestamp)),
            )
            return cursor.lastrowid

    def get_operation_logs(self, game_id):
        return self.query(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    # ----- players ------------------------------------------------------
    def create_player(self, player_id, name, created_at):
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
                (_to_id(player_id), name, _to_timestamp(created_at)),
            )

    def get_player(self, player_id):
        rows = self.query("SELECT * FROM players WHERE player_id = ?", (_to_id(player_id),))
        return rows[0] if rows else None

    def get_player_by_name(self, name):
        rows = self.query("SELECT * FROM players WHERE name = ?", (name,))
        return rows[0] if rows else None

    def list_players(self):
        return self.query("SELECT * FROM players ORDER BY created_at, name")

    def delete_player(self, player_id):
        with self.transaction() as conn:
            cursor = conn.execute(
                "DELETE FROM players WHERE player_id = ?", (_to_id(player_id),)
            )
            return cursor.rowcount > 0

    # ----- maintenance --------------------------------------------------
    def clear_all(self):
        with self.transaction() as conn:
            for table in TABLES:
                conn.execute(f"DELETE FROM {table}")
