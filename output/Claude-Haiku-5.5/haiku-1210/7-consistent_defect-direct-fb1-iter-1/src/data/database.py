"""SQLite persistence layer for players and battle records."""

import os
import sqlite3
import time
from contextlib import contextmanager

from utils.config import DEFAULT_DB_PATH

GAME_TYPES = ("gomoku", "xiangqi")
STATUS_ONGOING = "ongoing"
STATUS_FINISHED = "finished"

_SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS players (
        player_id  INTEGER PRIMARY KEY AUTOINCREMENT,
        name       TEXT NOT NULL UNIQUE,
        created_at INTEGER NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS games (
        game_id       INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type     TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
        player1_id    INTEGER NOT NULL,
        player2_id    INTEGER NOT NULL,
        start_time    INTEGER NOT NULL,
        end_time      INTEGER,
        total_moves   INTEGER NOT NULL DEFAULT 0,
        winner_id     INTEGER,
        move_sequence TEXT NOT NULL DEFAULT '',
        status        TEXT NOT NULL DEFAULT 'ongoing',
        created_at    INTEGER NOT NULL,
        updated_at    INTEGER NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
)


def serialize_moves(move_sequence):
    """Accept a list/tuple of move tokens or a string; return a space-separated string."""
    if move_sequence is None:
        return ""
    if isinstance(move_sequence, (list, tuple)):
        return " ".join(str(move) for move in move_sequence)
    return str(move_sequence)


class DatabaseManager:
    """Wraps a SQLite connection, creates tables automatically and manages transactions."""

    def __init__(self, db_path=None):
        self.db_path = db_path if db_path is not None else DEFAULT_DB_PATH
        if self.db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(self.db_path))
            os.makedirs(directory, exist_ok=True)
        # Autocommit mode: explicit transactions are controlled by self.transaction().
        self.conn = sqlite3.connect(self.db_path, isolation_level=None, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self):
        with self.transaction() as conn:
            for statement in _SCHEMA:
                conn.execute(statement)

    @contextmanager
    def transaction(self):
        """Begin a transaction; commit on success, roll back on any exception."""
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            yield self.conn
        except BaseException:
            self.conn.execute("ROLLBACK")
            raise
        else:
            self.conn.execute("COMMIT")

    def _query(self, sql, params=()):
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    # ----- players -----

    def create_player(self, name):
        """Insert a player. Returns the new player_id, or None if the name already exists."""
        try:
            with self.transaction() as conn:
                cursor = conn.execute(
                    "INSERT INTO players (name, created_at) VALUES (?, ?)",
                    (name, int(time.time())),
                )
                return cursor.lastrowid
        except sqlite3.IntegrityError:
            return None

    def list_players(self):
        return self._query("SELECT player_id, name, created_at FROM players ORDER BY player_id")

    def get_player(self, player_id):
        rows = self._query(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?", (player_id,)
        )
        return rows[0] if rows else None

    def delete_player(self, player_id):
        with self.transaction() as conn:
            cursor = conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cursor.rowcount > 0

    # ----- games -----

    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unknown game type: {game_type}")
        now = int(time.time())
        with self.transaction() as conn:
            cursor = conn.execute(
                """
                INSERT INTO games (game_type, player1_id, player2_id, start_time, total_moves,
                                   move_sequence, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, 0, '', ?, ?, ?)
                """,
                (game_type, player1_id, player2_id, int(start_time), STATUS_ONGOING, now, now),
            )
            return cursor.lastrowid

    def update_game_progress(self, game_id, total_moves, move_sequence):
        """Cache the in-progress move list (called every few moves and on exit)."""
        with self.transaction() as conn:
            conn.execute(
                "UPDATE games SET total_moves = ?, move_sequence = ?, updated_at = ? WHERE game_id = ?",
                (int(total_moves), serialize_moves(move_sequence), int(time.time()), game_id),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        with self.transaction() as conn:
            conn.execute(
                """
                UPDATE games
                   SET winner_id = ?, end_time = ?, total_moves = ?, move_sequence = ?,
                       status = ?, updated_at = ?
                 WHERE game_id = ?
                """,
                (
                    winner_id,
                    int(end_time),
                    int(total_moves),
                    serialize_moves(move_sequence),
                    STATUS_FINISHED,
                    int(time.time()),
                    game_id,
                ),
            )

    def get_game(self, game_id):
        rows = self._query("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def list_games(self, game_type=None, status=None):
        sql = "SELECT * FROM games WHERE 1=1"
        params = []
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        if status is not None:
            sql += " AND status = ?"
            params.append(status)
        sql += " ORDER BY game_id"
        return self._query(sql, params)

    def list_unfinished_games(self):
        return self.list_games(status=STATUS_ONGOING)

    def list_finished_games(self, game_type=None):
        return self.list_games(game_type=game_type, status=STATUS_FINISHED)

    def delete_all_data(self):
        """Remove every player and battle record."""
        with self.transaction() as conn:
            conn.execute("DELETE FROM games")
            conn.execute("DELETE FROM players")
            conn.execute("DELETE FROM sqlite_sequence")
