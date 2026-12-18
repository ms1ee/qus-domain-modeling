"""SQLite persistence layer for players, battle records and operation logs."""
from __future__ import annotations

import os
import sqlite3

_PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DEFAULT_DB_PATH = os.path.join(_PROJECT_ROOT, "data", "battle_data.db")

VALID_GAME_TYPES = ("gomoku", "xiangqi")

_SCHEMA = [
    """CREATE TABLE IF NOT EXISTS players (
        player_id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        created_at REAL NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS games (
        game_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL,
        player1_id TEXT NOT NULL,
        player2_id TEXT NOT NULL,
        start_time REAL NOT NULL,
        end_time REAL,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id TEXT,
        victory_result TEXT NOT NULL DEFAULT '',
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'ongoing',
        end_reason TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        operation_type TEXT NOT NULL,
        timestamp REAL NOT NULL,
        detail TEXT NOT NULL DEFAULT '')""",
    "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
]


class DatabaseManager:
    """Thin SQLite wrapper with automatic table creation and transactions."""

    def __init__(self, db_path=None):
        self.db_path = db_path or DEFAULT_DB_PATH
        if self.db_path != ":memory:":
            parent = os.path.dirname(os.path.abspath(self.db_path))
            os.makedirs(parent, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        with self.conn:
            for statement in _SCHEMA:
                self.conn.execute(statement)

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def _execute(self, sql, params=()):
        with self.conn:
            return self.conn.execute(sql, params)

    def query(self, sql, params=()):
        """Run a SELECT statement and return a list of dict rows."""
        cursor = self.conn.execute(sql, params)
        return [dict(row) for row in cursor.fetchall()]

    # ----- battle records -------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Insert a new ongoing battle and return its game_id."""
        if game_type not in VALID_GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        with self.conn:
            cursor = self.conn.execute(
                "INSERT INTO games (game_type, player1_id, player2_id, start_time, "
                "total_moves, move_sequence, status) VALUES (?, ?, ?, ?, 0, '', 'ongoing')",
                (game_type, player1_id, player2_id, float(start_time)),
            )
            return cursor.lastrowid

    def update_progress(self, game_id, total_moves, move_sequence):
        """Cache-flush helper: store the current move count and key move sequence."""
        self._execute(
            "UPDATE games SET total_moves = ?, move_sequence = ? WHERE game_id = ?",
            (int(total_moves), move_sequence, game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence, reason=""):
        """Mark a battle as finished. winner_id None means a draw."""
        victory = winner_id if winner_id else "draw"
        self._execute(
            "UPDATE games SET status = 'finished', winner_id = ?, victory_result = ?, "
            "end_time = ?, total_moves = ?, move_sequence = ?, end_reason = ? WHERE game_id = ?",
            (winner_id, victory, float(end_time), int(total_moves), move_sequence, reason or "", game_id),
        )

    def get_unfinished_game(self):
        rows = self.query(
            "SELECT * FROM games WHERE status = 'ongoing' ORDER BY game_id DESC LIMIT 1"
        )
        return rows[0] if rows else None

    def get_game(self, game_id):
        rows = self.query("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def list_games(self):
        return self.query("SELECT * FROM games ORDER BY game_id")

    # ----- operation logs -------------------------------------------------
    def add_operation_log(self, game_id, operation_type, timestamp, detail=""):
        self._execute(
            "INSERT INTO operation_logs (game_id, operation_type, timestamp, detail) VALUES (?, ?, ?, ?)",
            (game_id, operation_type, float(timestamp), detail or ""),
        )

    def list_operation_logs(self, game_id):
        return self.query(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    # ----- players --------------------------------------------------------
    def create_player(self, player_id, name, created_at):
        self._execute(
            "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
            (player_id, name, float(created_at)),
        )

    def list_players(self):
        return self.query("SELECT * FROM players ORDER BY created_at, player_id")

    def get_player(self, player_id):
        rows = self.query("SELECT * FROM players WHERE player_id = ?", (player_id,))
        return rows[0] if rows else None

    def get_player_by_name(self, name):
        rows = self.query("SELECT * FROM players WHERE name = ?", (name,))
        return rows[0] if rows else None

    def delete_player(self, player_id):
        with self.conn:
            cursor = self.conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cursor.rowcount > 0

    # ----- maintenance ----------------------------------------------------
    def clear_all(self):
        """Remove all players, battles and logs."""
        with self.conn:
            self.conn.execute("DELETE FROM operation_logs")
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
