"""SQLite data access layer with automatic schema creation and transactions."""
from __future__ import annotations

import os
import sqlite3
import time
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS players (
    player_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    created_at REAL NOT NULL
);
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
    status TEXT NOT NULL DEFAULT 'ongoing',
    result TEXT
);
CREATE TABLE IF NOT EXISTS move_logs (
    move_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id INTEGER NOT NULL,
    move_number INTEGER NOT NULL,
    coordinate TEXT NOT NULL,
    player_color TEXT NOT NULL,
    timestamp REAL NOT NULL,
    is_undone INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS operation_logs (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id INTEGER NOT NULL,
    operation_type TEXT NOT NULL,
    timestamp REAL NOT NULL,
    description TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS recovery_checkpoints (
    checkpoint_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id INTEGER NOT NULL,
    saved_at REAL NOT NULL,
    move_count INTEGER NOT NULL,
    snapshot TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS system_state (
    key TEXT PRIMARY KEY,
    value TEXT
);
"""

_DATA_TABLES = ("move_logs", "operation_logs", "recovery_checkpoints", "games", "players")


class DatabaseManager:
    """Owns the SQLite connection and exposes persistence operations."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            folder = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(folder, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(_SCHEMA)
        self.conn.commit()

    def close(self):
        if self.conn is not None:
            try:
                self.conn.commit()
            finally:
                self.conn.close()
                self.conn = None

    @contextmanager
    def transaction(self):
        cursor = self.conn.cursor()
        try:
            yield cursor
            self.conn.commit()
        except BaseException:
            self.conn.rollback()
            raise

    def fetch_all(self, sql, params=()):
        return [dict(row) for row in self.conn.execute(sql, tuple(params)).fetchall()]

    def fetch_one(self, sql, params=()):
        row = self.conn.execute(sql, tuple(params)).fetchone()
        return dict(row) if row is not None else None

    def _execute_write(self, sql, params=()):
        with self.transaction() as cursor:
            cursor.execute(sql, tuple(params))
            return cursor.lastrowid

    # ----- players -----
    def create_player(self, player_id, name, created_at=None):
        try:
            self._execute_write(
                "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
                (player_id, name, created_at if created_at is not None else time.time()),
            )
            return True
        except sqlite3.IntegrityError:
            return False

    def list_players(self):
        return self.fetch_all(
            "SELECT player_id, name, created_at FROM players ORDER BY created_at, player_id"
        )

    def get_player(self, player_id):
        return self.fetch_one(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?", (player_id,)
        )

    def delete_player(self, player_id):
        with self.transaction() as cursor:
            cursor.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cursor.rowcount > 0

    def count_players(self):
        row = self.fetch_one("SELECT COUNT(*) AS n FROM players")
        return int(row["n"]) if row else 0

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        return self._execute_write(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, status) "
            "VALUES (?, ?, ?, ?, 'ongoing')",
            (game_type, player1_id, player2_id, start_time),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        result = "win" if winner_id else "draw"
        self._execute_write(
            "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, move_sequence = ?, "
            "status = 'finished', result = ? WHERE game_id = ?",
            (winner_id, end_time, total_moves, move_sequence, result, game_id),
        )

    def set_result_label(self, game_id, label):
        self._execute_write("UPDATE games SET result = ? WHERE game_id = ?", (label, game_id))

    def update_game_progress(self, game_id, total_moves, move_sequence):
        self._execute_write(
            "UPDATE games SET total_moves = ?, move_sequence = ? WHERE game_id = ?",
            (total_moves, move_sequence, game_id),
        )

    def get_game(self, game_id):
        return self.fetch_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def list_games(self, status=None):
        if status:
            return self.fetch_all(
                "SELECT * FROM games WHERE status = ? ORDER BY start_time DESC, game_id DESC",
                (status,),
            )
        return self.fetch_all("SELECT * FROM games ORDER BY start_time DESC, game_id DESC")

    # ----- moves -----
    def add_move(self, game_id, move_number, coordinate, player_color, timestamp=None):
        self._execute_write(
            "INSERT INTO move_logs (game_id, move_number, coordinate, player_color, timestamp, is_undone) "
            "VALUES (?, ?, ?, ?, ?, 0)",
            (game_id, move_number, coordinate, player_color,
             timestamp if timestamp is not None else time.time()),
        )

    def mark_move_undone(self, game_id, move_number):
        self._execute_write(
            "UPDATE move_logs SET is_undone = 1 WHERE game_id = ? AND move_number = ? AND is_undone = 0",
            (game_id, move_number),
        )

    def discard_moves_after(self, game_id, last_number):
        self._execute_write(
            "UPDATE move_logs SET is_undone = 1 WHERE game_id = ? AND move_number > ? AND is_undone = 0",
            (game_id, last_number),
        )

    def get_active_moves(self, game_id):
        return self.fetch_all(
            "SELECT move_number, coordinate, player_color, timestamp FROM move_logs "
            "WHERE game_id = ? AND is_undone = 0 ORDER BY move_number",
            (game_id,),
        )

    # ----- operation logs -----
    def add_operation_log(self, game_id, operation_type, description="", timestamp=None):
        self._execute_write(
            "INSERT INTO operation_logs (game_id, operation_type, timestamp, description) VALUES (?, ?, ?, ?)",
            (game_id, operation_type, timestamp if timestamp is not None else time.time(), description),
        )

    def get_operation_logs(self, game_id):
        return self.fetch_all(
            "SELECT log_id, operation_type, timestamp, description FROM operation_logs "
            "WHERE game_id = ? ORDER BY log_id",
            (game_id,),
        )

    # ----- recovery checkpoints -----
    def save_checkpoint(self, game_id, move_count, snapshot, saved_at=None):
        self._execute_write(
            "INSERT INTO recovery_checkpoints (game_id, saved_at, move_count, snapshot) VALUES (?, ?, ?, ?)",
            (game_id, saved_at if saved_at is not None else time.time(), move_count, snapshot),
        )

    def get_latest_checkpoint(self, game_id):
        return self.fetch_one(
            "SELECT * FROM recovery_checkpoints WHERE game_id = ? ORDER BY checkpoint_id DESC LIMIT 1",
            (game_id,),
        )

    # ----- system state -----
    def set_state(self, key, value):
        self._execute_write(
            "INSERT INTO system_state (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )

    def get_state(self, key, default=None):
        row = self.fetch_one("SELECT value FROM system_state WHERE key = ?", (key,))
        return row["value"] if row else default

    # ----- maintenance -----
    def clear_all_data(self):
        with self.transaction() as cursor:
            for table in _DATA_TABLES:
                cursor.execute(f"DELETE FROM {table}")
            cursor.execute("DELETE FROM system_state")
