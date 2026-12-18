"""SQLite storage for players, battles, operation logs and system state."""
import os
import sqlite3
import time
from datetime import datetime

VALID_GAME_TYPES = ("gomoku", "xiangqi")

GAME_TYPE_ALIASES = {
    "gomoku": "gomoku",
    "five_in_a_row": "gomoku",
    "fiveinarow": "gomoku",
    "五子棋": "gomoku",
    "xiangqi": "xiangqi",
    "chinese_chess": "xiangqi",
    "chinesechess": "xiangqi",
    "chess": "xiangqi",
    "象棋": "xiangqi",
    "中国象棋": "xiangqi",
}


def normalize_game_type(game_type):
    """Map a game type label to 'gomoku' or 'xiangqi'.

    Known aliases are mapped directly; other labels are matched by keyword,
    and anything else is stored in lowercase form instead of being rejected.
    """
    if game_type is None:
        raise ValueError("game type is required")
    text = str(game_type).strip()
    if not text:
        raise ValueError("game type is required")
    key = text.lower().replace("-", "_").replace(" ", "_")
    if key in GAME_TYPE_ALIASES:
        return GAME_TYPE_ALIASES[key]
    if text in GAME_TYPE_ALIASES:
        return GAME_TYPE_ALIASES[text]
    if "gomoku" in key or "五子" in text or "five" in key:
        return "gomoku"
    if "xiangqi" in key or "chess" in key or "象" in text:
        return "xiangqi"
    return key


def normalize_time(value):
    """Convert a datetime, numeric string or number into a Unix timestamp float."""
    if isinstance(value, datetime):
        return value.timestamp()
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            try:
                return datetime.fromisoformat(value).timestamp()
            except ValueError:
                return time.time()
    return time.time()


class DatabaseManager:
    """Owns the SQLite connection, creates tables automatically and manages transactions."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self._conn = sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        statements = (
            """CREATE TABLE IF NOT EXISTS players (
                player_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                created_at REAL NOT NULL)""",
            """CREATE TABLE IF NOT EXISTS games (
                game_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_type TEXT NOT NULL,
                player1_id TEXT NOT NULL,
                player2_id TEXT NOT NULL,
                start_time REAL NOT NULL,
                end_time REAL,
                total_moves INTEGER NOT NULL DEFAULT 0,
                winner_id TEXT,
                victory_result TEXT,
                move_sequence TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'in_progress')""",
            """CREATE TABLE IF NOT EXISTS operation_logs (
                log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                operation_type TEXT NOT NULL,
                player_id TEXT,
                game_id INTEGER,
                timestamp REAL NOT NULL,
                details TEXT NOT NULL DEFAULT '')""",
            """CREATE TABLE IF NOT EXISTS system_state (
                key TEXT PRIMARY KEY,
                value TEXT)""",
        )
        with self._conn:
            for statement in statements:
                self._conn.execute(statement)

    def close(self):
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def _write(self, sql, params=()):
        """Execute a write statement inside a transaction (commit or rollback)."""
        with self._conn:
            return self._conn.execute(sql, tuple(params))

    def query(self, sql, params=()):
        """Run a read query and return a list of dictionaries."""
        with self._conn:
            rows = self._conn.execute(sql, tuple(params)).fetchall()
        return [dict(row) for row in rows]

    # ----- players -----
    def add_player(self, player_id, name, created_at):
        self._write(
            "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
            (player_id, name, normalize_time(created_at)),
        )

    def get_players(self):
        return self.query("SELECT * FROM players ORDER BY created_at ASC, player_id ASC")

    def get_player(self, player_id):
        rows = self.query("SELECT * FROM players WHERE player_id = ?", (player_id,))
        return rows[0] if rows else None

    def delete_player(self, player_id):
        cursor = self._write("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cursor.rowcount > 0

    def count_players(self):
        return self.query("SELECT COUNT(*) AS n FROM players")[0]["n"]

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        canonical = normalize_game_type(game_type)
        cursor = self._write(
            """INSERT INTO games (game_type, player1_id, player2_id, start_time, status)
               VALUES (?, ?, ?, ?, 'in_progress')""",
            (canonical, player1_id, player2_id, normalize_time(start_time)),
        )
        return cursor.lastrowid

    def save_progress(self, game_id, total_moves, move_sequence):
        self._write(
            """UPDATE games SET total_moves = ?, move_sequence = ?
               WHERE game_id = ? AND status = 'in_progress'""",
            (total_moves, move_sequence, game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        victory_result = "win" if winner_id else "draw"
        self._write(
            """UPDATE games SET end_time = ?, total_moves = ?, winner_id = ?,
                   victory_result = ?, move_sequence = ?, status = 'finished'
               WHERE game_id = ?""",
            (normalize_time(end_time), total_moves, winner_id, victory_result,
             move_sequence, game_id),
        )

    def get_game(self, game_id):
        rows = self.query("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def get_all_games(self):
        return self.query("SELECT * FROM games ORDER BY game_id ASC")

    def get_unfinished_game(self):
        rows = self.query(
            "SELECT * FROM games WHERE status = 'in_progress' ORDER BY game_id DESC LIMIT 1"
        )
        return rows[0] if rows else None

    # ----- operation logs -----
    def log_operation(self, operation_type, player_id, game_id, details, timestamp=None):
        if timestamp is None:
            timestamp = time.time()
        self._write(
            """INSERT INTO operation_logs (operation_type, player_id, game_id, timestamp, details)
               VALUES (?, ?, ?, ?, ?)""",
            (operation_type, player_id, game_id, normalize_time(timestamp), str(details)),
        )

    def get_operation_logs(self, game_id=None):
        if game_id is None:
            return self.query("SELECT * FROM operation_logs ORDER BY log_id ASC")
        return self.query(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id ASC", (game_id,)
        )

    # ----- system state -----
    def set_state(self, key, value):
        self._write(
            "INSERT OR REPLACE INTO system_state (key, value) VALUES (?, ?)",
            (key, None if value is None else str(value)),
        )

    def get_state(self, key, default=None):
        rows = self.query("SELECT value FROM system_state WHERE key = ?", (key,))
        if not rows or rows[0]["value"] is None:
            return default
        return rows[0]["value"]

    def clear_all(self):
        with self._conn:
            for table in ("operation_logs", "games", "players", "system_state"):
                self._conn.execute(f"DELETE FROM {table}")
