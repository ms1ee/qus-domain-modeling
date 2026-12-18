"""SQLite data access layer for players, battle records, battle logs and operation logs."""

import os
import sqlite3
import time
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")

_SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS players (
        player_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        created_at INTEGER NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS games (
        game_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
        player1_id INTEGER NOT NULL,
        player2_id INTEGER NOT NULL,
        start_time INTEGER NOT NULL,
        end_time INTEGER,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id INTEGER,
        result TEXT NOT NULL DEFAULT 'ongoing',
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'ongoing',
        created_at INTEGER NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS battle_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        step INTEGER NOT NULL,
        player_id INTEGER NOT NULL,
        move_text TEXT NOT NULL,
        UNIQUE (game_id, step)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        timestamp INTEGER NOT NULL,
        action TEXT NOT NULL,
        detail TEXT NOT NULL DEFAULT ''
    )
    """,
)

_GAME_QUERY = (
    "SELECT g.*, COALESCE(p1.name, '未知玩家') AS player1_name, "
    "COALESCE(p2.name, '未知玩家') AS player2_name "
    "FROM games g "
    "LEFT JOIN players p1 ON p1.player_id = g.player1_id "
    "LEFT JOIN players p2 ON p2.player_id = g.player2_id"
)


class DatabaseManager:
    """Owns the SQLite connection, creates tables and manages transactions."""

    def __init__(self, db_path=":memory:"):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self._conn = sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self):
        with self.transaction() as conn:
            for statement in _SCHEMA_STATEMENTS:
                conn.execute(statement)

    def _require_conn(self):
        if self._conn is None:
            raise RuntimeError("database connection is closed")
        return self._conn

    @contextmanager
    def transaction(self):
        """Commit on success, roll back on any exception."""
        conn = self._require_conn()
        try:
            yield conn
        except BaseException:
            conn.rollback()
            raise
        else:
            conn.commit()

    def close(self):
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def query(self, sql, params=()):
        """Run a SELECT and return a list of tuples."""
        conn = self._require_conn()
        return [tuple(row) for row in conn.execute(sql, params).fetchall()]

    def _fetch_dicts(self, sql, params=()):
        conn = self._require_conn()
        return [dict(row) for row in conn.execute(sql, params).fetchall()]

    # ------------------------------------------------------------------ players
    def add_player(self, name):
        with self.transaction() as conn:
            cur = conn.execute(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name, int(time.time())),
            )
            return cur.lastrowid

    def get_player(self, player_id):
        rows = self._fetch_dicts(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (player_id,),
        )
        return rows[0] if rows else None

    def list_players(self):
        return self._fetch_dicts(
            "SELECT player_id, name, created_at FROM players ORDER BY player_id"
        )

    def delete_player(self, player_id):
        with self.transaction() as conn:
            cur = conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cur.rowcount > 0

    # ------------------------------------------------------------------ games
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        with self.transaction() as conn:
            cur = conn.execute(
                "INSERT INTO games (game_type, player1_id, player2_id, start_time, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (game_type, player1_id, player2_id, int(start_time), int(time.time())),
            )
            return cur.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence, result=None):
        if isinstance(move_sequence, (list, tuple)):
            move_sequence = " ".join(str(m) for m in move_sequence)
        if result is None:
            result = "draw" if winner_id is None else "win"
        with self.transaction() as conn:
            cur = conn.execute(
                "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
                "move_sequence = ?, result = ?, status = 'finished' WHERE game_id = ?",
                (winner_id, int(end_time), int(total_moves), move_sequence, result, game_id),
            )
            return cur.rowcount > 0

    def get_game(self, game_id):
        rows = self._fetch_dicts(_GAME_QUERY + " WHERE g.game_id = ?", (game_id,))
        return rows[0] if rows else None

    def list_games(self):
        return self._fetch_dicts(_GAME_QUERY + " ORDER BY g.game_id DESC")

    def list_unfinished_games(self):
        return self._fetch_dicts(_GAME_QUERY + " WHERE g.status = 'ongoing' ORDER BY g.game_id")

    # ------------------------------------------------------------------ logs
    def replace_battle_logs(self, game_id, entries):
        """Replace the cached move log of a game. entries: iterable of (player_id, move_text)."""
        with self.transaction() as conn:
            conn.execute("DELETE FROM battle_logs WHERE game_id = ?", (game_id,))
            conn.executemany(
                "INSERT INTO battle_logs (game_id, step, player_id, move_text) VALUES (?, ?, ?, ?)",
                [(game_id, step, pid, text) for step, (pid, text) in enumerate(entries, start=1)],
            )

    def get_battle_logs(self, game_id):
        """Return list of (step, player_id, move_text) ordered by step."""
        return self.query(
            "SELECT step, player_id, move_text FROM battle_logs WHERE game_id = ? ORDER BY step",
            (game_id,),
        )

    def add_operation_log(self, game_id, action, detail=""):
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO operation_logs (game_id, timestamp, action, detail) VALUES (?, ?, ?, ?)",
                (game_id, int(time.time()), action, detail),
            )

    def get_operation_logs(self, game_id):
        return self.query(
            "SELECT timestamp, action, detail FROM operation_logs WHERE game_id = ? ORDER BY log_id",
            (game_id,),
        )

    # ------------------------------------------------------------------ maintenance
    def clear_all(self):
        with self.transaction() as conn:
            for table in ("battle_logs", "operation_logs", "games", "players"):
                conn.execute(f"DELETE FROM {table}")
            conn.execute("DELETE FROM sqlite_sequence")
