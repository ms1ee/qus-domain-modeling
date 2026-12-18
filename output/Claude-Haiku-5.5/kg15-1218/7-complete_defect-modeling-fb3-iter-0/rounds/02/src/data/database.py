"""SQLite persistence layer with automatic table creation and transaction management."""

import sqlite3
import threading
import time
from contextlib import contextmanager


class DatabaseManager:
    """Thin wrapper around sqlite3 providing battle, player and log storage."""

    GAME_TYPES = ("gomoku", "xiangqi")
    STATUS_ONGOING = "ongoing"
    STATUS_FINISHED = "finished"
    TABLES = ("operation_logs", "games", "player_profiles")

    def __init__(self, db_path="battle_records.db"):
        self.db_path = db_path
        self.transaction_active = False
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._create_tables()

    # ------------------------------------------------------------------
    # Infrastructure
    # ------------------------------------------------------------------
    def _create_tables(self):
        statements = [
            """
            CREATE TABLE IF NOT EXISTS player_profiles (
                player_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                created_at REAL NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS games (
                game_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_type TEXT NOT NULL,
                player1_id TEXT NOT NULL,
                player2_id TEXT NOT NULL,
                start_time REAL NOT NULL,
                end_time REAL,
                total_moves INTEGER NOT NULL DEFAULT 0,
                winner_id TEXT,
                victory_result TEXT,
                move_sequence TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'ongoing',
                recorded_at REAL NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS operation_logs (
                log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_id INTEGER NOT NULL,
                operation_type TEXT NOT NULL,
                timestamp REAL NOT NULL,
                details TEXT NOT NULL DEFAULT ''
            )
            """,
        ]
        with self.transaction():
            for statement in statements:
                self._execute(statement)

    @contextmanager
    def transaction(self):
        """Run a block inside a single transaction (nested calls join the outer one)."""
        with self._lock:
            if self.transaction_active:
                yield self._conn
                return
            self.transaction_active = True
            try:
                yield self._conn
                self._conn.commit()
            except BaseException:
                self._conn.rollback()
                raise
            finally:
                self.transaction_active = False

    def _execute(self, sql, params=()):
        with self._lock:
            cursor = self._conn.execute(sql, params)
            if not self.transaction_active:
                self._conn.commit()
            return cursor

    def query(self, sql, params=()):
        """Run a read-only query and return a list of dictionaries."""
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
            return [dict(row) for row in rows]

    def close(self):
        with self._lock:
            if self._conn is not None:
                self._conn.commit()
                self._conn.close()
                self._conn = None

    # ------------------------------------------------------------------
    # Battle records
    # ------------------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Insert a new unfinished battle and return its game_id."""
        if game_type not in self.GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        cursor = self._execute(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, "
            "total_moves, move_sequence, status, recorded_at) "
            "VALUES (?, ?, ?, ?, 0, '', ?, ?)",
            (
                game_type,
                str(player1_id),
                str(player2_id),
                float(start_time),
                self.STATUS_ONGOING,
                time.time(),
            ),
        )
        return cursor.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        """Mark a battle as finished with its result. winner_id None means draw."""
        victory_result = "draw" if winner_id is None else "win"
        self._execute(
            "UPDATE games SET winner_id = ?, victory_result = ?, end_time = ?, "
            "total_moves = ?, move_sequence = ?, status = ? WHERE game_id = ?",
            (
                None if winner_id is None else str(winner_id),
                victory_result,
                float(end_time),
                int(total_moves),
                move_sequence,
                self.STATUS_FINISHED,
                game_id,
            ),
        )

    def update_game_progress(self, game_id, total_moves, move_sequence):
        """Cache flush: persist the current move sequence of an ongoing battle."""
        self._execute(
            "UPDATE games SET total_moves = ?, move_sequence = ? "
            "WHERE game_id = ? AND status = ?",
            (int(total_moves), move_sequence, game_id, self.STATUS_ONGOING),
        )

    def get_game(self, game_id):
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM games WHERE game_id = ?", (game_id,)
            ).fetchone()
            return dict(row) if row else None

    def list_games(self):
        return self.query("SELECT * FROM games ORDER BY game_id DESC")

    def list_unfinished_games(self):
        return self.query(
            "SELECT * FROM games WHERE status = ? ORDER BY game_id DESC",
            (self.STATUS_ONGOING,),
        )

    def add_operation_log(self, game_id, operation_type, timestamp, details=""):
        self._execute(
            "INSERT INTO operation_logs (game_id, operation_type, timestamp, details) "
            "VALUES (?, ?, ?, ?)",
            (game_id, operation_type, float(timestamp), details or ""),
        )

    def get_operation_logs(self, game_id):
        return self.query(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id",
            (game_id,),
        )

    # ------------------------------------------------------------------
    # Players
    # ------------------------------------------------------------------
    def insert_player(self, player_id, name, created_at):
        try:
            self._execute(
                "INSERT INTO player_profiles (player_id, name, created_at) VALUES (?, ?, ?)",
                (str(player_id), name, float(created_at)),
            )
        except sqlite3.IntegrityError:
            return False
        return True

    def get_player(self, player_id):
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM player_profiles WHERE player_id = ?", (str(player_id),)
            ).fetchone()
            return dict(row) if row else None

    def get_player_by_name(self, name):
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM player_profiles WHERE name = ? ORDER BY created_at LIMIT 1",
                (name,),
            ).fetchone()
            return dict(row) if row else None

    def list_players(self):
        return self.query("SELECT * FROM player_profiles ORDER BY created_at, player_id")

    def delete_player(self, player_id):
        cursor = self._execute(
            "DELETE FROM player_profiles WHERE player_id = ?", (str(player_id),)
        )
        return cursor.rowcount > 0

    # ------------------------------------------------------------------
    # System maintenance
    # ------------------------------------------------------------------
    def clear_all(self):
        """Delete all system data inside one transaction."""
        with self.transaction():
            for table in self.TABLES:
                self._execute(f"DELETE FROM {table}")
