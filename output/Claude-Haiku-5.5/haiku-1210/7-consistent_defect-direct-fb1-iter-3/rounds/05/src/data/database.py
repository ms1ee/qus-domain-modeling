"""SQLite persistence layer for player profiles and battle records."""

import os
import sqlite3
import threading
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")

SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS players (
        player_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        created_at REAL NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS games (
        game_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL,
        player1_id INTEGER NOT NULL,
        player2_id INTEGER NOT NULL,
        start_time REAL NOT NULL,
        end_time REAL,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id INTEGER,
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'ongoing',
        result TEXT NOT NULL DEFAULT '',
        last_cache_time REAL
    )""",
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
    "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
)


class DatabaseManager:
    """Owns the SQLite connection, creates tables and wraps transactions."""

    def __init__(self, db_path=":memory:"):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    @contextmanager
    def transaction(self):
        """Yield a cursor inside a transaction; commit on success, roll back on error."""
        with self._lock:
            if self._conn is None:
                raise RuntimeError("Database connection is closed")
            cursor = self._conn.cursor()
            try:
                yield cursor
                self._conn.commit()
            except BaseException:
                self._conn.rollback()
                raise
            finally:
                cursor.close()

    def _init_schema(self):
        with self.transaction() as cursor:
            for statement in SCHEMA_STATEMENTS:
                cursor.execute(statement)

    def close(self):
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None

    def _fetch_all(self, sql, params=()):
        with self.transaction() as cursor:
            cursor.execute(sql, params)
            return [dict(row) for row in cursor.fetchall()]

    def _fetch_one(self, sql, params=()):
        rows = self._fetch_all(sql, params)
        return rows[0] if rows else None

    # ----- battle records -------------------------------------------------

    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Insert a new ongoing battle and return its game_id."""
        if game_type not in GAME_TYPES:
            raise ValueError("unsupported game type: %r" % (game_type,))
        with self.transaction() as cursor:
            cursor.execute(
                "INSERT INTO games (game_type, player1_id, player2_id, start_time, "
                "total_moves, move_sequence, status, result, last_cache_time) "
                "VALUES (?, ?, ?, ?, 0, '', 'ongoing', '', ?)",
                (game_type, player1_id, player2_id, start_time, start_time),
            )
            return cursor.lastrowid

    def cache_moves(self, game_id, move_sequence, total_moves, cache_time=None):
        """Persist the in-progress move list (real-time battle log cache)."""
        with self.transaction() as cursor:
            cursor.execute(
                "UPDATE games SET move_sequence = ?, total_moves = ?, last_cache_time = ? "
                "WHERE game_id = ? AND status = 'ongoing'",
                (move_sequence, total_moves, cache_time, game_id),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence, result="win"):
        """Mark a battle as finished with its outcome."""
        with self.transaction() as cursor:
            cursor.execute(
                "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
                "move_sequence = ?, status = 'finished', result = ? WHERE game_id = ?",
                (winner_id, end_time, total_moves, move_sequence, result, game_id),
            )

    def _filter_games(self, game_type=None, status=None, since=None):
        clauses = []
        params = []
        if game_type:
            clauses.append("game_type = ?")
            params.append(game_type)
        if status:
            clauses.append("status = ?")
            params.append(status)
        if since is not None:
            clauses.append("start_time >= ?")
            params.append(since)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        return self._fetch_all(
            "SELECT * FROM games%s ORDER BY game_id" % where, tuple(params)
        )

    def get_game(self, game_id):
        return self._fetch_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def get_unfinished_games(self):
        return list(reversed(self._filter_games(status="ongoing")))

    def list_games(self, game_type=None):
        return self._filter_games(game_type=game_type)

    def list_finished_games(self, game_type=None):
        return self._filter_games(game_type=game_type, status="finished")

    def list_games_since(self, since, game_type=None):
        return self._filter_games(game_type=game_type, since=since)

    # ----- players --------------------------------------------------------

    def insert_player(self, name, created_at):
        with self.transaction() as cursor:
            cursor.execute(
                "INSERT INTO players (name, created_at) VALUES (?, ?)", (name, created_at)
            )
            return cursor.lastrowid

    def list_players(self):
        return self._fetch_all("SELECT * FROM players ORDER BY player_id")

    def get_player(self, player_id):
        return self._fetch_one("SELECT * FROM players WHERE player_id = ?", (player_id,))

    def count_players(self):
        row = self._fetch_one("SELECT COUNT(*) AS cnt FROM players")
        return int(row["cnt"]) if row else 0

    def oldest_player_id(self):
        row = self._fetch_one(
            "SELECT player_id FROM players ORDER BY created_at, player_id LIMIT 1"
        )
        return row["player_id"] if row else None

    def delete_player(self, player_id):
        with self.transaction() as cursor:
            cursor.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cursor.rowcount > 0

    def clear_all_data(self):
        """Delete every battle and player record."""
        with self.transaction() as cursor:
            cursor.execute("DELETE FROM games")
            cursor.execute("DELETE FROM players")
            cursor.execute(
                "DELETE FROM sqlite_sequence WHERE name IN ('games', 'players')"
            )
