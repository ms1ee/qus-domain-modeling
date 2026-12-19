"""SQLite persistence layer: battle records, operation logs, players."""

import os
import sqlite3
import threading
import time
from contextlib import contextmanager

VALID_GAME_TYPES = ("gomoku", "xiangqi")
KEY_MOVE_COUNT = 8

SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS players (
        player_id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        created_at REAL NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS games (
        game_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
        player1_id TEXT NOT NULL,
        player2_id TEXT NOT NULL,
        start_time REAL NOT NULL,
        end_time REAL,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id TEXT,
        victory_result TEXT,
        move_sequence TEXT NOT NULL DEFAULT '',
        key_move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'in_progress')""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        timestamp REAL NOT NULL,
        operation_type TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '')""",
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
    "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
)


def _player_key(value):
    """Normalise a player reference (string id or Player-like object) to a string id."""
    if value is None:
        return None
    if hasattr(value, "player_id"):
        value = value.player_id
    return str(value)


def _sequence_text(move_sequence):
    """Accept a space separated string or an iterable of moves; return a string."""
    if move_sequence is None:
        return ""
    if isinstance(move_sequence, str):
        return move_sequence
    return " ".join(str(token) for token in move_sequence)


class DatabaseManager:
    """Thin transactional wrapper around an SQLite database."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self._lock = threading.RLock()
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    # ----- infrastructure -----
    def _create_tables(self):
        with self._transaction() as cursor:
            for statement in SCHEMA_STATEMENTS:
                cursor.execute(statement)

    @contextmanager
    def _transaction(self):
        """Run a block inside one transaction: commit on success, rollback on error."""
        with self._lock:
            cursor = self.conn.cursor()
            try:
                yield cursor
                self.conn.commit()
            except Exception:
                self.conn.rollback()
                raise
            finally:
                cursor.close()

    def _query_all(self, sql, params=()):
        with self._lock:
            rows = self.conn.execute(sql, params).fetchall()
            return [dict(row) for row in rows]

    def _query_one(self, sql, params=()):
        with self._lock:
            row = self.conn.execute(sql, params).fetchone()
            return dict(row) if row is not None else None

    def close(self):
        with self._lock:
            if self.conn is not None:
                self.conn.close()
                self.conn = None

    # ----- battles -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Insert a new in-progress battle and return its game_id."""
        if game_type not in VALID_GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        if start_time is None:
            start_time = time.time()
        with self._transaction() as cursor:
            cursor.execute(
                "INSERT INTO games (game_type, player1_id, player2_id, start_time, status) "
                "VALUES (?, ?, ?, ?, 'in_progress')",
                (game_type, _player_key(player1_id), _player_key(player2_id), float(start_time)),
            )
            return cursor.lastrowid

    def update_game_progress(self, game_id, total_moves, move_sequence):
        """Flush cached moves of an unfinished battle (used for real-time logging)."""
        text = _sequence_text(move_sequence)
        count = len(text.split()) if total_moves is None else int(total_moves)
        with self._transaction() as cursor:
            cursor.execute(
                "UPDATE games SET total_moves = ?, move_sequence = ? "
                "WHERE game_id = ? AND status = 'in_progress'",
                (count, text, game_id),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        """Mark a battle as finished and store its result."""
        winner_key = _player_key(winner_id)
        text = _sequence_text(move_sequence)
        count = len(text.split()) if total_moves is None else int(total_moves)
        end = time.time() if end_time is None else float(end_time)
        with self._transaction() as cursor:
            cursor.execute(
                "SELECT player1_id, player2_id FROM games WHERE game_id = ?", (game_id,)
            )
            row = cursor.fetchone()
            if row is None:
                raise ValueError(f"unknown game_id: {game_id}")
            if winner_key is None:
                victory = "draw"
            elif winner_key == row["player1_id"]:
                victory = "player1_win"
            elif winner_key == row["player2_id"]:
                victory = "player2_win"
            else:
                victory = "unknown_winner"
            key_sequence = " ".join(text.split()[:KEY_MOVE_COUNT])
            cursor.execute(
                "UPDATE games SET winner_id = ?, victory_result = ?, end_time = ?, "
                "total_moves = ?, move_sequence = ?, key_move_sequence = ?, status = 'finished' "
                "WHERE game_id = ?",
                (winner_key, victory, end, count, text, key_sequence, game_id),
            )

    def get_game(self, game_id):
        return self._query_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def list_games(self, game_type=None, status=None, since=None):
        """Return battles (newest first), optionally filtered by type, status and start time."""
        clauses = []
        params = []
        if game_type:
            clauses.append("game_type = ?")
            params.append(game_type)
        if status:
            clauses.append("status = ?")
            params.append(status)
        if since is not None:
            clauses.append("start_time >= ?")
            params.append(float(since))
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        sql = f"SELECT * FROM games{where} ORDER BY start_time DESC, game_id DESC"
        return self._query_all(sql, tuple(params))

    def get_unfinished_games(self):
        return self.list_games(status="in_progress")

    # ----- operation logs -----
    def add_operation_log(self, game_id, operation_type, description=""):
        with self._transaction() as cursor:
            cursor.execute(
                "INSERT INTO operation_logs (game_id, timestamp, operation_type, description) "
                "VALUES (?, ?, ?, ?)",
                (game_id, time.time(), operation_type, description),
            )

    def list_operation_logs(self, game_id):
        return self._query_all(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    # ----- players -----
    def insert_player(self, player_id, name, created_at):
        with self._transaction() as cursor:
            cursor.execute(
                "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
                (_player_key(player_id), name, float(created_at)),
            )

    def get_player(self, player_id):
        return self._query_one("SELECT * FROM players WHERE player_id = ?",
                               (_player_key(player_id),))

    def list_players(self):
        return self._query_all("SELECT * FROM players ORDER BY created_at ASC, player_id ASC")

    def delete_player(self, player_id):
        with self._transaction() as cursor:
            cursor.execute("DELETE FROM players WHERE player_id = ?", (_player_key(player_id),))
            return cursor.rowcount > 0

    # ----- maintenance -----
    def clear_all(self):
        """Remove every stored record (players, battles and logs)."""
        with self._transaction() as cursor:
            cursor.execute("DELETE FROM operation_logs")
            cursor.execute("DELETE FROM games")
            cursor.execute("DELETE FROM players")
