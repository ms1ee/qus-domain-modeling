"""SQLite data access layer for players, battle records, and operation logs."""

import sqlite3
import time

VALID_GAME_TYPES = ("gomoku", "xiangqi")
CACHE_BATCH_SIZE = 5


class DatabaseManager:
    """Manages the SQLite database with automatic table creation and transactions."""

    def __init__(self, db_path=":memory:"):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    # ------------------------------------------------------------------
    # Infrastructure
    # ------------------------------------------------------------------
    def _create_tables(self):
        statements = [
            """CREATE TABLE IF NOT EXISTS players (
                player_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                created_at INTEGER NOT NULL)""",
            """CREATE TABLE IF NOT EXISTS games (
                game_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_type TEXT NOT NULL,
                player1_id TEXT NOT NULL,
                player2_id TEXT NOT NULL,
                start_time INTEGER NOT NULL,
                end_time INTEGER,
                total_moves INTEGER NOT NULL DEFAULT 0,
                winner_id TEXT,
                result TEXT,
                move_sequence TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'ongoing')""",
            """CREATE TABLE IF NOT EXISTS operation_logs (
                log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_id INTEGER NOT NULL,
                operation_type TEXT NOT NULL,
                description TEXT NOT NULL,
                timestamp INTEGER NOT NULL)""",
            """CREATE TABLE IF NOT EXISTS battle_log_cache (
                cache_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_id INTEGER NOT NULL,
                batch_size INTEGER NOT NULL,
                cached_move_count INTEGER NOT NULL,
                saved_at INTEGER NOT NULL)""",
        ]
        with self.conn:
            for statement in statements:
                self.conn.execute(statement)

    def _execute(self, sql, params=()):
        with self.conn:
            cursor = self.conn.execute(sql, params)
            return cursor.lastrowid

    def fetch_all(self, sql, params=()):
        return self.conn.execute(sql, params).fetchall()

    def fetch_one(self, sql, params=()):
        return self.conn.execute(sql, params).fetchone()

    def close(self):
        self.conn.close()

    # ------------------------------------------------------------------
    # Players
    # ------------------------------------------------------------------
    def insert_player(self, player_id, name, created_at):
        self._execute(
            "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
            (player_id, name, created_at),
        )

    def player_name_exists(self, name):
        return self.fetch_one("SELECT 1 FROM players WHERE name = ?", (name,)) is not None

    def delete_player(self, player_id):
        with self.conn:
            cursor = self.conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cursor.rowcount > 0

    def list_players(self):
        return self.fetch_all(
            "SELECT player_id, name, created_at FROM players ORDER BY created_at, name"
        )

    def get_player(self, player_id):
        return self.fetch_one(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (player_id,),
        )

    # ------------------------------------------------------------------
    # Games
    # ------------------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Create a new ongoing battle record and return its game_id."""
        if game_type not in VALID_GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        return self._execute(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, status) "
            "VALUES (?, ?, ?, ?, 'ongoing')",
            (game_type, player1_id, player2_id, int(start_time)),
        )

    def update_progress(self, game_id, total_moves, move_sequence):
        """Flush cached moves to storage (real-time battle logging)."""
        now = int(time.time())
        with self.conn:
            self.conn.execute(
                "UPDATE games SET total_moves = ?, move_sequence = ? WHERE game_id = ?",
                (total_moves, move_sequence, game_id),
            )
            self.conn.execute(
                "INSERT INTO battle_log_cache (game_id, batch_size, cached_move_count, saved_at) "
                "VALUES (?, ?, ?, ?)",
                (game_id, CACHE_BATCH_SIZE, total_moves, now),
            )

    def _finish(self, game_id, winner_id, end_time, total_moves, move_sequence, result):
        with self.conn:
            self.conn.execute(
                "UPDATE games SET end_time = ?, total_moves = ?, move_sequence = ?, "
                "winner_id = ?, result = ?, status = 'finished' WHERE game_id = ?",
                (int(end_time), total_moves, move_sequence, winner_id, result, game_id),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        """Finish a battle. winner_id None means a draw."""
        result = "win" if winner_id else "draw"
        self._finish(game_id, winner_id, end_time, total_moves, move_sequence, result)

    def abandon_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        """Finish a battle by forfeit."""
        self._finish(game_id, winner_id, end_time, total_moves, move_sequence, "forfeit")

    def get_ongoing_game(self):
        return self.fetch_one(
            "SELECT * FROM games WHERE status = 'ongoing' ORDER BY game_id DESC LIMIT 1"
        )

    def get_game(self, game_id):
        return self.fetch_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def list_games(self):
        return self.fetch_all("SELECT * FROM games ORDER BY game_id")

    def list_finished_and_ongoing_with_moves(self):
        return self.fetch_all(
            "SELECT * FROM games WHERE move_sequence <> '' ORDER BY game_id"
        )

    # ------------------------------------------------------------------
    # Operation logs
    # ------------------------------------------------------------------
    def log_operation(self, game_id, operation_type, description, timestamp=None):
        ts = int(time.time()) if timestamp is None else int(timestamp)
        self._execute(
            "INSERT INTO operation_logs (game_id, operation_type, description, timestamp) "
            "VALUES (?, ?, ?, ?)",
            (game_id, operation_type, description, ts),
        )

    def get_operation_logs(self, game_id):
        return self.fetch_all(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    # ------------------------------------------------------------------
    # Maintenance
    # ------------------------------------------------------------------
    def clear_all(self):
        """Delete all system data."""
        with self.conn:
            for table in ("battle_log_cache", "operation_logs", "games", "players"):
                self.conn.execute(f"DELETE FROM {table}")
