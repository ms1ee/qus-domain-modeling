"""SQLite persistence layer: players, battle records and battle operation logs."""

import os
import sqlite3
import time
import uuid
from contextlib import contextmanager
from datetime import datetime

KEY_MOVE_COUNT = 6
VALID_GAME_TYPES = ("gomoku", "xiangqi")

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
        game_id TEXT PRIMARY KEY,
        game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
        player1_id TEXT NOT NULL,
        player2_id TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'in_progress',
        start_time REAL NOT NULL,
        end_time REAL,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id TEXT,
        victory_result TEXT,
        move_sequence TEXT NOT NULL DEFAULT '',
        key_move_sequence TEXT NOT NULL DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS battle_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id TEXT NOT NULL,
        timestamp REAL NOT NULL,
        operation_type TEXT NOT NULL,
        content TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
    "CREATE INDEX IF NOT EXISTS idx_logs_game ON battle_logs(game_id)",
]


def _player_id(value):
    """Accept a player ID string or an object exposing player_id."""
    if value is None:
        return None
    return getattr(value, "player_id", value)


def _timestamp(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.timestamp()
    return float(value)


def _moves_text(move_sequence):
    """Accept a space-separated string or a list/tuple of moves."""
    if move_sequence is None:
        return ""
    if isinstance(move_sequence, (list, tuple)):
        return " ".join(str(move) for move in move_sequence)
    return str(move_sequence)


class DatabaseManager:
    """Thin SQLite wrapper with automatic schema creation and transactions."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self._conn = sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self):
        with self.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)

    @contextmanager
    def transaction(self):
        try:
            yield self._conn
        except BaseException:
            self._conn.rollback()
            raise
        else:
            self._conn.commit()

    def close(self):
        self._conn.close()

    def _execute(self, sql, params=()):
        with self.transaction() as conn:
            cursor = conn.execute(sql, params)
            return cursor.rowcount

    def _fetch_all(self, sql, params=()):
        rows = self._conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def _fetch_one(self, sql, params=()):
        row = self._conn.execute(sql, params).fetchone()
        return dict(row) if row is not None else None

    # Battle records ------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in VALID_GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        game_id = uuid.uuid4().hex
        self._execute(
            """
            INSERT INTO games (game_id, game_type, player1_id, player2_id, status,
                               start_time, total_moves, move_sequence, key_move_sequence)
            VALUES (?, ?, ?, ?, 'in_progress', ?, 0, '', '')
            """,
            (game_id, game_type, _player_id(player1_id), _player_id(player2_id),
             _timestamp(start_time)),
        )
        return game_id

    def save_progress(self, game_id, total_moves, move_sequence):
        """Cache-style checkpoint of an unfinished battle (used for recovery)."""
        self._execute(
            """
            UPDATE games SET total_moves = ?, move_sequence = ?
            WHERE game_id = ? AND status = 'in_progress'
            """,
            (int(total_moves), _moves_text(move_sequence), game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        winner = _player_id(winner_id)
        moves = _moves_text(move_sequence)
        tokens = moves.split()
        key_sequence = " ".join(tokens[:KEY_MOVE_COUNT])
        victory_result = winner if winner else "draw"
        self._execute(
            """
            UPDATE games
            SET status = 'finished', winner_id = ?, victory_result = ?, end_time = ?,
                total_moves = ?, move_sequence = ?, key_move_sequence = ?
            WHERE game_id = ?
            """,
            (winner, victory_result, _timestamp(end_time), int(total_moves),
             moves, key_sequence, game_id),
        )

    def get_game(self, game_id):
        return self._fetch_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def list_games(self, status=None):
        if status is None:
            return self._fetch_all("SELECT * FROM games ORDER BY start_time DESC, rowid DESC")
        return self._fetch_all(
            "SELECT * FROM games WHERE status = ? ORDER BY start_time DESC, rowid DESC",
            (status,),
        )

    def list_finished_games(self):
        return self.list_games(status="finished")

    def list_unfinished_games(self):
        return self.list_games(status="in_progress")

    # Operation logs ------------------------------------------------------
    def add_log(self, game_id, operation_type, content, timestamp=None):
        ts = time.time() if timestamp is None else _timestamp(timestamp)
        self._execute(
            "INSERT INTO battle_logs (game_id, timestamp, operation_type, content) VALUES (?, ?, ?, ?)",
            (game_id, ts, operation_type, content),
        )

    def get_logs(self, game_id):
        return self._fetch_all(
            "SELECT * FROM battle_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    # Players -------------------------------------------------------------
    def create_player(self, player_id, name, created_at):
        try:
            self._execute(
                "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
                (player_id, name, _timestamp(created_at)),
            )
        except sqlite3.IntegrityError:
            return False
        return True

    def get_player(self, player_id):
        return self._fetch_one("SELECT * FROM players WHERE player_id = ?",
                               (_player_id(player_id),))

    def get_player_by_name(self, name):
        return self._fetch_one("SELECT * FROM players WHERE name = ?", (name,))

    def list_players(self):
        return self._fetch_all("SELECT * FROM players ORDER BY created_at, name")

    def delete_player(self, player_id):
        return self._execute("DELETE FROM players WHERE player_id = ?",
                             (_player_id(player_id),)) > 0

    # Maintenance ---------------------------------------------------------
    def clear_all_data(self):
        with self.transaction() as conn:
            conn.execute("DELETE FROM battle_logs")
            conn.execute("DELETE FROM games")
            conn.execute("DELETE FROM players")
