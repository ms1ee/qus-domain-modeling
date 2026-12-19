"""SQLite persistence layer for players and battle records."""
from __future__ import annotations

import os
import sqlite3
import time

GAME_TYPES = ("gomoku", "xiangqi")
STATUS_ONGOING = "ongoing"
STATUS_FINISHED = "finished"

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
    game_type TEXT NOT NULL,
    player1_id INTEGER NOT NULL,
    player2_id INTEGER NOT NULL,
    start_time INTEGER NOT NULL,
    end_time INTEGER,
    total_moves INTEGER NOT NULL DEFAULT 0,
    winner_id INTEGER,
    move_sequence TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'ongoing',
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL
)
"""


class DatabaseManager:
    """Owns the SQLite connection, creates tables and wraps transactions."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            folder = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(folder, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        with self.conn:
            self.conn.execute(_CREATE_PLAYERS)
            self.conn.execute(_CREATE_GAMES)
            self.conn.execute("CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)")
            self.conn.execute("CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)")

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    # ----- generic helpers -------------------------------------------------
    def _write(self, sql, params=()):
        """Execute a write statement inside a transaction (commit or rollback)."""
        with self.conn:
            cursor = self.conn.execute(sql, params)
        return cursor

    def query(self, sql, params=()):
        cursor = self.conn.execute(sql, params)
        return [dict(row) for row in cursor.fetchall()]

    def query_one(self, sql, params=()):
        cursor = self.conn.execute(sql, params)
        row = cursor.fetchone()
        return dict(row) if row is not None else None

    # ----- players ---------------------------------------------------------
    def add_player(self, name):
        """Insert a player. Returns the new player_id, or None if the name exists."""
        try:
            cursor = self._write("INSERT INTO players(name, created_at) VALUES(?, ?)",
                                 (name, int(time.time())))
            return cursor.lastrowid
        except sqlite3.IntegrityError:
            return None

    def delete_player(self, player_id):
        cursor = self._write("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cursor.rowcount > 0

    def get_player(self, player_id):
        return self.query_one("SELECT player_id, name FROM players WHERE player_id = ?",
                              (player_id,))

    def list_players(self):
        return self.query("SELECT player_id, name FROM players ORDER BY player_id")

    def player_count(self):
        row = self.query_one("SELECT COUNT(*) AS cnt FROM players")
        return int(row["cnt"]) if row else 0

    # ----- games -----------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Create an ongoing battle record and return its game_id."""
        if game_type not in GAME_TYPES:
            raise ValueError(f"unknown game type: {game_type}")
        now = int(time.time())
        cursor = self._write(
            "INSERT INTO games(game_type, player1_id, player2_id, start_time, end_time, "
            "total_moves, winner_id, move_sequence, status, created_at, updated_at) "
            "VALUES(?, ?, ?, ?, NULL, 0, NULL, '', ?, ?, ?)",
            (game_type, player1_id, player2_id, int(start_time), STATUS_ONGOING, now, now),
        )
        return cursor.lastrowid

    def update_progress(self, game_id, total_moves, move_sequence):
        """Cache flush of an ongoing battle (used every few moves and on exit)."""
        self._write("UPDATE games SET total_moves = ?, move_sequence = ?, updated_at = ? "
                    "WHERE game_id = ?",
                    (int(total_moves), move_sequence, int(time.time()), game_id))

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        self._write("UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
                    "move_sequence = ?, status = ?, updated_at = ? WHERE game_id = ?",
                    (winner_id, int(end_time), int(total_moves), move_sequence,
                     STATUS_FINISHED, int(time.time()), game_id))

    def get_game(self, game_id):
        return self.query_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def list_games(self, status=None):
        if status is None:
            return self.query("SELECT * FROM games ORDER BY game_id")
        return self.query("SELECT * FROM games WHERE status = ? ORDER BY game_id", (status,))

    def get_unfinished_games(self):
        return self.list_games(STATUS_ONGOING)

    def clear_all(self):
        """Delete all players and battle records, resetting id counters."""
        with self.conn:
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
            self.conn.execute("DELETE FROM sqlite_sequence")
