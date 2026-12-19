"""SQLite persistence layer with automatic table creation and transactions."""
import os
import sqlite3
import time
from contextlib import contextmanager

from utils.paths import data_dir

VALID_GAME_TYPES = ("gomoku", "xiangqi")

GAME_TYPE_ALIASES = {
    "gomoku": "gomoku",
    "five": "gomoku",
    "xiangqi": "xiangqi",
    "chinese chess": "xiangqi",
    "chinesechess": "xiangqi",
    "chess": "xiangqi",
}

SCHEMA = (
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
        status TEXT NOT NULL DEFAULT 'ongoing',
        updated_at INTEGER,
        board_size TEXT NOT NULL DEFAULT ''
    )""",
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
    "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
)


def _player_id(value):
    """Accept a Player-like object or a raw id."""
    if value is None:
        return None
    return getattr(value, "player_id", value)


def _sequence_text(sequence):
    """Accept a space-separated string or a list/tuple of moves."""
    if sequence is None:
        return ""
    if isinstance(sequence, (list, tuple)):
        return " ".join(str(item) for item in sequence)
    return str(sequence)


def _normalize_game_type(game_type):
    key = str(game_type).strip().lower()
    if key not in GAME_TYPE_ALIASES:
        raise ValueError(f"Unknown game type: {game_type}")
    return GAME_TYPE_ALIASES[key]


class DatabaseManager:
    """Owns the SQLite connection and exposes data access helpers."""

    def __init__(self, db_path=None):
        if db_path is None:
            db_path = os.path.join(data_dir(), "battle_data.db")
        self.db_path = db_path
        if db_path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.create_tables()

    # ------------------------------------------------------------------ infra
    def create_tables(self):
        with self.transaction() as conn:
            for statement in SCHEMA:
                conn.execute(statement)

    @contextmanager
    def transaction(self):
        """Commit on success, roll back on any exception."""
        try:
            yield self.conn
        except Exception:
            self.conn.rollback()
            raise
        else:
            self.conn.commit()

    def _fetch_one(self, sql, params=()):
        row = self.conn.execute(sql, params).fetchone()
        return dict(row) if row is not None else None

    def _fetch_all(self, sql, params=()):
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    def close(self):
        self.conn.close()

    # ------------------------------------------------------------------ games
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Insert a new ongoing battle and return its game_id."""
        game_type = _normalize_game_type(game_type)
        board_size = "15x15" if game_type == "gomoku" else "9x10"
        start = int(start_time)
        with self.transaction() as conn:
            cursor = conn.execute(
                "INSERT INTO games (game_type, player1_id, player2_id, start_time, "
                "total_moves, move_sequence, status, updated_at, board_size) "
                "VALUES (?, ?, ?, ?, 0, '', 'ongoing', ?, ?)",
                (game_type, _player_id(player1_id), _player_id(player2_id), start, start,
                 board_size),
            )
            return cursor.lastrowid

    def update_game_progress(self, game_id, total_moves, move_sequence):
        """Cache the current move list of an ongoing battle."""
        with self.transaction() as conn:
            conn.execute(
                "UPDATE games SET total_moves = ?, move_sequence = ?, updated_at = ? "
                "WHERE game_id = ? AND status = 'ongoing'",
                (int(total_moves), _sequence_text(move_sequence), int(time.time()), game_id),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        """Mark a battle as finished. winner_id may be None for a draw."""
        with self.transaction() as conn:
            conn.execute(
                "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
                "move_sequence = ?, status = 'finished', updated_at = ? WHERE game_id = ?",
                (_player_id(winner_id), int(end_time), int(total_moves),
                 _sequence_text(move_sequence), int(time.time()), game_id),
            )

    def get_game(self, game_id):
        return self._fetch_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def list_games(self, status=None, game_type=None):
        clauses, params = [], []
        if status is not None:
            clauses.append("status = ?")
            params.append(status)
        if game_type is not None:
            clauses.append("game_type = ?")
            params.append(_normalize_game_type(game_type))
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        return self._fetch_all(f"SELECT * FROM games{where} ORDER BY game_id", params)

    def get_unfinished_games(self):
        return self.list_games(status="ongoing")

    def list_finished_games(self, game_type=None):
        return self.list_games(status="finished", game_type=game_type)

    # ---------------------------------------------------------------- players
    def insert_player(self, name, created_at):
        with self.transaction() as conn:
            cursor = conn.execute(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name, int(created_at)),
            )
            return cursor.lastrowid

    def get_player(self, player_id):
        return self._fetch_one("SELECT * FROM players WHERE player_id = ?", (player_id,))

    def get_player_name(self, player_id):
        row = self._fetch_one("SELECT name FROM players WHERE player_id = ?", (player_id,))
        return row["name"] if row else None

    def list_players(self):
        return self._fetch_all("SELECT * FROM players ORDER BY player_id")

    def count_players(self):
        row = self._fetch_one("SELECT COUNT(*) AS n FROM players")
        return row["n"] if row else 0

    def delete_player_row(self, player_id):
        with self.transaction() as conn:
            cursor = conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cursor.rowcount > 0

    def has_ongoing_games(self, player_id):
        row = self._fetch_one(
            "SELECT COUNT(*) AS n FROM games WHERE status = 'ongoing' "
            "AND (player1_id = ? OR player2_id = ?)",
            (player_id, player_id),
        )
        return bool(row and row["n"] > 0)

    # ------------------------------------------------------------------ admin
    def clear_all_data(self):
        with self.transaction() as conn:
            conn.execute("DELETE FROM games")
            conn.execute("DELETE FROM players")
            conn.execute("DELETE FROM sqlite_sequence")
