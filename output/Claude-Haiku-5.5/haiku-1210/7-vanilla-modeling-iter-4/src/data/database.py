"""SQLite persistence layer: players, battle records, operation logs and saved states."""

import os
import sqlite3
import threading
import time
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")


class DatabaseManager:
    """Wraps an SQLite connection with automatic table creation and transactions."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self._lock = threading.RLock()
        self.connection = sqlite3.connect(db_path, check_same_thread=False)
        self.connection.row_factory = sqlite3.Row
        self._create_tables()

    # ------------------------------------------------------------------ infra
    def _create_tables(self):
        statements = [
            """CREATE TABLE IF NOT EXISTS players (
                player_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                created_at REAL NOT NULL)""",
            """CREATE TABLE IF NOT EXISTS games (
                game_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_type TEXT NOT NULL,
                player1_id TEXT NOT NULL,
                player2_id TEXT NOT NULL,
                winner_id TEXT,
                status TEXT NOT NULL DEFAULT 'ongoing',
                start_time REAL NOT NULL,
                end_time REAL,
                total_moves INTEGER NOT NULL DEFAULT 0,
                move_sequence TEXT NOT NULL DEFAULT '')""",
            """CREATE TABLE IF NOT EXISTS operation_logs (
                log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_id INTEGER,
                operation_type TEXT NOT NULL,
                detail TEXT,
                timestamp REAL NOT NULL)""",
            """CREATE TABLE IF NOT EXISTS saved_states (
                state_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_id INTEGER NOT NULL,
                saved_at REAL NOT NULL,
                is_recoverable INTEGER NOT NULL DEFAULT 1)""",
        ]
        with self._transaction() as conn:
            for statement in statements:
                conn.execute(statement)

    @contextmanager
    def _transaction(self):
        with self._lock:
            try:
                yield self.connection
                self.connection.commit()
            except Exception:
                self.connection.rollback()
                raise

    def _query(self, sql, params=()):
        with self._lock:
            cursor = self.connection.execute(sql, params)
            return [dict(row) for row in cursor.fetchall()]

    def close(self):
        with self._lock:
            try:
                self.connection.commit()
            finally:
                self.connection.close()

    # ---------------------------------------------------------------- players
    def add_player(self, player_id, name, created_at):
        try:
            with self._transaction() as conn:
                conn.execute(
                    "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
                    (player_id, name, created_at),
                )
        except sqlite3.IntegrityError:
            return False
        return True

    def remove_player(self, player_id):
        with self._transaction() as conn:
            cursor = conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            deleted = cursor.rowcount
        return deleted > 0

    def list_players(self):
        return self._query("SELECT * FROM players ORDER BY created_at, player_id")

    def get_player(self, player_id):
        rows = self._query("SELECT * FROM players WHERE player_id = ?", (player_id,))
        return rows[0] if rows else None

    def count_players(self):
        return self._query("SELECT COUNT(*) AS cnt FROM players")[0]["cnt"]

    # ------------------------------------------------------------------ games
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        with self._transaction() as conn:
            cursor = conn.execute(
                """INSERT INTO games (game_type, player1_id, player2_id, status,
                   start_time, total_moves, move_sequence)
                   VALUES (?, ?, ?, 'ongoing', ?, 0, '')""",
                (game_type, player1_id, player2_id, start_time),
            )
            return cursor.lastrowid

    def update_game_progress(self, game_id, total_moves, move_sequence):
        with self._transaction() as conn:
            conn.execute(
                "UPDATE games SET total_moves = ?, move_sequence = ? WHERE game_id = ?",
                (total_moves, move_sequence, game_id),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        with self._transaction() as conn:
            conn.execute(
                """UPDATE games SET status = 'finished', winner_id = ?, end_time = ?,
                   total_moves = ?, move_sequence = ? WHERE game_id = ?""",
                (winner_id, end_time, total_moves, move_sequence, game_id),
            )

    def suspend_game(self, game_id, total_moves, move_sequence, saved_at):
        """Mark a battle as suspended and create a recoverable saved state."""
        with self._transaction() as conn:
            conn.execute(
                """UPDATE games SET status = 'suspended', total_moves = ?,
                   move_sequence = ? WHERE game_id = ?""",
                (total_moves, move_sequence, game_id),
            )
            conn.execute(
                "INSERT INTO saved_states (game_id, saved_at, is_recoverable) VALUES (?, ?, 1)",
                (game_id, saved_at),
            )

    def resume_game(self, game_id):
        with self._transaction() as conn:
            conn.execute("UPDATE games SET status = 'ongoing' WHERE game_id = ?", (game_id,))
            conn.execute(
                "UPDATE saved_states SET is_recoverable = 0 WHERE game_id = ? AND is_recoverable = 1",
                (game_id,),
            )

    def recover_interrupted_games(self):
        """Convert games left 'ongoing' by an abnormal exit into recoverable suspended games."""
        now = time.time()
        with self._transaction() as conn:
            rows = conn.execute(
                "SELECT game_id FROM games WHERE status = 'ongoing'"
            ).fetchall()
            for row in rows:
                conn.execute(
                    "UPDATE games SET status = 'suspended' WHERE game_id = ?",
                    (row["game_id"],),
                )
                conn.execute(
                    "INSERT INTO saved_states (game_id, saved_at, is_recoverable) VALUES (?, ?, 1)",
                    (row["game_id"], now),
                )
            return len(rows)

    def get_game(self, game_id):
        rows = self._query("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def list_games(self, status=None, game_type=None):
        clauses = []
        params = []
        if status is not None:
            clauses.append("status = ?")
            params.append(status)
        if game_type is not None:
            clauses.append("game_type = ?")
            params.append(game_type)
        sql = "SELECT * FROM games"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY game_id"
        return self._query(sql, tuple(params))

    # ------------------------------------------------------- logs and states
    def add_operation_log(self, game_id, operation_type, detail, timestamp):
        with self._transaction() as conn:
            conn.execute(
                "INSERT INTO operation_logs (game_id, operation_type, detail, timestamp) VALUES (?, ?, ?, ?)",
                (game_id, operation_type, detail, timestamp),
            )

    def get_operation_logs(self, game_id):
        return self._query(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    def get_saved_states(self, game_id):
        return self._query(
            "SELECT * FROM saved_states WHERE game_id = ? ORDER BY state_id", (game_id,)
        )

    def clear_all_data(self):
        with self._transaction() as conn:
            for table in ("operation_logs", "saved_states", "games", "players"):
                conn.execute(f"DELETE FROM {table}")
