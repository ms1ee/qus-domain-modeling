"""SQLite persistence: players, battle records, move lists and operation logs."""

import datetime
import os
import sqlite3
import threading
import time
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")

_SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS players (
        player_id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        created_at REAL NOT NULL,
        level INTEGER NOT NULL DEFAULT 1
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS games (
        game_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL,
        player1_id TEXT NOT NULL,
        player2_id TEXT NOT NULL,
        start_time REAL NOT NULL,
        end_time REAL,
        winner_id TEXT,
        total_moves INTEGER NOT NULL DEFAULT 0,
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'in_progress'
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS moves (
        game_id INTEGER NOT NULL,
        move_number INTEGER NOT NULL,
        player_id TEXT NOT NULL,
        position TEXT NOT NULL,
        timestamp REAL NOT NULL,
        PRIMARY KEY (game_id, move_number)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER,
        operation_type TEXT NOT NULL,
        timestamp REAL NOT NULL,
        details TEXT NOT NULL DEFAULT ''
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
    "CREATE INDEX IF NOT EXISTS idx_moves_game ON moves(game_id)",
)


def player_key(value):
    """Accept either a player_id string or an object exposing a player_id attribute."""
    if value is None:
        return None
    return str(getattr(value, "player_id", value))


def to_timestamp(value):
    """Accept None (now), a numeric Unix timestamp, or a datetime."""
    if value is None:
        return time.time()
    if isinstance(value, datetime.datetime):
        return value.timestamp()
    return float(value)


class DatabaseManager:
    """Thread-safe wrapper around a SQLite connection with transactional writes."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self.is_initialized = False
        self.initialize()

    def initialize(self):
        with self.transaction() as conn:
            for statement in _SCHEMA:
                conn.execute(statement)
        self.is_initialized = True

    @contextmanager
    def transaction(self):
        with self._lock:
            try:
                yield self._conn
            except Exception:
                self._conn.rollback()
                raise
            else:
                self._conn.commit()

    def _fetchall(self, sql, params=()):
        with self._lock:
            return self._conn.execute(sql, params).fetchall()

    def _fetchone(self, sql, params=()):
        with self._lock:
            return self._conn.execute(sql, params).fetchone()

    def close(self):
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None
                self.is_initialized = False

    # ----- players -----
    def upsert_player(self, player_id, name, created_at, level=1):
        with self.transaction() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO players (player_id, name, created_at, level) VALUES (?, ?, ?, ?)",
                (player_id, name, created_at, level),
            )

    def player_name_exists(self, name):
        return self._fetchone("SELECT 1 FROM players WHERE name = ?", (name,)) is not None

    def get_player(self, player_id):
        key = player_key(player_id)
        if key is None:
            return None
        return self._fetchone("SELECT * FROM players WHERE player_id = ?", (key,))

    def list_players(self):
        return self._fetchall("SELECT * FROM players ORDER BY created_at, name")

    def delete_player(self, player_id):
        with self.transaction() as conn:
            cursor = conn.execute("DELETE FROM players WHERE player_id = ?", (player_key(player_id),))
            return cursor.rowcount > 0

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time=None):
        if game_type not in GAME_TYPES:
            raise ValueError(f"不支持的棋类类型：{game_type}")
        with self.transaction() as conn:
            cursor = conn.execute(
                "INSERT INTO games (game_type, player1_id, player2_id, start_time, status) "
                "VALUES (?, ?, ?, ?, 'in_progress')",
                (game_type, player_key(player1_id), player_key(player2_id), to_timestamp(start_time)),
            )
            return cursor.lastrowid

    def save_moves(self, game_id, moves):
        """Replace the stored move list of a game.

        moves: iterable of (move_number, player_id, position, timestamp).
        """
        moves = list(moves)
        sequence = " ".join(str(move[2]) for move in moves)
        with self.transaction() as conn:
            conn.execute("DELETE FROM moves WHERE game_id = ?", (game_id,))
            conn.executemany(
                "INSERT INTO moves (game_id, move_number, player_id, position, timestamp) "
                "VALUES (?, ?, ?, ?, ?)",
                [(game_id, number, player_key(pid), pos, ts) for number, pid, pos, ts in moves],
            )
            conn.execute(
                "UPDATE games SET total_moves = ?, move_sequence = ? WHERE game_id = ?",
                (len(moves), sequence, game_id),
            )

    def finish_game(self, game_id, winner_id=None, end_time=None, total_moves=None,
                    move_sequence=None, **kwargs):
        """Mark a game finished. Accepts keyword aliases and fills missing values from moves."""
        if "winner" in kwargs:
            winner_id = kwargs.pop("winner")
        if "winner_player_id" in kwargs:
            winner_id = kwargs.pop("winner_player_id")
        if "end" in kwargs:
            end_time = kwargs.pop("end")
        if total_moves is None or move_sequence is None:
            stored = self.get_moves(game_id)
            if total_moves is None:
                total_moves = len(stored)
            if move_sequence is None:
                move_sequence = " ".join(row["position"] for row in stored)
        with self.transaction() as conn:
            conn.execute(
                "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
                "move_sequence = ?, status = 'finished' WHERE game_id = ?",
                (player_key(winner_id), to_timestamp(end_time), int(total_moves),
                 str(move_sequence), game_id),
            )

    def get_game(self, game_id):
        return self._fetchone("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def list_games(self):
        return self._fetchall("SELECT * FROM games ORDER BY game_id")

    def list_unfinished_games(self):
        return self._fetchall(
            "SELECT * FROM games WHERE status = 'in_progress' ORDER BY start_time, game_id"
        )

    def list_games_in_chronological_order(self):
        return self._fetchall("SELECT * FROM games ORDER BY start_time, game_id")

    def list_finished_games(self, game_type=None):
        return self._fetchall(
            "SELECT * FROM games WHERE status = 'finished' AND (? IS NULL OR game_type = ?) "
            "ORDER BY start_time, game_id",
            (game_type, game_type),
        )

    def get_moves(self, game_id):
        return self._fetchall(
            "SELECT * FROM moves WHERE game_id = ? ORDER BY move_number", (game_id,)
        )

    def get_all_moves(self, game_type=None):
        return self._fetchall(
            "SELECT m.game_id, m.move_number, m.player_id, m.position, m.timestamp, g.game_type "
            "FROM moves m JOIN games g ON g.game_id = m.game_id "
            "WHERE (? IS NULL OR g.game_type = ?) ORDER BY m.game_id, m.move_number",
            (game_type, game_type),
        )

    # ----- operation logs -----
    def log_operation(self, game_id, operation_type, details, timestamp):
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO operation_logs (game_id, operation_type, timestamp, details) "
                "VALUES (?, ?, ?, ?)",
                (game_id, operation_type, timestamp, details),
            )

    def get_operation_logs(self, game_id=None):
        if game_id is None:
            return self._fetchall("SELECT * FROM operation_logs ORDER BY log_id")
        return self._fetchall(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    # ----- maintenance -----
    def clear_all(self):
        with self.transaction() as conn:
            for table in ("moves", "operation_logs", "games", "players"):
                conn.execute(f"DELETE FROM {table}")
