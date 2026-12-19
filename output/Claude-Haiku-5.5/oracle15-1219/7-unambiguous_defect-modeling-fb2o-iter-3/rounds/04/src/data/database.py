"""SQLite persistence layer: players, battles, operation logs and recovery snapshots."""

import os
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime

from utils.config import DEFAULT_DB_PATH


def _player_key(value):
    """Accept a player ID string or an object exposing ``player_id``."""
    if value is None:
        return None
    if hasattr(value, "player_id"):
        return str(value.player_id)
    return str(value)


def _timestamp(value):
    """Accept a Unix timestamp (number) or a datetime and return a float timestamp."""
    if value is None:
        return time.time()
    if isinstance(value, datetime):
        return value.timestamp()
    return float(value)


class DatabaseManager:
    """Manages the SQLite database used by the whole system.

    Tables are created automatically. Every write runs inside a transaction
    that is committed on success and rolled back on failure.
    """

    def __init__(self, db_path=DEFAULT_DB_PATH):
        self.db_path = db_path
        self.transaction_state = "idle"
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self._conn = sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row
        self._create_tables()

    # ------------------------------------------------------------------
    # connection / transaction handling
    # ------------------------------------------------------------------
    def close(self):
        if self._conn is not None:
            self._conn.close()
            self._conn = None
            self.transaction_state = "closed"

    @contextmanager
    def _transaction(self):
        if self._conn is None:
            raise RuntimeError("数据库连接已关闭。")
        self.transaction_state = "active"
        try:
            yield self._conn
            self._conn.commit()
            self.transaction_state = "committed"
        except Exception:
            self._conn.rollback()
            self.transaction_state = "rolled_back"
            raise

    def _execute(self, sql, params=()):
        with self._transaction() as conn:
            cursor = conn.execute(sql, params)
            return cursor.lastrowid, cursor.rowcount

    def _fetch_all(self, sql, params=()):
        with self._transaction() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def _fetch_one(self, sql, params=()):
        rows = self._fetch_all(sql, params)
        return rows[0] if rows else None

    def _create_tables(self):
        statements = [
            """CREATE TABLE IF NOT EXISTS players (
                player_id TEXT PRIMARY KEY,
                name TEXT NOT NULL UNIQUE,
                level INTEGER NOT NULL DEFAULT 1,
                created_at REAL NOT NULL)""",
            """CREATE TABLE IF NOT EXISTS battles (
                battle_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_type TEXT NOT NULL,
                player1_id TEXT NOT NULL,
                player2_id TEXT NOT NULL,
                start_time REAL NOT NULL,
                end_time REAL,
                total_moves INTEGER NOT NULL DEFAULT 0,
                winner_id TEXT,
                result TEXT,
                move_sequence TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'in_progress',
                created_at REAL NOT NULL)""",
            """CREATE TABLE IF NOT EXISTS operation_logs (
                log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                battle_id INTEGER NOT NULL,
                operation_type TEXT NOT NULL,
                timestamp REAL NOT NULL,
                description TEXT)""",
            """CREATE TABLE IF NOT EXISTS recovery_snapshots (
                snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
                battle_id INTEGER NOT NULL,
                cached_move_count INTEGER NOT NULL,
                saved_at REAL NOT NULL,
                state_data TEXT NOT NULL)""",
        ]
        with self._transaction() as conn:
            for statement in statements:
                conn.execute(statement)

    # ------------------------------------------------------------------
    # players
    # ------------------------------------------------------------------
    def add_player(self, player_id, name, level, created_at):
        self._execute(
            "INSERT INTO players(player_id, name, level, created_at) VALUES (?, ?, ?, ?)",
            (player_id, name, level, created_at),
        )

    def delete_player(self, player_id):
        _, rowcount = self._execute("DELETE FROM players WHERE player_id = ?", (player_id,))
        return rowcount > 0

    def get_players(self):
        return self._fetch_all("SELECT * FROM players ORDER BY created_at, player_id")

    def get_player(self, player_id):
        return self._fetch_one("SELECT * FROM players WHERE player_id = ?", (player_id,))

    def player_name_exists(self, name):
        return self._fetch_one("SELECT 1 AS found FROM players WHERE name = ?", (name,)) is not None

    def count_players(self):
        row = self._fetch_one("SELECT COUNT(*) AS total FROM players")
        return int(row["total"]) if row else 0

    def max_player_number(self):
        highest = 0
        for row in self._fetch_all("SELECT player_id FROM players"):
            digits = row["player_id"][1:]
            if digits.isdigit():
                highest = max(highest, int(digits))
        return highest

    def update_player_level(self, player_id, level):
        self._execute("UPDATE players SET level = ? WHERE player_id = ?", (level, player_id))

    # ------------------------------------------------------------------
    # battles
    # ------------------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        game_id, _ = self._execute(
            """INSERT INTO battles (game_type, player1_id, player2_id, start_time,
                   total_moves, move_sequence, status, created_at)
               VALUES (?, ?, ?, ?, 0, '', 'in_progress', ?)""",
            (game_type, _player_key(player1_id), _player_key(player2_id),
             _timestamp(start_time), time.time()),
        )
        return game_id

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        winner = _player_key(winner_id)
        result = "draw" if winner is None else "win"
        self._execute(
            """UPDATE battles SET winner_id = ?, end_time = ?, total_moves = ?,
                   move_sequence = ?, result = ?, status = 'finished'
               WHERE battle_id = ?""",
            (winner, _timestamp(end_time), total_moves, move_sequence, result, game_id),
        )

    def update_battle_progress(self, game_id, total_moves, move_sequence):
        self._execute(
            "UPDATE battles SET total_moves = ?, move_sequence = ? WHERE battle_id = ?",
            (total_moves, move_sequence, game_id),
        )

    def get_battle(self, game_id):
        return self._fetch_one("SELECT * FROM battles WHERE battle_id = ?", (game_id,))

    def list_battles(self):
        return self._fetch_all("SELECT * FROM battles ORDER BY battle_id")

    def get_unfinished_battles(self):
        return self._fetch_all(
            "SELECT * FROM battles WHERE status = 'in_progress' ORDER BY start_time, battle_id"
        )

    def get_finished_battles(self, game_type=None):
        if game_type is None:
            return self._fetch_all(
                "SELECT * FROM battles WHERE status = 'finished' ORDER BY start_time, battle_id"
            )
        return self._fetch_all(
            "SELECT * FROM battles WHERE status = 'finished' AND game_type = ? "
            "ORDER BY start_time, battle_id",
            (game_type,),
        )

    # ------------------------------------------------------------------
    # recovery snapshots and operation logs
    # ------------------------------------------------------------------
    def save_recovery_snapshot(self, game_id, cached_move_count, state_data):
        self._execute(
            """INSERT INTO recovery_snapshots (battle_id, cached_move_count, saved_at, state_data)
               VALUES (?, ?, ?, ?)""",
            (game_id, cached_move_count, time.time(), state_data),
        )

    def get_latest_snapshot(self, game_id):
        return self._fetch_one(
            """SELECT * FROM recovery_snapshots WHERE battle_id = ?
               ORDER BY snapshot_id DESC LIMIT 1""",
            (game_id,),
        )

    def add_operation_log(self, game_id, operation_type, description):
        self._execute(
            """INSERT INTO operation_logs (battle_id, operation_type, timestamp, description)
               VALUES (?, ?, ?, ?)""",
            (game_id, operation_type, time.time(), description),
        )

    def get_operation_logs(self, game_id):
        return self._fetch_all(
            "SELECT * FROM operation_logs WHERE battle_id = ? ORDER BY log_id", (game_id,)
        )

    # ------------------------------------------------------------------
    # maintenance
    # ------------------------------------------------------------------
    def clear_all_data(self):
        with self._transaction() as conn:
            for table in ("recovery_snapshots", "operation_logs", "battles", "players"):
                conn.execute(f"DELETE FROM {table}")
