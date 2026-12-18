"""SQLite persistence layer for players, battles, operation logs and snapshots."""
import os
import sqlite3
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")
KEY_MOVE_HEAD = 5
KEY_MOVE_TAIL = 5
KEY_MOVE_FULL_LIMIT = 10


def build_key_sequence(tokens):
    """Summarise a move list: the full list when short, otherwise head and tail moves."""
    if len(tokens) <= KEY_MOVE_FULL_LIMIT:
        return " ".join(tokens)
    return " ".join(tokens[:KEY_MOVE_HEAD] + ["..."] + tokens[-KEY_MOVE_TAIL:])


class DatabaseManager:
    """Owns the SQLite connection and exposes the persistence operations used by the system."""

    SCHEMA = (
        """CREATE TABLE IF NOT EXISTS players (
            player_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            level INTEGER NOT NULL DEFAULT 1,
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
            result TEXT,
            move_sequence TEXT NOT NULL DEFAULT '',
            key_move_sequence TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'in_progress'
        )""",
        """CREATE TABLE IF NOT EXISTS battle_logs (
            log_id INTEGER PRIMARY KEY AUTOINCREMENT,
            game_id INTEGER NOT NULL,
            timestamp REAL NOT NULL,
            operation_type TEXT NOT NULL,
            content TEXT NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS battle_snapshots (
            snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
            game_id INTEGER NOT NULL,
            move_count INTEGER NOT NULL,
            move_sequence TEXT NOT NULL,
            saved_at REAL NOT NULL
        )""",
        "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
        "CREATE INDEX IF NOT EXISTS idx_logs_game ON battle_logs(game_id)",
    )

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self._create_tables()

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def _create_tables(self):
        with self._transaction() as conn:
            for statement in self.SCHEMA:
                conn.execute(statement)

    @contextmanager
    def _transaction(self):
        try:
            yield self.conn
        except BaseException:
            self.conn.rollback()
            raise
        else:
            self.conn.commit()

    def _query(self, sql, params=()):
        return self.conn.execute(sql, params).fetchall()

    # ----- players -----
    def insert_player(self, player_id, name, level, created_at):
        with self._transaction() as conn:
            conn.execute(
                "INSERT INTO players (player_id, name, level, created_at) VALUES (?, ?, ?, ?)",
                (player_id, name, level, created_at),
            )

    def update_player_level(self, player_id, level):
        with self._transaction() as conn:
            cursor = conn.execute("UPDATE players SET level=? WHERE player_id=?", (level, player_id))
            return cursor.rowcount > 0

    def get_player_row(self, player_id):
        rows = self._query("SELECT * FROM players WHERE player_id=?", (player_id,))
        return rows[0] if rows else None

    def list_player_rows(self):
        return self._query("SELECT * FROM players ORDER BY created_at, player_id")

    def count_players(self):
        return self._query("SELECT COUNT(*) AS n FROM players")[0]["n"]

    def delete_player_row(self, player_id):
        with self._transaction() as conn:
            cursor = conn.execute("DELETE FROM players WHERE player_id=?", (player_id,))
            return cursor.rowcount > 0

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Insert a new in-progress game and return its game_id."""
        if game_type not in GAME_TYPES:
            raise ValueError(f"unknown game type: {game_type}")
        with self._transaction() as conn:
            cursor = conn.execute(
                "INSERT INTO games (game_type, player1_id, player2_id, start_time, status) "
                "VALUES (?, ?, ?, ?, 'in_progress')",
                (game_type, player1_id, player2_id, start_time),
            )
            return cursor.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        """Mark a game as finished and store its result and key move sequence."""
        tokens = move_sequence.split() if move_sequence else []
        key_sequence = build_key_sequence(tokens)
        result = "win" if winner_id else "draw"
        with self._transaction() as conn:
            conn.execute(
                "UPDATE games SET winner_id=?, result=?, end_time=?, total_moves=?, "
                "move_sequence=?, key_move_sequence=?, status='finished' WHERE game_id=?",
                (winner_id, result, end_time, total_moves, move_sequence, key_sequence, game_id),
            )

    def save_progress(self, game_id, total_moves, move_sequence, logs, saved_at):
        """Cache flush: update progress, append operation logs and store a snapshot atomically."""
        with self._transaction() as conn:
            conn.execute(
                "UPDATE games SET total_moves=?, move_sequence=? WHERE game_id=?",
                (total_moves, move_sequence, game_id),
            )
            if logs:
                conn.executemany(
                    "INSERT INTO battle_logs (game_id, timestamp, operation_type, content) VALUES (?, ?, ?, ?)",
                    [(game_id, ts, op, content) for ts, op, content in logs],
                )
            conn.execute(
                "INSERT INTO battle_snapshots (game_id, move_count, move_sequence, saved_at) VALUES (?, ?, ?, ?)",
                (game_id, total_moves, move_sequence, saved_at),
            )

    def append_logs(self, game_id, logs):
        if not logs:
            return
        with self._transaction() as conn:
            conn.executemany(
                "INSERT INTO battle_logs (game_id, timestamp, operation_type, content) VALUES (?, ?, ?, ?)",
                [(game_id, ts, op, content) for ts, op, content in logs],
            )

    def get_game(self, game_id):
        rows = self._query("SELECT * FROM games WHERE game_id=?", (game_id,))
        return rows[0] if rows else None

    def list_games(self):
        return self._query("SELECT * FROM games ORDER BY game_id")

    def list_unfinished_games(self):
        return self._query("SELECT * FROM games WHERE status='in_progress' ORDER BY game_id")

    def fetch_finished_games(self, game_type=None):
        if game_type is None:
            return self._query("SELECT * FROM games WHERE status='finished' ORDER BY start_time, game_id")
        return self._query(
            "SELECT * FROM games WHERE status='finished' AND game_type=? ORDER BY start_time, game_id",
            (game_type,),
        )

    def get_battle_logs(self, game_id):
        return self._query("SELECT * FROM battle_logs WHERE game_id=? ORDER BY log_id", (game_id,))

    def clear_all_data(self):
        with self._transaction() as conn:
            conn.execute("DELETE FROM battle_snapshots")
            conn.execute("DELETE FROM battle_logs")
            conn.execute("DELETE FROM games")
            conn.execute("DELETE FROM players")
