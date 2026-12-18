"""SQLite persistence layer: players, battle records, operation logs and system state."""
import os
import sqlite3
import time
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")
GAME_COLUMNS = (
    "game_id", "game_type", "player1_id", "player2_id", "start_time", "end_time",
    "winner_id", "total_moves", "move_sequence", "status", "forfeited",
)
_GAME_SELECT = "SELECT " + ", ".join(GAME_COLUMNS) + " FROM games"

SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS players (
        player_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        created_at REAL NOT NULL,
        level INTEGER NOT NULL DEFAULT 1
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS games (
        game_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL,
        player1_id INTEGER NOT NULL,
        player2_id INTEGER NOT NULL,
        start_time REAL NOT NULL,
        end_time REAL,
        winner_id INTEGER,
        total_moves INTEGER NOT NULL DEFAULT 0,
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'in_progress',
        forfeited INTEGER NOT NULL DEFAULT 0
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        operation_type TEXT NOT NULL,
        timestamp REAL NOT NULL,
        detail TEXT NOT NULL DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS system_state (
        state_key TEXT PRIMARY KEY,
        state_value TEXT
    )
    """,
)


class DatabaseManager:
    """Owns the SQLite connection and exposes the persistence operations."""

    def __init__(self, db_path="data/board_games.db"):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self._create_tables()

    def _create_tables(self):
        with self.transaction() as conn:
            for statement in SCHEMA:
                conn.execute(statement)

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

    def _write(self, sql, params=()):
        with self.transaction() as conn:
            return conn.execute(sql, params)

    def query(self, sql, params=()):
        return self.conn.execute(sql, params).fetchall()

    # ----- players -----
    def create_player(self, name):
        try:
            cursor = self._write(
                "INSERT INTO players (name, created_at, level) VALUES (?, ?, 1)",
                (name, time.time()))
        except sqlite3.IntegrityError:
            return None
        return cursor.lastrowid

    def delete_player(self, player_id):
        cursor = self._write("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cursor.rowcount > 0

    def get_player(self, player_id):
        rows = self.query(
            "SELECT player_id, name, created_at, level FROM players WHERE player_id = ?",
            (player_id,))
        return rows[0] if rows else None

    def list_players(self):
        return self.query(
            "SELECT player_id, name, created_at, level FROM players ORDER BY player_id")

    def count_players(self):
        return self.query("SELECT COUNT(*) FROM players")[0][0]

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError("unsupported game type: %s" % game_type)
        cursor = self._write(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, "
            "total_moves, move_sequence, status) VALUES (?, ?, ?, ?, 0, '', 'in_progress')",
            (game_type, player1_id, player2_id, start_time))
        return cursor.lastrowid

    def update_game_progress(self, game_id, total_moves, move_sequence):
        self._write(
            "UPDATE games SET total_moves = ?, move_sequence = ? WHERE game_id = ?",
            (total_moves, move_sequence, game_id))

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        self._write(
            "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
            "move_sequence = ?, status = 'finished' WHERE game_id = ?",
            (winner_id, end_time, total_moves, move_sequence, game_id))

    def mark_forfeited(self, game_id):
        self._write("UPDATE games SET forfeited = 1 WHERE game_id = ?", (game_id,))

    def set_game_status(self, game_id, status):
        self._write("UPDATE games SET status = ? WHERE game_id = ?", (status, game_id))

    def get_game(self, game_id):
        rows = self.query(_GAME_SELECT + " WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def list_games(self, game_type=None, status=None):
        sql = _GAME_SELECT + " WHERE 1=1"
        params = []
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        if status is not None:
            sql += " AND status = ?"
            params.append(status)
        sql += " ORDER BY game_id"
        return self.query(sql, tuple(params))

    # ----- logs -----
    def add_operation_log(self, game_id, operation_type, timestamp, detail=""):
        self._write(
            "INSERT INTO operation_logs (game_id, operation_type, timestamp, detail) "
            "VALUES (?, ?, ?, ?)",
            (game_id, operation_type, timestamp, detail))

    def get_operation_logs(self, game_id):
        return self.query(
            "SELECT operation_type, timestamp, detail FROM operation_logs "
            "WHERE game_id = ? ORDER BY log_id", (game_id,))

    # ----- system state -----
    def set_system_value(self, key, value):
        self._write(
            "INSERT OR REPLACE INTO system_state (state_key, state_value) VALUES (?, ?)",
            (key, "" if value is None else str(value)))

    def get_system_value(self, key):
        rows = self.query("SELECT state_value FROM system_state WHERE state_key = ?", (key,))
        return rows[0][0] if rows else None

    def clear_all_data(self):
        with self.transaction() as conn:
            for table in ("operation_logs", "games", "players", "system_state"):
                conn.execute("DELETE FROM %s" % table)
