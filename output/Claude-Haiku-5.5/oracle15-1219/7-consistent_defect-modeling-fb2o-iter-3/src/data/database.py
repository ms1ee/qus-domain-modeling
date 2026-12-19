"""SQLite persistence layer: players, battle records and operation logs."""

import datetime
import os
import sqlite3

GAME_TYPES = ("gomoku", "xiangqi")
KEY_MOVE_COUNT = 10

_SCHEMA = """
CREATE TABLE IF NOT EXISTS players (
    player_id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS games (
    game_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_type TEXT NOT NULL,
    player1_id TEXT NOT NULL,
    player2_id TEXT NOT NULL,
    start_time REAL NOT NULL,
    end_time REAL,
    total_moves INTEGER NOT NULL DEFAULT 0,
    winner_id TEXT,
    victory_result TEXT,
    key_move_sequence TEXT NOT NULL DEFAULT '',
    move_sequence TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'in_progress'
);

CREATE TABLE IF NOT EXISTS operation_logs (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id INTEGER NOT NULL,
    operation_type TEXT NOT NULL,
    timestamp REAL NOT NULL,
    detail TEXT NOT NULL DEFAULT ''
);
"""


def _to_timestamp(value):
    """Accept Unix timestamps, datetimes or ISO strings and return a float."""
    if value is None:
        return None
    if isinstance(value, datetime.datetime):
        return value.timestamp()
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return datetime.datetime.fromisoformat(value).timestamp()
    return float(value)


def _to_sequence(value):
    """Accept a space-separated string or a list/tuple of moves."""
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return " ".join(str(item) for item in value)
    return str(value)


def _to_player_id(value):
    """Accept a player id string or an object exposing player_id."""
    if value is None:
        return None
    if isinstance(value, str):
        return value if value else None
    return getattr(value, "player_id", str(value))


class DatabaseManager:
    """Transactional wrapper around a SQLite connection."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            folder = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(folder, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(_SCHEMA)
        self.conn.commit()

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    # ----- low level helpers -------------------------------------------------
    def _write(self, sql, params=()):
        """Execute a write statement inside a transaction (commit or rollback)."""
        with self.conn:
            return self.conn.execute(sql, params)

    def _query(self, sql, params=()):
        cur = self.conn.execute(sql, params)
        return [dict(row) for row in cur.fetchall()]

    def fetch_all(self, sql, params=()):
        """Run a read-only query and return rows as dictionaries."""
        return self._query(sql, params)

    # ----- battles -------------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        cur = self._write(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, status) "
            "VALUES (?, ?, ?, ?, 'in_progress')",
            (game_type, _to_player_id(player1_id), _to_player_id(player2_id),
             _to_timestamp(start_time)),
        )
        return cur.lastrowid

    def update_game_progress(self, game_id, total_moves, move_sequence):
        """Cache flush for unfinished battles."""
        self._write(
            "UPDATE games SET total_moves = ?, move_sequence = ? "
            "WHERE game_id = ? AND status = 'in_progress'",
            (int(total_moves), _to_sequence(move_sequence), game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        sequence = _to_sequence(move_sequence)
        moves = sequence.split()
        key_sequence = " ".join(moves[:KEY_MOVE_COUNT])
        winner = _to_player_id(winner_id)
        victory_result = winner if winner else "draw"
        self._write(
            "UPDATE games SET winner_id = ?, victory_result = ?, end_time = ?, "
            "total_moves = ?, move_sequence = ?, key_move_sequence = ?, status = 'finished' "
            "WHERE game_id = ?",
            (winner, victory_result, _to_timestamp(end_time), int(total_moves),
             sequence, key_sequence, game_id),
        )

    def get_game(self, game_id):
        rows = self._query("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def get_unfinished_games(self):
        return self._query(
            "SELECT * FROM games WHERE status = 'in_progress' ORDER BY game_id"
        )

    def list_games(self):
        return self._query("SELECT * FROM games ORDER BY game_id")

    def get_finished_games(self, game_type=None):
        if game_type:
            return self._query(
                "SELECT * FROM games WHERE status = 'finished' AND game_type = ? ORDER BY start_time",
                (game_type,),
            )
        return self._query("SELECT * FROM games WHERE status = 'finished' ORDER BY start_time")

    def add_operation_log(self, game_id, operation_type, detail, timestamp):
        self._write(
            "INSERT INTO operation_logs (game_id, operation_type, timestamp, detail) "
            "VALUES (?, ?, ?, ?)",
            (game_id, operation_type, _to_timestamp(timestamp), detail),
        )

    def get_operation_logs(self, game_id):
        return self._query(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    # ----- players -------------------------------------------------------------
    def save_player(self, player_id, name, created_at):
        try:
            self._write(
                "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
                (player_id, name, _to_timestamp(created_at)),
            )
            return True
        except sqlite3.IntegrityError:
            return False

    def delete_player(self, player_id):
        cur = self._write("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cur.rowcount > 0

    def get_player(self, player_id):
        rows = self._query("SELECT * FROM players WHERE player_id = ?", (player_id,))
        return rows[0] if rows else None

    def list_players(self):
        return self._query("SELECT * FROM players ORDER BY created_at, name")

    # ----- maintenance -----------------------------------------------------------
    def clear_all_data(self):
        with self.conn:
            for table in ("operation_logs", "games", "players"):
                self.conn.execute(f"DELETE FROM {table}")
