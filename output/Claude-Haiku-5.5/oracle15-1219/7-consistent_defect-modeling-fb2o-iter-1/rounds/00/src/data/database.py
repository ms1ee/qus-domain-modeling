"""SQLite persistence layer for players, battles and operation logs."""
import os
import sqlite3

GAME_TYPES = ("gomoku", "xiangqi")

SCHEMA = """
CREATE TABLE IF NOT EXISTS players (
    player_id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    created_at INTEGER NOT NULL,
    skill_level INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS games (
    game_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_type TEXT NOT NULL,
    player1_id TEXT NOT NULL,
    player2_id TEXT NOT NULL,
    start_time INTEGER NOT NULL,
    end_time INTEGER,
    winner_id TEXT,
    total_moves INTEGER NOT NULL DEFAULT 0,
    move_sequence TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'ongoing',
    result TEXT
);
CREATE TABLE IF NOT EXISTS operation_logs (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id INTEGER NOT NULL,
    timestamp INTEGER NOT NULL,
    operation_type TEXT NOT NULL,
    detail TEXT
);
"""


class DatabaseManager:
    """Owns the SQLite connection and exposes battle/player persistence."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self):
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def _write(self, sql, params=()):
        """Execute a write statement inside a transaction; returns the cursor."""
        with self.conn:
            cursor = self.conn.execute(sql, params)
        return cursor

    def _query(self, sql, params=()):
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    def close(self):
        self.conn.close()

    # ----- battles -------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Insert a new ongoing battle and return its game_id."""
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        cursor = self._write(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, status) "
            "VALUES (?, ?, ?, ?, 'ongoing')",
            (game_type, str(player1_id), str(player2_id), int(start_time)),
        )
        return cursor.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        """Mark a battle finished. winner_id None means a draw."""
        result = "draw" if winner_id is None else "win"
        self._write(
            "UPDATE games SET status = 'finished', winner_id = ?, end_time = ?, "
            "total_moves = ?, move_sequence = ?, result = ? WHERE game_id = ?",
            (None if winner_id is None else str(winner_id), int(end_time),
             int(total_moves), move_sequence, result, int(game_id)),
        )

    def update_game_progress(self, game_id, total_moves, move_sequence):
        """Persist the in-progress move list (used by the move cache)."""
        self._write(
            "UPDATE games SET total_moves = ?, move_sequence = ? WHERE game_id = ?",
            (int(total_moves), move_sequence, int(game_id)),
        )

    def get_game(self, game_id):
        rows = self._query("SELECT * FROM games WHERE game_id = ?", (int(game_id),))
        return rows[0] if rows else None

    def get_unfinished_game(self):
        """Return the most recent ongoing battle, or None."""
        rows = self._query(
            "SELECT * FROM games WHERE status = 'ongoing' ORDER BY game_id DESC LIMIT 1"
        )
        return rows[0] if rows else None

    def list_games(self, finished_only=False):
        sql = "SELECT * FROM games"
        if finished_only:
            sql += " WHERE status = 'finished'"
        sql += " ORDER BY game_id"
        return self._query(sql)

    # ----- operation logs ------------------------------------------------
    def add_operation_log(self, game_id, operation_type, detail=""):
        import time
        self._write(
            "INSERT INTO operation_logs (game_id, timestamp, operation_type, detail) "
            "VALUES (?, ?, ?, ?)",
            (int(game_id), int(time.time()), operation_type, detail),
        )

    def list_operation_logs(self, game_id):
        return self._query(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id",
            (int(game_id),),
        )

    # ----- players -------------------------------------------------------
    def insert_player(self, player_id, name, created_at):
        self._write(
            "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
            (player_id, name, int(created_at)),
        )

    def list_players(self):
        return self._query("SELECT * FROM players ORDER BY player_id")

    def get_player(self, player_id):
        rows = self._query("SELECT * FROM players WHERE player_id = ?", (str(player_id),))
        return rows[0] if rows else None

    def get_player_by_name(self, name):
        rows = self._query("SELECT * FROM players WHERE name = ?", (name,))
        return rows[0] if rows else None

    def delete_player(self, player_id):
        cursor = self._write("DELETE FROM players WHERE player_id = ?", (str(player_id),))
        return cursor.rowcount > 0

    def next_player_id(self):
        numbers = []
        for row in self._query("SELECT player_id FROM players"):
            pid = row["player_id"]
            if pid[:1] == "P" and pid[1:].isdigit():
                numbers.append(int(pid[1:]))
        return f"P{max(numbers, default=0) + 1:03d}"

    # ----- maintenance ---------------------------------------------------
    def clear_all_data(self):
        with self.conn:
            self.conn.execute("DELETE FROM operation_logs")
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
