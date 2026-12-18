"""SQLite persistence layer with automatic table creation and transactions."""

import os
import sqlite3
import time
import uuid
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")
KEY_OPENING_MOVES = 6
KEY_ENDING_MOVES = 4
KEY_SEQUENCE_THRESHOLD = 10

SCHEMA_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS players (
        player_id TEXT PRIMARY KEY,
        name TEXT NOT NULL UNIQUE,
        created_at REAL NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS games (
        game_id INTEGER PRIMARY KEY AUTOINCREMENT,
        battle_id TEXT NOT NULL,
        game_type TEXT NOT NULL,
        player1_id TEXT NOT NULL,
        player2_id TEXT NOT NULL,
        start_time REAL NOT NULL,
        end_time REAL,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id TEXT,
        result TEXT,
        key_move_sequence TEXT NOT NULL DEFAULT '',
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'ongoing'
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER,
        player_id TEXT,
        operation_type TEXT NOT NULL,
        timestamp REAL NOT NULL,
        details TEXT NOT NULL DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS recovery_cache (
        cache_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        saved_at REAL NOT NULL,
        pending_move_count INTEGER NOT NULL,
        pending_moves TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS system_state (
        state_key TEXT PRIMARY KEY,
        state_value TEXT
    )
    """,
]

CLEARABLE_TABLES = ("recovery_cache", "operation_logs", "games", "players", "system_state")


def _player_id(value):
    """Accept a player ID string or a Player-like object and return the ID."""
    if value is None:
        return None
    if hasattr(value, "player_id"):
        return value.player_id
    return value


class DatabaseManager:
    """Thin data-access layer over SQLite."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.is_initialized = False
        self._initialize()

    def _initialize(self):
        with self.transaction():
            for statement in SCHEMA_STATEMENTS:
                self.conn.execute(statement)
        self.is_initialized = True

    @contextmanager
    def transaction(self):
        """Commit on success, roll back on any exception."""
        try:
            yield self.conn
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None
        self.is_initialized = False

    def _query(self, sql, params=()):
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    def _write(self, sql, params=()):
        with self.transaction():
            cursor = self.conn.execute(sql, params)
            return cursor.lastrowid, cursor.rowcount

    # ----- players -----
    def insert_player(self, player_id, name, created_at):
        self._write(
            "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
            (player_id, name, created_at),
        )

    def count_players(self):
        return self._query("SELECT COUNT(*) AS n FROM players")[0]["n"]

    def list_players(self):
        return self._query("SELECT * FROM players ORDER BY created_at, name")

    def get_player(self, player_id):
        rows = self._query("SELECT * FROM players WHERE player_id = ?", (player_id,))
        return rows[0] if rows else None

    def delete_player(self, player_id):
        _, count = self._write("DELETE FROM players WHERE player_id = ?", (player_id,))
        return count > 0

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        battle_id = uuid.uuid4().hex
        game_id, _ = self._write(
            "INSERT INTO games (battle_id, game_type, player1_id, player2_id, start_time, status) "
            "VALUES (?, ?, ?, ?, ?, 'ongoing')",
            (battle_id, game_type, _player_id(player1_id), _player_id(player2_id), start_time),
        )
        return game_id

    def update_game_progress(self, game_id, total_moves, move_sequence):
        self._write(
            "UPDATE games SET total_moves = ?, move_sequence = ? WHERE game_id = ?",
            (total_moves, move_sequence, game_id),
        )

    def save_recovery_cache(self, game_id, pending_moves, pending_count, saved_at):
        self._write(
            "INSERT INTO recovery_cache (game_id, saved_at, pending_move_count, pending_moves) "
            "VALUES (?, ?, ?, ?)",
            (game_id, saved_at, pending_count, pending_moves),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence, reason=""):
        tokens = move_sequence.split()
        if len(tokens) <= KEY_SEQUENCE_THRESHOLD:
            key_tokens = tokens
        else:
            key_tokens = tokens[:KEY_OPENING_MOVES] + tokens[-KEY_ENDING_MOVES:]
        winner = _player_id(winner_id)
        result = reason or ("draw" if winner is None else "win")
        self._write(
            "UPDATE games SET end_time = ?, total_moves = ?, winner_id = ?, result = ?, "
            "key_move_sequence = ?, move_sequence = ?, status = 'finished' WHERE game_id = ?",
            (end_time, total_moves, winner, result, " ".join(key_tokens), move_sequence, game_id),
        )

    def get_unfinished_game(self):
        rows = self._query(
            "SELECT * FROM games WHERE status = 'ongoing' ORDER BY game_id DESC LIMIT 1"
        )
        return rows[0] if rows else None

    def list_games(self):
        return self._query("SELECT * FROM games ORDER BY start_time, game_id")

    # ----- logs -----
    def add_operation_log(self, game_id, player_id, operation_type, details=""):
        self._write(
            "INSERT INTO operation_logs (game_id, player_id, operation_type, timestamp, details) "
            "VALUES (?, ?, ?, ?, ?)",
            (game_id, _player_id(player_id), operation_type, time.time(), details),
        )

    def list_operation_logs(self, game_id=None):
        if game_id is None:
            return self._query("SELECT * FROM operation_logs ORDER BY log_id")
        return self._query(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    # ----- system state -----
    def set_state(self, key, value):
        self._write(
            "INSERT OR REPLACE INTO system_state (state_key, state_value) VALUES (?, ?)",
            (key, str(value)),
        )

    def get_state(self, key, default=None):
        rows = self._query("SELECT state_value FROM system_state WHERE state_key = ?", (key,))
        return rows[0]["state_value"] if rows else default

    # ----- maintenance -----
    def clear_all_data(self):
        with self.transaction():
            for table in CLEARABLE_TABLES:
                self.conn.execute(f"DELETE FROM {table}")
