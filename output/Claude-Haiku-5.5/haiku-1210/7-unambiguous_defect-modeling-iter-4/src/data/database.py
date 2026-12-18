"""SQLite persistence layer for players, battles, operation logs and snapshots."""
import os
import sqlite3
import time
from contextlib import contextmanager

from utils.config import DEFAULT_DB_PATH

KEY_MOVE_COUNT = 10


class DatabaseManager:
    """Owns the SQLite connection, creates tables automatically and manages transactions."""

    GAME_TYPES = ("gomoku", "xiangqi")

    _SCHEMA = (
        """CREATE TABLE IF NOT EXISTS players (
            player_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            created_at REAL NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS games (
            game_id INTEGER PRIMARY KEY AUTOINCREMENT,
            game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
            player1_id TEXT NOT NULL,
            player2_id TEXT NOT NULL,
            start_time REAL NOT NULL,
            end_time REAL,
            total_moves INTEGER NOT NULL DEFAULT 0,
            winner_id TEXT,
            result TEXT NOT NULL DEFAULT 'unfinished',
            move_sequence TEXT NOT NULL DEFAULT '',
            key_move_sequence TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'in_progress',
            display_style TEXT NOT NULL DEFAULT 'standard')""",
        """CREATE TABLE IF NOT EXISTS operation_logs (
            log_id INTEGER PRIMARY KEY AUTOINCREMENT,
            game_id INTEGER NOT NULL,
            operation_type TEXT NOT NULL,
            timestamp REAL NOT NULL,
            details TEXT NOT NULL DEFAULT '')""",
        """CREATE TABLE IF NOT EXISTS snapshots (
            snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
            game_id INTEGER NOT NULL,
            move_count INTEGER NOT NULL,
            saved_at REAL NOT NULL,
            state TEXT NOT NULL DEFAULT '')""",
        "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
        "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
    )

    def __init__(self, db_path=None):
        self.db_path = db_path or DEFAULT_DB_PATH
        if self.db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(self.db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        with self._transaction():
            for statement in self._SCHEMA:
                self.conn.execute(statement)

    @contextmanager
    def _transaction(self):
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

    def fetch_all(self, sql, params=()):
        cursor = self.conn.execute(sql, params)
        return cursor.fetchall()

    def _fetch_one(self, sql, params=()):
        cursor = self.conn.execute(sql, params)
        return cursor.fetchone()

    # ----- players -----
    def create_player(self, player_id, name, created_at):
        with self._transaction():
            self.conn.execute(
                "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
                (player_id, name, created_at),
            )

    def get_player(self, player_id):
        return self._fetch_one("SELECT * FROM players WHERE player_id = ?", (player_id,))

    def list_players(self):
        return self.fetch_all("SELECT * FROM players ORDER BY created_at, player_id")

    def count_players(self):
        row = self._fetch_one("SELECT COUNT(*) AS n FROM players")
        return int(row["n"])

    def player_name_exists(self, name):
        row = self._fetch_one(
            "SELECT 1 FROM players WHERE name = ? COLLATE NOCASE", (name,)
        )
        return row is not None

    def delete_player(self, player_id):
        with self._transaction():
            cursor = self.conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cursor.rowcount > 0

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time, display_style="standard"):
        if game_type not in self.GAME_TYPES:
            raise ValueError("unsupported game type: %r" % (game_type,))
        with self._transaction():
            cursor = self.conn.execute(
                """INSERT INTO games (game_type, player1_id, player2_id, start_time,
                       total_moves, result, move_sequence, key_move_sequence, status, display_style)
                   VALUES (?, ?, ?, ?, 0, 'unfinished', '', '', 'in_progress', ?)""",
                (game_type, player1_id, player2_id, start_time, display_style),
            )
            return cursor.lastrowid

    def cache_battle_progress(self, game_id, total_moves, move_sequence):
        """Flush cached moves and store a recovery snapshot in one transaction."""
        now = time.time()
        with self._transaction():
            self.conn.execute(
                "UPDATE games SET total_moves = ?, move_sequence = ? WHERE game_id = ?",
                (total_moves, move_sequence, game_id),
            )
            self.conn.execute(
                "INSERT INTO snapshots (game_id, move_count, saved_at, state) VALUES (?, ?, ?, ?)",
                (game_id, total_moves, now, move_sequence),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence, result=None):
        if result is None:
            result = "draw" if winner_id is None else "win"
        key_moves = " ".join(move_sequence.split()[:KEY_MOVE_COUNT])
        with self._transaction():
            self.conn.execute(
                """UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?,
                       move_sequence = ?, key_move_sequence = ?, result = ?, status = 'finished'
                   WHERE game_id = ?""",
                (winner_id, end_time, total_moves, move_sequence, key_moves, result, game_id),
            )

    def log_operation(self, game_id, operation_type, timestamp, details):
        with self._transaction():
            self.conn.execute(
                "INSERT INTO operation_logs (game_id, operation_type, timestamp, details) VALUES (?, ?, ?, ?)",
                (game_id, operation_type, timestamp, details),
            )

    def get_operation_logs(self, game_id):
        return self.fetch_all(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    def get_game(self, game_id):
        return self._fetch_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def list_games(self):
        return self.fetch_all("SELECT * FROM games ORDER BY game_id")

    def list_unfinished_games(self):
        return self.fetch_all(
            "SELECT * FROM games WHERE status = 'in_progress' ORDER BY game_id"
        )

    def clear_all(self):
        with self._transaction():
            for table in ("snapshots", "operation_logs", "games", "players"):
                self.conn.execute("DELETE FROM %s" % table)
