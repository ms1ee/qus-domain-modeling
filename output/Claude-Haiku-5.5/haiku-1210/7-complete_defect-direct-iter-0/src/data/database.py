"""SQLite data access layer with automatic table creation and transactions."""

import sqlite3
import time

GAME_TYPES = ("gomoku", "xiangqi")

SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS players (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        created_at INTEGER NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS games (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
        player1_id INTEGER NOT NULL REFERENCES players(id),
        player2_id INTEGER NOT NULL REFERENCES players(id),
        start_time INTEGER NOT NULL,
        end_time INTEGER,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id INTEGER REFERENCES players(id),
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'ongoing',
        result_type TEXT,
        created_at INTEGER NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL REFERENCES games(id),
        timestamp INTEGER NOT NULL,
        action TEXT NOT NULL,
        detail TEXT NOT NULL DEFAULT ''
    )""",
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
    "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
)


class DatabaseManager:
    """Owns the SQLite connection and exposes battle record operations."""

    def __init__(self, db_path):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self._create_tables()

    def _create_tables(self):
        with self.conn:
            for statement in SCHEMA_STATEMENTS:
                self.conn.execute(statement)

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    # ------------------------------------------------------------------
    # Generic helpers (each write runs in its own transaction)
    # ------------------------------------------------------------------
    def execute_write(self, sql, params=()):
        with self.conn:
            cursor = self.conn.execute(sql, params)
            return cursor.lastrowid

    def fetch_all(self, sql, params=()):
        return self.conn.execute(sql, params).fetchall()

    def fetch_one(self, sql, params=()):
        return self.conn.execute(sql, params).fetchone()

    # ------------------------------------------------------------------
    # Players
    # ------------------------------------------------------------------
    def create_player(self, name, created_at=None):
        """Insert a player. Returns the new id, or None if the name already exists."""
        if created_at is None:
            created_at = int(time.time())
        try:
            return self.execute_write(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name, created_at),
            )
        except sqlite3.IntegrityError:
            return None

    def list_players(self):
        return self.fetch_all("SELECT id, name, created_at FROM players ORDER BY id")

    def get_player_row(self, player_id):
        return self.fetch_one(
            "SELECT id, name, created_at FROM players WHERE id = ?", (player_id,)
        )

    def delete_player(self, player_id):
        """Delete a player together with the games and logs they participated in."""
        with self.conn:
            found = self.conn.execute(
                "SELECT 1 FROM players WHERE id = ?", (player_id,)
            ).fetchone()
            if found is None:
                return False
            self.conn.execute(
                "DELETE FROM operation_logs WHERE game_id IN "
                "(SELECT id FROM games WHERE player1_id = ? OR player2_id = ?)",
                (player_id, player_id),
            )
            self.conn.execute(
                "DELETE FROM games WHERE player1_id = ? OR player2_id = ?",
                (player_id, player_id),
            )
            self.conn.execute("DELETE FROM players WHERE id = ?", (player_id,))
        return True

    # ------------------------------------------------------------------
    # Games
    # ------------------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Create an ongoing game record and return its game_id."""
        if game_type not in GAME_TYPES:
            raise ValueError(f"unknown game type: {game_type}")
        return self.execute_write(
            """INSERT INTO games (game_type, player1_id, player2_id, start_time,
                   end_time, total_moves, winner_id, move_sequence, status,
                   result_type, created_at)
               VALUES (?, ?, ?, ?, NULL, 0, NULL, '', 'ongoing', NULL, ?)""",
            (game_type, player1_id, player2_id, start_time, int(time.time())),
        )

    def update_progress(self, game_id, total_moves, move_sequence):
        """Cache the current move list of an ongoing game (used for recovery)."""
        self.execute_write(
            "UPDATE games SET total_moves = ?, move_sequence = ? WHERE id = ?",
            (total_moves, move_sequence, game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence,
                    result_type=None):
        """Mark a game as finished. winner_id None means a draw."""
        if result_type is None:
            result_type = "draw" if winner_id is None else "win"
        self.execute_write(
            """UPDATE games
               SET winner_id = ?, end_time = ?, total_moves = ?, move_sequence = ?,
                   status = 'finished', result_type = ?
               WHERE id = ?""",
            (winner_id, end_time, total_moves, move_sequence, result_type, game_id),
        )

    def get_ongoing_games(self):
        return self.fetch_all(
            """SELECT g.*, p1.name AS player1_name, p2.name AS player2_name
               FROM games g
               JOIN players p1 ON p1.id = g.player1_id
               JOIN players p2 ON p2.id = g.player2_id
               WHERE g.status = 'ongoing'
               ORDER BY g.start_time, g.id"""
        )

    def get_game(self, game_id):
        return self.fetch_one(
            """SELECT g.*, p1.name AS player1_name, p2.name AS player2_name,
                      w.name AS winner_name
               FROM games g
               JOIN players p1 ON p1.id = g.player1_id
               JOIN players p2 ON p2.id = g.player2_id
               LEFT JOIN players w ON w.id = g.winner_id
               WHERE g.id = ?""",
            (game_id,),
        )

    def list_games(self):
        return self.fetch_all(
            """SELECT g.*, p1.name AS player1_name, p2.name AS player2_name,
                      w.name AS winner_name
               FROM games g
               JOIN players p1 ON p1.id = g.player1_id
               JOIN players p2 ON p2.id = g.player2_id
               LEFT JOIN players w ON w.id = g.winner_id
               ORDER BY g.start_time, g.id"""
        )

    # ------------------------------------------------------------------
    # Operation logs
    # ------------------------------------------------------------------
    def add_operation_log(self, game_id, action, detail=""):
        self.execute_write(
            "INSERT INTO operation_logs (game_id, timestamp, action, detail) "
            "VALUES (?, ?, ?, ?)",
            (game_id, int(time.time()), action, detail),
        )

    def get_operation_logs(self, game_id):
        return self.fetch_all(
            "SELECT timestamp, action, detail FROM operation_logs "
            "WHERE game_id = ? ORDER BY id",
            (game_id,),
        )

    # ------------------------------------------------------------------
    # System
    # ------------------------------------------------------------------
    def clear_all(self):
        """Delete every player, game and log record."""
        with self.conn:
            self.conn.execute("DELETE FROM operation_logs")
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
