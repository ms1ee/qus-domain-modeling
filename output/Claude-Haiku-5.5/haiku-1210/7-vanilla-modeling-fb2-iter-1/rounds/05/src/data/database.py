"""SQLite persistence layer: players, battles, operation logs and system state."""

import os
import sqlite3
import threading

SCHEMA_VERSION = 1
VALID_GAME_TYPES = ("gomoku", "xiangqi")
STATUS_IN_PROGRESS = "in_progress"
STATUS_FINISHED = "finished"
STATUS_ABANDONED = "abandoned"

_SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS schema_info (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS players (
        player_id TEXT PRIMARY KEY,
        name TEXT NOT NULL UNIQUE,
        created_at REAL NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS battles (
        battle_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL,
        player1_id TEXT NOT NULL,
        player2_id TEXT NOT NULL,
        start_time REAL NOT NULL,
        end_time REAL,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id TEXT,
        result TEXT,
        key_move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'in_progress'
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        battle_id INTEGER NOT NULL,
        operation_type TEXT NOT NULL,
        timestamp REAL NOT NULL,
        details TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS system_state (
        key TEXT PRIMARY KEY,
        value TEXT
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_battles_start ON battles(start_time)",
    "CREATE INDEX IF NOT EXISTS idx_battles_status ON battles(status)",
    "CREATE INDEX IF NOT EXISTS idx_logs_battle ON operation_logs(battle_id)",
)


class DatabaseManager:
    """Thin transactional wrapper around a SQLite database."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._create_tables()

    # ------------------------------------------------------------------
    # infrastructure
    # ------------------------------------------------------------------
    def _create_tables(self):
        with self._lock, self._conn:
            for statement in _SCHEMA_STATEMENTS:
                self._conn.execute(statement)
            self._conn.execute(
                "INSERT OR REPLACE INTO schema_info (key, value) VALUES ('schema_version', ?)",
                (str(SCHEMA_VERSION),),
            )

    def close(self):
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None

    def _write(self, sql, params=()):
        """Execute a write statement inside a transaction; returns (lastrowid, rowcount)."""
        with self._lock, self._conn:
            cursor = self._conn.execute(sql, params)
            return cursor.lastrowid, cursor.rowcount

    def _read(self, sql, params=()):
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    # ------------------------------------------------------------------
    # players
    # ------------------------------------------------------------------
    def add_player(self, player_id, name, created_at):
        try:
            self._write(
                "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
                (player_id, name, created_at),
            )
        except sqlite3.IntegrityError:
            return False
        return True

    def list_players(self):
        return self._read(
            "SELECT player_id, name, created_at FROM players ORDER BY created_at, name"
        )

    def get_player(self, player_id):
        rows = self._read(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (player_id,),
        )
        return rows[0] if rows else None

    def count_players(self):
        return self._read("SELECT COUNT(*) AS n FROM players")[0]["n"]

    def delete_player(self, player_id):
        _, rowcount = self._write("DELETE FROM players WHERE player_id = ?", (player_id,))
        return rowcount > 0

    def player_name_map(self):
        return {row["player_id"]: row["name"] for row in self.list_players()}

    # ------------------------------------------------------------------
    # battles
    # ------------------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in VALID_GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        game_id, _ = self._write(
            "INSERT INTO battles (game_type, player1_id, player2_id, start_time, "
            "total_moves, key_move_sequence, status) VALUES (?, ?, ?, ?, 0, '', ?)",
            (game_type, player1_id, player2_id, start_time, STATUS_IN_PROGRESS),
        )
        return game_id

    def update_game_progress(self, game_id, total_moves, move_sequence):
        """Cache flush: persist the current move list of an in-progress battle."""
        self._write(
            "UPDATE battles SET total_moves = ?, key_move_sequence = ? "
            "WHERE battle_id = ? AND status = ?",
            (total_moves, move_sequence, game_id, STATUS_IN_PROGRESS),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence, result=None):
        if result is None:
            result = "draw" if winner_id is None else "win"
        self._write(
            "UPDATE battles SET end_time = ?, total_moves = ?, winner_id = ?, result = ?, "
            "key_move_sequence = ?, status = ? WHERE battle_id = ?",
            (end_time, total_moves, winner_id, result, move_sequence, STATUS_FINISHED, game_id),
        )

    def abandon_battle(self, battle_id):
        self._write(
            "UPDATE battles SET status = ? WHERE battle_id = ? AND status = ?",
            (STATUS_ABANDONED, battle_id, STATUS_IN_PROGRESS),
        )

    def abandon_unfinished_battles(self):
        _, rowcount = self._write(
            "UPDATE battles SET status = ? WHERE status = ?",
            (STATUS_ABANDONED, STATUS_IN_PROGRESS),
        )
        return rowcount

    def get_unfinished_battle(self):
        rows = self._read(
            "SELECT * FROM battles WHERE status = ? ORDER BY battle_id DESC LIMIT 1",
            (STATUS_IN_PROGRESS,),
        )
        return rows[0] if rows else None

    def get_battles(self):
        return self._read("SELECT * FROM battles ORDER BY battle_id DESC")

    def get_battle(self, battle_id):
        rows = self._read("SELECT * FROM battles WHERE battle_id = ?", (battle_id,))
        return rows[0] if rows else None

    def get_finished_battles(self, game_type=None):
        if game_type is None:
            return self._read(
                "SELECT * FROM battles WHERE status = ? ORDER BY start_time",
                (STATUS_FINISHED,),
            )
        return self._read(
            "SELECT * FROM battles WHERE status = ? AND game_type = ? ORDER BY start_time",
            (STATUS_FINISHED, game_type),
        )

    def get_battle_participants(self):
        """Return (start_time, player1_id, player2_id) tuples sorted by start time."""
        rows = self._read(
            "SELECT start_time, player1_id, player2_id FROM battles ORDER BY start_time, battle_id"
        )
        return [(row["start_time"], row["player1_id"], row["player2_id"]) for row in rows]

    # ------------------------------------------------------------------
    # operation logs and state
    # ------------------------------------------------------------------
    def add_operation_log(self, battle_id, operation_type, timestamp, details):
        self._write(
            "INSERT INTO operation_logs (battle_id, operation_type, timestamp, details) "
            "VALUES (?, ?, ?, ?)",
            (battle_id, operation_type, timestamp, details),
        )

    def get_operation_logs(self, battle_id):
        return self._read(
            "SELECT operation_type, timestamp, details FROM operation_logs "
            "WHERE battle_id = ? ORDER BY log_id",
            (battle_id,),
        )

    def set_state(self, key, value):
        self._write(
            "INSERT OR REPLACE INTO system_state (key, value) VALUES (?, ?)",
            (key, None if value is None else str(value)),
        )

    def get_state(self, key, default=None):
        rows = self._read("SELECT value FROM system_state WHERE key = ?", (key,))
        if not rows or rows[0]["value"] is None:
            return default
        return rows[0]["value"]

    def clear_all(self):
        with self._lock, self._conn:
            for table in ("operation_logs", "battles", "players", "system_state"):
                self._conn.execute(f"DELETE FROM {table}")
