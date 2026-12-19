"""SQLite persistence for players, battle records and operation logs."""

import os
import sqlite3
import time

VALID_GAME_TYPES = ("gomoku", "xiangqi")

_SCHEMA = (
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
        updated_at REAL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        logged_at REAL NOT NULL,
        operation TEXT NOT NULL
    )
    """,
)


class DatabaseManager:
    """Thin transactional wrapper around a SQLite database."""

    def __init__(self, db_path=":memory:"):
        self.db_path = db_path
        if db_path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        with self._conn:  # one transaction for schema creation
            for statement in _SCHEMA:
                self._conn.execute(statement)

    def close(self):
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def _execute(self, sql, params=()):
        """Run a write statement inside a transaction (commit on success, rollback on error)."""
        with self._conn:
            return self._conn.execute(sql, params)

    def fetch_all(self, sql, params=()):
        return self._conn.execute(sql, params).fetchall()

    def fetch_one(self, sql, params=()):
        return self._conn.execute(sql, params).fetchone()

    # ------------------------------------------------------------ players
    def create_player(self, name):
        cursor = self._execute(
            "INSERT INTO players (name, created_at) VALUES (?, ?)", (name, time.time())
        )
        return cursor.lastrowid

    def get_player(self, player_id):
        row = self.fetch_one("SELECT * FROM players WHERE player_id = ?", (player_id,))
        return dict(row) if row else None

    def get_player_by_name(self, name):
        row = self.fetch_one("SELECT * FROM players WHERE name = ?", (name,))
        return dict(row) if row else None

    def list_players(self):
        return [dict(r) for r in self.fetch_all("SELECT * FROM players ORDER BY player_id")]

    def delete_player(self, player_id):
        cursor = self._execute("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cursor.rowcount > 0

    # ------------------------------------------------------------ games
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in VALID_GAME_TYPES:
            raise ValueError(f"unknown game type: {game_type}")
        cursor = self._execute(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, total_moves, "
            "move_sequence, status, result, updated_at) VALUES (?, ?, ?, ?, 0, '', 'ongoing', '', ?)",
            (game_type, player1_id, player2_id, start_time, time.time()),
        )
        return cursor.lastrowid

    def save_progress(self, game_id, move_sequence, total_moves):
        self._execute(
            "UPDATE games SET move_sequence = ?, total_moves = ?, updated_at = ? "
            "WHERE game_id = ? AND status = 'ongoing'",
            (move_sequence, total_moves, time.time(), game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        result = "win" if winner_id is not None else "draw"
        self._execute(
            "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, move_sequence = ?, "
            "status = 'finished', result = ?, updated_at = ? WHERE game_id = ?",
            (winner_id, end_time, total_moves, move_sequence, result, time.time(), game_id),
        )

    def get_game(self, game_id):
        row = self.fetch_one("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return dict(row) if row else None

    def list_games(self, status=None):
        if status is None:
            rows = self.fetch_all("SELECT * FROM games ORDER BY game_id")
        else:
            rows = self.fetch_all(
                "SELECT * FROM games WHERE status = ? ORDER BY game_id", (status,)
            )
        return [dict(r) for r in rows]

    def list_unfinished_games(self):
        return self.list_games(status="ongoing")

    # ------------------------------------------------------------ logs
    def log_operation(self, game_id, operation):
        self._execute(
            "INSERT INTO operation_logs (game_id, logged_at, operation) VALUES (?, ?, ?)",
            (game_id, time.time(), operation),
        )

    def get_operations(self, game_id):
        return [
            dict(r)
            for r in self.fetch_all(
                "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
            )
        ]

    # ------------------------------------------------------------ maintenance
    def clear_all(self):
        with self._conn:
            self._conn.execute("DELETE FROM operation_logs")
            self._conn.execute("DELETE FROM games")
            self._conn.execute("DELETE FROM players")
