"""SQLite persistence layer with transaction management and move caching."""

import os
import sqlite3
import time
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")
CACHE_INTERVAL = 5

SCHEMA = [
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
        duration INTEGER,
        updated_time INTEGER
    )""",
    """CREATE TABLE IF NOT EXISTS game_moves (
        game_id INTEGER NOT NULL,
        move_index INTEGER NOT NULL,
        move_text TEXT NOT NULL,
        PRIMARY KEY (game_id, move_index)
    )""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        created_at INTEGER NOT NULL,
        message TEXT NOT NULL
    )""",
]


class DatabaseManager:
    """Owns the SQLite connection, schema creation and move caching."""

    def __init__(self, db_path, cache_interval=CACHE_INTERVAL):
        self.db_path = db_path
        self.cache_interval = max(1, int(cache_interval))
        if db_path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self._conn = sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row
        self._pending = {}
        self._closed = False
        self._init_schema()

    def _init_schema(self):
        with self.transaction() as cursor:
            for statement in SCHEMA:
                cursor.execute(statement)

    @contextmanager
    def transaction(self):
        """Run a block inside a transaction; commit on success, roll back on error."""
        cursor = self._conn.cursor()
        try:
            yield cursor
            self._conn.commit()
        except BaseException:
            self._conn.rollback()
            raise
        finally:
            cursor.close()

    def _query(self, sql, params=()):
        with self.transaction() as cursor:
            cursor.execute(sql, params)
            return [dict(row) for row in cursor.fetchall()]

    def _execute(self, sql, params=()):
        with self.transaction() as cursor:
            cursor.execute(sql, params)
            return cursor.lastrowid

    def close(self):
        if self._closed:
            return
        self.flush_all()
        self._conn.close()
        self._closed = True

    # ----- game records -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unknown game type: {game_type}")
        start = int(start_time)
        return self._execute(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, status, updated_time) "
            "VALUES (?, ?, ?, ?, 'ongoing', ?)",
            (game_type, player1_id, player2_id, start, start),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        self.flush_moves(game_id)
        rows = self._query("SELECT start_time FROM games WHERE game_id = ?", (game_id,))
        if not rows:
            raise ValueError(f"game {game_id} does not exist")
        end = int(end_time)
        status = "finished" if winner_id is not None else "draw"
        self._execute(
            "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, move_sequence = ?, "
            "status = ?, duration = ?, updated_time = ? WHERE game_id = ?",
            (winner_id, end, int(total_moves), move_sequence, status,
             end - rows[0]["start_time"], end, game_id),
        )

    def save_progress(self, game_id, total_moves):
        self.flush_moves(game_id)
        self._execute(
            "UPDATE games SET total_moves = ?, updated_time = ? WHERE game_id = ?",
            (int(total_moves), int(time.time()), game_id),
        )

    def get_game(self, game_id):
        rows = self._query("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def get_unfinished_games(self):
        return self._query(
            "SELECT * FROM games WHERE status = 'ongoing' ORDER BY updated_time DESC, game_id DESC"
        )

    def list_games(self):
        return self._query(
            """SELECT g.game_id, g.game_type, g.player1_id, g.player2_id, g.start_time, g.end_time,
                      g.total_moves, g.winner_id, g.move_sequence, g.status,
                      p1.name AS player1_name, p2.name AS player2_name, w.name AS winner_name
               FROM games g
               LEFT JOIN players p1 ON p1.player_id = g.player1_id
               LEFT JOIN players p2 ON p2.player_id = g.player2_id
               LEFT JOIN players w ON w.player_id = g.winner_id
               ORDER BY g.game_id DESC"""
        )

    def fetch_games(self, finished_only=False, game_type=None):
        sql = "SELECT * FROM games WHERE 1=1"
        params = []
        if finished_only:
            sql += " AND status IN ('finished', 'draw')"
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        sql += " ORDER BY start_time, game_id"
        return self._query(sql, params)

    # ----- move cache -----
    def record_move(self, game_id, move_index, move_text):
        """Cache a move; the cache is flushed to disk every `cache_interval` moves."""
        pending = self._pending.setdefault(game_id, {})
        pending[move_index] = move_text
        if len(pending) >= self.cache_interval:
            self.flush_moves(game_id)

    def flush_moves(self, game_id):
        pending = self._pending.pop(game_id, None)
        if not pending:
            return
        rows = [(game_id, index, text) for index, text in sorted(pending.items())]
        with self.transaction() as cursor:
            cursor.executemany(
                "INSERT OR REPLACE INTO game_moves (game_id, move_index, move_text) VALUES (?, ?, ?)",
                rows,
            )

    def flush_all(self):
        for game_id in list(self._pending.keys()):
            self.flush_moves(game_id)

    def delete_move(self, game_id, move_index):
        pending = self._pending.get(game_id)
        if pending is not None:
            pending.pop(move_index, None)
        self._execute(
            "DELETE FROM game_moves WHERE game_id = ? AND move_index = ?",
            (game_id, move_index),
        )

    def get_game_moves(self, game_id):
        self.flush_moves(game_id)
        rows = self._query(
            "SELECT move_text FROM game_moves WHERE game_id = ? ORDER BY move_index",
            (game_id,),
        )
        return [row["move_text"] for row in rows]

    def append_log(self, game_id, message):
        self._execute(
            "INSERT INTO operation_logs (game_id, created_at, message) VALUES (?, ?, ?)",
            (game_id, int(time.time()), message),
        )

    # ----- players -----
    def insert_player(self, name, created_at):
        try:
            return self._execute(
                "INSERT INTO players (name, created_at) VALUES (?, ?)", (name, int(created_at))
            )
        except sqlite3.IntegrityError:
            return None

    def delete_player(self, player_id):
        active = self._query(
            "SELECT COUNT(*) AS n FROM games WHERE status = 'ongoing' AND (player1_id = ? OR player2_id = ?)",
            (player_id, player_id),
        )
        if active[0]["n"] > 0:
            return False
        with self.transaction() as cursor:
            cursor.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cursor.rowcount > 0

    def get_players(self):
        return self._query("SELECT player_id, name, created_at FROM players ORDER BY player_id")

    def get_player(self, player_id):
        rows = self._query(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?", (player_id,)
        )
        return rows[0] if rows else None

    def count_players(self):
        return self._query("SELECT COUNT(*) AS n FROM players")[0]["n"]

    # ----- maintenance -----
    def clear_all_data(self):
        self._pending.clear()
        with self.transaction() as cursor:
            for table in ("game_moves", "operation_logs", "games", "players"):
                cursor.execute(f"DELETE FROM {table}")
            cursor.execute("DELETE FROM sqlite_sequence")
