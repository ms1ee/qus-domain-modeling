"""SQLite persistence layer: players, battles, moves, operation logs and system state."""

import os
import sqlite3


class DatabaseManager:
    """Owns the SQLite connection. Tables are created automatically on startup."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        statements = [
            """CREATE TABLE IF NOT EXISTS players (
                player_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                level INTEGER NOT NULL DEFAULT 1,
                created_at REAL NOT NULL)""",
            """CREATE TABLE IF NOT EXISTS games (
                game_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_type TEXT NOT NULL,
                player1_id TEXT NOT NULL,
                player2_id TEXT NOT NULL,
                start_time REAL NOT NULL,
                end_time REAL,
                total_moves INTEGER NOT NULL DEFAULT 0,
                winner_id TEXT,
                result TEXT,
                key_move_sequence TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'in_progress')""",
            """CREATE TABLE IF NOT EXISTS operation_logs (
                log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_id INTEGER NOT NULL,
                operation_type TEXT NOT NULL,
                description TEXT NOT NULL,
                timestamp REAL NOT NULL)""",
            """CREATE TABLE IF NOT EXISTS system_state (
                key TEXT PRIMARY KEY,
                value TEXT)""",
        ]
        with self.conn:
            for statement in statements:
                self.conn.execute(statement)

    def _execute(self, sql, params=()):
        """Run a write statement inside a transaction (commit on success, rollback on error)."""
        with self.conn:
            cursor = self.conn.execute(sql, params)
        return cursor

    def _query(self, sql, params=()):
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    def close(self):
        self.conn.close()

    # ---------- players ----------
    def add_player(self, player_id, name, level, created_at):
        self._execute(
            "INSERT INTO players (player_id, name, level, created_at) VALUES (?, ?, ?, ?)",
            (player_id, name, level, created_at),
        )

    def count_players(self):
        row = self.conn.execute("SELECT COUNT(*) AS n FROM players").fetchone()
        return row["n"]

    def get_players(self):
        return self._query("SELECT * FROM players ORDER BY created_at, rowid")

    def get_player(self, player_id):
        rows = self._query("SELECT * FROM players WHERE player_id = ?", (player_id,))
        return rows[0] if rows else None

    def player_name_exists(self, name):
        row = self.conn.execute(
            "SELECT COUNT(*) AS n FROM players WHERE name = ?", (name,)
        ).fetchone()
        return row["n"] > 0

    def remove_player(self, player_id):
        cursor = self._execute("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cursor.rowcount > 0

    # ---------- games ----------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        cursor = self._execute(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, status) "
            "VALUES (?, ?, ?, ?, 'in_progress')",
            (game_type, player1_id, player2_id, start_time),
        )
        return cursor.lastrowid

    def update_moves(self, game_id, move_sequence, total_moves):
        self._execute(
            "UPDATE games SET key_move_sequence = ?, total_moves = ? WHERE game_id = ?",
            (move_sequence, total_moves, game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence, result=None):
        if result is None:
            result = "win" if winner_id else "draw"
        self._execute(
            "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
            "key_move_sequence = ?, result = ?, status = 'finished' WHERE game_id = ?",
            (winner_id, end_time, total_moves, move_sequence, result, game_id),
        )

    def mark_abandoned(self, game_id):
        self._execute(
            "UPDATE games SET status = 'abandoned' WHERE game_id = ? AND status = 'in_progress'",
            (game_id,),
        )

    def get_game(self, game_id):
        rows = self._query("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def get_unfinished_game(self):
        rows = self._query(
            "SELECT * FROM games WHERE status = 'in_progress' ORDER BY game_id DESC LIMIT 1"
        )
        return rows[0] if rows else None

    def list_games(self, only_finished=False, game_type=None):
        sql = "SELECT * FROM games"
        clauses = []
        params = []
        if only_finished:
            clauses.append("status = 'finished'")
        if game_type:
            clauses.append("game_type = ?")
            params.append(game_type)
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY game_id"
        return self._query(sql, params)

    # ---------- operation logs ----------
    def add_operation_log(self, game_id, operation_type, description, timestamp):
        self._execute(
            "INSERT INTO operation_logs (game_id, operation_type, description, timestamp) "
            "VALUES (?, ?, ?, ?)",
            (game_id, operation_type, description, timestamp),
        )

    def get_operation_logs(self, game_id):
        return self._query(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    # ---------- system state ----------
    def set_state(self, key, value):
        self._execute(
            "INSERT OR REPLACE INTO system_state (key, value) VALUES (?, ?)",
            (key, None if value is None else str(value)),
        )

    def get_state(self, key, default=None):
        rows = self._query("SELECT value FROM system_state WHERE key = ?", (key,))
        if not rows or rows[0]["value"] is None:
            return default
        return rows[0]["value"]

    def clear_all_data(self):
        with self.conn:
            for table in ("operation_logs", "games", "players", "system_state"):
                self.conn.execute(f"DELETE FROM {table}")
