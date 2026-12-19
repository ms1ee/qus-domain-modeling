"""SQLite persistence layer with automatic table creation and transactions."""
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime

GAME_TYPES = ("gomoku", "xiangqi")
GAME_STATUS_IN_PROGRESS = "in_progress"
GAME_STATUS_FINISHED = "finished"
METADATA_VERSION = 1

SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS players (
        player_id TEXT PRIMARY KEY,
        name TEXT NOT NULL UNIQUE,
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
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'in_progress',
        last_saved_at INTEGER,
        metadata_version INTEGER NOT NULL DEFAULT 1)""",
    """CREATE TABLE IF NOT EXISTS moves (
        game_id INTEGER NOT NULL,
        seq_no INTEGER NOT NULL,
        player_id TEXT NOT NULL,
        coordinate TEXT NOT NULL,
        notation TEXT NOT NULL,
        timestamp INTEGER NOT NULL,
        PRIMARY KEY (game_id, seq_no))""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER,
        operation_type TEXT NOT NULL,
        detail TEXT,
        timestamp INTEGER NOT NULL)""",
)

DATA_TABLES = ("operation_logs", "moves", "games", "players")


def _normalize_id(value):
    """Accept a plain ID string or a Player-like object (uses its player_id)."""
    if value is None:
        return None
    return str(getattr(value, "player_id", value))


def _normalize_time(value):
    """Accept Unix timestamps, datetime objects or ISO-format strings; return int seconds."""
    if isinstance(value, datetime):
        return int(value.timestamp())
    if isinstance(value, str):
        try:
            return int(float(value))
        except ValueError:
            return int(datetime.fromisoformat(value).timestamp())
    return int(value)


class DatabaseManager:
    """Wraps a SQLite connection. db_path may be ':memory:'."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self):
        with self.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)

    @contextmanager
    def transaction(self):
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

    def _fetch_all(self, sql, params=()):
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    def _fetch_one(self, sql, params=()):
        row = self.conn.execute(sql, params).fetchone()
        return dict(row) if row is not None else None

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        game_type = str(game_type).lower()
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        player1_id = _normalize_id(player1_id)
        player2_id = _normalize_id(player2_id)
        start_time = _normalize_time(start_time)
        with self.transaction() as conn:
            cursor = conn.execute(
                "INSERT INTO games (game_type, player1_id, player2_id, start_time, "
                "status, last_saved_at, metadata_version) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (game_type, player1_id, player2_id, start_time,
                 GAME_STATUS_IN_PROGRESS, start_time, METADATA_VERSION),
            )
            return cursor.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        winner_id = _normalize_id(winner_id)
        end_time = _normalize_time(end_time)
        if isinstance(move_sequence, (list, tuple)):
            move_sequence = " ".join(str(m) for m in move_sequence)
        with self.transaction() as conn:
            conn.execute(
                "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
                "move_sequence = ?, status = ?, last_saved_at = ?, "
                "metadata_version = metadata_version + 1 WHERE game_id = ?",
                (winner_id, end_time, int(total_moves), move_sequence or "",
                 GAME_STATUS_FINISHED, end_time, game_id),
            )

    def get_game(self, game_id):
        return self._fetch_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def list_games(self, status=None, game_type=None, since=None):
        clauses, params = [], []
        if status is not None:
            clauses.append("status = ?")
            params.append(status)
        if game_type is not None:
            clauses.append("game_type = ?")
            params.append(str(game_type).lower())
        if since is not None:
            clauses.append("start_time >= ?")
            params.append(_normalize_time(since))
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        return self._fetch_all(f"SELECT * FROM games{where} ORDER BY game_id", params)

    def get_unfinished_games(self):
        return self.list_games(status=GAME_STATUS_IN_PROGRESS)

    # ----- moves (real-time battle log cache target) -----
    def save_moves(self, game_id, moves):
        with self.transaction() as conn:
            for move in moves:
                conn.execute(
                    "INSERT OR REPLACE INTO moves (game_id, seq_no, player_id, coordinate, "
                    "notation, timestamp) VALUES (?, ?, ?, ?, ?, ?)",
                    (game_id, move["seq_no"], _normalize_id(move["player_id"]), move["coordinate"],
                     move["notation"], _normalize_time(move["timestamp"])),
                )
            conn.execute(
                "UPDATE games SET total_moves = (SELECT COUNT(*) FROM moves WHERE game_id = ?), "
                "last_saved_at = strftime('%s','now') WHERE game_id = ?",
                (game_id, game_id),
            )

    def delete_move(self, game_id, seq_no):
        with self.transaction() as conn:
            conn.execute("DELETE FROM moves WHERE game_id = ? AND seq_no = ?", (game_id, seq_no))
            conn.execute(
                "UPDATE games SET total_moves = (SELECT COUNT(*) FROM moves WHERE game_id = ?) "
                "WHERE game_id = ?",
                (game_id, game_id),
            )

    def load_moves(self, game_id):
        return self._fetch_all(
            "SELECT * FROM moves WHERE game_id = ? ORDER BY seq_no", (game_id,))

    # ----- operation logs -----
    def add_operation_log(self, game_id, operation_type, detail, timestamp):
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO operation_logs (game_id, operation_type, detail, timestamp) "
                "VALUES (?, ?, ?, ?)",
                (game_id, operation_type, detail, _normalize_time(timestamp)),
            )

    def list_operation_logs(self, game_id):
        return self._fetch_all(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,))

    # ----- players -----
    def add_player(self, player_id, name, created_at):
        try:
            with self.transaction() as conn:
                conn.execute(
                    "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
                    (player_id, name, _normalize_time(created_at)),
                )
            return True
        except sqlite3.IntegrityError:
            return False

    def get_player(self, player_id):
        return self._fetch_one("SELECT * FROM players WHERE player_id = ?", (player_id,))

    def get_player_by_name(self, name):
        return self._fetch_one("SELECT * FROM players WHERE name = ?", (name,))

    def list_players(self):
        return self._fetch_all("SELECT * FROM players ORDER BY player_id")

    def count_players(self):
        row = self._fetch_one("SELECT COUNT(*) AS n FROM players")
        return row["n"] if row else 0

    def delete_player(self, player_id):
        with self.transaction() as conn:
            cursor = conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cursor.rowcount > 0

    # ----- maintenance -----
    def clear_all(self):
        with self.transaction() as conn:
            for table in DATA_TABLES:
                conn.execute(f"DELETE FROM {table}")
