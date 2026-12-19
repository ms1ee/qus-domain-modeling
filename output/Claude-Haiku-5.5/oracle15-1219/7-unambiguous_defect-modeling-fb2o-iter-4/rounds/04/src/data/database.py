"""SQLite persistence layer for players, battle records and operation logs."""

import os
import sqlite3
import uuid

GAME_TYPES = ("gomoku", "xiangqi")
IN_PROGRESS_STATUS = "in_progress"

_SCHEMA = [
    """CREATE TABLE IF NOT EXISTS players (
        player_id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        level INTEGER NOT NULL DEFAULT 1,
        created_at REAL NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS games (
        game_id INTEGER PRIMARY KEY AUTOINCREMENT,
        battle_id TEXT NOT NULL UNIQUE,
        game_type TEXT NOT NULL,
        player1_id TEXT NOT NULL,
        player2_id TEXT NOT NULL,
        start_time REAL NOT NULL,
        end_time REAL,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id TEXT,
        victory_result TEXT,
        key_move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'in_progress',
        display_style TEXT NOT NULL DEFAULT 'standard',
        last_update REAL
    )""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        operation_type TEXT NOT NULL,
        description TEXT NOT NULL,
        timestamp REAL NOT NULL
    )""",
]


class DatabaseManager:
    """Owns the SQLite connection and exposes persistence operations."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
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

    def _write(self, sql, params=()):
        with self.conn:
            return self.conn.execute(sql, params)

    def fetch_all(self, sql, params=()):
        cursor = self.conn.execute(sql, params)
        return [dict(row) for row in cursor.fetchall()]

    def fetch_one(self, sql, params=()):
        rows = self.fetch_all(sql, params)
        return rows[0] if rows else None

    # ----- players -----

    def insert_player(self, player_id, name, level, created_at):
        self._write(
            "INSERT INTO players (player_id, name, level, created_at) VALUES (?, ?, ?, ?)",
            (player_id, name, level, created_at),
        )

    def update_player_level(self, player_id, level):
        return self._write(
            "UPDATE players SET level = ? WHERE player_id = ?", (level, player_id)
        ).rowcount > 0

    def delete_player(self, player_id):
        return self._write(
            "DELETE FROM players WHERE player_id = ?", (player_id,)
        ).rowcount > 0

    def get_player(self, player_id):
        return self.fetch_one("SELECT * FROM players WHERE player_id = ?", (player_id,))

    def list_players(self):
        return self.fetch_all("SELECT * FROM players ORDER BY created_at, name")

    def count_players(self):
        return self.fetch_one("SELECT COUNT(*) AS n FROM players")["n"]

    def player_name_exists(self, name):
        return self.fetch_one(
            "SELECT 1 AS found FROM players WHERE name = ? COLLATE NOCASE", (name,)
        ) is not None

    # ----- games -----

    def create_game_record(self, game_type, player1_id, player2_id, start_time, display_style="standard"):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        battle_id = uuid.uuid4().hex[:12].upper()
        with self.conn:
            cursor = self.conn.execute(
                """INSERT INTO games (battle_id, game_type, player1_id, player2_id, start_time,
                       end_time, total_moves, winner_id, victory_result, key_move_sequence,
                       status, display_style, last_update)
                   VALUES (?, ?, ?, ?, ?, NULL, 0, NULL, NULL, '', ?, ?, ?)""",
                (battle_id, game_type, player1_id, player2_id, start_time,
                 IN_PROGRESS_STATUS, display_style, start_time),
            )
            return cursor.lastrowid

    def update_game_progress(self, game_id, total_moves, move_sequence):
        import time
        self._write(
            "UPDATE games SET total_moves = ?, key_move_sequence = ?, last_update = ? WHERE game_id = ?",
            (total_moves, move_sequence, time.time(), game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence, status="finished"):
        victory = winner_id if winner_id else "draw"
        self._write(
            """UPDATE games SET winner_id = ?, victory_result = ?, end_time = ?,
                   total_moves = ?, key_move_sequence = ?, status = ?, last_update = ?
               WHERE game_id = ?""",
            (winner_id, victory, end_time, total_moves, move_sequence, status, end_time, game_id),
        )

    def save_operation_logs(self, game_id, entries):
        if not entries:
            return
        with self.conn:
            self.conn.executemany(
                "INSERT INTO operation_logs (game_id, operation_type, description, timestamp) VALUES (?, ?, ?, ?)",
                [(game_id, op, desc, ts) for op, desc, ts in entries],
            )

    def get_operation_logs(self, game_id):
        return self.fetch_all(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    def get_game(self, game_id):
        return self.fetch_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def get_unfinished_games(self):
        return self.fetch_all(
            "SELECT * FROM games WHERE status = ? ORDER BY start_time", (IN_PROGRESS_STATUS,)
        )

    def get_all_games(self):
        return self.fetch_all("SELECT * FROM games ORDER BY start_time DESC, game_id DESC")

    def clear_all_data(self):
        with self.conn:
            self.conn.execute("DELETE FROM operation_logs")
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
