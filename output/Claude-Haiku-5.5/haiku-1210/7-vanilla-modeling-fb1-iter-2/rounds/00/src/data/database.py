"""SQLite data access layer for players, battles and operation logs."""
import os
import sqlite3
import time
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")

_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS players (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        created_at REAL NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS games (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL,
        player1_id TEXT NOT NULL,
        player2_id TEXT NOT NULL,
        winner_id TEXT,
        start_time REAL NOT NULL,
        end_time REAL,
        total_moves INTEGER NOT NULL DEFAULT 0,
        move_sequence TEXT NOT NULL DEFAULT '',
        key_moves TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'ongoing',
        victory_result TEXT NOT NULL DEFAULT ''
    )""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER,
        action TEXT NOT NULL,
        timestamp REAL NOT NULL,
        details TEXT NOT NULL DEFAULT ''
    )""",
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
    "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
)


class DatabaseManager:
    """Owns the SQLite connection and exposes persistence operations."""

    KEY_MOVE_COUNT = 10

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def close(self):
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    @contextmanager
    def _transaction(self):
        try:
            yield self._conn
            self._conn.commit()
        except Exception:
            self._conn.rollback()
            raise

    def _init_schema(self):
        with self._transaction() as conn:
            for statement in _SCHEMA:
                conn.execute(statement)

    def _fetch_all(self, sql, params=()):
        return [dict(row) for row in self._conn.execute(sql, params).fetchall()]

    def _fetch_one(self, sql, params=()):
        row = self._conn.execute(sql, params).fetchone()
        return dict(row) if row is not None else None

    @staticmethod
    def _to_int(value):
        try:
            return int(value)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _normalize_player(row):
        if row is None:
            return None
        row["id"] = str(row["id"])
        return row

    # ------------------------------------------------------------ players
    def add_player(self, name, created_at=None):
        """Insert a player; return the new player id as a string, or None if the name exists."""
        created_at = time.time() if created_at is None else created_at
        try:
            with self._transaction() as conn:
                cursor = conn.execute(
                    "INSERT INTO players (name, created_at) VALUES (?, ?)", (name, created_at)
                )
                return str(cursor.lastrowid)
        except sqlite3.IntegrityError:
            return None

    def delete_player(self, player_id):
        pid = self._to_int(player_id)
        if pid is None:
            return False
        with self._transaction() as conn:
            cursor = conn.execute("DELETE FROM players WHERE id = ?", (pid,))
            return cursor.rowcount > 0

    def count_players(self):
        row = self._fetch_one("SELECT COUNT(*) AS total FROM players")
        return int(row["total"]) if row else 0

    def list_players(self):
        rows = self._fetch_all("SELECT id, name, created_at FROM players ORDER BY id")
        return [self._normalize_player(row) for row in rows]

    def get_player(self, player_id):
        pid = self._to_int(player_id)
        if pid is None:
            return None
        row = self._fetch_one("SELECT id, name, created_at FROM players WHERE id = ?", (pid,))
        return self._normalize_player(row)

    # ------------------------------------------------------------ games
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Create an ongoing battle record and return its game id."""
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        with self._transaction() as conn:
            cursor = conn.execute(
                """INSERT INTO games (game_type, player1_id, player2_id, start_time, status)
                   VALUES (?, ?, ?, ?, 'ongoing')""",
                (game_type, str(player1_id), str(player2_id), float(start_time)),
            )
            return cursor.lastrowid

    def update_progress(self, game_id, total_moves, move_sequence):
        """Persist cached progress so an abnormal exit can be recovered."""
        moves = str(move_sequence).split()
        key_moves = " ".join(moves[: self.KEY_MOVE_COUNT])
        with self._transaction() as conn:
            conn.execute(
                "UPDATE games SET total_moves = ?, move_sequence = ?, key_moves = ? WHERE id = ?",
                (int(total_moves), " ".join(moves), key_moves, int(game_id)),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence, victory_result=None):
        """Mark a battle as finished with its result."""
        if victory_result is None:
            victory_result = "draw" if winner_id is None else "win"
        winner = None if winner_id is None else str(winner_id)
        moves = str(move_sequence).split()
        key_moves = " ".join(moves[: self.KEY_MOVE_COUNT])
        with self._transaction() as conn:
            conn.execute(
                """UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, move_sequence = ?,
                   key_moves = ?, victory_result = ?, status = 'finished' WHERE id = ?""",
                (winner, float(end_time), int(total_moves), " ".join(moves), key_moves,
                 victory_result, int(game_id)),
            )

    def abandon_game(self, game_id):
        with self._transaction() as conn:
            conn.execute(
                "UPDATE games SET status = 'abandoned', end_time = ? WHERE id = ?",
                (time.time(), int(game_id)),
            )

    def get_unfinished_game(self):
        return self._fetch_one(
            "SELECT * FROM games WHERE status = 'ongoing' ORDER BY id DESC LIMIT 1"
        )

    def get_game(self, game_id):
        return self._fetch_one("SELECT * FROM games WHERE id = ?", (int(game_id),))

    def list_games(self):
        return self._fetch_all("SELECT * FROM games ORDER BY id ASC")

    # ------------------------------------------------------------ logs
    def log_operation(self, game_id, action, details="", timestamp=None):
        timestamp = time.time() if timestamp is None else timestamp
        with self._transaction() as conn:
            conn.execute(
                "INSERT INTO operation_logs (game_id, action, timestamp, details) VALUES (?, ?, ?, ?)",
                (None if game_id is None else int(game_id), action, float(timestamp), str(details)),
            )

    def list_operation_logs(self, game_id=None):
        if game_id is None:
            return self._fetch_all("SELECT * FROM operation_logs ORDER BY id")
        return self._fetch_all(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY id", (int(game_id),)
        )

    # ------------------------------------------------------------ maintenance
    def clear_all_data(self):
        with self._transaction() as conn:
            conn.execute("DELETE FROM operation_logs")
            conn.execute("DELETE FROM games")
            conn.execute("DELETE FROM players")
            conn.execute("DELETE FROM sqlite_sequence")
