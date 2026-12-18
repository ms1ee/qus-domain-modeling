"""SQLite persistence layer: players, battles, operation logs and recovery cache."""

import os
import sqlite3

from utils.config import DEFAULT_DB_PATH

VALID_GAME_TYPES = ("gomoku", "xiangqi")
KEY_MOVE_COUNT = 10


class DatabaseManager:
    """Manages the SQLite database. Tables are created automatically on startup."""

    def __init__(self, db_path=DEFAULT_DB_PATH):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.connection = sqlite3.connect(db_path)
        self.connection.row_factory = sqlite3.Row
        self._create_tables()

    # ------------------------------------------------------------------ setup
    def _create_tables(self):
        statements = (
            """CREATE TABLE IF NOT EXISTS players (
                player_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                created_at REAL NOT NULL)""",
            """CREATE TABLE IF NOT EXISTS games (
                game_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
                player1_id TEXT NOT NULL,
                player2_id TEXT NOT NULL,
                start_time REAL NOT NULL,
                end_time REAL,
                total_moves INTEGER NOT NULL DEFAULT 0,
                winner_id TEXT,
                victory_result TEXT NOT NULL DEFAULT 'none',
                move_sequence TEXT NOT NULL DEFAULT '',
                key_move_sequence TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'in_progress')""",
            """CREATE TABLE IF NOT EXISTS operation_logs (
                log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_id INTEGER NOT NULL,
                operation_type TEXT NOT NULL,
                timestamp REAL NOT NULL,
                description TEXT NOT NULL)""",
            """CREATE TABLE IF NOT EXISTS battle_cache (
                cache_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_id INTEGER NOT NULL UNIQUE,
                last_saved_move_number INTEGER NOT NULL,
                move_sequence TEXT NOT NULL,
                saved_at REAL NOT NULL)""",
        )
        with self.connection:
            for statement in statements:
                self.connection.execute(statement)

    def close(self):
        if self.connection is not None:
            self.connection.close()
            self.connection = None

    # ---------------------------------------------------------- low level
    def _query(self, sql, params=()):
        with self.connection:
            rows = self.connection.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def _execute(self, sql, params=()):
        with self.connection:
            cursor = self.connection.execute(sql, params)
            return cursor.lastrowid, cursor.rowcount

    # ------------------------------------------------------------ players
    def insert_player(self, player_id, name, created_at):
        self._execute(
            "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
            (player_id, name, created_at),
        )

    def fetch_player(self, player_id):
        rows = self._query("SELECT * FROM players WHERE player_id = ?", (player_id,))
        return rows[0] if rows else None

    def fetch_players(self):
        return self._query("SELECT * FROM players ORDER BY created_at, player_id")

    def remove_player(self, player_id):
        _, count = self._execute("DELETE FROM players WHERE player_id = ?", (player_id,))
        return count > 0

    def count_players(self):
        return self._query("SELECT COUNT(*) AS total FROM players")[0]["total"]

    # -------------------------------------------------------------- games
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Insert a new in-progress battle and return its game_id."""
        if game_type not in VALID_GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        game_id, _ = self._execute(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, status) "
            "VALUES (?, ?, ?, ?, 'in_progress')",
            (game_type, player1_id, player2_id, start_time),
        )
        return game_id

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence,
                    victory_result=None):
        """Mark a battle as finished and clear its recovery cache (single transaction)."""
        tokens = [token for token in move_sequence.split(",") if token]
        key_sequence = ",".join(tokens[:KEY_MOVE_COUNT])
        if victory_result is None:
            victory_result = "win" if winner_id else "draw"
        with self.connection:
            self.connection.execute(
                "UPDATE games SET end_time = ?, total_moves = ?, winner_id = ?, "
                "victory_result = ?, move_sequence = ?, key_move_sequence = ?, "
                "status = 'finished' WHERE game_id = ?",
                (end_time, total_moves, winner_id, victory_result, move_sequence,
                 key_sequence, game_id),
            )
            self.connection.execute("DELETE FROM battle_cache WHERE game_id = ?", (game_id,))

    def save_battle_cache(self, game_id, move_sequence, move_number, saved_at):
        """Store a recovery checkpoint and mirror the sequence into the games table."""
        with self.connection:
            self.connection.execute(
                "INSERT OR REPLACE INTO battle_cache "
                "(game_id, last_saved_move_number, move_sequence, saved_at) "
                "VALUES (?, ?, ?, ?)",
                (game_id, move_number, move_sequence, saved_at),
            )
            self.connection.execute(
                "UPDATE games SET move_sequence = ?, total_moves = ? WHERE game_id = ?",
                (move_sequence, move_number, game_id),
            )

    def get_recovery_sequence(self, game_id):
        """Return the latest persisted move sequence for a battle (cache first)."""
        cached = self._query(
            "SELECT move_sequence FROM battle_cache WHERE game_id = ?", (game_id,))
        if cached:
            return cached[0]["move_sequence"]
        rows = self._query("SELECT move_sequence FROM games WHERE game_id = ?", (game_id,))
        return rows[0]["move_sequence"] if rows else ""

    def list_unfinished_games(self):
        return self._query(
            "SELECT g.*, COALESCE(c.move_sequence, g.move_sequence) AS recovery_sequence "
            "FROM games g LEFT JOIN battle_cache c ON c.game_id = g.game_id "
            "WHERE g.status = 'in_progress' ORDER BY g.start_time, g.game_id"
        )

    def list_games(self):
        return self._query("SELECT * FROM games ORDER BY start_time, game_id")

    def list_finished_games(self, game_type=None):
        if game_type is None:
            return self._query(
                "SELECT * FROM games WHERE status = 'finished' ORDER BY start_time, game_id")
        return self._query(
            "SELECT * FROM games WHERE status = 'finished' AND game_type = ? "
            "ORDER BY start_time, game_id", (game_type,))

    def delete_game(self, game_id):
        with self.connection:
            self.connection.execute("DELETE FROM operation_logs WHERE game_id = ?", (game_id,))
            self.connection.execute("DELETE FROM battle_cache WHERE game_id = ?", (game_id,))
            cursor = self.connection.execute("DELETE FROM games WHERE game_id = ?", (game_id,))
            return cursor.rowcount > 0

    # ---------------------------------------------------- operation logs
    def add_operation_log(self, game_id, operation_type, description, timestamp):
        self._execute(
            "INSERT INTO operation_logs (game_id, operation_type, timestamp, description) "
            "VALUES (?, ?, ?, ?)",
            (game_id, operation_type, timestamp, description),
        )

    def list_operation_logs(self, game_id):
        return self._query(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,))

    # ------------------------------------------------------ system data
    def clear_all_data(self):
        """Remove every record in every table (manual system reset)."""
        with self.connection:
            for table in ("operation_logs", "battle_cache", "games", "players"):
                self.connection.execute(f"DELETE FROM {table}")
