"""SQLite persistence layer for players and battle records."""

import datetime
import os
import sqlite3
import time

from utils.config import DEFAULT_SETTINGS

VALID_GAME_TYPES = ("gomoku", "xiangqi")

_CREATE_PLAYERS = """
CREATE TABLE IF NOT EXISTS players (
    player_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    created_at INTEGER NOT NULL
)
"""

_CREATE_GAMES = """
CREATE TABLE IF NOT EXISTS games (
    game_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
    player1_id INTEGER NOT NULL,
    player2_id INTEGER NOT NULL,
    start_time INTEGER NOT NULL,
    end_time INTEGER,
    total_moves INTEGER NOT NULL DEFAULT 0,
    winner_id INTEGER,
    move_sequence TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'ongoing' CHECK (status IN ('ongoing', 'finished')),
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL
)
"""


def _to_player_id(value):
    """Accept a player ID or a Player-like object and return the integer ID (or None)."""
    if value is None:
        return None
    return getattr(value, "player_id", value)


def _to_timestamp(value):
    """Accept a Unix timestamp, a datetime, or a numeric string and return an int timestamp."""
    if isinstance(value, datetime.datetime):
        return int(value.timestamp())
    if isinstance(value, str):
        return int(float(value))
    return int(value)


class DatabaseManager:
    """Owns the SQLite connection and exposes CRUD helpers with transactions."""

    def __init__(self, db_path=None):
        self.db_path = db_path or DEFAULT_SETTINGS["db_path"]
        if self.db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(self.db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self.create_tables()

    def create_tables(self):
        with self.conn:
            self.conn.execute(_CREATE_PLAYERS)
            self.conn.execute(_CREATE_GAMES)
            self.conn.execute("CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)")
            self.conn.execute("CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)")

    def close(self):
        self.conn.close()

    def fetch_all(self, sql, params=()):
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    def fetch_one(self, sql, params=()):
        row = self.conn.execute(sql, params).fetchone()
        return dict(row) if row is not None else None

    # ----- players -----
    def insert_player(self, name, created_at):
        """Insert a player; returns player_id, or None if the name already exists."""
        try:
            with self.conn:
                cursor = self.conn.execute(
                    "INSERT INTO players (name, created_at) VALUES (?, ?)",
                    (name, _to_timestamp(created_at)),
                )
                return cursor.lastrowid
        except sqlite3.IntegrityError:
            return None

    def get_players(self):
        return self.fetch_all("SELECT player_id, name, created_at FROM players ORDER BY player_id")

    def get_player(self, player_id):
        return self.fetch_one(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (_to_player_id(player_id),),
        )

    def count_players(self):
        return self.fetch_one("SELECT COUNT(*) AS n FROM players")["n"]

    def delete_player(self, player_id):
        with self.conn:
            cursor = self.conn.execute(
                "DELETE FROM players WHERE player_id = ?", (_to_player_id(player_id),)
            )
            return cursor.rowcount > 0

    def has_ongoing_game(self, player_id):
        pid = _to_player_id(player_id)
        row = self.fetch_one(
            "SELECT COUNT(*) AS n FROM games WHERE status = 'ongoing' "
            "AND (player1_id = ? OR player2_id = ?)",
            (pid, pid),
        )
        return row["n"] > 0

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Create an ongoing battle record and return its game_id."""
        if game_type not in VALID_GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        now = int(time.time())
        with self.conn:
            cursor = self.conn.execute(
                "INSERT INTO games (game_type, player1_id, player2_id, start_time, end_time, "
                "total_moves, winner_id, move_sequence, status, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, NULL, 0, NULL, '', 'ongoing', ?, ?)",
                (game_type, _to_player_id(player1_id), _to_player_id(player2_id),
                 _to_timestamp(start_time), now, now),
            )
            return cursor.lastrowid

    def save_progress(self, game_id, move_sequence, total_moves):
        """Checkpoint the move sequence of an ongoing battle (real-time logging)."""
        with self.conn:
            self.conn.execute(
                "UPDATE games SET move_sequence = ?, total_moves = ?, updated_at = ? "
                "WHERE game_id = ? AND status = 'ongoing'",
                (move_sequence, int(total_moves), int(time.time()), game_id),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        """Mark a battle as finished with its result."""
        with self.conn:
            self.conn.execute(
                "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
                "move_sequence = ?, status = 'finished', updated_at = ? WHERE game_id = ?",
                (_to_player_id(winner_id), _to_timestamp(end_time), int(total_moves),
                 move_sequence, int(time.time()), game_id),
            )

    def get_game(self, game_id):
        return self.fetch_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def get_ongoing_games(self):
        return self.fetch_all("SELECT * FROM games WHERE status = 'ongoing' ORDER BY start_time")

    def get_finished_games(self):
        return self.fetch_all("SELECT * FROM games WHERE status = 'finished' ORDER BY end_time DESC")

    # ----- maintenance -----
    def clear_all_data(self):
        """Remove every player and battle record."""
        with self.conn:
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
            try:
                self.conn.execute("DELETE FROM sqlite_sequence")
            except sqlite3.OperationalError:
                pass
