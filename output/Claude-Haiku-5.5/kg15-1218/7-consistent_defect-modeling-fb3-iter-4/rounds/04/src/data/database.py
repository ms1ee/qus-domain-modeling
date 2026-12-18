"""SQLite persistence layer: players, battle records, operation logs and snapshots."""
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime

GAME_TYPES = ("gomoku", "xiangqi")
GAME_TYPE_ALIASES = {
    "gomoku": "gomoku",
    "five_in_a_row": "gomoku",
    "fiveinarow": "gomoku",
    "wuziqi": "gomoku",
    "五子棋": "gomoku",
    "xiangqi": "xiangqi",
    "chinese_chess": "xiangqi",
    "chinesechess": "xiangqi",
    "chinese chess": "xiangqi",
    "象棋": "xiangqi",
    "中国象棋": "xiangqi",
}
STATUS_IN_PROGRESS = "in_progress"
STATUS_FINISHED = "finished"

SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS players (
        player_id TEXT PRIMARY KEY,
        name TEXT NOT NULL UNIQUE,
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
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        operation_type TEXT NOT NULL,
        timestamp REAL NOT NULL,
        details TEXT NOT NULL DEFAULT ''
    )""",
    """CREATE TABLE IF NOT EXISTS battle_snapshots (
        snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        move_count INTEGER NOT NULL,
        saved_at REAL NOT NULL,
        serialized_state TEXT NOT NULL
    )""",
)


def normalize_game_type(game_type):
    """Map a game type string to its canonical form; unknown values are kept (lower-cased)."""
    if not isinstance(game_type, str):
        return str(game_type)
    key = game_type.strip().lower()
    return GAME_TYPE_ALIASES.get(key, GAME_TYPE_ALIASES.get(game_type.strip(), key))


def to_player_id(value):
    """Accept a player ID string or a Player-like object and return the ID string."""
    if value is None:
        return None
    if hasattr(value, "player_id"):
        return str(value.player_id)
    return str(value)


def to_timestamp(value):
    """Accept a Unix timestamp, a datetime, or an ISO-format string; return a Unix timestamp float."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.timestamp()
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return datetime.fromisoformat(value.strip()).timestamp()
    return float(value)


def to_move_sequence(value):
    """Accept a space-separated string or a list of move tokens; return the string form."""
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return " ".join(str(token) for token in value)
    return str(value)


