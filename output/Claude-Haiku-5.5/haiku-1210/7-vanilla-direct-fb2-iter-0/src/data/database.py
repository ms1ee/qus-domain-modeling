"""SQLite persistence layer for players, battle records and operation logs."""

import os
import sqlite3
import threading
import time
from contextlib import contextmanager

VALID_GAME_TYPES = ("gomoku", "xiangqi")

SCHEMA_STATEMENTS = [
    """CREATE TABLE IF NOT EXISTS players (
        player_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        created_at INTEGER NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS games (
        game_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
        player1_id INTEGER NOT NULL,
        player2_id INTEGER NOT NULL,
        start_time INTEGER NOT NULL,
        end_time INTEGER,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id INTEGER,
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'unfinished'
            CHECK (status IN ('unfinished', 'finished')),
        last_saved_moves INTEGER NOT NULL DEFAULT 0,
        created_at INTEGER NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        timestamp INTEGER NOT NULL,
        action TEXT NOT NULL
    )""",
    "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
    "CREATE INDEX IF NOT EXISTS idx_logs_game ON operation_logs(game_id)",
]


def _player_id(value):
    """Accept a plain ID or a Player-like object."""
    if value is None:
        return None
    if hasattr(value, "player_id"):
        return int(value.player_id)
    return int(value)


def _timestamp(value):
    if value is None:
        return int(time.time())
    return int(value)


def _sequence_text(move_sequence):
    """Normalise a move sequence (string, list or tuple of moves) to a space-separated string."""
    if move_sequence is None:
        return ""
    if isinstance(move_sequence, str):
        return move_sequence.strip()
    parts = []
    for item in move_sequence:
        if isinstance(item, str):
            parts.append(item)
        elif isinstance(item, (tuple, list)):
            parts.append("-".join(str(x) for x in item))
        else:
            parts.append(str(item))
    return " ".join(parts)


class DatabaseManager:
    """Owns the SQLite connection, creates tables and manages transactions."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self._lock = threading.RLock()
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        with self._lock, self.conn:
            for statement in SCHEMA_STATEMENTS:
                self.conn.execute(statement)

    def close(self):
        with self._lock:
            try:
                self.conn.close()
            except sqlite3.Error:
                pass

    @contextmanager
    def transaction(self):
        """Run several statements atomically."""
        with self._lock:
            try:
                yield self.conn
                self.conn.commit()
            except Exception:
                self.conn.rollback()
                raise

    def _execute(self, sql, params=()):
        with self._lock, self.conn:
            return self.conn.execute(sql, tuple(params))

    def fetch_all(self, sql, params=()):
        with self._lock:
            return self.conn.execute(sql, tuple(params)).fetchall()

    def fetch_one(self, sql, params=()):
        with self._lock:
            return self.conn.execute(sql, tuple(params)).fetchone()

    # ----- players -----
    def add_player(self, name):
        """Insert a player. Returns the new player_id, or None if the name exists."""
        try:
            cursor = self._execute(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name, int(time.time())),
            )
            return cursor.lastrowid
        except sqlite3.IntegrityError:
            return None

    def list_players(self):
        return self.fetch_all("SELECT player_id, name FROM players ORDER BY player_id")

    def get_player(self, player_id):
        return self.fetch_one(
            "SELECT player_id, name FROM players WHERE player_id = ?", (_player_id(player_id),)
        )

    def count_players(self):
        row = self.fetch_one("SELECT COUNT(*) AS n FROM players")
        return int(row["n"]) if row else 0

    def delete_player(self, player_id):
        with self.transaction() as conn:
            cursor = conn.execute("DELETE FROM players WHERE player_id = ?",
                                  (_player_id(player_id),))
            return cursor.rowcount > 0

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if hasattr(game_type, "game_type"):
            game_type = game_type.game_type
        game_type = str(game_type).strip().lower()
        if game_type not in VALID_GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        cursor = self._execute(
            """INSERT INTO games (game_type, player1_id, player2_id, start_time, created_at)
               VALUES (?, ?, ?, ?, ?)""",
            (game_type, _player_id(player1_id), _player_id(player2_id),
             _timestamp(start_time), int(time.time())),
        )
        return cursor.lastrowid

    def update_game_progress(self, game_id, total_moves, move_sequence):
        """Cache the current move list of an unfinished game."""
        cursor = self._execute(
            """UPDATE games SET total_moves = ?, move_sequence = ?, last_saved_moves = ?
               WHERE game_id = ?""",
            (int(total_moves), _sequence_text(move_sequence), int(total_moves), game_id),
        )
        return cursor.rowcount > 0

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        cursor = self._execute(
            """UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?,
                   move_sequence = ?, last_saved_moves = ?, status = 'finished'
               WHERE game_id = ?""",
            (_player_id(winner_id), _timestamp(end_time), int(total_moves),
             _sequence_text(move_sequence), int(total_moves), game_id),
        )
        return cursor.rowcount > 0

    def get_game(self, game_id):
        return self.fetch_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def get_unfinished_games(self):
        return self.fetch_all(
            "SELECT * FROM games WHERE status = 'unfinished' ORDER BY start_time DESC, game_id DESC"
        )

    def list_games(self):
        return self.fetch_all("SELECT * FROM games ORDER BY game_id DESC")

    # ----- operation logs -----
    def add_operation_log(self, game_id, action, timestamp=None):
        self._execute(
            "INSERT INTO operation_logs (game_id, timestamp, action) VALUES (?, ?, ?)",
            (game_id, int(timestamp or time.time()), str(action)),
        )

    def get_operation_logs(self, game_id):
        return self.fetch_all(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    # ----- maintenance -----
    def clear_all(self):
        with self.transaction() as conn:
            conn.execute("DELETE FROM operation_logs")
            conn.execute("DELETE FROM games")
            conn.execute("DELETE FROM players")
