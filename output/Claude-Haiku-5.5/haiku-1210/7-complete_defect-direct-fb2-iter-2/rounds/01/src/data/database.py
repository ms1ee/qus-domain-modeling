"""SQLite data access layer for players, battles, logs and recovery caches."""

import os
import sqlite3
import time
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")

_SCHEMA = (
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
        result TEXT,
        end_reason TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS game_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        step INTEGER NOT NULL DEFAULT 0,
        operation TEXT NOT NULL,
        detail TEXT NOT NULL DEFAULT '',
        created_at INTEGER NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS game_cache (
        game_id INTEGER PRIMARY KEY,
        moves TEXT NOT NULL,
        updated_at INTEGER NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS system_state (
        key TEXT PRIMARY KEY,
        value TEXT
    )""",
)


class DatabaseManager:
    """Owns the SQLite connection and exposes typed operations."""

    def __init__(self, db_path=":memory:"):
        self.db_path = db_path
        if db_path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        with self.transaction() as cur:
            for statement in _SCHEMA:
                cur.execute(statement)

    # ----- connection / transactions -------------------------------------
    @contextmanager
    def transaction(self):
        cur = self.conn.cursor()
        try:
            yield cur
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise
        finally:
            cur.close()

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def query(self, sql, params=()):
        with self.transaction() as cur:
            cur.execute(sql, tuple(params))
            return cur.fetchall()

    def execute(self, sql, params=()):
        with self.transaction() as cur:
            cur.execute(sql, tuple(params))
            return cur.lastrowid

    # ----- players --------------------------------------------------------
    def add_player(self, name):
        try:
            return self.execute(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name, int(time.time())),
            )
        except sqlite3.IntegrityError:
            return None

    def get_player(self, player_id):
        rows = self.query("SELECT * FROM players WHERE player_id = ?", (player_id,))
        return dict(rows[0]) if rows else None

    def get_player_by_name(self, name):
        rows = self.query("SELECT * FROM players WHERE name = ?", (name,))
        return dict(rows[0]) if rows else None

    def list_players(self):
        return [dict(r) for r in self.query("SELECT * FROM players ORDER BY player_id")]

    def remove_player(self, player_id):
        with self.transaction() as cur:
            cur.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cur.rowcount > 0

    # ----- games ----------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        return self.execute(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, status) "
            "VALUES (?, ?, ?, ?, 'ongoing')",
            (game_type, player1_id, player2_id, int(start_time)),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence,
                    end_reason="completed"):
        if isinstance(move_sequence, (list, tuple)):
            move_sequence = " ".join(str(m) for m in move_sequence)
        result = "draw" if winner_id is None else "win"
        with self.transaction() as cur:
            cur.execute(
                "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
                "move_sequence = ?, status = 'finished', result = ?, end_reason = ? "
                "WHERE game_id = ?",
                (winner_id, int(end_time), int(total_moves), move_sequence,
                 result, end_reason, game_id),
            )
            cur.execute("DELETE FROM game_cache WHERE game_id = ?", (game_id,))

    def get_game(self, game_id):
        rows = self.query("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return dict(rows[0]) if rows else None

    _GAME_VIEW_SQL = (
        "SELECT g.*, p1.name AS player1_name, p2.name AS player2_name, "
        "w.name AS winner_name FROM games g "
        "LEFT JOIN players p1 ON g.player1_id = p1.player_id "
        "LEFT JOIN players p2 ON g.player2_id = p2.player_id "
        "LEFT JOIN players w ON g.winner_id = w.player_id "
    )

    def list_games(self):
        rows = self.query(self._GAME_VIEW_SQL + "ORDER BY g.game_id DESC")
        return [dict(r) for r in rows]

    def list_unfinished_games(self):
        rows = self.query(
            self._GAME_VIEW_SQL + "WHERE g.status = 'ongoing' ORDER BY g.game_id"
        )
        return [dict(r) for r in rows]

    # ----- logs -----------------------------------------------------------
    def log_operation(self, game_id, operation, detail="", step=0):
        self.execute(
            "INSERT INTO game_logs (game_id, step, operation, detail, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (game_id, int(step), operation, str(detail), int(time.time())),
        )

    def get_logs(self, game_id):
        rows = self.query(
            "SELECT * FROM game_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )
        return [dict(r) for r in rows]

    # ----- recovery cache -------------------------------------------------
    def save_cache(self, game_id, moves):
        with self.transaction() as cur:
            cur.execute(
                "INSERT OR REPLACE INTO game_cache (game_id, moves, updated_at) "
                "VALUES (?, ?, ?)",
                (game_id, " ".join(moves), int(time.time())),
            )

    def load_cache(self, game_id):
        rows = self.query("SELECT moves FROM game_cache WHERE game_id = ?", (game_id,))
        if not rows or not rows[0]["moves"]:
            return []
        return rows[0]["moves"].split(" ")

    def delete_cache(self, game_id):
        with self.transaction() as cur:
            cur.execute("DELETE FROM game_cache WHERE game_id = ?", (game_id,))

    # ----- system state ---------------------------------------------------
    def set_state(self, key, value):
        with self.transaction() as cur:
            cur.execute(
                "INSERT OR REPLACE INTO system_state (key, value) VALUES (?, ?)",
                (key, str(value)),
            )

    def get_state(self, key, default=None):
        rows = self.query("SELECT value FROM system_state WHERE key = ?", (key,))
        return rows[0]["value"] if rows else default

    # ----- maintenance ----------------------------------------------------
    def clear_all(self):
        with self.transaction() as cur:
            for table in ("game_logs", "game_cache", "games", "players", "system_state"):
                cur.execute(f"DELETE FROM {table}")
            cur.execute("DELETE FROM sqlite_sequence")
