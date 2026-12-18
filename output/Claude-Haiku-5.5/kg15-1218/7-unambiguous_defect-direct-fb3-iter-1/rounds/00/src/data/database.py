"""SQLite data layer: schema creation, transactions and CRUD helpers."""

import os
import sqlite3
import time

GAME_TYPES = ("gomoku", "xiangqi")
STATUS_ONGOING = "ongoing"
STATUS_FINISHED = "finished"

SCHEMA = """
CREATE TABLE IF NOT EXISTS players (
    player_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS games (
    game_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_type TEXT NOT NULL,
    player1_id INTEGER NOT NULL,
    player2_id INTEGER NOT NULL,
    start_time INTEGER NOT NULL,
    end_time INTEGER,
    total_moves INTEGER NOT NULL DEFAULT 0,
    winner_id INTEGER,
    move_sequence TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'ongoing',
    result_type TEXT,
    updated_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS operation_log (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id INTEGER NOT NULL,
    operation TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '',
    created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS system_state (
    state_key TEXT PRIMARY KEY,
    state_value TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time);
CREATE INDEX IF NOT EXISTS idx_games_status ON games(status);
"""

_GAME_SELECT = """
SELECT g.*, p1.name AS player1_name, p2.name AS player2_name, w.name AS winner_name
FROM games g
LEFT JOIN players p1 ON p1.player_id = g.player1_id
LEFT JOIN players p2 ON p2.player_id = g.player2_id
LEFT JOIN players w ON w.player_id = g.winner_id
"""


class DatabaseManager:
    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    # ----- low level helpers -----
    def _write(self, sql, params=()):
        """Execute a write statement inside a transaction (commit or rollback)."""
        with self.conn:
            cursor = self.conn.execute(sql, params)
            return cursor.lastrowid, cursor.rowcount

    def query(self, sql, params=()):
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    def query_one(self, sql, params=()):
        rows = self.query(sql, params)
        return rows[0] if rows else None

    # ----- players -----
    def insert_player(self, name, created_at=None):
        ts = int(created_at if created_at is not None else time.time())
        try:
            last_id, _ = self._write(
                "INSERT INTO players (name, created_at) VALUES (?, ?)", (name, ts))
        except sqlite3.IntegrityError:
            return None
        return last_id

    def count_players(self):
        return self.query_one("SELECT COUNT(*) AS c FROM players")["c"]

    def list_players(self):
        return self.query("SELECT player_id, name, created_at FROM players ORDER BY player_id")

    def get_player(self, player_id):
        return self.query_one(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?", (player_id,))

    def delete_player(self, player_id):
        _, rowcount = self._write("DELETE FROM players WHERE player_id = ?", (player_id,))
        return rowcount > 0

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unknown game type: {game_type}")
        ts = int(start_time)
        last_id, _ = self._write(
            """INSERT INTO games (game_type, player1_id, player2_id, start_time,
               total_moves, move_sequence, status, updated_at)
               VALUES (?, ?, ?, ?, 0, '', 'ongoing', ?)""",
            (game_type, player1_id, player2_id, ts, ts))
        return last_id

    def update_game_moves(self, game_id, total_moves, move_sequence):
        self._write(
            "UPDATE games SET total_moves = ?, move_sequence = ?, updated_at = ? WHERE game_id = ?",
            (total_moves, move_sequence, int(time.time()), game_id))

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence,
                    result_type=None):
        if result_type is None:
            result_type = "win" if winner_id is not None else "draw"
        self._write(
            """UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?,
               move_sequence = ?, status = 'finished', result_type = ?, updated_at = ?
               WHERE game_id = ?""",
            (winner_id, int(end_time), total_moves, move_sequence, result_type,
             int(time.time()), game_id))

    def get_game(self, game_id):
        return self.query_one(_GAME_SELECT + " WHERE g.game_id = ?", (game_id,))

    def list_games(self, status=None, game_type=None, since=None, until=None):
        conditions = []
        params = []
        if status:
            conditions.append("g.status = ?")
            params.append(status)
        if game_type:
            conditions.append("g.game_type = ?")
            params.append(game_type)
        if since is not None:
            conditions.append("g.start_time >= ?")
            params.append(since)
        if until is not None:
            conditions.append("g.start_time <= ?")
            params.append(until)
        sql = _GAME_SELECT
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY g.game_id"
        return self.query(sql, params)

    # ----- operation log -----
    def log_operation(self, game_id, operation, detail="", created_at=None):
        ts = int(created_at if created_at is not None else time.time())
        self._write(
            "INSERT INTO operation_log (game_id, operation, detail, created_at) VALUES (?, ?, ?, ?)",
            (game_id, operation, detail, ts))

    def get_operation_log(self, game_id):
        return self.query(
            "SELECT operation, detail, created_at FROM operation_log WHERE game_id = ? ORDER BY log_id",
            (game_id,))

    # ----- system state -----
    def set_state(self, key, value):
        self._write(
            "INSERT OR REPLACE INTO system_state (state_key, state_value) VALUES (?, ?)",
            (key, str(value)))

    def get_state(self, key, default=None):
        row = self.query_one("SELECT state_value FROM system_state WHERE state_key = ?", (key,))
        return row["state_value"] if row else default

    def delete_state(self, key):
        self._write("DELETE FROM system_state WHERE state_key = ?", (key,))

    # ----- maintenance -----
    def clear_all(self):
        with self.conn:
            for table in ("operation_log", "games", "players", "system_state"):
                self.conn.execute(f"DELETE FROM {table}")
