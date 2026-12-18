"""SQLite persistence layer: players, battle records and battle logs."""
import os
import sqlite3
import time
from contextlib import contextmanager

from utils.config import DEFAULT_DB_PATH

BOARD_SIZES = {"gomoku": "15x15", "xiangqi": "10x9"}


class DatabaseManager:
    """Manages the SQLite database with automatic table creation and transactions."""

    def __init__(self, db_path=DEFAULT_DB_PATH):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    @contextmanager
    def transaction(self):
        """Commit on success, roll back and re-raise on failure."""
        try:
            yield self.conn
        except Exception:
            self.conn.rollback()
            raise
        else:
            self.conn.commit()

    def _create_tables(self):
        with self.transaction() as conn:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS players (
                    player_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    created_at REAL NOT NULL
                )"""
            )
            conn.execute(
                """CREATE TABLE IF NOT EXISTS games (
                    game_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
                    board_size TEXT NOT NULL,
                    player1_id INTEGER NOT NULL,
                    player2_id INTEGER NOT NULL,
                    start_time REAL NOT NULL,
                    end_time REAL,
                    total_moves INTEGER NOT NULL DEFAULT 0,
                    winner_id INTEGER,
                    result TEXT,
                    move_sequence TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'ongoing',
                    last_saved REAL
                )"""
            )
            conn.execute(
                """CREATE TABLE IF NOT EXISTS game_logs (
                    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    game_id INTEGER NOT NULL,
                    logged_at REAL NOT NULL,
                    action TEXT NOT NULL
                )"""
            )

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def query(self, sql, params=()):
        """Run a read query and return a list of dict rows."""
        cursor = self.conn.execute(sql, tuple(params))
        return [dict(row) for row in cursor.fetchall()]

    # ----- players -----
    def insert_player(self, name):
        """Insert a player. Returns the new player_id, or None if the name exists."""
        try:
            with self.transaction() as conn:
                cursor = conn.execute(
                    "INSERT INTO players (name, created_at) VALUES (?, ?)",
                    (name, time.time()),
                )
                return cursor.lastrowid
        except sqlite3.IntegrityError:
            return None

    def delete_player(self, player_id):
        with self.transaction() as conn:
            cursor = conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cursor.rowcount > 0

    def get_player(self, player_id):
        rows = self.query("SELECT player_id, name, created_at FROM players WHERE player_id = ?",
                          (player_id,))
        return rows[0] if rows else None

    def list_players(self):
        return self.query("SELECT player_id, name, created_at FROM players ORDER BY player_id")

    def count_players(self):
        return self.query("SELECT COUNT(*) AS cnt FROM players")[0]["cnt"]

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Create an ongoing battle record and return its game_id."""
        if game_type not in BOARD_SIZES:
            raise ValueError(f"unknown game type: {game_type}")
        with self.transaction() as conn:
            cursor = conn.execute(
                """INSERT INTO games (game_type, board_size, player1_id, player2_id,
                       start_time, total_moves, move_sequence, status, last_saved)
                   VALUES (?, ?, ?, ?, ?, 0, '', 'ongoing', ?)""",
                (game_type, BOARD_SIZES[game_type], player1_id, player2_id,
                 start_time, start_time),
            )
            return cursor.lastrowid

    def update_game_progress(self, game_id, total_moves, move_sequence):
        """Cache the current progress of an unfinished battle."""
        with self.transaction() as conn:
            conn.execute(
                "UPDATE games SET total_moves = ?, move_sequence = ?, last_saved = ? WHERE game_id = ?",
                (total_moves, move_sequence, time.time(), game_id),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        result = "draw" if winner_id is None else "win"
        with self.transaction() as conn:
            conn.execute(
                """UPDATE games SET end_time = ?, winner_id = ?, result = ?, total_moves = ?,
                       move_sequence = ?, status = 'finished', last_saved = ?
                   WHERE game_id = ?""",
                (end_time, winner_id, result, total_moves, move_sequence, time.time(), game_id),
            )

    def add_game_log(self, game_id, action):
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO game_logs (game_id, logged_at, action) VALUES (?, ?, ?)",
                (game_id, time.time(), action),
            )

    def get_logs(self, game_id):
        return self.query(
            "SELECT logged_at, action FROM game_logs WHERE game_id = ? ORDER BY log_id",
            (game_id,),
        )

    def get_game(self, game_id):
        rows = self.query("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def get_unfinished_games(self):
        return self.query(
            "SELECT * FROM games WHERE status = 'ongoing' ORDER BY start_time ASC"
        )

    def list_games(self):
        return self.query("SELECT * FROM games ORDER BY game_id")

    def list_finished_games(self, game_type=None):
        if game_type:
            return self.query(
                "SELECT * FROM games WHERE status = 'finished' AND game_type = ? ORDER BY start_time",
                (game_type,),
            )
        return self.query("SELECT * FROM games WHERE status = 'finished' ORDER BY start_time")

    def clear_all_data(self):
        """Remove every player, battle and log record."""
        with self.transaction() as conn:
            conn.execute("DELETE FROM game_logs")
            conn.execute("DELETE FROM games")
            conn.execute("DELETE FROM players")
            conn.execute("DELETE FROM sqlite_sequence")
