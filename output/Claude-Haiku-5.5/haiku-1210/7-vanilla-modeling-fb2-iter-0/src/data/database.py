"""SQLite persistence layer."""
import os
import sqlite3
from datetime import datetime

GAME_TYPES = ("gomoku", "xiangqi")
GAME_TYPE_ALIASES = {
    "gomoku": "gomoku",
    "五子棋": "gomoku",
    "xiangqi": "xiangqi",
    "chinese chess": "xiangqi",
    "中国象棋": "xiangqi",
    "象棋": "xiangqi",
}

SCHEMA = [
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
        winner_id TEXT,
        total_moves INTEGER NOT NULL DEFAULT 0,
        key_move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'ongoing',
        result TEXT NOT NULL DEFAULT ''
    )""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER,
        operation_type TEXT NOT NULL,
        timestamp REAL NOT NULL,
        details TEXT NOT NULL DEFAULT ''
    )""",
]


def _normalize_game_type(game_type):
    key = str(game_type).strip()
    normalized = GAME_TYPE_ALIASES.get(key, GAME_TYPE_ALIASES.get(key.lower()))
    if normalized not in GAME_TYPES:
        raise ValueError("unknown game type: %s" % game_type)
    return normalized


def _normalize_time(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.timestamp()
    return float(value)


class DatabaseManager:
    """Wraps an SQLite connection with automatic schema creation and transactions."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        with self.conn:
            for statement in SCHEMA:
                self.conn.execute(statement)

    def _write(self, sql, params=()):
        with self.conn:  # commits on success, rolls back on exception
            cursor = self.conn.execute(sql, params)
        return cursor

    def _read(self, sql, params=()):
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    def close(self):
        self.conn.close()

    def _to_player_id(self, value):
        """Accept a player id, a Player-like object, or a registered player name."""
        if value is None:
            return None
        if hasattr(value, "player_id"):
            return str(value.player_id)
        text = str(value)
        if self.get_player(text) is not None:
            return text
        for row in self.list_players():
            if row["name"] == text:
                return row["player_id"]
        return text

    # ---------- players ----------
    def create_player(self, player_id, name, created_at):
        self._write(
            "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
            (player_id, name, created_at),
        )

    def delete_player(self, player_id):
        cursor = self._write("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cursor.rowcount > 0

    def get_player(self, player_id):
        rows = self._read("SELECT * FROM players WHERE player_id = ?", (str(player_id),))
        return rows[0] if rows else None

    def get_player_name(self, player_id):
        player = self.get_player(player_id)
        return player["name"] if player else str(player_id)

    def list_players(self):
        return self._read("SELECT * FROM players ORDER BY created_at ASC, player_id ASC")

    def count_players(self):
        return self._read("SELECT COUNT(*) AS n FROM players")[0]["n"]

    def player_name_exists(self, name):
        rows = self._read("SELECT 1 AS found FROM players WHERE name = ?", (name,))
        return bool(rows)

    # ---------- games ----------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        game_type = _normalize_game_type(game_type)
        cursor = self._write(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, status) "
            "VALUES (?, ?, ?, ?, 'ongoing')",
            (game_type, self._to_player_id(player1_id), self._to_player_id(player2_id),
             _normalize_time(start_time)),
        )
        return cursor.lastrowid

    def update_progress(self, game_id, total_moves, move_sequence):
        self._write(
            "UPDATE games SET total_moves = ?, key_move_sequence = ? WHERE game_id = ?",
            (total_moves, move_sequence, game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        winner = self._to_player_id(winner_id) if winner_id is not None else None
        result = ("WIN:%s" % winner) if winner else "DRAW"
        self._write(
            "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
            "key_move_sequence = ?, status = 'finished', result = ? WHERE game_id = ?",
            (winner, _normalize_time(end_time), total_moves, move_sequence, result, game_id),
        )

    def get_game(self, game_id):
        rows = self._read("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def get_unfinished_game(self):
        rows = self.query_games(status="ongoing")
        return rows[-1] if rows else None

    def query_games(self, game_type=None, player_id=None, since=None, status=None):
        sql = "SELECT * FROM games WHERE 1 = 1"
        params = []
        if game_type:
            sql += " AND game_type = ?"
            params.append(_normalize_game_type(game_type))
        if player_id:
            pid = self._to_player_id(player_id)
            sql += " AND (player1_id = ? OR player2_id = ?)"
            params.extend([pid, pid])
        if since is not None:
            sql += " AND start_time >= ?"
            params.append(float(since))
        if status:
            sql += " AND status = ?"
            params.append(status)
        sql += " ORDER BY start_time ASC, game_id ASC"
        return self._read(sql, params)

    def list_games(self):
        return self.query_games()

    # ---------- logs ----------
    def add_operation_log(self, game_id, operation_type, details, timestamp):
        self._write(
            "INSERT INTO operation_logs (game_id, operation_type, timestamp, details) "
            "VALUES (?, ?, ?, ?)",
            (game_id, operation_type, timestamp, details),
        )

    def get_operation_logs(self, game_id):
        return self._read(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id ASC", (game_id,)
        )

    # ---------- maintenance ----------
    def clear_all(self):
        with self.conn:
            self.conn.execute("DELETE FROM operation_logs")
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
