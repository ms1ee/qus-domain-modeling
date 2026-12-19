"""SQLite persistence layer with automatic table creation and transactions."""

import os
import sqlite3
import time

GAME_TYPES = ("gomoku", "xiangqi")
KEY_MOVE_COUNT = 10
STATUS_IN_PROGRESS = "in_progress"
STATUS_FINISHED = "finished"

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
        victory_result TEXT,
        key_move_sequence TEXT NOT NULL DEFAULT '',
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'in_progress',
        forfeited INTEGER NOT NULL DEFAULT 0
    )""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        action TEXT NOT NULL,
        timestamp REAL NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        FOREIGN KEY (game_id) REFERENCES games(game_id) ON DELETE CASCADE
    )""",
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
    "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
)


class DatabaseManager:
    """Owns the SQLite connection and exposes persistence operations."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        with self.conn:
            for statement in SCHEMA_STATEMENTS:
                self.conn.execute(statement)

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    # ----- helpers -----
    def _run(self, sql, params=()):
        with self.conn:
            return self.conn.execute(sql, params)

    def _fetch_all(self, sql, params=()):
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    def _fetch_one(self, sql, params=()):
        row = self.conn.execute(sql, params).fetchone()
        return dict(row) if row is not None else None

    @staticmethod
    def _sequence_text(move_sequence):
        if move_sequence is None:
            return ""
        if isinstance(move_sequence, (list, tuple)):
            return " ".join(str(item) for item in move_sequence)
        return str(move_sequence)

    # ----- battle records -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        with self.conn:
            cursor = self.conn.execute(
                "INSERT INTO games (game_type, player1_id, player2_id, start_time, status) "
                "VALUES (?, ?, ?, ?, ?)",
                (game_type, player1_id, player2_id, float(start_time), STATUS_IN_PROGRESS),
            )
        return cursor.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        sequence = self._sequence_text(move_sequence)
        key_sequence = " ".join(sequence.split()[:KEY_MOVE_COUNT])
        result = "draw" if winner_id is None else "win"
        self._run(
            "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, move_sequence = ?, "
            "key_move_sequence = ?, victory_result = ?, status = ? WHERE game_id = ?",
            (winner_id, float(end_time), int(total_moves), sequence, key_sequence,
             result, STATUS_FINISHED, game_id),
        )

    def set_victory_detail(self, game_id, detail, forfeited=False):
        self._run(
            "UPDATE games SET victory_result = ?, forfeited = ? WHERE game_id = ?",
            (detail, 1 if forfeited else 0, game_id),
        )

    def update_progress(self, game_id, total_moves, move_sequence):
        """Flush cached progress of an unfinished battle (used for recovery)."""
        sequence = self._sequence_text(move_sequence)
        key_sequence = " ".join(sequence.split()[:KEY_MOVE_COUNT])
        self._run(
            "UPDATE games SET total_moves = ?, move_sequence = ?, key_move_sequence = ? "
            "WHERE game_id = ?",
            (int(total_moves), sequence, key_sequence, game_id),
        )

    def get_game(self, game_id):
        return self._fetch_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def list_games(self, status=None, game_type=None):
        clauses = []
        params = []
        if status:
            clauses.append("status = ?")
            params.append(status)
        if game_type:
            clauses.append("game_type = ?")
            params.append(game_type)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        return self._fetch_all(f"SELECT * FROM games{where} ORDER BY game_id", params)

    def list_unfinished_games(self):
        return self.list_games(status=STATUS_IN_PROGRESS)

    # ----- operation logs -----
    def add_operation_log(self, game_id, action, description="", timestamp=None):
        self._run(
            "INSERT INTO operation_logs (game_id, action, timestamp, description) VALUES (?, ?, ?, ?)",
            (game_id, action, float(timestamp if timestamp is not None else time.time()), description),
        )

    def get_operation_logs(self, game_id):
        return self._fetch_all(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    # ----- players -----
    def create_player(self, player_id, name, created_at):
        self._run(
            "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
            (player_id, name, float(created_at)),
        )

    def delete_player(self, player_id):
        cursor = self._run("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cursor.rowcount > 0

    def get_player(self, player_id):
        return self._fetch_one("SELECT * FROM players WHERE player_id = ?", (player_id,))

    def list_players(self):
        return self._fetch_all("SELECT * FROM players ORDER BY created_at, player_id")

    def count_players(self):
        row = self._fetch_one("SELECT COUNT(*) AS total FROM players")
        return int(row["total"]) if row else 0

    def name_exists(self, name):
        return self._fetch_one("SELECT 1 AS found FROM players WHERE name = ?", (name,)) is not None

    def get_player_names(self):
        return {row["player_id"]: row["name"] for row in self.list_players()}

    # ----- maintenance -----
    def clear_all(self):
        with self.conn:
            self.conn.execute("DELETE FROM operation_logs")
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
