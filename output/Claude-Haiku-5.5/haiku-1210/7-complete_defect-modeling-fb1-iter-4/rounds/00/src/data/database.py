"""SQLite persistence layer: players, battles, operation logs, caches and system state."""
import sqlite3
import time

DEFAULT_DB_PATH = "board_game.db"

SCHEMA = """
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
    victory_result TEXT NOT NULL DEFAULT 'ongoing',
    move_sequence TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'ongoing'
);
CREATE TABLE IF NOT EXISTS operation_logs (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id INTEGER,
    operation TEXT NOT NULL,
    timestamp REAL NOT NULL,
    details TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS battle_cache (
    cache_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id INTEGER NOT NULL,
    move_count INTEGER NOT NULL,
    saved_at REAL NOT NULL,
    state_data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS system_state (
    state_id INTEGER PRIMARY KEY CHECK (state_id = 1),
    last_exit_time REAL,
    unfinished_game_id INTEGER
);
"""


class DatabaseManager:
    """Thin wrapper around sqlite3 with automatic schema creation and transactions."""

    def __init__(self, db_path=DEFAULT_DB_PATH):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        with self.conn:
            self.conn.execute(
                "INSERT OR IGNORE INTO system_state (state_id, last_exit_time, unfinished_game_id) "
                "VALUES (1, NULL, NULL)"
            )

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    # ----- helpers -----
    def _execute(self, sql, params=()):
        with self.conn:
            return self.conn.execute(sql, params)

    def _query(self, sql, params=()):
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    def _query_one(self, sql, params=()):
        rows = self._query(sql, params)
        return rows[0] if rows else None

    # ----- players -----
    def insert_player(self, player_id, name, created_at):
        try:
            self._execute(
                "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
                (player_id, name, created_at),
            )
            return True
        except sqlite3.IntegrityError:
            return False

    def get_player(self, player_id):
        return self._query_one("SELECT * FROM players WHERE player_id = ?", (player_id,))

    def get_player_by_name(self, name):
        return self._query_one("SELECT * FROM players WHERE name = ?", (name,))

    def list_players(self):
        return self._query("SELECT * FROM players ORDER BY created_at, name")

    def delete_player(self, player_id):
        cur = self._execute("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cur.rowcount > 0

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        cur = self._execute(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, status) "
            "VALUES (?, ?, ?, ?, 'ongoing')",
            (game_type, player1_id, player2_id, start_time),
        )
        return cur.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        victory = "draw" if winner_id is None else "win"
        with self.conn:
            self.conn.execute(
                "UPDATE games SET end_time = ?, total_moves = ?, winner_id = ?, "
                "victory_result = ?, move_sequence = ?, status = 'finished' WHERE game_id = ?",
                (end_time, total_moves, winner_id, victory, move_sequence, game_id),
            )
            self.conn.execute(
                "UPDATE system_state SET unfinished_game_id = NULL "
                "WHERE state_id = 1 AND unfinished_game_id = ?",
                (game_id,),
            )

    def mark_game_status(self, game_id, status):
        self._execute("UPDATE games SET status = ? WHERE game_id = ?", (status, game_id))

    def get_game(self, game_id):
        return self._query_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def list_games(self, game_type=None, status=None):
        sql = "SELECT * FROM games WHERE 1=1"
        params = []
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        if status:
            sql += " AND status = ?"
            params.append(status)
        sql += " ORDER BY game_id"
        return self._query(sql, params)

    def get_finished_games(self, game_type=None):
        return self.list_games(game_type=game_type, status="finished")

    # ----- operation logs -----
    def log_operation(self, game_id, operation, details=""):
        self._execute(
            "INSERT INTO operation_logs (game_id, operation, timestamp, details) VALUES (?, ?, ?, ?)",
            (game_id, operation, time.time(), details),
        )

    def get_operation_logs(self, game_id):
        return self._query(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    # ----- battle cache (recovery) -----
    def save_cache(self, game_id, move_count, state_data):
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO battle_cache (game_id, move_count, saved_at, state_data) VALUES (?, ?, ?, ?)",
                (game_id, move_count, time.time(), state_data),
            )
            self.conn.execute(
                "DELETE FROM battle_cache WHERE game_id = ? AND cache_id < ?",
                (game_id, cur.lastrowid),
            )

    def get_latest_cache(self, game_id):
        return self._query_one(
            "SELECT * FROM battle_cache WHERE game_id = ? ORDER BY cache_id DESC LIMIT 1",
            (game_id,),
        )

    # ----- system state -----
    def set_unfinished_game(self, game_id, last_exit_time=None):
        self._execute(
            "UPDATE system_state SET unfinished_game_id = ?, "
            "last_exit_time = COALESCE(?, last_exit_time) WHERE state_id = 1",
            (game_id, last_exit_time),
        )

    def get_unfinished_game_id(self):
        row = self._query_one("SELECT unfinished_game_id FROM system_state WHERE state_id = 1")
        return row["unfinished_game_id"] if row else None

    def get_last_exit_time(self):
        row = self._query_one("SELECT last_exit_time FROM system_state WHERE state_id = 1")
        return row["last_exit_time"] if row else None

    # ----- maintenance -----
    def clear_all(self):
        with self.conn:
            for table in ("operation_logs", "battle_cache", "games", "players"):
                self.conn.execute(f"DELETE FROM {table}")
            self.conn.execute(
                "UPDATE system_state SET last_exit_time = NULL, unfinished_game_id = NULL WHERE state_id = 1"
            )
