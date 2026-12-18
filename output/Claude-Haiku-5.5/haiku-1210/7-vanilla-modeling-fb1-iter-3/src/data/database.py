"""SQLite persistence layer for players, battles, moves and operation logs."""

import os
import sqlite3
import time
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")
GAME_STATUS_IN_PROGRESS = "in_progress"
GAME_STATUS_FINISHED = "finished"

SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS players (
        player_id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        created_at REAL NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS games (
        game_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL,
        player1_id TEXT NOT NULL,
        player2_id TEXT NOT NULL,
        start_time REAL NOT NULL,
        end_time REAL,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id TEXT,
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'in_progress'
    )""",
    """CREATE TABLE IF NOT EXISTS moves (
        game_id INTEGER NOT NULL,
        move_number INTEGER NOT NULL,
        notation TEXT NOT NULL,
        PRIMARY KEY (game_id, move_number)
    )""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER,
        operation TEXT NOT NULL,
        timestamp REAL NOT NULL,
        details TEXT
    )""",
    "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
)

GAME_SELECT = """
SELECT g.game_id, g.game_type, g.player1_id, g.player2_id, g.start_time, g.end_time,
       g.total_moves, g.winner_id, g.move_sequence, g.status,
       p1.name AS player1_name, p2.name AS player2_name, w.name AS winner_name
FROM games g
LEFT JOIN players p1 ON p1.player_id = g.player1_id
LEFT JOIN players p2 ON p2.player_id = g.player2_id
LEFT JOIN players w ON w.player_id = g.winner_id
"""


class DatabaseManager:
    """Owns the SQLite connection and exposes the persistence API."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            folder = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(folder, exist_ok=True)
        self.connection = sqlite3.connect(db_path, check_same_thread=False)
        self.connection.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        with self.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)

    @contextmanager
    def transaction(self):
        """Commit on success, roll back on any exception."""
        try:
            yield self.connection
        except BaseException:
            self.connection.rollback()
            raise
        else:
            self.connection.commit()

    def close(self):
        try:
            self.connection.close()
        except sqlite3.Error:
            pass

    # ------------------------------------------------------------------
    # Generic helpers
    # ------------------------------------------------------------------
    def query(self, sql, params=()):
        rows = self.connection.execute(sql, tuple(params)).fetchall()
        return [dict(row) for row in rows]

    def query_one(self, sql, params=()):
        rows = self.query(sql, params)
        return rows[0] if rows else None

    # ------------------------------------------------------------------
    # Players
    # ------------------------------------------------------------------
    def count_players(self):
        row = self.query_one("SELECT COUNT(*) AS n FROM players")
        return int(row["n"]) if row else 0

    def player_name_exists(self, name):
        row = self.query_one("SELECT 1 AS x FROM players WHERE name = ?", (name,))
        return row is not None

    def insert_player(self, player_id, name, created_at):
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
                (player_id, name, created_at),
            )

    def list_players(self):
        return self.query("SELECT * FROM players ORDER BY created_at, name")

    def get_player(self, player_id):
        return self.query_one("SELECT * FROM players WHERE player_id = ?", (player_id,))

    def delete_player(self, player_id):
        with self.transaction() as conn:
            cursor = conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cursor.rowcount > 0

    def has_unfinished_games_for(self, player_id):
        row = self.query_one(
            "SELECT 1 AS x FROM games WHERE status = ? AND (player1_id = ? OR player2_id = ?) LIMIT 1",
            (GAME_STATUS_IN_PROGRESS, player_id, player_id),
        )
        return row is not None

    # ------------------------------------------------------------------
    # Battles
    # ------------------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        with self.transaction() as conn:
            cursor = conn.execute(
                """INSERT INTO games (game_type, player1_id, player2_id, start_time,
                       total_moves, move_sequence, status)
                   VALUES (?, ?, ?, ?, 0, '', ?)""",
                (game_type, player1_id, player2_id, start_time, GAME_STATUS_IN_PROGRESS),
            )
            return cursor.lastrowid

    def save_progress(self, game_id, moves):
        """Replace the stored move list of an unfinished game (cache flush)."""
        moves = list(moves)
        with self.transaction() as conn:
            conn.execute("DELETE FROM moves WHERE game_id = ?", (game_id,))
            conn.executemany(
                "INSERT INTO moves (game_id, move_number, notation) VALUES (?, ?, ?)",
                [(game_id, index, text) for index, text in enumerate(moves, start=1)],
            )
            conn.execute(
                "UPDATE games SET total_moves = ?, move_sequence = ? WHERE game_id = ?",
                (len(moves), ",".join(moves), game_id),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        if not isinstance(move_sequence, str):
            move_sequence = ",".join(move_sequence)
        with self.transaction() as conn:
            conn.execute(
                """UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?,
                       move_sequence = ?, status = ? WHERE game_id = ?""",
                (winner_id, end_time, total_moves, move_sequence,
                 GAME_STATUS_FINISHED, game_id),
            )

    def get_game(self, game_id):
        return self.query_one(GAME_SELECT + " WHERE g.game_id = ?", (game_id,))

    def get_unfinished_game(self):
        return self.query_one(
            GAME_SELECT + " WHERE g.status = ? ORDER BY g.game_id DESC LIMIT 1",
            (GAME_STATUS_IN_PROGRESS,),
        )

    def get_moves(self, game_id):
        rows = self.query(
            "SELECT notation FROM moves WHERE game_id = ? ORDER BY move_number",
            (game_id,),
        )
        return [row["notation"] for row in rows]

    def list_games(self):
        return self.query(GAME_SELECT + " ORDER BY g.game_id")

    def finished_games(self, game_type=None):
        sql = "SELECT * FROM games WHERE status = ?"
        params = [GAME_STATUS_FINISHED]
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        sql += " ORDER BY start_time"
        return self.query(sql, params)

    def add_operation_log(self, game_id, operation, details):
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO operation_logs (game_id, operation, timestamp, details) VALUES (?, ?, ?, ?)",
                (game_id, operation, time.time(), details),
            )

    def get_operation_logs(self, game_id):
        return self.query(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id",
            (game_id,),
        )

    def clear_all(self):
        with self.transaction() as conn:
            for table in ("moves", "operation_logs", "games", "players"):
                conn.execute(f"DELETE FROM {table}")
