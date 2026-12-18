"""SQLite data access layer with automatic schema creation and transactions."""

import os
import sqlite3
import time

from utils.config import DEFAULT_DB_PATH

GAME_TYPES = ("gomoku", "xiangqi")
GAME_STATUSES = ("ongoing", "finished")

SCHEMA = [
    """
    CREATE TABLE IF NOT EXISTS players (
        player_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        created_at REAL NOT NULL
    )
    """,
    """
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
        status TEXT NOT NULL DEFAULT 'ongoing' CHECK (status IN ('ongoing', 'finished')),
        cached_moves INTEGER NOT NULL DEFAULT 0,
        created_at REAL NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
    "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
]


class DatabaseManager:
    """Owns the SQLite connection and exposes the data operations used by the app."""

    def __init__(self, db_path=None):
        if db_path is None:
            db_path = DEFAULT_DB_PATH
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.create_tables()

    def create_tables(self):
        with self.conn:
            for statement in SCHEMA:
                self.conn.execute(statement)

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def _write(self, sql, params=()):
        """Execute a write statement inside a transaction (commit or rollback)."""
        with self.conn:
            return self.conn.execute(sql, params)

    def fetch_all(self, sql, params=()):
        rows = self.conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    # ----- players -------------------------------------------------------
    def insert_player(self, name, created_at=None):
        """Insert a player profile. Returns the new player_id, or None if the name exists."""
        try:
            cursor = self._write(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name, created_at if created_at is not None else time.time()),
            )
            return cursor.lastrowid
        except sqlite3.IntegrityError:
            return None

    def get_players(self):
        return self.fetch_all(
            "SELECT player_id, name, created_at FROM players ORDER BY player_id ASC"
        )

    def get_player_row(self, player_id):
        rows = self.fetch_all(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (player_id,),
        )
        return rows[0] if rows else None

    def delete_player(self, player_id):
        cursor = self._write("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cursor.rowcount > 0

    # ----- games ---------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        cursor = self._write(
            """
            INSERT INTO games (game_type, player1_id, player2_id, start_time, end_time,
                               total_moves, winner_id, move_sequence, status, cached_moves, created_at)
            VALUES (?, ?, ?, ?, NULL, 0, NULL, '', 'ongoing', 0, ?)
            """,
            (game_type, player1_id, player2_id, start_time, time.time()),
        )
        return cursor.lastrowid

    def update_game_progress(self, game_id, move_sequence, total_moves):
        """Cache the current move sequence (called every few moves for recovery)."""
        self._write(
            "UPDATE games SET move_sequence = ?, total_moves = ?, cached_moves = ? WHERE game_id = ?",
            (move_sequence, total_moves, total_moves, game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        self._write(
            """
            UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?,
                             move_sequence = ?, status = 'finished', cached_moves = ?
            WHERE game_id = ?
            """,
            (winner_id, end_time, total_moves, move_sequence, total_moves, game_id),
        )

    def get_game(self, game_id):
        rows = self.fetch_all("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def get_unfinished_games(self):
        return self.fetch_all(
            "SELECT * FROM games WHERE status = 'ongoing' ORDER BY game_id ASC"
        )

    def get_all_games(self):
        return self.fetch_all(
            "SELECT * FROM games ORDER BY start_time DESC, game_id DESC"
        )

    def clear_all_data(self):
        with self.conn:
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
