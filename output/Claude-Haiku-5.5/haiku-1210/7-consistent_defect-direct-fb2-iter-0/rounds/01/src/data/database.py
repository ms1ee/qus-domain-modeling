"""SQLite data access layer for players, battle records and the move cache."""

import os
import sqlite3
import threading
import time
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")
STATUS_UNFINISHED = "unfinished"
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
    status TEXT NOT NULL DEFAULT 'unfinished',
    result_reason TEXT NOT NULL DEFAULT '',
    created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS move_cache (
    game_id INTEGER NOT NULL,
    move_index INTEGER NOT NULL,
    move_text TEXT NOT NULL,
    PRIMARY KEY (game_id, move_index)
);
"""


class DatabaseManager:
    """Owns the SQLite connection, creates tables and manages transactions."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.executescript(SCHEMA)
            self._conn.commit()

    @contextmanager
    def transaction(self):
        """Run a block inside a transaction: commit on success, rollback on error."""
        with self._lock:
            try:
                yield self._conn
                self._conn.commit()
            except BaseException:
                self._conn.rollback()
                raise

    def _query(self, sql, params=()):
        with self._lock:
            cursor = self._conn.execute(sql, params)
            return [dict(row) for row in cursor.fetchall()]

    def _query_one(self, sql, params=()):
        rows = self._query(sql, params)
        return rows[0] if rows else None

    def close(self):
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None

    # ----- players -----
    def insert_player(self, name, created_at=None):
        """Insert a player. Returns the new player_id, or None if the name already exists."""
        created_at = int(created_at if created_at is not None else time.time())
        try:
            with self.transaction() as conn:
                cursor = conn.execute(
                    "INSERT INTO players (name, created_at) VALUES (?, ?)",
                    (name, created_at),
                )
                return cursor.lastrowid
        except sqlite3.IntegrityError:
            return None

    def delete_player(self, player_id):
        with self.transaction() as conn:
            cursor = conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cursor.rowcount > 0

    def get_player(self, player_id):
        return self._query_one("SELECT * FROM players WHERE player_id = ?", (player_id,))

    def list_players(self):
        return self._query("SELECT * FROM players ORDER BY player_id")

    def count_players(self):
        return self._query_one("SELECT COUNT(*) AS n FROM players")["n"]

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Create an unfinished game record and return its game_id."""
        if game_type not in GAME_TYPES:
            raise ValueError(f"unknown game type: {game_type}")
        start = int(start_time)
        with self.transaction() as conn:
            cursor = conn.execute(
                "INSERT INTO games (game_type, player1_id, player2_id, start_time, "
                "status, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (game_type, player1_id, player2_id, start, STATUS_UNFINISHED,
                 int(time.time())),
            )
            return cursor.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence,
                    reason=""):
        """Mark a game finished and store its final result."""
        if isinstance(move_sequence, (list, tuple)):
            move_sequence = " ".join(move_sequence)
        with self.transaction() as conn:
            conn.execute(
                "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
                "move_sequence = ?, status = ?, result_reason = ? WHERE game_id = ?",
                (winner_id, int(end_time), int(total_moves), move_sequence,
                 STATUS_FINISHED, reason or "", game_id),
            )

    def get_game(self, game_id):
        return self._query_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def list_games(self, status=None, game_type=None):
        clauses, params = [], []
        if status:
            clauses.append("status = ?")
            params.append(status)
        if game_type:
            clauses.append("game_type = ?")
            params.append(game_type)
        sql = "SELECT * FROM games"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY game_id"
        return self._query(sql, tuple(params))

    # ----- move cache (real-time logging and recovery) -----
    def save_moves(self, game_id, start_index, moves):
        rows = [(game_id, start_index + i, text) for i, text in enumerate(moves)]
        with self.transaction() as conn:
            conn.executemany(
                "INSERT OR REPLACE INTO move_cache (game_id, move_index, move_text) "
                "VALUES (?, ?, ?)",
                rows,
            )

    def load_moves(self, game_id):
        rows = self._query(
            "SELECT move_text FROM move_cache WHERE game_id = ? ORDER BY move_index",
            (game_id,),
        )
        return [row["move_text"] for row in rows]

    def delete_move(self, game_id, move_index):
        with self.transaction() as conn:
            conn.execute(
                "DELETE FROM move_cache WHERE game_id = ? AND move_index = ?",
                (game_id, move_index),
            )

    def clear_move_cache(self, game_id):
        with self.transaction() as conn:
            conn.execute("DELETE FROM move_cache WHERE game_id = ?", (game_id,))

    # ----- maintenance -----
    def clear_all_data(self):
        """Remove every player, game and cached move."""
        with self.transaction() as conn:
            conn.execute("DELETE FROM move_cache")
            conn.execute("DELETE FROM games")
            conn.execute("DELETE FROM players")
            conn.execute("DELETE FROM sqlite_sequence")
