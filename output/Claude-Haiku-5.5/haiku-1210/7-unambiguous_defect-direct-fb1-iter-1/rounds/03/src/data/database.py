"""SQLite persistence layer with automatic table creation and transactions."""

import os
import sqlite3
import time

VALID_GAME_TYPES = ("gomoku", "xiangqi")


def _join_moves(move_sequence):
    if move_sequence is None:
        return ""
    if isinstance(move_sequence, (list, tuple)):
        return " ".join(str(m) for m in move_sequence)
    return str(move_sequence)


class DatabaseManager:
    """Thin wrapper around sqlite3 for players, games, logs and system state."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        statements = [
            """CREATE TABLE IF NOT EXISTS players (
                   player_id INTEGER PRIMARY KEY AUTOINCREMENT,
                   name TEXT NOT NULL UNIQUE,
                   created_at INTEGER NOT NULL)""",
            """CREATE TABLE IF NOT EXISTS games (
                   game_id INTEGER PRIMARY KEY AUTOINCREMENT,
                   game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
                   player1_id INTEGER NOT NULL,
                   player2_id INTEGER NOT NULL,
                   start_time INTEGER NOT NULL,
                   end_time INTEGER,
                   total_moves INTEGER NOT NULL DEFAULT 0,
                   winner_id INTEGER,
                   result TEXT NOT NULL DEFAULT 'ongoing',
                   move_sequence TEXT NOT NULL DEFAULT '',
                   status TEXT NOT NULL DEFAULT 'ongoing',
                   last_saved_time INTEGER)""",
            """CREATE TABLE IF NOT EXISTS operation_logs (
                   log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                   game_id INTEGER NOT NULL,
                   timestamp INTEGER NOT NULL,
                   action TEXT NOT NULL,
                   detail TEXT)""",
            """CREATE TABLE IF NOT EXISTS system_state (
                   key TEXT PRIMARY KEY,
                   value TEXT)""",
        ]
        with self.conn:
            for statement in statements:
                self.conn.execute(statement)

    # ------------------------------------------------------------------ #
    # Players
    # ------------------------------------------------------------------ #
    def insert_player(self, name, created_at=None):
        """Insert a player; returns the new player_id or None if the name is taken."""
        try:
            with self.conn:
                cur = self.conn.execute(
                    "INSERT INTO players(name, created_at) VALUES (?, ?)",
                    (name, int(created_at or time.time())),
                )
            return cur.lastrowid
        except sqlite3.IntegrityError:
            return None

    def list_players(self):
        rows = self.conn.execute(
            "SELECT player_id, name FROM players ORDER BY player_id").fetchall()
        return [dict(r) for r in rows]

    def get_player(self, player_id):
        row = self.conn.execute(
            "SELECT player_id, name FROM players WHERE player_id = ?", (player_id,)).fetchone()
        return dict(row) if row else None

    def count_players(self):
        return self.conn.execute("SELECT COUNT(*) FROM players").fetchone()[0]

    def delete_player(self, player_id):
        with self.conn:
            cur = self.conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cur.rowcount > 0

    def has_ongoing_game(self, player_id):
        row = self.conn.execute(
            "SELECT 1 FROM games WHERE status = 'ongoing' AND (player1_id = ? OR player2_id = ?) LIMIT 1",
            (player_id, player_id),
        ).fetchone()
        return row is not None

    # ------------------------------------------------------------------ #
    # Games
    # ------------------------------------------------------------------ #
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in VALID_GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        with self.conn:
            cur = self.conn.execute(
                """INSERT INTO games(game_type, player1_id, player2_id, start_time,
                                     total_moves, result, move_sequence, status, last_saved_time)
                   VALUES (?, ?, ?, ?, 0, 'ongoing', '', 'ongoing', ?)""",
                (game_type, player1_id, player2_id, int(start_time), int(start_time)),
            )
        return cur.lastrowid

    def save_progress(self, game_id, move_sequence, timestamp=None):
        """Cache the current move sequence of an unfinished game."""
        seq = _join_moves(move_sequence)
        total = len(seq.split()) if seq else 0
        with self.conn:
            self.conn.execute(
                """UPDATE games SET move_sequence = ?, total_moves = ?, last_saved_time = ?
                   WHERE game_id = ? AND status = 'ongoing'""",
                (seq, total, int(timestamp or time.time()), game_id),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence, result=None):
        seq = _join_moves(move_sequence)
        if result is None:
            result = "draw" if winner_id is None else "win"
        with self.conn:
            self.conn.execute(
                """UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, move_sequence = ?,
                                    result = ?, status = 'finished', last_saved_time = ?
                   WHERE game_id = ?""",
                (winner_id, int(end_time), int(total_moves), seq, result, int(end_time), game_id),
            )

    def get_game(self, game_id):
        row = self.conn.execute("SELECT * FROM games WHERE game_id = ?", (game_id,)).fetchone()
        return dict(row) if row else None

    def list_games(self, status=None):
        if status:
            rows = self.conn.execute(
                "SELECT * FROM games WHERE status = ? ORDER BY game_id", (status,)).fetchall()
        else:
            rows = self.conn.execute("SELECT * FROM games ORDER BY game_id DESC").fetchall()
        return [dict(r) for r in rows]

    def get_unfinished_games(self):
        return self.list_games("ongoing")

    # ------------------------------------------------------------------ #
    # Operation logs and system state
    # ------------------------------------------------------------------ #
    def add_operation_log(self, game_id, action, detail="", timestamp=None):
        with self.conn:
            self.conn.execute(
                "INSERT INTO operation_logs(game_id, timestamp, action, detail) VALUES (?, ?, ?, ?)",
                (game_id, int(timestamp or time.time()), action, detail),
            )

    def get_operation_logs(self, game_id):
        rows = self.conn.execute(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)).fetchall()
        return [dict(r) for r in rows]

    def set_state(self, key, value):
        with self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO system_state(key, value) VALUES (?, ?)", (key, str(value)))

    def get_state(self, key, default=None):
        row = self.conn.execute("SELECT value FROM system_state WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default

    def clear_all_data(self):
        with self.conn:
            for table in ("operation_logs", "games", "players", "system_state"):
                self.conn.execute(f"DELETE FROM {table}")

    def close(self):
        self.conn.close()
