"""SQLite persistence layer: players, battle records, moves, operation logs, cache and system state."""

import os
import sqlite3
from contextlib import contextmanager

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS players (
        player_id TEXT PRIMARY KEY,
        name TEXT NOT NULL UNIQUE,
        created_at REAL NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS games (
        game_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL,
        player1_id TEXT NOT NULL,
        player2_id TEXT NOT NULL,
        start_time REAL NOT NULL,
        end_time REAL,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id TEXT,
        result TEXT,
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'ongoing',
        forfeit_by TEXT,
        display_style TEXT NOT NULL DEFAULT 'standard')""",
    """CREATE TABLE IF NOT EXISTS moves (
        move_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        sequence_number INTEGER NOT NULL,
        side TEXT NOT NULL,
        coordinate TEXT NOT NULL,
        timestamp REAL NOT NULL,
        is_undone INTEGER NOT NULL DEFAULT 0)""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER,
        operation_type TEXT NOT NULL,
        timestamp REAL NOT NULL,
        details TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS battle_cache (
        cache_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        last_cached_move_number INTEGER NOT NULL,
        cached_at REAL NOT NULL,
        snapshot TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS system_state (
        id INTEGER PRIMARY KEY CHECK (id = 1),
        last_exit_time REAL,
        unfinished_game_id INTEGER)""",
)

TABLES = ("moves", "operation_logs", "battle_cache", "games", "players", "system_state")


class DatabaseManager:
    GAME_TYPES = ("gomoku", "xiangqi")

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self._conn = sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row
        self._create_tables()

    def close(self):
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    @contextmanager
    def transaction(self):
        """Run a block inside a transaction: commit on success, roll back on error."""
        try:
            yield self._conn
            self._conn.commit()
        except Exception:
            self._conn.rollback()
            raise

    def _create_tables(self):
        with self.transaction() as conn:
            for statement in SCHEMA:
                conn.execute(statement)

    def _execute(self, sql, params=()):
        with self.transaction() as conn:
            return conn.execute(sql, params)

    def _query(self, sql, params=()):
        with self.transaction() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    # ----- players -----
    def create_player(self, player_id, name, created_at):
        self._execute(
            "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
            (player_id, name, created_at),
        )

    def player_name_exists(self, name):
        return bool(self._query("SELECT 1 FROM players WHERE name = ?", (name,)))

    def delete_player(self, player_id):
        cursor = self._execute("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cursor.rowcount > 0

    def list_players(self):
        return self._query("SELECT player_id, name, created_at FROM players ORDER BY created_at, name")

    def get_player(self, player_id):
        rows = self._query("SELECT player_id, name, created_at FROM players WHERE player_id = ?", (player_id,))
        return rows[0] if rows else None

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in self.GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        cursor = self._execute(
            """INSERT INTO games (game_type, player1_id, player2_id, start_time, status,
                                  move_sequence, total_moves, display_style)
               VALUES (?, ?, ?, ?, 'ongoing', '', 0, 'standard')""",
            (game_type, player1_id, player2_id, start_time),
        )
        return cursor.lastrowid

    def update_game_progress(self, game_id, total_moves, move_sequence, status):
        self._execute(
            "UPDATE games SET total_moves = ?, move_sequence = ?, status = ? WHERE game_id = ?",
            (total_moves, move_sequence, status, game_id),
        )

    def set_status(self, game_id, status):
        self._execute("UPDATE games SET status = ? WHERE game_id = ?", (status, game_id))

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence,
                    status="finished", forfeit_by=None, display_style=None):
        result = winner_id if winner_id else "draw"
        self._execute(
            """UPDATE games SET end_time = ?, total_moves = ?, move_sequence = ?, winner_id = ?,
                                result = ?, status = ?, forfeit_by = ?,
                                display_style = COALESCE(?, display_style)
               WHERE game_id = ?""",
            (end_time, total_moves, move_sequence, winner_id, result, status,
             forfeit_by, display_style, game_id),
        )

    def get_game(self, game_id):
        rows = self._query("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def list_games(self, game_type=None):
        if game_type:
            return self._query(
                "SELECT * FROM games WHERE game_type = ? ORDER BY start_time, game_id", (game_type,))
        return self._query("SELECT * FROM games ORDER BY start_time, game_id")

    def get_unfinished_game(self):
        rows = self._query(
            "SELECT * FROM games WHERE status IN ('ongoing', 'suspended') ORDER BY game_id DESC LIMIT 1")
        return rows[0] if rows else None

    # ----- moves -----
    def record_move(self, game_id, sequence_number, side, coordinate, timestamp):
        self._execute(
            """INSERT INTO moves (game_id, sequence_number, side, coordinate, timestamp, is_undone)
               VALUES (?, ?, ?, ?, ?, 0)""",
            (game_id, sequence_number, side, coordinate, timestamp),
        )

    def mark_move_undone(self, game_id, sequence_number):
        self._execute(
            """UPDATE moves SET is_undone = 1
               WHERE game_id = ? AND sequence_number = ? AND is_undone = 0""",
            (game_id, sequence_number),
        )

    def get_moves(self, game_id):
        return self._query(
            """SELECT sequence_number, side, coordinate, timestamp FROM moves
               WHERE game_id = ? AND is_undone = 0 ORDER BY sequence_number, move_id""",
            (game_id,),
        )

    # ----- logs and cache -----
    def log_operation(self, game_id, operation_type, details, timestamp=None):
        self._execute(
            "INSERT INTO operation_logs (game_id, operation_type, timestamp, details) VALUES (?, ?, ?, ?)",
            (game_id, operation_type, timestamp if timestamp is not None else _now(), details),
        )

    def get_operation_logs(self, game_id):
        return self._query(
            "SELECT operation_type, timestamp, details FROM operation_logs WHERE game_id = ? ORDER BY log_id",
            (game_id,),
        )

    def save_cache(self, game_id, move_number, snapshot, cached_at=None):
        self._execute(
            """INSERT INTO battle_cache (game_id, last_cached_move_number, cached_at, snapshot)
               VALUES (?, ?, ?, ?)""",
            (game_id, move_number, cached_at if cached_at is not None else _now(), snapshot),
        )

    def get_latest_cache(self, game_id):
        rows = self._query(
            "SELECT * FROM battle_cache WHERE game_id = ? ORDER BY cache_id DESC LIMIT 1", (game_id,))
        return rows[0] if rows else None

    # ----- system state -----
    def set_system_state(self, last_exit_time, unfinished_game_id):
        self._execute(
            "INSERT OR REPLACE INTO system_state (id, last_exit_time, unfinished_game_id) VALUES (1, ?, ?)",
            (last_exit_time, unfinished_game_id),
        )

    def get_system_state(self):
        rows = self._query("SELECT * FROM system_state WHERE id = 1")
        return rows[0] if rows else None

    # ----- maintenance -----
    def clear_all(self):
        with self.transaction() as conn:
            for table in TABLES:
                conn.execute(f"DELETE FROM {table}")


def _now():
    import time
    return time.time()
