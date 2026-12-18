"""SQLite persistence layer: schema creation, transactions and CRUD helpers."""

import os
import sqlite3
import threading
import time
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")

SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS players (
        player_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        created_at REAL NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS games (
        game_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
        player1_id INTEGER NOT NULL,
        player2_id INTEGER NOT NULL,
        start_time REAL NOT NULL,
        end_time REAL,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id INTEGER,
        result TEXT NOT NULL DEFAULT 'ongoing',
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'ongoing',
        updated_at REAL NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
    "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
)

GAME_VIEW_SQL = """
SELECT g.*,
       COALESCE(p1.name, '已删除玩家') AS player1_name,
       COALESCE(p2.name, '已删除玩家') AS player2_name
FROM games g
LEFT JOIN players p1 ON p1.player_id = g.player1_id
LEFT JOIN players p2 ON p2.player_id = g.player2_id
"""


class DatabaseManager:
    """Owns the SQLite connection, creates tables and manages transactions."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            parent = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(parent, exist_ok=True)
        self._lock = threading.RLock()
        self._closed = False
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._create_tables()

    @contextmanager
    def transaction(self):
        """Run a block inside a transaction; commit on success, roll back on error."""
        with self._lock:
            try:
                yield self._conn
                self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise

    def _create_tables(self):
        with self.transaction() as conn:
            for stmt in SCHEMA_STATEMENTS:
                conn.execute(stmt)

    def close(self):
        with self._lock:
            if not self._closed:
                self._conn.close()
                self._closed = True

    def query(self, sql, params=()):
        with self._lock:
            cur = self._conn.execute(sql, tuple(params))
            return [dict(row) for row in cur.fetchall()]

    # ----- players -----
    def add_player(self, name):
        try:
            with self.transaction() as conn:
                cur = conn.execute(
                    "INSERT INTO players (name, created_at) VALUES (?, ?)",
                    (name, time.time()),
                )
                return cur.lastrowid
        except sqlite3.IntegrityError:
            return None

    def list_players(self):
        return self.query("SELECT player_id, name, created_at FROM players ORDER BY player_id")

    def get_player(self, player_id):
        rows = self.query(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (player_id,),
        )
        return rows[0] if rows else None

    def delete_player(self, player_id):
        with self.transaction() as conn:
            cur = conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cur.rowcount > 0

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        with self.transaction() as conn:
            cur = conn.execute(
                """INSERT INTO games (game_type, player1_id, player2_id, start_time,
                       total_moves, result, move_sequence, status, updated_at)
                   VALUES (?, ?, ?, ?, 0, 'ongoing', '', 'ongoing', ?)""",
                (game_type, player1_id, player2_id, start_time, time.time()),
            )
            return cur.lastrowid

    def update_game_progress(self, game_id, total_moves, move_sequence):
        with self.transaction() as conn:
            conn.execute(
                """UPDATE games SET total_moves = ?, move_sequence = ?, updated_at = ?
                   WHERE game_id = ? AND status = 'ongoing'""",
                (total_moves, move_sequence, time.time(), game_id),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        result = "draw" if winner_id is None else "win"
        with self.transaction() as conn:
            conn.execute(
                """UPDATE games SET status = 'finished', result = ?, winner_id = ?,
                       end_time = ?, total_moves = ?, move_sequence = ?, updated_at = ?
                   WHERE game_id = ?""",
                (result, winner_id, end_time, total_moves, move_sequence, time.time(), game_id),
            )

    def abandon_game(self, game_id):
        now = time.time()
        with self.transaction() as conn:
            conn.execute(
                """UPDATE games SET status = 'abandoned', end_time = ?, updated_at = ?
                   WHERE game_id = ? AND status = 'ongoing'""",
                (now, now, game_id),
            )

    def get_game(self, game_id):
        rows = self.query(GAME_VIEW_SQL + " WHERE g.game_id = ?", (game_id,))
        return rows[0] if rows else None

    def list_unfinished_games(self):
        return self.query(
            GAME_VIEW_SQL + " WHERE g.status = 'ongoing' ORDER BY g.start_time DESC"
        )

    def list_games(self):
        return self.query(GAME_VIEW_SQL + " ORDER BY g.start_time DESC, g.game_id DESC")

    def clear_all_data(self):
        with self.transaction() as conn:
            conn.execute("DELETE FROM games")
            conn.execute("DELETE FROM players")
