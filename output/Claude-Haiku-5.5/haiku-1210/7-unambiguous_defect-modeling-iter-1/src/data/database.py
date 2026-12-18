"""SQLite persistence layer for players, battles, operation logs and settings."""
import os
import sqlite3
import time
from contextlib import contextmanager

VALID_GAME_TYPES = ("gomoku", "xiangqi")
KEY_MOVE_HEAD = 6
KEY_MOVE_TAIL = 4

SCHEMA = """
CREATE TABLE IF NOT EXISTS players (
    player_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS battles (
    battle_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_type TEXT NOT NULL,
    player1_id TEXT NOT NULL,
    player2_id TEXT NOT NULL,
    start_time REAL NOT NULL,
    end_time REAL,
    total_moves INTEGER NOT NULL DEFAULT 0,
    winner_id TEXT,
    victory_result TEXT,
    key_move_sequence TEXT NOT NULL DEFAULT '',
    move_sequence TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'in_progress'
);
CREATE INDEX IF NOT EXISTS idx_battles_status ON battles(status);
CREATE INDEX IF NOT EXISTS idx_battles_start ON battles(start_time);
CREATE TABLE IF NOT EXISTS operation_logs (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    battle_id INTEGER,
    operation_type TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    timestamp REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
);
"""


def extract_key_moves(move_sequence, head=KEY_MOVE_HEAD, tail=KEY_MOVE_TAIL):
    """Summarise a move sequence: opening moves, an ellipsis and closing moves."""
    tokens = move_sequence.split() if move_sequence else []
    if len(tokens) <= head + tail:
        return " ".join(tokens)
    return " ".join(tokens[:head] + ["..."] + tokens[-tail:])


class DatabaseManager:
    """Owns the SQLite connection and exposes persistence operations."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.is_initialized = False
        self.initialize()

    def initialize(self):
        """Create tables automatically if they do not exist."""
        self.conn.executescript(SCHEMA)
        self.conn.commit()
        self.is_initialized = True

    @contextmanager
    def transaction(self):
        """Commit on success, roll back on any exception."""
        try:
            yield self.conn
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None
            self.is_initialized = False

    def fetch_all(self, sql, params=()):
        cursor = self.conn.execute(sql, params)
        return [dict(row) for row in cursor.fetchall()]

    def fetch_one(self, sql, params=()):
        rows = self.fetch_all(sql, params)
        return rows[0] if rows else None

    # ----- players -------------------------------------------------------
    def insert_player(self, player_id, name, created_at):
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
                (player_id, name, created_at),
            )

    def get_player(self, player_id):
        return self.fetch_one(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (player_id,),
        )

    def list_players(self):
        return self.fetch_all(
            "SELECT player_id, name, created_at FROM players ORDER BY created_at, player_id"
        )

    def count_players(self):
        row = self.fetch_one("SELECT COUNT(*) AS n FROM players")
        return int(row["n"]) if row else 0

    def delete_player(self, player_id):
        with self.transaction() as conn:
            cursor = conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cursor.rowcount > 0

    # ----- battles -------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in VALID_GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        with self.transaction() as conn:
            cursor = conn.execute(
                "INSERT INTO battles (game_type, player1_id, player2_id, start_time, "
                "total_moves, move_sequence, key_move_sequence, status) "
                "VALUES (?, ?, ?, ?, 0, '', '', 'in_progress')",
                (game_type, player1_id, player2_id, start_time),
            )
            return cursor.lastrowid

    def update_game_progress(self, game_id, total_moves, move_sequence):
        """Persist buffered progress of an unfinished battle (recovery point)."""
        with self.transaction() as conn:
            conn.execute(
                "UPDATE battles SET total_moves = ?, move_sequence = ?, "
                "key_move_sequence = ? WHERE battle_id = ? AND status = 'in_progress'",
                (total_moves, move_sequence, extract_key_moves(move_sequence), game_id),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        with self.transaction() as conn:
            forfeited = conn.execute(
                "SELECT 1 FROM operation_logs WHERE battle_id = ? "
                "AND operation_type = 'forfeit' LIMIT 1",
                (game_id,),
            ).fetchone()
            if winner_id is None:
                victory = "draw"
            elif forfeited is not None:
                victory = "forfeit"
            else:
                victory = "win"
            conn.execute(
                "UPDATE battles SET end_time = ?, total_moves = ?, winner_id = ?, "
                "victory_result = ?, key_move_sequence = ?, move_sequence = ?, "
                "status = 'finished' WHERE battle_id = ?",
                (
                    end_time,
                    total_moves,
                    winner_id,
                    victory,
                    extract_key_moves(move_sequence),
                    move_sequence,
                    game_id,
                ),
            )

    def get_game(self, game_id):
        return self.fetch_one("SELECT * FROM battles WHERE battle_id = ?", (game_id,))

    def list_games(self, status=None):
        if status is None:
            return self.fetch_all("SELECT * FROM battles ORDER BY battle_id")
        return self.fetch_all(
            "SELECT * FROM battles WHERE status = ? ORDER BY start_time", (status,)
        )

    def get_unfinished_games(self):
        return self.list_games(status="in_progress")

    # ----- operation logs ------------------------------------------------
    def log_operation(self, battle_id, operation_type, description="", timestamp=None):
        when = timestamp if timestamp is not None else time.time()
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO operation_logs (battle_id, operation_type, description, timestamp) "
                "VALUES (?, ?, ?, ?)",
                (battle_id, operation_type, description or "", when),
            )

    def list_operation_logs(self, battle_id=None):
        if battle_id is None:
            return self.fetch_all("SELECT * FROM operation_logs ORDER BY log_id")
        return self.fetch_all(
            "SELECT * FROM operation_logs WHERE battle_id = ? ORDER BY log_id", (battle_id,)
        )

    # ----- settings ------------------------------------------------------
    def set_setting(self, key, value):
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, str(value)),
            )

    def get_setting(self, key, default=None):
        row = self.fetch_one("SELECT value FROM settings WHERE key = ?", (key,))
        return row["value"] if row else default

    # ----- maintenance ---------------------------------------------------
    def clear_all_data(self):
        with self.transaction() as conn:
            conn.execute("DELETE FROM operation_logs")
            conn.execute("DELETE FROM battles")
            conn.execute("DELETE FROM players")
            conn.execute("DELETE FROM settings")
