"""SQLite persistence: players, battles, move records, operation logs and system state."""

import sqlite3
import threading
import time
from contextlib import contextmanager

VALID_GAME_TYPES = ("gomoku", "xiangqi")
KEY_MOVE_COUNT = 6

_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS players (
        player_id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        created_at REAL NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS games (
        game_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL,
        player1_id TEXT NOT NULL,
        player2_id TEXT NOT NULL,
        start_time REAL NOT NULL,
        end_time REAL,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id TEXT,
        result TEXT NOT NULL DEFAULT 'pending',
        status TEXT NOT NULL DEFAULT 'in_progress',
        move_sequence TEXT NOT NULL DEFAULT '',
        key_move_sequence TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS battle_moves (
        game_id INTEGER NOT NULL,
        move_number INTEGER NOT NULL,
        coordinate TEXT NOT NULL,
        timestamp REAL NOT NULL,
        PRIMARY KEY (game_id, move_number))""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER,
        operation_type TEXT NOT NULL,
        timestamp REAL NOT NULL,
        details TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS system_state (
        key TEXT PRIMARY KEY,
        value TEXT)""",
)

_ALL_TABLES = ("players", "games", "battle_moves", "operation_logs", "system_state")


def _player_id_of(value):
    """Accept either a player ID string or an object exposing player_id."""
    if value is None:
        return None
    return getattr(value, "player_id", value)


class DatabaseManager:
    """Transactional wrapper around a single SQLite connection."""

    def __init__(self, db_path):
        self.db_path = db_path
        self.transaction_active = False
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            for statement in _SCHEMA:
                self._conn.execute(statement)

    def close(self):
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None

    @contextmanager
    def transaction(self):
        """Run a block inside BEGIN/COMMIT; rolls back on any exception."""
        with self._lock:
            if self.transaction_active:
                yield self
                return
            self._conn.execute("BEGIN IMMEDIATE")
            self.transaction_active = True
            try:
                yield self
                self._conn.execute("COMMIT")
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise
            finally:
                self.transaction_active = False

    def _execute(self, sql, params=()):
        with self._lock:
            return self._conn.execute(sql, params)

    def _fetch_all(self, sql, params=()):
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def _fetch_one(self, sql, params=()):
        with self._lock:
            row = self._conn.execute(sql, params).fetchone()
        return dict(row) if row is not None else None

    # ----- players -------------------------------------------------------
    def insert_player(self, player_id, name, created_at):
        self._execute(
            "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
            (player_id, name, created_at),
        )

    def fetch_players(self):
        return self._fetch_all(
            "SELECT player_id, name, created_at FROM players ORDER BY created_at, player_id"
        )

    def fetch_player(self, player_id):
        return self._fetch_one(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (player_id,),
        )

    def count_players(self):
        row = self._fetch_one("SELECT COUNT(*) AS n FROM players")
        return row["n"] if row else 0

    def delete_player(self, player_id):
        cursor = self._execute("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cursor.rowcount > 0

    # ----- games ---------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Insert a new in-progress battle and return its game_id."""
        if isinstance(game_type, str):
            game_type = game_type.strip().lower()
        if game_type not in VALID_GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        if start_time is None:
            start_time = time.time()
        player1_id = _player_id_of(player1_id)
        player2_id = _player_id_of(player2_id)
        with self.transaction():
            cursor = self._execute(
                "INSERT INTO games (game_type, player1_id, player2_id, start_time) "
                "VALUES (?, ?, ?, ?)",
                (game_type, player1_id, player2_id, start_time),
            )
            game_id = cursor.lastrowid
        return game_id

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        """Mark a battle as finished. winner_id None means a draw."""
        winner_id = _player_id_of(winner_id)
        if end_time is None:
            end_time = time.time()
        if isinstance(move_sequence, (list, tuple)):
            move_sequence = " ".join(str(item) for item in move_sequence)
        move_sequence = move_sequence or ""
        tokens = move_sequence.split()
        if total_moves is None:
            total_moves = len(tokens)
        key_sequence = " ".join(tokens[:KEY_MOVE_COUNT])
        result = "draw" if winner_id is None else "win"
        with self.transaction():
            self._execute(
                "UPDATE games SET end_time = ?, total_moves = ?, winner_id = ?, result = ?, "
                "status = 'finished', move_sequence = ?, key_move_sequence = ? "
                "WHERE game_id = ?",
                (end_time, total_moves, winner_id, result, move_sequence, key_sequence, game_id),
            )

    def fetch_game(self, game_id):
        return self._fetch_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def fetch_games(self, game_type=None):
        if game_type is None:
            return self._fetch_all("SELECT * FROM games ORDER BY game_id")
        return self._fetch_all(
            "SELECT * FROM games WHERE game_type = ? ORDER BY game_id", (game_type,)
        )

    def fetch_unfinished_games(self):
        return self._fetch_all(
            "SELECT * FROM games WHERE status = 'in_progress' ORDER BY game_id"
        )

    def delete_game(self, game_id):
        with self.transaction():
            self._execute("DELETE FROM battle_moves WHERE game_id = ?", (game_id,))
            self._execute("DELETE FROM operation_logs WHERE game_id = ?", (game_id,))
            self._execute("DELETE FROM games WHERE game_id = ?", (game_id,))

    # ----- moves ---------------------------------------------------------
    def add_moves(self, game_id, moves):
        """moves: iterable of (move_number, coordinate, timestamp)."""
        rows = [(game_id, number, coord, ts) for number, coord, ts in moves]
        if not rows:
            return
        with self.transaction():
            with self._lock:
                self._conn.executemany(
                    "INSERT OR REPLACE INTO battle_moves "
                    "(game_id, move_number, coordinate, timestamp) VALUES (?, ?, ?, ?)",
                    rows,
                )

    def delete_move(self, game_id, move_number):
        self._execute(
            "DELETE FROM battle_moves WHERE game_id = ? AND move_number = ?",
            (game_id, move_number),
        )

    def fetch_game_moves(self, game_id):
        """Return list of (move_number, coordinate) ordered by move number."""
        rows = self._fetch_all(
            "SELECT move_number, coordinate FROM battle_moves WHERE game_id = ? "
            "ORDER BY move_number",
            (game_id,),
        )
        return [(row["move_number"], row["coordinate"]) for row in rows]

    # ----- logs ----------------------------------------------------------
    def add_operation_log(self, game_id, operation_type, timestamp, details=""):
        self._execute(
            "INSERT INTO operation_logs (game_id, operation_type, timestamp, details) "
            "VALUES (?, ?, ?, ?)",
            (game_id, operation_type, timestamp, details),
        )

    def fetch_operation_logs(self, game_id):
        return self._fetch_all(
            "SELECT operation_type, timestamp, details FROM operation_logs "
            "WHERE game_id = ? ORDER BY log_id",
            (game_id,),
        )

    # ----- system state --------------------------------------------------
    def set_state(self, key, value):
        self._execute(
            "INSERT OR REPLACE INTO system_state (key, value) VALUES (?, ?)",
            (key, None if value is None else str(value)),
        )

    def get_state(self, key, default=None):
        row = self._fetch_one("SELECT value FROM system_state WHERE key = ?", (key,))
        if row is None or row["value"] is None:
            return default
        return row["value"]

    # ----- maintenance ---------------------------------------------------
    def clear_all_data(self):
        with self.transaction():
            for table in _ALL_TABLES:
                self._execute(f"DELETE FROM {table}")