class DatabaseManager:
    """Thin transactional wrapper around a SQLite database."""

    def __init__(self, db_path):
        self.db_path = db_path
        self._conn = sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        with self._conn:
            for statement in SCHEMA_STATEMENTS:
                self._conn.execute(statement)

    def _write(self, sql, params=()):
        # Each write runs in a transaction: committed on success, rolled back on error.
        with self._conn:
            return self._conn.execute(sql, params)

    def _read(self, sql, params=()):
        return [dict(row) for row in self._conn.execute(sql, params).fetchall()]

    @contextmanager
    def transaction(self):
        """Group several statements into one atomic transaction."""
        with self._conn:
            yield self._conn

    def close(self):
        self._conn.close()

    # ----- players -----
    def add_player(self, player_id, name, created_at):
        try:
            self._write(
                "INSERT INTO players(player_id, name, created_at) VALUES (?, ?, ?)",
                (to_player_id(player_id), name, created_at),
            )
            return True
        except sqlite3.IntegrityError:
            return False

    def delete_player(self, player_id):
        cursor = self._write("DELETE FROM players WHERE player_id = ?", (to_player_id(player_id),))
        return cursor.rowcount > 0

    def list_players(self):
        return self._read("SELECT * FROM players ORDER BY created_at, player_id")

    def get_player(self, player_id):
        rows = self._read("SELECT * FROM players WHERE player_id = ?", (to_player_id(player_id),))
        return rows[0] if rows else None

    def get_player_by_name(self, name):
        rows = self._read("SELECT * FROM players WHERE name = ?", (name,))
        return rows[0] if rows else None

    def resolve_player_id(self, identifier):
        """Return the stored player_id for an ID, Player object, or player name."""
        pid = to_player_id(identifier)
        if self.get_player(pid) is not None:
            return pid
        by_name = self.get_player_by_name(pid)
        if by_name is not None:
            return by_name["player_id"]
        return pid

    def count_players(self):
        return self._read("SELECT COUNT(*) AS n FROM players")[0]["n"]

    def player_name_map(self):
        return {row["player_id"]: row["name"] for row in self._read("SELECT player_id, name FROM players")}

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time=None):
        game_type = normalize_game_type(game_type)
        if start_time is None:
            start_time = time.time()
        cursor = self._write(
            "INSERT INTO games(game_type, player1_id, player2_id, start_time, status) "
            "VALUES (?, ?, ?, ?, ?)",
            (game_type, self.resolve_player_id(player1_id), self.resolve_player_id(player2_id),
             to_timestamp(start_time), STATUS_IN_PROGRESS),
        )
        return cursor.lastrowid

    def update_progress(self, game_id, total_moves, move_sequence):
        self._write(
            "UPDATE games SET total_moves = ?, move_sequence = ? WHERE game_id = ?",
            (total_moves, to_move_sequence(move_sequence), game_id),
        )

    def finish_game(self, game_id, winner_id=None, end_time=None, total_moves=None, move_sequence=None):
        if end_time is None:
            end_time = time.time()
        if move_sequence is None:
            existing = self.get_game(game_id)
            move_sequence = existing["move_sequence"] if existing else ""
        sequence_text = to_move_sequence(move_sequence)
        if total_moves is None:
            total_moves = len(sequence_text.split())
        winner = None if winner_id is None else self.resolve_player_id(winner_id)
        self._write(
            "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
            "move_sequence = ?, status = ? WHERE game_id = ?",
            (winner, to_timestamp(end_time), int(total_moves), sequence_text,
             STATUS_FINISHED, game_id),
        )

    def get_game(self, game_id):
        rows = self._read("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def list_games(self):
        return self._read("SELECT * FROM games ORDER BY game_id DESC")

    def list_unfinished_games(self):
        return self._read(
            "SELECT * FROM games WHERE status = ? ORDER BY game_id DESC", (STATUS_IN_PROGRESS,)
        )

    def get_finished_games(self, game_type=None):
        if game_type is None:
            return self._read("SELECT * FROM games WHERE status = ? ORDER BY start_time", (STATUS_FINISHED,))
        return self._read(
            "SELECT * FROM games WHERE status = ? AND game_type = ? ORDER BY start_time",
            (STATUS_FINISHED, normalize_game_type(game_type)),
        )

    def get_games_since(self, since_timestamp):
        return self._read(
            "SELECT * FROM games WHERE start_time >= ? ORDER BY start_time",
            (to_timestamp(since_timestamp),),
        )

    def get_games_by_type(self, game_type):
        return self._read(
            "SELECT * FROM games WHERE game_type = ? ORDER BY start_time",
            (normalize_game_type(game_type),),
        )

    # ----- logs and snapshots -----
    def log_operation(self, game_id, operation_type, timestamp, details=""):
        self._write(
            "INSERT INTO operation_logs(game_id, operation_type, timestamp, details) VALUES (?, ?, ?, ?)",
            (game_id, operation_type, timestamp, details),
        )

    def get_operation_logs(self, game_id):
        return self._read(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    def save_snapshot(self, game_id, move_count, saved_at, serialized_state):
        self._write(
            "INSERT INTO battle_snapshots(game_id, move_count, saved_at, serialized_state) "
            "VALUES (?, ?, ?, ?)",
            (game_id, move_count, saved_at, serialized_state),
        )

    def get_latest_snapshot(self, game_id):
        rows = self._read(
            "SELECT * FROM battle_snapshots WHERE game_id = ? ORDER BY snapshot_id DESC LIMIT 1",
            (game_id,),
        )
        return rows[0] if rows else None

    def clear_all_data(self):
        with self.transaction() as conn:
            for table in ("battle_snapshots", "operation_logs", "games", "players"):
                conn.execute(f"DELETE FROM {table}")
