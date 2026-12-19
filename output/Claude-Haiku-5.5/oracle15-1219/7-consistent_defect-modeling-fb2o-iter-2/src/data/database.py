"""SQLite persistence layer for players, battles, moves and operation logs."""

import os
import sqlite3
from contextlib import contextmanager

VALID_GAME_TYPES = ("gomoku", "xiangqi")

SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS players (
        player_id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        level INTEGER NOT NULL DEFAULT 1,
        created_at REAL NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS games (
        game_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL,
        status TEXT NOT NULL,
        player1_id TEXT NOT NULL,
        player2_id TEXT NOT NULL,
        start_time REAL NOT NULL,
        end_time REAL,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id TEXT,
        move_sequence TEXT NOT NULL DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS game_moves (
        game_id INTEGER NOT NULL,
        move_number INTEGER NOT NULL,
        player_id TEXT NOT NULL,
        color TEXT NOT NULL,
        coordinate TEXT NOT NULL,
        timestamp REAL NOT NULL,
        PRIMARY KEY (game_id, move_number)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER,
        operation_type TEXT NOT NULL,
        description TEXT NOT NULL,
        timestamp REAL NOT NULL
    )
    """,
)


class DatabaseManager:
    """Wraps a SQLite connection with automatic schema creation and transactions."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        with self.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)

    @contextmanager
    def transaction(self):
        """Commit on success, roll back on any exception."""
        try:
            yield self.conn
        except Exception:
            self.conn.rollback()
            raise
        else:
            self.conn.commit()

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    # ------------------------------------------------------------------ #
    # Players
    # ------------------------------------------------------------------ #
    def create_player(self, player_id, name, level, created_at):
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO players (player_id, name, level, created_at) VALUES (?, ?, ?, ?)",
                (player_id, name, int(level), float(created_at)),
            )

    def get_players(self):
        rows = self.conn.execute(
            "SELECT * FROM players ORDER BY created_at, player_id"
        ).fetchall()
        return [dict(row) for row in rows]

    def get_player(self, player_id):
        row = self.conn.execute(
            "SELECT * FROM players WHERE player_id = ?", (player_id,)
        ).fetchone()
        return dict(row) if row else None

    def delete_player(self, player_id):
        with self.transaction() as conn:
            cursor = conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cursor.rowcount > 0

    def update_player_level(self, player_id, level):
        with self.transaction() as conn:
            conn.execute(
                "UPDATE players SET level = ? WHERE player_id = ?", (int(level), player_id)
            )

    # ------------------------------------------------------------------ #
    # Games
    # ------------------------------------------------------------------ #
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in VALID_GAME_TYPES:
            raise ValueError(f"Unknown game type: {game_type}")
        with self.transaction() as conn:
            cursor = conn.execute(
                "INSERT INTO games (game_type, status, player1_id, player2_id, start_time) "
                "VALUES (?, 'in_progress', ?, ?, ?)",
                (game_type, player1_id, player2_id, float(start_time)),
            )
            return cursor.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        with self.transaction() as conn:
            cursor = conn.execute(
                "UPDATE games SET status = 'finished', winner_id = ?, end_time = ?, "
                "total_moves = ?, move_sequence = ? WHERE game_id = ?",
                (winner_id, float(end_time), int(total_moves), move_sequence or "", game_id),
            )
            if cursor.rowcount == 0:
                raise ValueError(f"Game not found: {game_id}")

    def get_game(self, game_id):
        row = self.conn.execute("SELECT * FROM games WHERE game_id = ?", (game_id,)).fetchone()
        return dict(row) if row else None

    def get_all_games(self):
        rows = self.conn.execute("SELECT * FROM games ORDER BY game_id").fetchall()
        return [dict(row) for row in rows]

    def get_unfinished_games(self):
        rows = self.conn.execute(
            "SELECT * FROM games WHERE status = 'in_progress' ORDER BY start_time, game_id"
        ).fetchall()
        return [dict(row) for row in rows]

    def get_finished_games(self, game_type=None):
        sql = "SELECT * FROM games WHERE status = 'finished'"
        params = []
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        sql += " ORDER BY game_id"
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    def get_all_moves(self, game_type=None):
        """Return {game_id: [coordinate, ...]} for finished games in move order."""
        sql = (
            "SELECT m.game_id, m.coordinate FROM game_moves m "
            "JOIN games g ON g.game_id = m.game_id WHERE g.status = 'finished'"
        )
        params = []
        if game_type:
            sql += " AND g.game_type = ?"
            params.append(game_type)
        sql += " ORDER BY m.game_id, m.move_number"
        result = {}
        for row in self.conn.execute(sql, params).fetchall():
            result.setdefault(row["game_id"], []).append(row["coordinate"])
        return result

    # ------------------------------------------------------------------ #
    # Moves (real-time cache)
    # ------------------------------------------------------------------ #
    def save_moves(self, game_id, moves):
        """Replace the stored move list of a game atomically.

        moves: iterable of dicts with keys move_number, player_id, color,
        coordinate, timestamp.
        """
        with self.transaction() as conn:
            conn.execute("DELETE FROM game_moves WHERE game_id = ?", (game_id,))
            conn.executemany(
                "INSERT INTO game_moves (game_id, move_number, player_id, color, coordinate, timestamp) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                [
                    (
                        game_id,
                        int(m["move_number"]),
                        m["player_id"],
                        m["color"],
                        m["coordinate"],
                        float(m["timestamp"]),
                    )
                    for m in moves
                ],
            )

    def get_moves(self, game_id):
        rows = self.conn.execute(
            "SELECT * FROM game_moves WHERE game_id = ? ORDER BY move_number", (game_id,)
        ).fetchall()
        return [dict(row) for row in rows]

    # ------------------------------------------------------------------ #
    # Operation logs
    # ------------------------------------------------------------------ #
    def add_operation_log(self, game_id, operation_type, description, timestamp):
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO operation_logs (game_id, operation_type, description, timestamp) "
                "VALUES (?, ?, ?, ?)",
                (game_id, operation_type, description, float(timestamp)),
            )

    def get_operation_logs(self, game_id=None):
        if game_id is None:
            rows = self.conn.execute("SELECT * FROM operation_logs ORDER BY log_id").fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
            ).fetchall()
        return [dict(row) for row in rows]

    # ------------------------------------------------------------------ #
    # Maintenance
    # ------------------------------------------------------------------ #
    def clear_all(self):
        with self.transaction() as conn:
            for table in ("operation_logs", "game_moves", "games", "players"):
                conn.execute(f"DELETE FROM {table}")
