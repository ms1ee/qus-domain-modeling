"""SQLite persistence layer for players, battle records, logs and snapshots."""

import os
import sqlite3
import time

GAME_TYPES = ("gomoku", "xiangqi")
KEY_MOVE_COUNT = 10

SCHEMA = (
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
        result TEXT,
        key_move_sequence TEXT NOT NULL DEFAULT '',
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'in_progress')""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        action_type TEXT NOT NULL,
        timestamp REAL NOT NULL,
        details TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS battle_snapshots (
        snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        move_count INTEGER NOT NULL,
        saved_at REAL NOT NULL,
        board_state TEXT NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
    "CREATE INDEX IF NOT EXISTS idx_snapshots_game ON battle_snapshots(game_id)",
)

DATA_TABLES = ("battle_snapshots", "operation_logs", "games", "players")


def normalize_player_id(value):
    """Convert a Player object, number or string reference into a storage key."""
    if value is None:
        return None
    if hasattr(value, "player_id"):
        return str(value.player_id)
    return str(value)


class DatabaseManager:
    """Manages the SQLite connection, table creation and transactional access."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        with self.conn:
            for statement in SCHEMA:
                self.conn.execute(statement)

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def _execute(self, sql, params=()):
        """Run a write statement inside a transaction (commit or rollback)."""
        with self.conn:
            return self.conn.execute(sql, params)

    def _fetch_all(self, sql, params=()):
        return self.conn.execute(sql, params).fetchall()

    def _fetch_one(self, sql, params=()):
        return self.conn.execute(sql, params).fetchone()

    # ----- battle records -----

    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Insert a new in-progress battle record and return its game_id."""
        if game_type not in GAME_TYPES:
            raise ValueError("unsupported game type: %s" % game_type)
        cursor = self._execute(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, status) "
            "VALUES (?, ?, ?, ?, 'in_progress')",
            (game_type, normalize_player_id(player1_id), normalize_player_id(player2_id),
             float(start_time)),
        )
        return cursor.lastrowid

    def save_snapshot(self, game_id, move_count, move_sequence, board_state, saved_at=None):
        """Cache a battle snapshot and refresh the battle's progress fields."""
        saved_at = time.time() if saved_at is None else saved_at
        key_moves = " ".join(move_sequence.split()[:KEY_MOVE_COUNT])
        with self.conn:
            self.conn.execute(
                "INSERT INTO battle_snapshots (game_id, move_count, saved_at, board_state) "
                "VALUES (?, ?, ?, ?)",
                (game_id, move_count, saved_at, board_state),
            )
            self.conn.execute(
                "UPDATE games SET total_moves = ?, move_sequence = ?, key_move_sequence = ? "
                "WHERE game_id = ?",
                (move_count, move_sequence, key_moves, game_id),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence, result=None):
        """Mark a battle as finished. winner_id None means a draw."""
        winner_key = normalize_player_id(winner_id)
        if result is None:
            result = "draw" if winner_key is None else "win"
        key_moves = " ".join(move_sequence.split()[:KEY_MOVE_COUNT])
        self._execute(
            "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, move_sequence = ?, "
            "key_move_sequence = ?, result = ?, status = 'finished' WHERE game_id = ?",
            (winner_key, end_time, total_moves, move_sequence, key_moves, result, game_id),
        )

    def add_operation_log(self, game_id, action_type, details="", timestamp=None):
        timestamp = time.time() if timestamp is None else timestamp
        self._execute(
            "INSERT INTO operation_logs (game_id, action_type, timestamp, details) "
            "VALUES (?, ?, ?, ?)",
            (game_id, action_type, timestamp, details),
        )

    def get_operation_logs(self, game_id):
        return self._fetch_all(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    def get_latest_snapshot(self, game_id):
        return self._fetch_one(
            "SELECT * FROM battle_snapshots WHERE game_id = ? ORDER BY snapshot_id DESC LIMIT 1",
            (game_id,),
        )

    def get_game(self, game_id):
        return self._fetch_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def list_games(self, game_type=None):
        if game_type is None:
            return self._fetch_all("SELECT * FROM games ORDER BY game_id")
        return self._fetch_all(
            "SELECT * FROM games WHERE game_type = ? ORDER BY game_id", (game_type,)
        )

    def list_unfinished_games(self):
        return self._fetch_all(
            "SELECT * FROM games WHERE status = 'in_progress' ORDER BY game_id"
        )

    def list_games_since(self, timestamp):
        return self._fetch_all(
            "SELECT * FROM games WHERE start_time >= ? ORDER BY game_id", (timestamp,)
        )

    def list_finished_games(self, game_type=None):
        if game_type is None:
            return self._fetch_all(
                "SELECT * FROM games WHERE status = 'finished' ORDER BY game_id"
            )
        return self._fetch_all(
            "SELECT * FROM games WHERE status = 'finished' AND game_type = ? ORDER BY game_id",
            (game_type,),
        )

    # ----- players -----

    def insert_player(self, player_id, name, created_at=None):
        created_at = time.time() if created_at is None else created_at
        self._execute(
            "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
            (normalize_player_id(player_id), name, created_at),
        )

    def get_player(self, player_id):
        return self._fetch_one("SELECT * FROM players WHERE player_id = ?",
                               (normalize_player_id(player_id),))

    def list_players(self):
        return self._fetch_all("SELECT * FROM players ORDER BY created_at, player_id")

    def count_players(self):
        row = self._fetch_one("SELECT COUNT(*) AS total FROM players")
        return int(row["total"])

    def delete_player(self, player_id):
        cursor = self._execute("DELETE FROM players WHERE player_id = ?",
                               (normalize_player_id(player_id),))
        return cursor.rowcount > 0

    # ----- maintenance -----

    def clear_all_data(self):
        """Remove every stored record (players, battles, logs, snapshots)."""
        with self.conn:
            for table in DATA_TABLES:
                self.conn.execute("DELETE FROM %s" % table)
