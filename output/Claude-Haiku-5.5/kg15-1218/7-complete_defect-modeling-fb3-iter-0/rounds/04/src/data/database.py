"""SQLite persistence layer with automatic table creation and transaction management."""

import datetime
import sqlite3
import threading
import time
from contextlib import contextmanager


GAME_TYPE_ALIASES = {
    "gomoku": "gomoku",
    "五子棋": "gomoku",
    "xiangqi": "xiangqi",
    "chinese chess": "xiangqi",
    "chinesechess": "xiangqi",
    "中国象棋": "xiangqi",
    "象棋": "xiangqi",
}


def _normalize_game_type(game_type):
    key = str(game_type).strip().lower()
    return GAME_TYPE_ALIASES.get(key, GAME_TYPE_ALIASES.get(str(game_type).strip(), key))


def _id_text(value):
    """Accept a player id string/int or a Player-like object."""
    if hasattr(value, "player_id"):
        value = value.player_id
    return str(value)


def _to_timestamp(value):
    """Accept Unix timestamps, datetime/date objects or ISO strings."""
    if value is None:
        return time.time()
    if isinstance(value, datetime.datetime):
        return value.timestamp()
    if isinstance(value, datetime.date):
        return datetime.datetime.combine(value, datetime.time()).timestamp()
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return datetime.datetime.fromisoformat(value).timestamp()
    return float(value)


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
        normalized_type = _normalize_game_type(game_type)
        if normalized_type not in self.GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        cursor = self._execute(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, "
            "total_moves, move_sequence, status, recorded_at) "
            "VALUES (?, ?, ?, ?, 0, '', ?, ?)",
            (
                normalized_type,
                _id_text(player1_id),
                _id_text(player2_id),
                _to_timestamp(start_time),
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
                None if winner_id is None else _id_text(winner_id),
                victory_result,
                _to_timestamp(end_time),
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
            (game_id, operation_type, _to_timestamp(timestamp), details or ""),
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
                (_id_text(player_id), name, _to_timestamp(created_at)),
            )
        except sqlite3.IntegrityError:
            return False
        return True

    def get_player(self, player_id):
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM player_profiles WHERE player_id = ?", (_id_text(player_id),)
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
            "DELETE FROM player_profiles WHERE player_id = ?", (_id_text(player_id),)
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
