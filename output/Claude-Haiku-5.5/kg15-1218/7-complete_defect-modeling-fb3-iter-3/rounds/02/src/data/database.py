"""SQLite persistence layer for players, battles, moves and operation logs."""

import sqlite3
import threading
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")
STATUS_ONGOING = "ongoing"
STATUS_FINISHED = "finished"

_SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS player_profiles (
        player_id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        created_at REAL NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS games (
        game_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL,
        player1_id TEXT NOT NULL,
        player2_id TEXT NOT NULL,
        start_time REAL NOT NULL,
        end_time REAL,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id TEXT,
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'ongoing'
    )""",
    """CREATE TABLE IF NOT EXISTS moves (
        game_id INTEGER NOT NULL,
        move_index INTEGER NOT NULL,
        player_id TEXT NOT NULL,
        color TEXT NOT NULL,
        notation TEXT NOT NULL,
        timestamp REAL NOT NULL,
        is_undone INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (game_id, move_index)
    )""",
    """CREATE TABLE IF NOT EXISTS operation_log (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER,
        operation_type TEXT NOT NULL,
        timestamp REAL NOT NULL,
        detail TEXT NOT NULL DEFAULT ''
    )""",
)


class DatabaseManager:
    """Thread-safe SQLite wrapper with automatic schema creation and transactions."""

    def __init__(self, db_path):
        self.db_path = db_path
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        with self._transaction() as conn:
            for statement in _SCHEMA_STATEMENTS:
                conn.execute(statement)

    @contextmanager
    def _transaction(self):
        with self._lock:
            try:
                yield self._conn
            except BaseException:
                self._conn.rollback()
                raise
            else:
                self._conn.commit()

    def _read(self, sql, params=()):
        with self._lock:
            cursor = self._conn.execute(sql, params)
            return [dict(row) for row in cursor.fetchall()]

    def _read_one(self, sql, params=()):
        rows = self._read(sql, params)
        return rows[0] if rows else None

    def close(self):
        with self._lock:
            self._conn.close()

    def fetch_all(self, sql, params=()):
        """Run a read-only query and return a list of dict rows."""
        return self._read(sql, params)

    # ----- players -----
    def insert_player(self, player_id, name, created_at):
        try:
            with self._transaction() as conn:
                conn.execute(
                    "INSERT INTO player_profiles (player_id, name, created_at) VALUES (?, ?, ?)",
                    (player_id, name, created_at),
                )
        except sqlite3.IntegrityError:
            return False
        return True

    def get_player(self, player_id):
        return self._read_one(
            "SELECT * FROM player_profiles WHERE player_id = ?", (player_id,)
        )

    def get_player_by_name(self, name):
        return self._read_one(
            "SELECT * FROM player_profiles WHERE name = ? ORDER BY created_at LIMIT 1",
            (name,),
        )

    def list_players(self):
        return self._read(
            "SELECT * FROM player_profiles ORDER BY created_at, player_id"
        )

    def delete_player(self, player_id):
        with self._transaction() as conn:
            cursor = conn.execute(
                "DELETE FROM player_profiles WHERE player_id = ?", (player_id,)
            )
            return cursor.rowcount > 0

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Insert a new battle record and return its game_id."""
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        with self._transaction() as conn:
            cursor = conn.execute(
                "INSERT INTO games (game_type, player1_id, player2_id, start_time, status) "
                "VALUES (?, ?, ?, ?, ?)",
                (game_type, player1_id, player2_id, start_time, STATUS_ONGOING),
            )
            return cursor.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        with self._transaction() as conn:
            conn.execute(
                "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
                "move_sequence = ?, status = ? WHERE game_id = ?",
                (winner_id, end_time, total_moves, move_sequence, STATUS_FINISHED, game_id),
            )

    def get_game(self, game_id):
        return self._read_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def list_games(self):
        return self._read("SELECT * FROM games ORDER BY game_id")

    def list_ongoing_games(self):
        return self._read(
            "SELECT * FROM games WHERE status = ? ORDER BY start_time", (STATUS_ONGOING,)
        )

    # ----- moves -----
    def save_moves(self, game_id, moves):
        """Persist a batch of moves. Each move is a dict with move_index, player_id,
        color, notation and timestamp."""
        rows = [
            (
                game_id,
                move["move_index"],
                move["player_id"],
                move["color"],
                move["notation"],
                move["timestamp"],
            )
            for move in moves
        ]
        with self._transaction() as conn:
            conn.executemany(
                "INSERT OR REPLACE INTO moves (game_id, move_index, player_id, color, "
                "notation, timestamp, is_undone) VALUES (?, ?, ?, ?, ?, ?, 0)",
                rows,
            )

    def mark_move_undone(self, game_id, move_index):
        with self._transaction() as conn:
            conn.execute(
                "UPDATE moves SET is_undone = 1 WHERE game_id = ? AND move_index = ?",
                (game_id, move_index),
            )

    def get_moves(self, game_id):
        return self._read(
            "SELECT move_index, player_id, color, notation, timestamp FROM moves "
            "WHERE game_id = ? AND is_undone = 0 ORDER BY move_index",
            (game_id,),
        )

    # ----- operation logs -----
    def add_operation_log(self, game_id, operation_type, timestamp, detail):
        with self._transaction() as conn:
            conn.execute(
                "INSERT INTO operation_log (game_id, operation_type, timestamp, detail) "
                "VALUES (?, ?, ?, ?)",
                (game_id, operation_type, timestamp, detail),
            )

    def get_operation_logs(self, game_id):
        return self._read(
            "SELECT * FROM operation_log WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    # ----- maintenance -----
    def clear_all(self):
        with self._transaction() as conn:
            conn.execute("DELETE FROM moves")
            conn.execute("DELETE FROM operation_log")
            conn.execute("DELETE FROM games")
            conn.execute("DELETE FROM player_profiles")
