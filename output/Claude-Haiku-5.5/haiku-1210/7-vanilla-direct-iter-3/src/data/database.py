"""SQLite persistence layer for players, battle records and operation logs."""

import sqlite3
import threading
import time
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")
STATUS_ONGOING = "ongoing"
STATUS_FINISHED = "finished"

SCHEMA = """
CREATE TABLE IF NOT EXISTS players (
    player_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS games (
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
    last_saved_at INTEGER,
    created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS operation_logs (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id INTEGER NOT NULL,
    created_at INTEGER NOT NULL,
    content TEXT NOT NULL
);
"""

GAME_SELECT = """
SELECT g.*, p1.name AS player1_name, p2.name AS player2_name, pw.name AS winner_name
FROM games g
LEFT JOIN players p1 ON p1.player_id = g.player1_id
LEFT JOIN players p2 ON p2.player_id = g.player2_id
LEFT JOIN players pw ON pw.player_id = g.winner_id
"""


class DatabaseManager:
    """Thread-safe wrapper around a SQLite connection with transaction support."""

    def __init__(self, db_path):
        self.db_path = db_path
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.executescript(SCHEMA)
            self._conn.commit()

    def close(self):
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None

    @contextmanager
    def transaction(self):
        with self._lock:
            try:
                yield self._conn
                self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise

    def fetch_all(self, sql, params=()):
        with self._lock:
            return self._conn.execute(sql, tuple(params)).fetchall()

    def fetch_one(self, sql, params=()):
        with self._lock:
            return self._conn.execute(sql, tuple(params)).fetchone()

    def _insert(self, sql, params):
        with self.transaction() as conn:
            cursor = conn.execute(sql, tuple(params))
            return cursor.lastrowid

    def _write(self, sql, params):
        with self.transaction() as conn:
            cursor = conn.execute(sql, tuple(params))
            return cursor.rowcount

    # ---------------- players ----------------
    def add_player(self, name, created_at):
        try:
            return self._insert(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name, created_at),
            )
        except sqlite3.IntegrityError:
            return None

    def count_players(self):
        row = self.fetch_one("SELECT COUNT(*) AS n FROM players")
        return row["n"]

    def list_players(self):
        return self.fetch_all(
            "SELECT player_id, name, created_at FROM players ORDER BY player_id"
        )

    def get_player(self, player_id):
        return self.fetch_one(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (player_id,),
        )

    def delete_player(self, player_id):
        return self._write("DELETE FROM players WHERE player_id = ?", (player_id,)) > 0

    # ---------------- games ----------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unknown game type: {game_type}")
        now = int(time.time())
        return self._insert(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, "
            "total_moves, move_sequence, status, last_saved_at, created_at) "
            "VALUES (?, ?, ?, ?, 0, '', ?, ?, ?)",
            (game_type, player1_id, player2_id, int(start_time), STATUS_ONGOING, now, now),
        )

    def update_game_progress(self, game_id, total_moves, move_sequence):
        self._write(
            "UPDATE games SET total_moves = ?, move_sequence = ?, last_saved_at = ? "
            "WHERE game_id = ? AND status = ?",
            (total_moves, move_sequence, int(time.time()), game_id, STATUS_ONGOING),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        self._write(
            "UPDATE games SET status = ?, winner_id = ?, end_time = ?, total_moves = ?, "
            "move_sequence = ?, last_saved_at = ? WHERE game_id = ?",
            (
                STATUS_FINISHED,
                winner_id,
                int(end_time),
                total_moves,
                move_sequence,
                int(time.time()),
                game_id,
            ),
        )

    def get_game(self, game_id):
        return self.fetch_one(GAME_SELECT + " WHERE g.game_id = ?", (game_id,))

    def get_unfinished_games(self):
        return self.fetch_all(
            GAME_SELECT + " WHERE g.status = ? ORDER BY g.start_time ASC, g.game_id ASC",
            (STATUS_ONGOING,),
        )

    def get_all_games(self):
        return self.fetch_all(GAME_SELECT + " ORDER BY g.game_id ASC")

    def add_operation_log(self, game_id, content):
        self._insert(
            "INSERT INTO operation_logs (game_id, created_at, content) VALUES (?, ?, ?)",
            (game_id, int(time.time()), content),
        )

    def get_operation_logs(self, game_id):
        return self.fetch_all(
            "SELECT created_at, content FROM operation_logs WHERE game_id = ? ORDER BY log_id",
            (game_id,),
        )

    def clear_all_data(self):
        with self.transaction() as conn:
            conn.execute("DELETE FROM operation_logs")
            conn.execute("DELETE FROM games")
            conn.execute("DELETE FROM players")
            conn.execute("DELETE FROM sqlite_sequence")
