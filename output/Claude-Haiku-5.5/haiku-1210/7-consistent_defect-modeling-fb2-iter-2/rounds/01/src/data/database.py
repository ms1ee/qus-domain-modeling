"""SQLite persistence layer: players, battle records, operation logs."""
import os
import sqlite3
import time

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_DB_PATH = os.path.join(PROJECT_ROOT, "data", "battle_records.db")
VALID_GAME_TYPES = ("gomoku", "xiangqi")

SCHEMA = """
CREATE TABLE IF NOT EXISTS players (
    player_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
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
    status TEXT NOT NULL DEFAULT 'in_progress'
);
CREATE TABLE IF NOT EXISTS operation_logs (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id INTEGER NOT NULL,
    operation_type TEXT NOT NULL,
    timestamp REAL NOT NULL
);
"""


class DatabaseManager:
    """Owns the SQLite connection and exposes transactional data operations."""

    def __init__(self, db_path=DEFAULT_DB_PATH):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def _write(self, sql, params=()):
        # The connection context manager commits on success and rolls back on error.
        with self.conn:
            cursor = self.conn.execute(sql, params)
        return cursor

    def _query(self, sql, params=()):
        return self.conn.execute(sql, params).fetchall()

    def close(self):
        self.conn.close()

    # ----- players -----
    def add_player(self, name, created_at=None):
        """Insert a player. Returns the new player_id, or None on duplicate name."""
        try:
            cursor = self._write(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name, created_at if created_at is not None else time.time()),
            )
        except sqlite3.IntegrityError:
            return None
        return cursor.lastrowid

    def get_player(self, player_id):
        rows = self._query("SELECT * FROM players WHERE player_id = ?", (player_id,))
        return rows[0] if rows else None

    def get_player_by_name(self, name):
        rows = self._query("SELECT * FROM players WHERE name = ?", (name,))
        return rows[0] if rows else None

    def list_players(self):
        return self._query("SELECT * FROM players ORDER BY player_id")

    def count_players(self):
        return self._query("SELECT COUNT(*) AS n FROM players")[0]["n"]

    def delete_player(self, player_id):
        cursor = self._write("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cursor.rowcount > 0

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in VALID_GAME_TYPES:
            raise ValueError("game_type must be 'gomoku' or 'xiangqi'")
        cursor = self._write(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, status) "
            "VALUES (?, ?, ?, ?, 'in_progress')",
            (game_type, player1_id, player2_id, start_time),
        )
        return cursor.lastrowid

    def update_game_progress(self, game_id, total_moves, move_sequence):
        self._write(
            "UPDATE games SET total_moves = ?, move_sequence = ? WHERE game_id = ?",
            (total_moves, move_sequence, game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        self._write(
            "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
            "move_sequence = ?, status = 'finished' WHERE game_id = ?",
            (winner_id, end_time, total_moves, move_sequence, game_id),
        )

    def get_game(self, game_id):
        rows = self._query("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def list_games(self, game_type=None, status=None):
        sql = "SELECT * FROM games WHERE 1=1"
        params = []
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        if status is not None:
            sql += " AND status = ?"
            params.append(status)
        sql += " ORDER BY start_time DESC, game_id DESC"
        return self._query(sql, params)

    def get_unfinished_games(self):
        return self.list_games(status="in_progress")

    # ----- logs -----
    def log_operation(self, game_id, operation_type, timestamp=None):
        self._write(
            "INSERT INTO operation_logs (game_id, operation_type, timestamp) VALUES (?, ?, ?)",
            (game_id, operation_type, timestamp if timestamp is not None else time.time()),
        )

    def get_operation_logs(self, game_id):
        return self._query(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    # ----- maintenance -----
    def clear_all_data(self):
        with self.conn:
            self.conn.execute("DELETE FROM operation_logs")
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
