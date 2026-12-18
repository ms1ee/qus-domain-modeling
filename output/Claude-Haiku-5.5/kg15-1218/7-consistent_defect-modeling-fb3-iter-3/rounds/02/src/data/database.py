"""SQLite data access layer: players, battles, snapshots and operation logs."""
import sqlite3
import time

GAME_TYPES = ("gomoku", "xiangqi")
KEY_MOVE_COUNT = 6
MAX_PLAYER_PROFILES = 10

SCHEMA = """
CREATE TABLE IF NOT EXISTS players (
    player_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS games (
    game_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
    player1_id TEXT NOT NULL,
    player2_id TEXT NOT NULL,
    start_time REAL NOT NULL,
    end_time REAL,
    total_moves INTEGER NOT NULL DEFAULT 0,
    winner_id TEXT,
    result TEXT,
    key_move_sequence TEXT NOT NULL DEFAULT '',
    move_sequence TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'in_progress'
);
CREATE TABLE IF NOT EXISTS snapshots (
    snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id INTEGER NOT NULL REFERENCES games(game_id) ON DELETE CASCADE,
    move_count INTEGER NOT NULL,
    saved_at REAL NOT NULL,
    serialized_state TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS operation_logs (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id INTEGER REFERENCES games(game_id) ON DELETE CASCADE,
    operation_type TEXT NOT NULL,
    timestamp REAL NOT NULL,
    description TEXT NOT NULL DEFAULT ''
);
"""


class DatabaseManager:
    """Thin transactional wrapper around an SQLite connection."""

    def __init__(self, db_path=":memory:"):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.create_tables()

    def create_tables(self):
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def _write(self, sql, params=()):
        # The connection context manager commits on success and rolls back on error.
        with self.conn:
            cursor = self.conn.execute(sql, params)
        return cursor

    def _read(self, sql, params=()):
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    def close(self):
        self.conn.close()

    # ---------------- players ----------------
    def add_player(self, name):
        """Insert a player profile.

        Returns the new numeric id, or None when the name is a duplicate or the
        store already holds MAX_PLAYER_PROFILES profiles.
        """
        if len(self._read("SELECT player_id FROM players")) >= MAX_PLAYER_PROFILES:
            return None
        try:
            cursor = self._write(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name, time.time()),
            )
        except sqlite3.IntegrityError:
            return None
        return cursor.lastrowid

    def list_players(self):
        return self._read(
            "SELECT player_id, name, created_at FROM players ORDER BY player_id"
        )

    def get_player(self, player_id):
        try:
            pid = int(player_id)
        except (TypeError, ValueError):
            return None
        rows = self._read(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?", (pid,)
        )
        return rows[0] if rows else None

    def get_player_name(self, player_id):
        row = self.get_player(player_id)
        return row["name"] if row else None

    def delete_player(self, player_id):
        try:
            pid = int(player_id)
        except (TypeError, ValueError):
            return False
        cursor = self._write("DELETE FROM players WHERE player_id = ?", (pid,))
        return cursor.rowcount > 0

    # ---------------- games ----------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Create an in-progress battle record and return its game_id."""
        if game_type not in GAME_TYPES:
            raise ValueError(f"unknown game type: {game_type}")
        cursor = self._write(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, status) "
            "VALUES (?, ?, ?, ?, 'in_progress')",
            (game_type, str(player1_id), str(player2_id), float(start_time)),
        )
        return cursor.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        """Mark a battle finished with its result and move record."""
        if isinstance(move_sequence, (list, tuple)):
            move_sequence = " ".join(str(move) for move in move_sequence)
        move_sequence = move_sequence or ""
        key_moves = " ".join(move_sequence.split()[:KEY_MOVE_COUNT])
        winner = None if winner_id is None else str(winner_id)
        result = "draw" if winner is None else "win"
        self._write(
            "UPDATE games SET winner_id = ?, result = ?, end_time = ?, total_moves = ?, "
            "move_sequence = ?, key_move_sequence = ?, status = 'finished' "
            "WHERE game_id = ?",
            (winner, result, float(end_time), int(total_moves), move_sequence,
             key_moves, game_id),
        )

    def get_game(self, game_id):
        rows = self._read("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def get_all_games(self):
        return self._read("SELECT * FROM games ORDER BY start_time, game_id")

    def get_finished_games(self, game_type=None):
        if game_type is None:
            return self._read(
                "SELECT * FROM games WHERE status = 'finished' ORDER BY start_time, game_id"
            )
        return self._read(
            "SELECT * FROM games WHERE status = 'finished' AND game_type = ? "
            "ORDER BY start_time, game_id",
            (game_type,),
        )

    def get_unfinished_games(self):
        return self._read(
            "SELECT * FROM games WHERE status = 'in_progress' ORDER BY start_time, game_id"
        )

    # ---------------- snapshots and logs ----------------
    def save_snapshot(self, game_id, move_count, serialized_state, saved_at=None):
        saved_at = time.time() if saved_at is None else saved_at
        cursor = self._write(
            "INSERT INTO snapshots (game_id, move_count, saved_at, serialized_state) "
            "VALUES (?, ?, ?, ?)",
            (game_id, int(move_count), float(saved_at), serialized_state),
        )
        return cursor.lastrowid

    def get_latest_snapshot(self, game_id):
        rows = self._read(
            "SELECT * FROM snapshots WHERE game_id = ? ORDER BY snapshot_id DESC LIMIT 1",
            (game_id,),
        )
        return rows[0] if rows else None

    def add_operation_log(self, game_id, operation_type, description, timestamp=None):
        timestamp = time.time() if timestamp is None else timestamp
        cursor = self._write(
            "INSERT INTO operation_logs (game_id, operation_type, timestamp, description) "
            "VALUES (?, ?, ?, ?)",
            (game_id, operation_type, float(timestamp), description),
        )
        return cursor.lastrowid

    def get_operation_logs(self, game_id):
        return self._read(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    # ---------------- maintenance ----------------
    def clear_all_data(self):
        """Delete every record in every table (manual system reset)."""
        with self.conn:
            for table in ("operation_logs", "snapshots", "games", "players"):
                self.conn.execute(f"DELETE FROM {table}")
