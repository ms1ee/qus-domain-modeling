"""SQLite data access layer for battle records and player profiles."""

import os
import sqlite3
import time
import uuid
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")


class DatabaseManager:
    """Owns the SQLite connection and exposes persistence operations."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.create_tables()

    @contextmanager
    def transaction(self):
        """Commit on success, roll back on any exception."""
        try:
            yield self.conn
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

    def create_tables(self):
        statements = [
            """CREATE TABLE IF NOT EXISTS players (
                player_id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                created_at REAL NOT NULL)""",
            """CREATE TABLE IF NOT EXISTS games (
                game_id INTEGER PRIMARY KEY AUTOINCREMENT,
                battle_id TEXT NOT NULL UNIQUE,
                game_type TEXT NOT NULL,
                player1_id INTEGER NOT NULL,
                player2_id INTEGER NOT NULL,
                start_time REAL NOT NULL,
                end_time REAL,
                total_moves INTEGER NOT NULL DEFAULT 0,
                winner_id INTEGER,
                result TEXT NOT NULL DEFAULT 'unfinished',
                move_sequence TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'ongoing',
                created_at REAL NOT NULL)""",
            """CREATE TABLE IF NOT EXISTS moves (
                game_id INTEGER NOT NULL,
                move_index INTEGER NOT NULL,
                notation TEXT NOT NULL,
                PRIMARY KEY (game_id, move_index))""",
            """CREATE TABLE IF NOT EXISTS operations (
                op_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_id INTEGER NOT NULL,
                timestamp REAL NOT NULL,
                operation TEXT NOT NULL)""",
        ]
        with self.transaction() as conn:
            for statement in statements:
                conn.execute(statement)

    # ------------------------------------------------------------------
    # Game records
    # ------------------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError("unknown game type: %s" % game_type)
        battle_id = uuid.uuid4().hex
        with self.transaction() as conn:
            cursor = conn.execute(
                "INSERT INTO games (battle_id, game_type, player1_id, player2_id, "
                "start_time, status, created_at) VALUES (?, ?, ?, ?, ?, 'ongoing', ?)",
                (battle_id, game_type, player1_id, player2_id, start_time, time.time()),
            )
            return cursor.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence, result=None):
        if isinstance(move_sequence, (list, tuple)):
            move_sequence = " ".join(str(item) for item in move_sequence)
        if result is None:
            result = "win" if winner_id is not None else "draw"
        with self.transaction() as conn:
            conn.execute(
                "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
                "move_sequence = ?, result = ?, status = 'finished' WHERE game_id = ?",
                (winner_id, end_time, total_moves, move_sequence, result, game_id),
            )

    def get_game(self, game_id):
        row = self.conn.execute("SELECT * FROM games WHERE game_id = ?", (game_id,)).fetchone()
        return dict(row) if row else None

    def list_games(self, game_type=None, status=None):
        query = "SELECT * FROM games WHERE 1=1"
        params = []
        if game_type is not None:
            query += " AND game_type = ?"
            params.append(game_type)
        if status is not None:
            query += " AND status = ?"
            params.append(status)
        query += " ORDER BY start_time ASC, game_id ASC"
        return [dict(row) for row in self.conn.execute(query, params).fetchall()]

    def get_unfinished_games(self):
        return self.list_games(status="ongoing")

    # ------------------------------------------------------------------
    # Move cache and operation log
    # ------------------------------------------------------------------
    def save_moves(self, game_id, notations):
        """Replace the stored move list of a game with the given notations."""
        with self.transaction() as conn:
            conn.execute("DELETE FROM moves WHERE game_id = ?", (game_id,))
            conn.executemany(
                "INSERT INTO moves (game_id, move_index, notation) VALUES (?, ?, ?)",
                [(game_id, index, notation) for index, notation in enumerate(notations)],
            )

    def get_moves(self, game_id):
        rows = self.conn.execute(
            "SELECT notation FROM moves WHERE game_id = ? ORDER BY move_index ASC",
            (game_id,),
        ).fetchall()
        return [row["notation"] for row in rows]

    def log_operation(self, game_id, operation, timestamp=None):
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO operations (game_id, timestamp, operation) VALUES (?, ?, ?)",
                (game_id, time.time() if timestamp is None else timestamp, operation),
            )

    def get_operations(self, game_id):
        rows = self.conn.execute(
            "SELECT timestamp, operation FROM operations WHERE game_id = ? ORDER BY op_id ASC",
            (game_id,),
        ).fetchall()
        return [(row["timestamp"], row["operation"]) for row in rows]

    # ------------------------------------------------------------------
    # Players
    # ------------------------------------------------------------------
    def add_player(self, name):
        with self.transaction() as conn:
            cursor = conn.execute(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name, time.time()),
            )
            return cursor.lastrowid

    def player_name_exists(self, name):
        row = self.conn.execute("SELECT 1 FROM players WHERE name = ?", (name,)).fetchone()
        return row is not None

    def count_players(self):
        return self.conn.execute("SELECT COUNT(*) AS n FROM players").fetchone()["n"]

    def list_players(self):
        """Return a list of (player_id, name) tuples ordered by player_id."""
        rows = self.conn.execute(
            "SELECT player_id, name FROM players ORDER BY player_id ASC"
        ).fetchall()
        return [(row["player_id"], row["name"]) for row in rows]

    def get_player(self, player_id):
        row = self.conn.execute(
            "SELECT player_id, name FROM players WHERE player_id = ?", (player_id,)
        ).fetchone()
        return (row["player_id"], row["name"]) if row else None

    def delete_player(self, player_id):
        with self.transaction() as conn:
            cursor = conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cursor.rowcount > 0

    # ------------------------------------------------------------------
    # Maintenance
    # ------------------------------------------------------------------
    def clear_all(self):
        """Delete every stored record and reset ID counters."""
        with self.transaction() as conn:
            for table in ("operations", "moves", "games", "players"):
                conn.execute("DELETE FROM %s" % table)
            conn.execute("DELETE FROM sqlite_sequence")

    def close(self):
        self.conn.close()
