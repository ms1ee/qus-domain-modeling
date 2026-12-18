"""SQLite persistence layer: players, battle records and operation logs."""
import os
import sqlite3
import threading
import time
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")
MAX_PLAYERS = 20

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
        status TEXT NOT NULL DEFAULT 'unfinished',
        result_reason TEXT NOT NULL DEFAULT '',
        created_at INTEGER NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        step INTEGER NOT NULL,
        action TEXT NOT NULL,
        detail TEXT NOT NULL DEFAULT '',
        timestamp INTEGER NOT NULL
    )""",
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
    "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
)

_GAME_SELECT = """
    SELECT g.game_id, g.game_type, g.player1_id, g.player2_id, g.start_time,
           g.end_time, g.total_moves, g.winner_id, g.move_sequence, g.status,
           g.result_reason, g.created_at,
           p1.name AS player1_name, p2.name AS player2_name
    FROM games g
    LEFT JOIN players p1 ON p1.player_id = g.player1_id
    LEFT JOIN players p2 ON p2.player_id = g.player2_id
"""


class DatabaseManager:
    """Thin transactional wrapper around a SQLite connection."""

    def __init__(self, db_path=":memory:"):
        self.db_path = db_path
        if db_path != ":memory:":
            parent = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(parent, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self):
        with self.transaction() as conn:
            for stmt in _SCHEMA:
                conn.execute(stmt)

    @contextmanager
    def transaction(self):
        with self._lock:
            try:
                yield self._conn
                self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise

    def _query(self, sql, params=()):
        with self._lock:
            return [dict(row) for row in self._conn.execute(sql, params).fetchall()]

    def close(self):
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None

    # ------------------------------------------------------------ players
    def count_players(self):
        rows = self._query("SELECT COUNT(*) AS c FROM players")
        return rows[0]["c"] if rows else 0

    def create_player(self, name):
        with self.transaction() as conn:
            count = conn.execute("SELECT COUNT(*) FROM players").fetchone()[0]
            if count >= MAX_PLAYERS:
                return None
            try:
                cur = conn.execute(
                    "INSERT INTO players (name, created_at) VALUES (?, ?)",
                    (name, int(time.time())),
                )
            except sqlite3.IntegrityError:
                return None
            return cur.lastrowid

    def list_players(self):
        return self._query("SELECT player_id, name, created_at FROM players ORDER BY player_id")

    def get_player(self, player_id):
        rows = self._query(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?", (player_id,)
        )
        return rows[0] if rows else None

    def delete_player(self, player_id):
        with self.transaction() as conn:
            cur = conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cur.rowcount > 0

    def has_unfinished_games(self, player_id):
        rows = self._query(
            "SELECT COUNT(*) AS c FROM games WHERE status = 'unfinished' "
            "AND (player1_id = ? OR player2_id = ?)",
            (player_id, player_id),
        )
        return bool(rows and rows[0]["c"] > 0)

    # ------------------------------------------------------------ games
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"未知游戏类型: {game_type}")
        with self.transaction() as conn:
            cur = conn.execute(
                "INSERT INTO games (game_type, player1_id, player2_id, start_time, end_time, "
                "total_moves, winner_id, move_sequence, status, result_reason, created_at) "
                "VALUES (?, ?, ?, ?, NULL, 0, NULL, '', 'unfinished', '', ?)",
                (game_type, player1_id, player2_id, int(start_time), int(time.time())),
            )
            return cur.lastrowid

    def update_game_progress(self, game_id, total_moves, move_sequence):
        with self.transaction() as conn:
            conn.execute(
                "UPDATE games SET total_moves = ?, move_sequence = ? WHERE game_id = ?",
                (int(total_moves), move_sequence, game_id),
            )

    def add_operation_logs(self, game_id, entries):
        """entries: iterable of (step, action, detail, timestamp)."""
        rows = [(game_id, step, action, detail, ts) for step, action, detail, ts in entries]
        if not rows:
            return
        with self.transaction() as conn:
            conn.executemany(
                "INSERT INTO operation_logs (game_id, step, action, detail, timestamp) "
                "VALUES (?, ?, ?, ?, ?)",
                rows,
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence, result_reason=""):
        with self.transaction() as conn:
            conn.execute(
                "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
                "move_sequence = ?, status = 'finished', result_reason = ? WHERE game_id = ?",
                (winner_id, int(end_time), int(total_moves), move_sequence, result_reason, game_id),
            )

    def get_game(self, game_id):
        rows = self._query(_GAME_SELECT + " WHERE g.game_id = ?", (game_id,))
        return rows[0] if rows else None

    def get_all_games(self):
        return self._query(_GAME_SELECT + " ORDER BY g.start_time DESC, g.game_id DESC")

    def get_unfinished_games(self):
        return self._query(
            _GAME_SELECT + " WHERE g.status = 'unfinished' ORDER BY g.start_time, g.game_id"
        )

    def get_operation_logs(self, game_id):
        return self._query(
            "SELECT log_id, game_id, step, action, detail, timestamp FROM operation_logs "
            "WHERE game_id = ? ORDER BY log_id",
            (game_id,),
        )

    def clear_all_data(self):
        with self.transaction() as conn:
            conn.execute("DELETE FROM operation_logs")
            conn.execute("DELETE FROM games")
            conn.execute("DELETE FROM players")
