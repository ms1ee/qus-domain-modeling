"""SQLite persistence layer for players, battles, moves and operation logs."""

import os
import sqlite3
import time
from contextlib import contextmanager

VALID_GAME_TYPES = ("gomoku", "xiangqi")

SCHEMA = """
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
    total_moves INTEGER NOT NULL DEFAULT 0,
    winner_id TEXT,
    result TEXT NOT NULL DEFAULT 'pending',
    status TEXT NOT NULL DEFAULT 'in_progress',
    move_sequence TEXT NOT NULL DEFAULT '',
    last_flushed_move INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS moves (
    move_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id INTEGER NOT NULL REFERENCES games(game_id) ON DELETE CASCADE,
    move_number INTEGER NOT NULL,
    side TEXT NOT NULL,
    notation TEXT NOT NULL,
    timestamp REAL NOT NULL,
    is_undone INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS operation_logs (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id INTEGER REFERENCES games(game_id) ON DELETE CASCADE,
    operation_type TEXT NOT NULL,
    timestamp REAL NOT NULL,
    detail TEXT NOT NULL DEFAULT ''
);
"""


class DatabaseManager:
    """Owns the SQLite connection and exposes persistence operations."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    @contextmanager
    def transaction(self):
        """Run a block inside a transaction; commit on success, roll back on error."""
        try:
            yield self.conn
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

    def fetch_all(self, sql, params=()):
        cursor = self.conn.execute(sql, params)
        return [dict(row) for row in cursor.fetchall()]

    def fetch_one(self, sql, params=()):
        cursor = self.conn.execute(sql, params)
        row = cursor.fetchone()
        return dict(row) if row is not None else None

    # ----- players -----
    def insert_player(self, player_id, name, created_at):
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
                (player_id, name, created_at),
            )

    def get_player_row(self, player_id):
        return self.fetch_one("SELECT * FROM players WHERE player_id = ?", (player_id,))

    def list_player_rows(self):
        return self.fetch_all("SELECT * FROM players ORDER BY created_at, player_id")

    def delete_player_row(self, player_id):
        with self.transaction() as conn:
            cursor = conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cursor.rowcount > 0

    def count_players(self):
        row = self.fetch_one("SELECT COUNT(*) AS cnt FROM players")
        return row["cnt"] if row else 0

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in VALID_GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        with self.transaction() as conn:
            cursor = conn.execute(
                "INSERT INTO games (game_type, player1_id, player2_id, start_time, "
                "status, result, created_at) VALUES (?, ?, ?, ?, 'in_progress', 'pending', ?)",
                (game_type, player1_id, player2_id, start_time, time.time()),
            )
            return cursor.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        result = "win" if winner_id else "draw"
        with self.transaction() as conn:
            conn.execute(
                "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
                "move_sequence = ?, status = 'finished', result = ? WHERE game_id = ?",
                (winner_id, end_time, total_moves, move_sequence, result, game_id),
            )

    def save_moves(self, game_id, moves):
        """Replace the stored active moves of a game (cache flush)."""
        notations = [m["notation"] for m in moves]
        with self.transaction() as conn:
            conn.execute("DELETE FROM moves WHERE game_id = ?", (game_id,))
            conn.executemany(
                "INSERT INTO moves (game_id, move_number, side, notation, timestamp, is_undone) "
                "VALUES (?, ?, ?, ?, ?, 0)",
                [
                    (game_id, index, m["side"], m["notation"], m["timestamp"])
                    for index, m in enumerate(moves, start=1)
                ],
            )
            conn.execute(
                "UPDATE games SET total_moves = ?, move_sequence = ?, last_flushed_move = ? "
                "WHERE game_id = ?",
                (len(moves), " ".join(notations), len(moves), game_id),
            )

    def load_moves(self, game_id):
        return self.fetch_all(
            "SELECT move_number, side, notation, timestamp FROM moves "
            "WHERE game_id = ? AND is_undone = 0 ORDER BY move_number",
            (game_id,),
        )

    def get_game(self, game_id):
        return self.fetch_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def list_games(self):
        return self.fetch_all("SELECT * FROM games ORDER BY start_time, game_id")

    def list_unfinished_games(self):
        return self.fetch_all(
            "SELECT * FROM games WHERE status = 'in_progress' ORDER BY start_time, game_id"
        )

    # ----- operation logs -----
    def add_operation_log(self, game_id, operation_type, timestamp, detail=""):
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO operation_logs (game_id, operation_type, timestamp, detail) "
                "VALUES (?, ?, ?, ?)",
                (game_id, operation_type, timestamp, detail),
            )

    def get_operation_logs(self, game_id):
        return self.fetch_all(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    # ----- maintenance -----
    def clear_all(self):
        with self.transaction() as conn:
            for table in ("operation_logs", "moves", "games", "players"):
                conn.execute(f"DELETE FROM {table}")
