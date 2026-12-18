"""SQLite persistence layer: players, battles, moves, operation logs and cache."""
import os
import sqlite3
import time
from contextlib import contextmanager

DATA_DIR = os.path.join(os.getcwd(), "data_store")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "boardgame.db")
GAME_TYPES = ("gomoku", "xiangqi")

_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS players (
        player_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        created_at REAL NOT NULL,
        level INTEGER NOT NULL DEFAULT 1)""",
    """CREATE TABLE IF NOT EXISTS games (
        game_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
        player1_id INTEGER NOT NULL,
        player2_id INTEGER NOT NULL,
        start_time REAL NOT NULL,
        end_time REAL,
        winner_id INTEGER,
        total_moves INTEGER NOT NULL DEFAULT 0,
        move_sequence TEXT NOT NULL DEFAULT '',
        key_move_sequence TEXT NOT NULL DEFAULT '',
        victory_result TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'ongoing')""",
    """CREATE TABLE IF NOT EXISTS moves (
        move_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        sequence_number INTEGER NOT NULL,
        player_id INTEGER NOT NULL,
        coordinate TEXT NOT NULL,
        timestamp REAL NOT NULL,
        UNIQUE (game_id, sequence_number))""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        operation_type TEXT NOT NULL,
        timestamp REAL NOT NULL,
        description TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS battle_cache (
        game_id INTEGER PRIMARY KEY,
        flush_interval_moves INTEGER NOT NULL,
        last_flushed_move INTEGER NOT NULL,
        cached_data TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS system_state (
        state_key TEXT PRIMARY KEY,
        state_value TEXT NOT NULL)""",
)

_DATA_TABLES = ("operation_logs", "battle_cache", "moves", "games", "players", "system_state")


def _normalize_sequence(move_sequence):
    """Accept a comma-separated string, or any iterable of moves, and return a string."""
    if move_sequence is None:
        return ""
    if isinstance(move_sequence, (list, tuple)):
        return ",".join(str(m) for m in move_sequence)
    return str(move_sequence)


class DatabaseManager:
    """Thin transactional wrapper around a sqlite3 connection."""

    def __init__(self, db_path=DEFAULT_DB_PATH):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        with self.transaction() as conn:
            for statement in _SCHEMA:
                conn.execute(statement)

    @contextmanager
    def transaction(self):
        """Commit on success, roll back on any exception."""
        try:
            yield self.conn
        except BaseException:
            self.conn.rollback()
            raise
        else:
            self.conn.commit()

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def query(self, sql, params=()):
        return self.conn.execute(sql, tuple(params)).fetchall()

    # ---- players ----
    def create_player(self, name):
        try:
            with self.transaction() as conn:
                cur = conn.execute(
                    "INSERT INTO players (name, created_at, level) VALUES (?, ?, 1)",
                    (name, time.time()))
                return cur.lastrowid
        except sqlite3.IntegrityError:
            return None

    def delete_player(self, player_id):
        with self.transaction() as conn:
            cur = conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cur.rowcount > 0

    def list_players(self):
        return self.query("SELECT player_id, name, created_at, level FROM players ORDER BY player_id")

    def count_players(self):
        return self.query("SELECT COUNT(*) AS n FROM players")[0]["n"]

    def get_player(self, player_id):
        rows = self.query("SELECT player_id, name, created_at, level FROM players WHERE player_id = ?",
                          (player_id,))
        return rows[0] if rows else None

    def get_player_by_name(self, name):
        rows = self.query("SELECT player_id, name, created_at, level FROM players WHERE name = ?", (name,))
        return rows[0] if rows else None

    # ---- games ----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        with self.transaction() as conn:
            cur = conn.execute(
                "INSERT INTO games (game_type, player1_id, player2_id, start_time, status) "
                "VALUES (?, ?, ?, ?, 'ongoing')",
                (game_type, player1_id, player2_id, float(start_time)))
            return cur.lastrowid

    def append_moves(self, game_id, records, total_moves):
        """records: iterable of (sequence_number, player_id, coordinate, timestamp)."""
        with self.transaction() as conn:
            conn.executemany(
                "INSERT INTO moves (game_id, sequence_number, player_id, coordinate, timestamp) "
                "VALUES (?, ?, ?, ?, ?)",
                [(game_id, seq, pid, coord, float(ts)) for seq, pid, coord, ts in records])
            conn.execute("UPDATE games SET total_moves = ? WHERE game_id = ?", (total_moves, game_id))

    def delete_move(self, game_id, sequence_number, total_moves):
        with self.transaction() as conn:
            conn.execute("DELETE FROM moves WHERE game_id = ? AND sequence_number = ?",
                         (game_id, sequence_number))
            conn.execute("UPDATE games SET total_moves = ? WHERE game_id = ?", (total_moves, game_id))

    def save_cache(self, game_id, flush_interval, last_flushed, cached_data):
        with self.transaction() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO battle_cache "
                "(game_id, flush_interval_moves, last_flushed_move, cached_data) VALUES (?, ?, ?, ?)",
                (game_id, flush_interval, last_flushed, cached_data))

    def get_cache(self, game_id):
        rows = self.query("SELECT * FROM battle_cache WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def add_operation_log(self, game_id, operation_type, timestamp, description):
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO operation_logs (game_id, operation_type, timestamp, description) "
                "VALUES (?, ?, ?, ?)",
                (game_id, operation_type, float(timestamp), description))

    def get_logs(self, game_id):
        return self.query("SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,))

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        sequence = _normalize_sequence(move_sequence)
        key_sequence = ",".join(sequence.split(",")[:10]) if sequence else ""
        victory_result = "DRAW" if winner_id is None else "WIN"
        total = int(total_moves) if total_moves is not None else 0
        with self.transaction() as conn:
            conn.execute(
                "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, move_sequence = ?, "
                "key_move_sequence = ?, victory_result = ?, status = 'finished' WHERE game_id = ?",
                (winner_id, float(end_time), total, sequence, key_sequence,
                 victory_result, game_id))
            conn.execute("DELETE FROM battle_cache WHERE game_id = ?", (game_id,))
            rec = conn.execute("SELECT player1_id, player2_id FROM games WHERE game_id = ?",
                               (game_id,)).fetchone()
            if rec is not None:
                conn.execute(
                    "UPDATE players SET level = MIN(10, 1 + (SELECT COUNT(*) FROM games g "
                    "WHERE g.winner_id = players.player_id AND g.status = 'finished') / 5) "
                    "WHERE player_id IN (?, ?)",
                    (rec["player1_id"], rec["player2_id"]))

    def get_game(self, game_id):
        rows = self.query("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def list_games(self, status=None):
        if status is None:
            return self.query("SELECT * FROM games ORDER BY game_id")
        return self.query("SELECT * FROM games WHERE status = ? ORDER BY game_id", (status,))

    def get_moves(self, game_id):
        return self.query("SELECT * FROM moves WHERE game_id = ? ORDER BY sequence_number", (game_id,))

    # ---- system state ----
    def set_state(self, key, value):
        with self.transaction() as conn:
            conn.execute("INSERT OR REPLACE INTO system_state (state_key, state_value) VALUES (?, ?)",
                         (key, str(value)))

    def get_state(self, key, default=None):
        rows = self.query("SELECT state_value FROM system_state WHERE state_key = ?", (key,))
        return rows[0]["state_value"] if rows else default

    def clear_state(self, key):
        with self.transaction() as conn:
            conn.execute("DELETE FROM system_state WHERE state_key = ?", (key,))

    def clear_all(self):
        """Remove every record and reset identifiers to the default empty state."""
        with self.transaction() as conn:
            for table in _DATA_TABLES:
                conn.execute(f"DELETE FROM {table}")
            conn.execute("DELETE FROM sqlite_sequence")
