"""SQLite persistence layer for players, battle records, operation logs and system state."""
import sqlite3
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")
TABLE_NAMES = ("operation_logs", "games", "players", "system_state")

_SCHEMA_STATEMENTS = (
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
        victory_result TEXT,
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'ongoing',
        metadata_version INTEGER NOT NULL DEFAULT 1
    )""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        operation_type TEXT NOT NULL,
        timestamp REAL NOT NULL,
        details TEXT NOT NULL DEFAULT ''
    )""",
    """CREATE TABLE IF NOT EXISTS system_state (
        state_key TEXT PRIMARY KEY,
        state_value TEXT
    )""",
)


class DatabaseManager:
    """Wraps a SQLite connection, creates tables automatically and manages transactions."""

    def __init__(self, db_path):
        self.db_path = db_path
        self._in_transaction = False
        self._closed = False
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    @property
    def is_transaction_active(self):
        return self._in_transaction

    def _init_schema(self):
        with self.transaction() as conn:
            for statement in _SCHEMA_STATEMENTS:
                conn.execute(statement)

    @contextmanager
    def transaction(self):
        """Run a block inside a transaction; commit on success, roll back on error."""
        if self._in_transaction:
            yield self.conn
            return
        self._in_transaction = True
        try:
            yield self.conn
            self.conn.commit()
        except BaseException:
            self.conn.rollback()
            raise
        finally:
            self._in_transaction = False

    def _execute(self, sql, params=()):
        with self.transaction() as conn:
            cursor = conn.execute(sql, params)
            return cursor.rowcount, cursor.lastrowid

    def _query(self, sql, params=()):
        rows = self.conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def _query_one(self, sql, params=()):
        row = self.conn.execute(sql, params).fetchone()
        return dict(row) if row is not None else None

    def close(self):
        if not self._closed:
            self.conn.close()
            self._closed = True

    # ----- players -----
    def insert_player(self, player_id, name, created_at):
        try:
            self._execute("INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
                          (player_id, name, created_at))
        except sqlite3.IntegrityError:
            return False
        return True

    def delete_player(self, player_id):
        rowcount, _ = self._execute("DELETE FROM players WHERE player_id = ?", (player_id,))
        return rowcount > 0

    def get_player(self, player_id):
        return self._query_one("SELECT * FROM players WHERE player_id = ?", (player_id,))

    def get_player_by_name(self, name):
        return self._query_one("SELECT * FROM players WHERE name = ? ORDER BY created_at LIMIT 1",
                               (name,))

    def list_players(self):
        return self._query("SELECT * FROM players ORDER BY created_at, player_id")

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unknown game type: {game_type}")
        _, game_id = self._execute(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, status) "
            "VALUES (?, ?, ?, ?, 'ongoing')",
            (game_type, player1_id, player2_id, start_time))
        return game_id

    def update_game_progress(self, game_id, total_moves, move_sequence):
        self._execute("UPDATE games SET total_moves = ?, move_sequence = ? WHERE game_id = ?",
                      (total_moves, move_sequence, game_id))

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence,
                    victory_result=None):
        if victory_result is None:
            victory_result = "draw" if winner_id is None else "win"
        self._execute(
            "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, move_sequence = ?, "
            "victory_result = ?, status = 'finished' WHERE game_id = ?",
            (winner_id, end_time, total_moves, move_sequence, victory_result, game_id))

    def get_game(self, game_id):
        return self._query_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def list_games(self, status=None, game_type=None):
        sql = "SELECT * FROM games WHERE 1 = 1"
        params = []
        if status is not None:
            sql += " AND status = ?"
            params.append(status)
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        sql += " ORDER BY game_id"
        return self._query(sql, params)

    # ----- logs and state -----
    def log_operation(self, game_id, operation_type, timestamp, details):
        self._execute(
            "INSERT INTO operation_logs (game_id, operation_type, timestamp, details) "
            "VALUES (?, ?, ?, ?)",
            (game_id, operation_type, timestamp, details or ""))

    def get_logs(self, game_id):
        return self._query(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,))

    def set_state(self, key, value):
        self._execute("INSERT OR REPLACE INTO system_state (state_key, state_value) VALUES (?, ?)",
                      (key, str(value)))

    def get_state(self, key, default=None):
        row = self._query_one("SELECT state_value FROM system_state WHERE state_key = ?", (key,))
        return default if row is None else row["state_value"]

    def clear_all(self):
        with self.transaction() as conn:
            for table in TABLE_NAMES:
                conn.execute(f"DELETE FROM {table}")
