"""SQLite persistence layer for players and battle records."""
import os
import sqlite3
import time
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")
STATUS_ONGOING = "ongoing"
STATUS_FINISHED = "finished"

SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS players (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        created_at INTEGER NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS games (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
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
        last_saved_time INTEGER
    )""",
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
    "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
)


def _normalize_id(value):
    """Return an integer player id from an int, numeric string, or Player-like object."""
    if value is None:
        return None
    if hasattr(value, "player_id"):
        value = value.player_id
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        return int(value.strip())
    return value


def _normalize_sequence(move_sequence):
    """Accept a string, or a list/tuple of move tokens, and return a space-separated string."""
    if move_sequence is None:
        return ""
    if isinstance(move_sequence, (list, tuple)):
        return " ".join(str(token) for token in move_sequence)
    return str(move_sequence)


def _normalize_game_type(game_type):
    if isinstance(game_type, str):
        return game_type.strip().lower()
    return game_type


class DatabaseManager:
    """Owns the SQLite connection, creates tables and manages transactions."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    @contextmanager
    def transaction(self):
        """Commit on success, roll back on any exception."""
        if self.conn is None:
            raise RuntimeError("Database connection is closed.")
        try:
            yield self.conn
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

    def _create_tables(self):
        with self.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    # ----- generic helpers -----
    def fetch_all(self, sql, params=()):
        cursor = self.conn.execute(sql, params)
        return [dict(row) for row in cursor.fetchall()]

    def fetch_one(self, sql, params=()):
        cursor = self.conn.execute(sql, params)
        row = cursor.fetchone()
        return dict(row) if row is not None else None

    def _execute(self, sql, params=()):
        with self.transaction() as conn:
            cursor = conn.execute(sql, params)
            return cursor.lastrowid

    # ----- game records -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Insert a new ongoing battle record and return its game_id."""
        game_type = _normalize_game_type(game_type)
        if game_type not in GAME_TYPES:
            raise ValueError(f"Unknown game type: {game_type}")
        if start_time is None:
            start_time = time.time()
        start_time = int(start_time)
        return self._execute(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, "
            "total_moves, move_sequence, status, last_saved_time) "
            "VALUES (?, ?, ?, ?, 0, '', ?, ?)",
            (game_type, _normalize_id(player1_id), _normalize_id(player2_id),
             start_time, STATUS_ONGOING, start_time),
        )

    def save_progress(self, game_id, total_moves, move_sequence):
        """Persist the current move sequence of an ongoing battle (crash recovery)."""
        move_sequence = _normalize_sequence(move_sequence)
        if total_moves is None:
            total_moves = len(move_sequence.split())
        with self.transaction() as conn:
            conn.execute(
                "UPDATE games SET total_moves = ?, move_sequence = ?, last_saved_time = ? "
                "WHERE id = ?",
                (int(total_moves), move_sequence, int(time.time()), game_id),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence,
                    result_type=None):
        """Mark a battle as finished. result_type defaults to 'win' or 'draw'."""
        winner_id = _normalize_id(winner_id)
        move_sequence = _normalize_sequence(move_sequence)
        if total_moves is None:
            total_moves = len(move_sequence.split())
        if end_time is None:
            end_time = time.time()
        if result_type is None:
            result_type = "draw" if winner_id is None else "win"
        with self.transaction() as conn:
            conn.execute(
                "UPDATE games SET end_time = ?, total_moves = ?, move_sequence = ?, "
                "winner_id = ?, result_type = ?, status = ?, last_saved_time = ? "
                "WHERE id = ?",
                (int(end_time), int(total_moves), move_sequence, winner_id, result_type,
                 STATUS_FINISHED, int(time.time()), game_id),
            )

    def get_game(self, game_id):
        return self.fetch_one("SELECT * FROM games WHERE id = ?", (game_id,))

    def get_unfinished_games(self):
        return self.fetch_all(
            "SELECT * FROM games WHERE status = ? ORDER BY start_time DESC, id DESC",
            (STATUS_ONGOING,),
        )

    def get_finished_games(self, game_type=None):
        if game_type is None:
            return self.fetch_all(
                "SELECT * FROM games WHERE status = ? ORDER BY id", (STATUS_FINISHED,))
        return self.fetch_all(
            "SELECT * FROM games WHERE status = ? AND game_type = ? ORDER BY id",
            (STATUS_FINISHED, _normalize_game_type(game_type)),
        )

    def list_games(self):
        return self.fetch_all("SELECT * FROM games ORDER BY id")

    # ----- players -----
    def insert_player(self, name, created_at):
        """Insert a player. Returns the new id, or None if the name already exists."""
        try:
            return self._execute(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name, int(created_at)),
            )
        except sqlite3.IntegrityError:
            return None

    def delete_player(self, player_id):
        with self.transaction() as conn:
            cursor = conn.execute("DELETE FROM players WHERE id = ?",
                                  (_normalize_id(player_id),))
            return cursor.rowcount > 0

    def get_player(self, player_id):
        return self.fetch_one("SELECT * FROM players WHERE id = ?",
                              (_normalize_id(player_id),))

    def list_players(self):
        return self.fetch_all("SELECT * FROM players ORDER BY id")

    # ----- maintenance -----
    def clear_all(self):
        with self.transaction() as conn:
            conn.execute("DELETE FROM games")
            conn.execute("DELETE FROM players")
