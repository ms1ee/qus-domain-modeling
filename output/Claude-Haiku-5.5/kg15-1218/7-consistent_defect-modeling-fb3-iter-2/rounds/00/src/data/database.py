"""SQLite persistence layer with automatic schema creation and transactions."""
import os
import sqlite3
import threading
import time
from contextlib import contextmanager

SCHEMA = """
CREATE TABLE IF NOT EXISTS players (
    player_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    level INTEGER NOT NULL DEFAULT 1,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS games (
    game_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_type TEXT NOT NULL,
    player1_id TEXT NOT NULL,
    player2_id TEXT NOT NULL,
    start_time REAL NOT NULL,
    end_time REAL,
    total_moves INTEGER NOT NULL DEFAULT 0,
    winner_id TEXT,
    move_sequence TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'in_progress',
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS moves (
    game_id INTEGER NOT NULL,
    move_number INTEGER NOT NULL,
    coordinate TEXT NOT NULL,
    timestamp REAL NOT NULL,
    PRIMARY KEY (game_id, move_number)
);
CREATE TABLE IF NOT EXISTS operation_logs (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id INTEGER,
    operation_type TEXT NOT NULL,
    timestamp REAL NOT NULL,
    details TEXT NOT NULL DEFAULT ''
);
"""


class DatabaseManager:
    """Thin, thread-safe wrapper around a SQLite connection."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.executescript(SCHEMA)
            self._conn.commit()

    @contextmanager
    def _transaction(self):
        with self._lock:
            try:
                yield self._conn
                self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise

    def _fetch(self, sql, params=()):
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
            return [dict(row) for row in rows]

    def _fetch_one(self, sql, params=()):
        rows = self._fetch(sql, params)
        return rows[0] if rows else None

    def close(self):
        with self._lock:
            self._conn.close()

    # ---------------- players ----------------
    def insert_player(self, player_id, name, level, created_at):
        with self._transaction() as conn:
            conn.execute(
                "INSERT INTO players (player_id, name, level, created_at) VALUES (?, ?, ?, ?)",
                (player_id, name, level, created_at),
            )

    def get_players(self):
        return self._fetch("SELECT * FROM players ORDER BY created_at DESC, player_id")

    def get_player(self, player_id):
        return self._fetch_one("SELECT * FROM players WHERE player_id = ?", (player_id,))

    def delete_player(self, player_id):
        with self._transaction() as conn:
            cur = conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cur.rowcount > 0

    def update_player_level(self, player_id, level):
        with self._transaction() as conn:
            conn.execute("UPDATE players SET level = ? WHERE player_id = ?", (level, player_id))

    def count_wins(self, player_id):
        row = self._fetch_one(
            "SELECT COUNT(*) AS n FROM games WHERE winner_id = ? AND status = 'finished'",
            (player_id,),
        )
        return int(row["n"]) if row else 0

    # ---------------- games ----------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        with self._transaction() as conn:
            cur = conn.execute(
                "INSERT INTO games (game_type, player1_id, player2_id, start_time, status, created_at) "
                "VALUES (?, ?, ?, ?, 'in_progress', ?)",
                (game_type, player1_id, player2_id, start_time, time.time()),
            )
            return cur.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        with self._transaction() as conn:
            conn.execute(
                "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
                "move_sequence = ?, status = 'finished' WHERE game_id = ?",
                (winner_id, end_time, total_moves, move_sequence, game_id),
            )

    def get_game(self, game_id):
        return self._fetch_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def list_games(self):
        return self._fetch("SELECT * FROM games ORDER BY start_time DESC, game_id DESC")

    def get_unfinished_games(self):
        return self._fetch(
            "SELECT * FROM games WHERE status = 'in_progress' ORDER BY start_time DESC, game_id DESC"
        )

    def get_finished_games(self, game_type=None):
        if game_type:
            return self._fetch(
                "SELECT * FROM games WHERE status = 'finished' AND game_type = ? ORDER BY start_time",
                (game_type,),
            )
        return self._fetch("SELECT * FROM games WHERE status = 'finished' ORDER BY start_time")

    # ---------------- moves ----------------
    def append_moves(self, game_id, moves):
        """moves: iterable of (move_number, coordinate, timestamp)."""
        rows = [(game_id, n, coord, ts) for n, coord, ts in moves]
        if not rows:
            return
        with self._transaction() as conn:
            conn.executemany(
                "INSERT OR REPLACE INTO moves (game_id, move_number, coordinate, timestamp) "
                "VALUES (?, ?, ?, ?)",
                rows,
            )

    def get_moves(self, game_id):
        rows = self._fetch(
            "SELECT coordinate FROM moves WHERE game_id = ? ORDER BY move_number", (game_id,)
        )
        return [row["coordinate"] for row in rows]

    def delete_move(self, game_id, move_number):
        with self._transaction() as conn:
            cur = conn.execute(
                "DELETE FROM moves WHERE game_id = ? AND move_number = ?", (game_id, move_number)
            )
            return cur.rowcount > 0

    def get_move_sequences(self, game_type=None):
        """Return a list of move-coordinate lists, one per finished game."""
        sql = (
            "SELECT g.game_id, m.coordinate FROM games g "
            "JOIN moves m ON m.game_id = g.game_id WHERE g.status = 'finished'"
        )
        params = ()
        if game_type:
            sql += " AND g.game_type = ?"
            params = (game_type,)
        sql += " ORDER BY g.game_id, m.move_number"
        sequences = []
        current_id = None
        for row in self._fetch(sql, params):
            if row["game_id"] != current_id:
                sequences.append([])
                current_id = row["game_id"]
            sequences[-1].append(row["coordinate"])
        return sequences

    # ---------------- logs ----------------
    def log_operation(self, game_id, operation_type, timestamp, details):
        with self._transaction() as conn:
            conn.execute(
                "INSERT INTO operation_logs (game_id, operation_type, timestamp, details) "
                "VALUES (?, ?, ?, ?)",
                (game_id, operation_type, timestamp, details),
            )

    def get_operation_logs(self, game_id):
        return self._fetch(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    # ---------------- maintenance ----------------
    def clear_all_data(self):
        with self._transaction() as conn:
            for table in ("moves", "operation_logs", "games", "players"):
                conn.execute(f"DELETE FROM {table}")
