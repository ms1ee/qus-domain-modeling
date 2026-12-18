"""SQLite persistence layer for players and battle records."""

import os
import sqlite3
import threading
import time
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")
GAME_STATUS_IN_PROGRESS = "in_progress"
GAME_STATUS_FINISHED = "finished"

SCHEMA = """
CREATE TABLE IF NOT EXISTS players (
    player_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS games (
    game_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
    player1_id INTEGER NOT NULL,
    player2_id INTEGER NOT NULL,
    start_time REAL NOT NULL,
    end_time REAL,
    total_moves INTEGER NOT NULL DEFAULT 0,
    winner_id INTEGER,
    move_sequence TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'in_progress',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_games_start_time ON games (start_time);
CREATE INDEX IF NOT EXISTS idx_games_status ON games (status);
"""


class DatabaseManager:
    """Owns the SQLite connection, creates tables automatically and manages transactions."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA)
        self._conn.commit()

    def close(self):
        with self._lock:
            if self._conn is not None:
                try:
                    self._conn.commit()
                finally:
                    self._conn.close()
                    self._conn = None

    def _ensure_open(self):
        if self._conn is None:
            raise RuntimeError("database connection is closed")

    @contextmanager
    def transaction(self):
        """Run a block inside a transaction: commit on success, roll back on error."""
        with self._lock:
            self._ensure_open()
            try:
                yield self._conn
            except BaseException:
                self._conn.rollback()
                raise
            else:
                self._conn.commit()

    def _fetch_all(self, sql, params=()):
        with self._lock:
            self._ensure_open()
            return [dict(row) for row in self._conn.execute(sql, params).fetchall()]

    def _fetch_one(self, sql, params=()):
        rows = self._fetch_all(sql, params)
        return rows[0] if rows else None

    # ------------------------------------------------------------------ players
    def create_player(self, name):
        with self.transaction() as conn:
            cursor = conn.execute(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name, time.time()),
            )
            return cursor.lastrowid

    def delete_player(self, player_id):
        with self.transaction() as conn:
            conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))

    def list_players(self):
        return self._fetch_all("SELECT player_id, name, created_at FROM players ORDER BY player_id")

    def get_player(self, player_id):
        return self._fetch_one(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?", (player_id,)
        )

    def get_player_name(self, player_id):
        if player_id is None:
            return "-"
        row = self.get_player(player_id)
        return row["name"] if row else f"已删除玩家#{player_id}"

    def count_unfinished_for_player(self, player_id):
        row = self._fetch_one(
            "SELECT COUNT(*) AS n FROM games WHERE status = ? AND (player1_id = ? OR player2_id = ?)",
            (GAME_STATUS_IN_PROGRESS, player_id, player_id),
        )
        return row["n"] if row else 0

    # ------------------------------------------------------------------ games
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        now = time.time()
        with self.transaction() as conn:
            cursor = conn.execute(
                "INSERT INTO games (game_type, player1_id, player2_id, start_time, end_time, "
                "total_moves, winner_id, move_sequence, status, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, NULL, 0, NULL, '', ?, ?, ?)",
                (game_type, player1_id, player2_id, start_time, GAME_STATUS_IN_PROGRESS, now, now),
            )
            return cursor.lastrowid

    def update_game_progress(self, game_id, total_moves, move_sequence):
        """Checkpoint: persist the current move list of an unfinished game."""
        with self.transaction() as conn:
            conn.execute(
                "UPDATE games SET total_moves = ?, move_sequence = ?, updated_at = ? WHERE game_id = ?",
                (total_moves, move_sequence, time.time(), game_id),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        with self.transaction() as conn:
            conn.execute(
                "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, move_sequence = ?, "
                "status = ?, updated_at = ? WHERE game_id = ?",
                (winner_id, end_time, total_moves, move_sequence,
                 GAME_STATUS_FINISHED, time.time(), game_id),
            )

    def get_game(self, game_id):
        return self._fetch_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def list_games(self, status=None):
        if status is None:
            return self._fetch_all("SELECT * FROM games ORDER BY game_id")
        return self._fetch_all("SELECT * FROM games WHERE status = ? ORDER BY game_id", (status,))

    def get_unfinished_games(self):
        return self._fetch_all(
            "SELECT * FROM games WHERE status = ? ORDER BY start_time, game_id",
            (GAME_STATUS_IN_PROGRESS,),
        )

    def clear_all(self):
        with self.transaction() as conn:
            conn.execute("DELETE FROM games")
            conn.execute("DELETE FROM players")
            conn.execute("DELETE FROM sqlite_sequence")
