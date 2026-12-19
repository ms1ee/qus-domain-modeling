"""SQLite persistence for players, battle records and operation logs."""
import os
import sqlite3
import threading
import time
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS players (
        player_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        created_at INTEGER NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS games (
        game_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
        player1_id INTEGER NOT NULL,
        player2_id INTEGER NOT NULL,
        start_time INTEGER NOT NULL,
        end_time INTEGER,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id INTEGER,
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'ongoing' CHECK (status IN ('ongoing', 'finished')),
        result TEXT,
        updated_at INTEGER
    )""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        timestamp INTEGER NOT NULL,
        content TEXT NOT NULL
    )""",
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
    "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
]


def serialize_moves(moves):
    """Convert a list of move strings (or an existing string) into storage form."""
    if moves is None:
        return ""
    if isinstance(moves, str):
        return ";".join(part for part in moves.split(";") if part)
    return ";".join(str(move) for move in moves)


def split_moves(sequence):
    if not sequence:
        return []
    return [part for part in sequence.split(";") if part]


class DatabaseManager:
    """Owns the SQLite connection, schema creation and transactions."""

    def __init__(self, db_path=None):
        if db_path is None:
            db_path = os.path.join("data", "battle_data.db")
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    @contextmanager
    def _transaction(self):
        with self._lock:
            try:
                yield self._conn
                self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise

    def _init_schema(self):
        with self._transaction() as conn:
            for statement in SCHEMA:
                conn.execute(statement)

    def fetch_all(self, sql, params=()):
        with self._lock:
            cursor = self._conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]

    def fetch_one(self, sql, params=()):
        with self._lock:
            cursor = self._conn.execute(sql, tuple(params))
            row = cursor.fetchone()
            return dict(row) if row is not None else None

    # ----- battle records -------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        with self._transaction() as conn:
            cursor = conn.execute(
                "INSERT INTO games (game_type, player1_id, player2_id, start_time, "
                "total_moves, move_sequence, status, updated_at) "
                "VALUES (?, ?, ?, ?, 0, '', 'ongoing', ?)",
                (game_type, player1_id, player2_id, int(start_time), int(time.time())),
            )
            return cursor.lastrowid

    def save_progress(self, game_id, moves, total_moves=None):
        """Cache-style progress save for an ongoing game."""
        sequence = serialize_moves(moves)
        if total_moves is None:
            total_moves = len(split_moves(sequence))
        with self._transaction() as conn:
            conn.execute(
                "UPDATE games SET move_sequence = ?, total_moves = ?, updated_at = ? "
                "WHERE game_id = ? AND status = 'ongoing'",
                (sequence, int(total_moves), int(time.time()), game_id),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        sequence = serialize_moves(move_sequence)
        result = "win" if winner_id is not None else "draw"
        with self._transaction() as conn:
            conn.execute(
                "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
                "move_sequence = ?, status = 'finished', result = ?, updated_at = ? "
                "WHERE game_id = ?",
                (winner_id, int(end_time), int(total_moves), sequence, result,
                 int(time.time()), game_id),
            )

    def get_game(self, game_id):
        return self.fetch_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def get_ongoing_games(self):
        return self.fetch_all(
            "SELECT * FROM games WHERE status = 'ongoing' ORDER BY start_time DESC, game_id DESC"
        )

    def get_game_history(self, limit=None):
        sql = "SELECT * FROM games ORDER BY game_id DESC"
        params = ()
        if limit is not None:
            sql += " LIMIT ?"
            params = (int(limit),)
        return self.fetch_all(sql, params)

    # ----- players --------------------------------------------------------
    def create_player(self, name):
        with self._transaction() as conn:
            cursor = conn.execute(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name, int(time.time())),
            )
            return cursor.lastrowid

    def get_players(self):
        return self.fetch_all("SELECT player_id, name, created_at FROM players ORDER BY player_id")

    def get_player(self, player_id):
        return self.fetch_one(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?", (player_id,)
        )

    def count_players(self):
        row = self.fetch_one("SELECT COUNT(*) AS cnt FROM players")
        return row["cnt"] if row else 0

    def delete_player(self, player_id):
        with self._transaction() as conn:
            cursor = conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cursor.rowcount > 0

    # ----- operation logs -------------------------------------------------
    def add_operation_log(self, game_id, content):
        with self._transaction() as conn:
            conn.execute(
                "INSERT INTO operation_logs (game_id, timestamp, content) VALUES (?, ?, ?)",
                (game_id, int(time.time()), content),
            )

    def get_operation_logs(self, game_id):
        return self.fetch_all(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    # ----- maintenance ----------------------------------------------------
    def clear_all_data(self):
        with self._transaction() as conn:
            conn.execute("DELETE FROM operation_logs")
            conn.execute("DELETE FROM games")
            conn.execute("DELETE FROM players")
            try:
                conn.execute("DELETE FROM sqlite_sequence")
            except sqlite3.OperationalError:
                pass

    def close(self):
        with self._lock:
            try:
                self._conn.commit()
            finally:
                self._conn.close()
