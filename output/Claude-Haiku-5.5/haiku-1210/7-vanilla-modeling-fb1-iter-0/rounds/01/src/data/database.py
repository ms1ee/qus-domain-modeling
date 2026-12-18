"""SQLite persistence layer for players, battles, snapshots and operation logs."""

import sqlite3
from contextlib import contextmanager

VALID_GAME_TYPES = ("gomoku", "xiangqi")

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
        end_reason TEXT,
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'in_progress'
    )""",
    """CREATE TABLE IF NOT EXISTS snapshots (
        snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        move_count INTEGER NOT NULL,
        saved_at REAL NOT NULL,
        state_data TEXT NOT NULL,
        FOREIGN KEY (game_id) REFERENCES games (game_id)
    )""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER,
        operation_type TEXT NOT NULL,
        timestamp REAL NOT NULL,
        details TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS system_state (
        key TEXT PRIMARY KEY,
        value TEXT
    )""",
)


class DatabaseManager:
    """Owns the SQLite connection and exposes typed persistence operations."""

    def __init__(self, db_path="board_game.db"):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.create_tables()

    @contextmanager
    def _transaction(self):
        """Run a block inside a transaction: commit on success, rollback on error."""
        cur = self.conn.cursor()
        try:
            yield cur
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise
        finally:
            cur.close()

    def create_tables(self):
        """Create all tables if they do not exist yet."""
        with self._transaction() as cur:
            for statement in SCHEMA_STATEMENTS:
                cur.execute(statement)

    def close(self):
        self.conn.close()

    def query(self, sql, params=()):
        """Execute a read query and return all rows."""
        with self._transaction() as cur:
            cur.execute(sql, tuple(params))
            return cur.fetchall()

    # ----- players -------------------------------------------------------
    def create_player(self, player_id, name, created_at):
        with self._transaction() as cur:
            cur.execute(
                "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
                (player_id, name, created_at),
            )

    def delete_player(self, player_id):
        with self._transaction() as cur:
            cur.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cur.rowcount > 0

    def list_players(self):
        return self.query("SELECT * FROM players ORDER BY created_at, name")

    def get_player(self, player_id):
        rows = self.query("SELECT * FROM players WHERE player_id = ?", (player_id,))
        return rows[0] if rows else None

    def count_players(self):
        return self.query("SELECT COUNT(*) AS n FROM players")[0]["n"]

    # ----- games ---------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Insert an in-progress battle record and return its game_id."""
        if game_type not in VALID_GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        with self._transaction() as cur:
            cur.execute(
                "INSERT INTO games (game_type, player1_id, player2_id, start_time, status) "
                "VALUES (?, ?, ?, ?, 'in_progress')",
                (game_type, player1_id, player2_id, start_time),
            )
            return cur.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence,
                    end_reason=None, status="finished"):
        """Mark a battle as finished (or aborted) and store its final data."""
        with self._transaction() as cur:
            cur.execute(
                "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
                "move_sequence = ?, end_reason = ?, status = ? WHERE game_id = ?",
                (winner_id, end_time, total_moves, move_sequence, end_reason, status, game_id),
            )

    def get_game(self, game_id):
        rows = self.query("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def get_unfinished_games(self):
        return self.query(
            "SELECT * FROM games WHERE status = 'in_progress' ORDER BY start_time DESC"
        )

    def get_history(self):
        return self.query("SELECT * FROM games ORDER BY start_time DESC, game_id DESC")

    # ----- snapshots and logs -------------------------------------------
    def save_snapshot(self, game_id, move_count, state_data, saved_at):
        with self._transaction() as cur:
            cur.execute(
                "INSERT INTO snapshots (game_id, move_count, saved_at, state_data) "
                "VALUES (?, ?, ?, ?)",
                (game_id, move_count, saved_at, state_data),
            )

    def get_latest_snapshot(self, game_id):
        rows = self.query(
            "SELECT * FROM snapshots WHERE game_id = ? ORDER BY snapshot_id DESC LIMIT 1",
            (game_id,),
        )
        return rows[0] if rows else None

    def add_operation_log(self, game_id, operation_type, timestamp, details=""):
        with self._transaction() as cur:
            cur.execute(
                "INSERT INTO operation_logs (game_id, operation_type, timestamp, details) "
                "VALUES (?, ?, ?, ?)",
                (game_id, operation_type, timestamp, details),
            )

    def get_operation_logs(self, game_id):
        return self.query(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    # ----- system state -------------------------------------------------
    def set_state(self, key, value):
        with self._transaction() as cur:
            cur.execute(
                "INSERT INTO system_state (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, str(value)),
            )

    def get_state(self, key):
        rows = self.query("SELECT value FROM system_state WHERE key = ?", (key,))
        return rows[0]["value"] if rows else None

    def clear_all_data(self):
        """Delete every record, returning the database to its default state."""
        with self._transaction() as cur:
            for table in ("snapshots", "operation_logs", "games", "players", "system_state"):
                cur.execute(f"DELETE FROM {table}")
