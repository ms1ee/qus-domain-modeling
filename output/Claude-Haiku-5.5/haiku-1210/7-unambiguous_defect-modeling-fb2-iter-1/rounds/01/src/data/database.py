"""SQLite persistence layer for players, battle records and operation logs."""
import os
import sqlite3
from contextlib import contextmanager

from utils.config import PROJECT_ROOT

DEFAULT_DB_PATH = os.path.join(PROJECT_ROOT, "data", "battle_records.db")
VALID_GAME_TYPES = ("gomoku", "xiangqi")
KEY_MOVE_COUNT = 10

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
        key_move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'in_progress',
        forfeited INTEGER NOT NULL DEFAULT 0,
        current_turn TEXT,
        last_saved_at REAL,
        recovery_flag INTEGER NOT NULL DEFAULT 0
    )""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        operation_type TEXT NOT NULL,
        timestamp REAL NOT NULL,
        details TEXT NOT NULL DEFAULT ''
    )""",
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
    "CREATE INDEX IF NOT EXISTS idx_logs_game ON operation_logs(game_id)",
)


class DatabaseManager:
    """Owns the SQLite connection, creates tables automatically and manages transactions."""

    def __init__(self, db_path=DEFAULT_DB_PATH):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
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
        except Exception:
            self.connection.rollback()
            raise
        else:
            self.connection.commit()

    def close(self):
        if self.connection is not None:
            try:
                self.connection.commit()
            finally:
                self.connection.close()
                self.connection = None

    def _query(self, sql, params=()):
        rows = self.connection.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def _query_one(self, sql, params=()):
        rows = self.connection.execute(sql, params).fetchall()
        return dict(rows[0]) if rows else None

    def _write(self, sql, params=()):
        with self.transaction() as conn:
            return conn.execute(sql, params)

    # ----- players -----
    def create_player(self, player_id, name, created_at):
        try:
            self._write("INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
                        (player_id, name, created_at))
            return True
        except sqlite3.IntegrityError:
            return False

    def delete_player(self, player_id):
        cursor = self._write("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cursor.rowcount > 0

    def get_player(self, player_id):
        return self._query_one("SELECT * FROM players WHERE player_id = ?", (player_id,))

    def get_players(self):
        return self._query("SELECT * FROM players ORDER BY created_at, player_id")

    def count_players(self):
        row = self._query_one("SELECT COUNT(*) AS cnt FROM players")
        return int(row["cnt"]) if row else 0

    def player_name_map(self):
        return {row["player_id"]: row["name"] for row in self.get_players()}

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in VALID_GAME_TYPES:
            raise ValueError(f"unknown game type: {game_type}")
        cursor = self._write(
            """INSERT INTO games (game_type, player1_id, player2_id, start_time, status,
                                  current_turn, last_saved_at, move_sequence, key_move_sequence)
               VALUES (?, ?, ?, ?, 'in_progress', ?, ?, '', '')""",
            (game_type, player1_id, player2_id, start_time, player1_id, start_time),
        )
        return cursor.lastrowid

    @staticmethod
    def _key_moves(move_sequence):
        return " ".join((move_sequence or "").split()[:KEY_MOVE_COUNT])

    def save_progress(self, game_id, total_moves, move_sequence, current_turn, timestamp):
        self._write(
            """UPDATE games SET total_moves = ?, move_sequence = ?, key_move_sequence = ?,
                                current_turn = ?, last_saved_at = ?
               WHERE game_id = ?""",
            (total_moves, move_sequence, self._key_moves(move_sequence), current_turn,
             timestamp, game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        self._write(
            """UPDATE games SET status = 'finished', winner_id = ?, end_time = ?, total_moves = ?,
                                move_sequence = ?, key_move_sequence = ?, current_turn = NULL,
                                last_saved_at = ?
               WHERE game_id = ?""",
            (winner_id, end_time, total_moves, move_sequence, self._key_moves(move_sequence),
             end_time, game_id),
        )

    def set_forfeited(self, game_id, forfeited=True):
        self._write("UPDATE games SET forfeited = ? WHERE game_id = ?",
                    (1 if forfeited else 0, game_id))

    def mark_recovered(self, game_id):
        self._write("UPDATE games SET recovery_flag = 1 WHERE game_id = ?", (game_id,))

    def mark_all_unfinished_for_recovery(self):
        self._write("UPDATE games SET recovery_flag = 1 WHERE status = 'in_progress'")

    def get_game(self, game_id):
        return self._query_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def get_unfinished_games(self):
        return self._query(
            "SELECT * FROM games WHERE status = 'in_progress' ORDER BY start_time, game_id")

    def get_all_games(self, game_type=None):
        if game_type:
            return self._query("SELECT * FROM games WHERE game_type = ? ORDER BY game_id",
                               (game_type,))
        return self._query("SELECT * FROM games ORDER BY game_id")

    def get_finished_games(self, game_type=None):
        if game_type:
            return self._query(
                "SELECT * FROM games WHERE status = 'finished' AND game_type = ? ORDER BY start_time",
                (game_type,))
        return self._query("SELECT * FROM games WHERE status = 'finished' ORDER BY start_time")

    def get_games_since(self, timestamp):
        return self._query("SELECT * FROM games WHERE start_time >= ? ORDER BY start_time",
                           (timestamp,))

    # ----- operation logs -----
    def insert_operation_log(self, game_id, operation_type, timestamp, details=""):
        self._write(
            "INSERT INTO operation_logs (game_id, operation_type, timestamp, details) VALUES (?, ?, ?, ?)",
            (game_id, operation_type, timestamp, details or ""),
        )

    def get_operation_logs(self, game_id):
        return self._query(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,))

    # ----- maintenance -----
    def clear_all(self):
        with self.transaction() as conn:
            conn.execute("DELETE FROM operation_logs")
            conn.execute("DELETE FROM games")
            conn.execute("DELETE FROM players")
            try:
                conn.execute("DELETE FROM sqlite_sequence WHERE name IN ('games', 'operation_logs')")
            except sqlite3.OperationalError:
                pass
