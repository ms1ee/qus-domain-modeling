"""SQLite persistence layer with automatic schema creation and transaction handling."""

import os
import sqlite3
import threading
import time
from contextlib import contextmanager

SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS players (
        player_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        created_at INTEGER NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS games (
        game_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL,
        player1_id INTEGER NOT NULL,
        player2_id INTEGER NOT NULL,
        start_time INTEGER NOT NULL,
        end_time INTEGER,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id INTEGER,
        result_type TEXT,
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'ongoing',
        created_at INTEGER NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS game_moves (
        game_id INTEGER NOT NULL,
        move_index INTEGER NOT NULL,
        move_text TEXT NOT NULL,
        PRIMARY KEY (game_id, move_index)
    )""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER,
        timestamp INTEGER NOT NULL,
        operation TEXT NOT NULL,
        detail TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS system_state (
        key TEXT PRIMARY KEY,
        value TEXT
    )""",
)

VALID_GAME_TYPES = ("gomoku", "xiangqi")


class DatabaseManager:
    """Wraps a SQLite connection; creates tables automatically and manages transactions."""

    def __init__(self, db_path="battle_data.db"):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    # ------------------------------------------------------------------ core
    def _init_schema(self):
        with self.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)

    @contextmanager
    def transaction(self):
        """Run a block inside a transaction: commit on success, rollback on error."""
        with self._lock:
            try:
                yield self._conn
                self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise

    def execute(self, sql, params=()):
        with self.transaction() as conn:
            cursor = conn.execute(sql, params)
            return cursor.lastrowid

    def query(self, sql, params=()):
        with self._lock:
            return self._conn.execute(sql, params).fetchall()

    def close(self):
        with self._lock:
            try:
                self._conn.close()
            except sqlite3.Error:
                pass

    # --------------------------------------------------------------- players
    def create_player(self, name):
        """Insert a player. Returns the new player_id, or None if the name already exists."""
        try:
            return self.execute(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name, int(time.time())),
            )
        except sqlite3.IntegrityError:
            return None

    def get_player(self, player_id):
        rows = self.query("SELECT * FROM players WHERE player_id = ?", (player_id,))
        return rows[0] if rows else None

    def list_players(self):
        return self.query("SELECT * FROM players ORDER BY player_id")

    def delete_player(self, player_id):
        """Delete a player unless they are part of an unfinished battle."""
        with self.transaction() as conn:
            busy = conn.execute(
                "SELECT 1 FROM games WHERE status = 'ongoing' "
                "AND (player1_id = ? OR player2_id = ?) LIMIT 1",
                (player_id, player_id),
            ).fetchone()
            if busy:
                return False
            cursor = conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cursor.rowcount > 0

    # ----------------------------------------------------------------- games
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in VALID_GAME_TYPES:
            raise ValueError(f"unknown game type: {game_type}")
        return self.execute(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, "
            "total_moves, move_sequence, status, created_at) "
            "VALUES (?, ?, ?, ?, 0, '', 'ongoing', ?)",
            (game_type, player1_id, player2_id, int(start_time), int(time.time())),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        result_type = "draw" if winner_id is None else "win"
        with self.transaction() as conn:
            conn.execute(
                "UPDATE games SET end_time = ?, winner_id = ?, total_moves = ?, "
                "move_sequence = ?, status = 'finished', result_type = ? WHERE game_id = ?",
                (int(end_time), winner_id, int(total_moves), move_sequence, result_type, game_id),
            )

    def set_result_type(self, game_id, result_type):
        with self.transaction() as conn:
            conn.execute(
                "UPDATE games SET result_type = ? WHERE game_id = ?",
                (result_type, game_id),
            )

    def update_progress(self, game_id, total_moves, move_sequence):
        """Persist in-progress statistics (used for recovery after abnormal exit)."""
        with self.transaction() as conn:
            conn.execute(
                "UPDATE games SET total_moves = ?, move_sequence = ? WHERE game_id = ?",
                (int(total_moves), move_sequence, game_id),
            )

    def get_game(self, game_id):
        rows = self.query("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def get_all_games(self):
        return self.query("SELECT * FROM games ORDER BY game_id")

    def get_unfinished_games(self):
        return self.query("SELECT * FROM games WHERE status = 'ongoing' ORDER BY game_id")

    def get_finished_games(self, game_type=None):
        if game_type is None:
            return self.query(
                "SELECT * FROM games WHERE status = 'finished' ORDER BY start_time, game_id"
            )
        return self.query(
            "SELECT * FROM games WHERE status = 'finished' AND game_type = ? "
            "ORDER BY start_time, game_id",
            (game_type,),
        )

    # ----------------------------------------------------- move cache / logs
    def save_moves(self, game_id, moves):
        """moves: iterable of (move_index, move_text). Cached every few moves."""
        rows = [(game_id, int(index), text) for index, text in moves]
        if not rows:
            return
        with self.transaction() as conn:
            conn.executemany(
                "INSERT OR REPLACE INTO game_moves (game_id, move_index, move_text) "
                "VALUES (?, ?, ?)",
                rows,
            )

    def delete_moves_from(self, game_id, start_index):
        with self.transaction() as conn:
            conn.execute(
                "DELETE FROM game_moves WHERE game_id = ? AND move_index >= ?",
                (game_id, int(start_index)),
            )

    def get_moves(self, game_id):
        rows = self.query(
            "SELECT move_text FROM game_moves WHERE game_id = ? ORDER BY move_index",
            (game_id,),
        )
        return [row["move_text"] for row in rows]

    def log_operation(self, game_id, operation, detail=""):
        self.execute(
            "INSERT INTO operation_logs (game_id, timestamp, operation, detail) "
            "VALUES (?, ?, ?, ?)",
            (game_id, int(time.time()), operation, detail),
        )

    def get_logs(self, game_id=None):
        if game_id is None:
            return self.query("SELECT * FROM operation_logs ORDER BY log_id")
        return self.query(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    # ------------------------------------------------------------ system state
    def set_state(self, key, value):
        with self.transaction() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO system_state (key, value) VALUES (?, ?)",
                (key, str(value)),
            )

    def get_state(self, key):
        rows = self.query("SELECT value FROM system_state WHERE key = ?", (key,))
        return rows[0]["value"] if rows else None

    # ------------------------------------------------------------------ reset
    def clear_all_data(self):
        with self.transaction() as conn:
            for table in ("game_moves", "operation_logs", "games", "players", "system_state"):
                conn.execute(f"DELETE FROM {table}")
            try:
                conn.execute("DELETE FROM sqlite_sequence")
            except sqlite3.OperationalError:
                pass
