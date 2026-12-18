"""SQLite persistence layer for player profiles and battle records."""
import os
import sqlite3

SCHEMA_VERSION = 1
VALID_GAME_TYPES = ("gomoku", "xiangqi")
KEY_MOVE_COUNT = 10


class DatabaseManager:
    """Owns the SQLite connection, creates tables and manages transactions."""

    def __init__(self, db_path="boardgame.db"):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self._create_tables()

    def _create_tables(self):
        statements = (
            """CREATE TABLE IF NOT EXISTS schema_info (
                   id INTEGER PRIMARY KEY CHECK (id = 1),
                   version INTEGER NOT NULL)""",
            """CREATE TABLE IF NOT EXISTS players (
                   player_id TEXT PRIMARY KEY,
                   name TEXT NOT NULL,
                   level INTEGER NOT NULL DEFAULT 1,
                   created_at REAL NOT NULL)""",
            """CREATE TABLE IF NOT EXISTS games (
                   game_id INTEGER PRIMARY KEY AUTOINCREMENT,
                   game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
                   player1_id TEXT NOT NULL,
                   player2_id TEXT NOT NULL,
                   start_time REAL NOT NULL,
                   end_time REAL,
                   total_moves INTEGER NOT NULL DEFAULT 0,
                   winner_id TEXT,
                   victory_result TEXT,
                   key_move_sequence TEXT NOT NULL DEFAULT '',
                   move_sequence TEXT NOT NULL DEFAULT '',
                   status TEXT NOT NULL DEFAULT 'in_progress')""",
        )
        with self.conn:
            for statement in statements:
                self.conn.execute(statement)
            self.conn.execute(
                "INSERT OR IGNORE INTO schema_info (id, version) VALUES (1, ?)",
                (SCHEMA_VERSION,),
            )

    # ----- low level helpers -------------------------------------------------
    def _write(self, sql, params=()):
        """Execute a write statement inside a transaction (commit or rollback)."""
        with self.conn:
            cursor = self.conn.execute(sql, params)
        return cursor

    def query(self, sql, params=()):
        cursor = self.conn.execute(sql, params)
        return [dict(row) for row in cursor.fetchall()]

    def get_schema_version(self):
        rows = self.query("SELECT version FROM schema_info WHERE id = 1")
        return rows[0]["version"] if rows else None

    def close(self):
        try:
            self.conn.close()
        except sqlite3.Error:
            pass

    # ----- battle records ----------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in VALID_GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        cursor = self._write(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, status) "
            "VALUES (?, ?, ?, ?, 'in_progress')",
            (game_type, str(player1_id), str(player2_id), float(start_time)),
        )
        return cursor.lastrowid

    def update_moves(self, game_id, total_moves, move_sequence):
        """Flush cached moves to the battle record (used every 5 moves and on exit)."""
        tokens = (move_sequence or "").split()
        self._write(
            "UPDATE games SET total_moves = ?, move_sequence = ?, key_move_sequence = ? "
            "WHERE game_id = ?",
            (int(total_moves), " ".join(tokens), " ".join(tokens[:KEY_MOVE_COUNT]), game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence,
                    victory_result=None):
        tokens = (move_sequence or "").split()
        if victory_result is None:
            victory_result = "win" if winner_id else "draw"
        self._write(
            "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, move_sequence = ?, "
            "key_move_sequence = ?, victory_result = ?, status = 'finished' WHERE game_id = ?",
            (
                winner_id,
                float(end_time),
                int(total_moves),
                " ".join(tokens),
                " ".join(tokens[:KEY_MOVE_COUNT]),
                victory_result,
                game_id,
            ),
        )

    def mark_status(self, game_id, status, end_time=None):
        self._write(
            "UPDATE games SET status = ?, end_time = COALESCE(?, end_time) WHERE game_id = ?",
            (status, end_time, game_id),
        )

    def get_game(self, game_id):
        rows = self.query("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def get_unfinished_game(self):
        rows = self.query(
            "SELECT * FROM games WHERE status = 'in_progress' ORDER BY game_id DESC LIMIT 1"
        )
        return rows[0] if rows else None

    def list_games(self):
        return self.query("SELECT * FROM games ORDER BY game_id")

    # ----- players -----------------------------------------------------------
    def insert_player(self, player_id, name, level, created_at):
        self._write(
            "INSERT INTO players (player_id, name, level, created_at) VALUES (?, ?, ?, ?)",
            (player_id, name, int(level), float(created_at)),
        )

    def get_player_row(self, player_id):
        rows = self.query("SELECT * FROM players WHERE player_id = ?", (player_id,))
        return rows[0] if rows else None

    def list_player_rows(self):
        return self.query("SELECT * FROM players ORDER BY created_at, player_id")

    def delete_player(self, player_id):
        cursor = self._write("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cursor.rowcount > 0

    def clear_all(self):
        with self.conn:
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
