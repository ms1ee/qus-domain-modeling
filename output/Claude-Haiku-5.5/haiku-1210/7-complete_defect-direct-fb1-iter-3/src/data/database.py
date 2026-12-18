"""SQLite persistence layer with automatic table creation and transactions."""
import os
import sqlite3
import time

GAME_TYPES = ("gomoku", "xiangqi")

SCHEMA = """
CREATE TABLE IF NOT EXISTS players (
    player_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS games (
    game_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
    player1_id INTEGER NOT NULL,
    player2_id INTEGER NOT NULL,
    start_time INTEGER NOT NULL,
    end_time INTEGER,
    winner_id INTEGER,
    total_moves INTEGER NOT NULL DEFAULT 0,
    move_sequence TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'ongoing',
    result_type TEXT,
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time);
CREATE INDEX IF NOT EXISTS idx_games_players ON games(player1_id, player2_id);
CREATE TABLE IF NOT EXISTS game_logs (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id INTEGER NOT NULL REFERENCES games(game_id) ON DELETE CASCADE,
    move_no INTEGER NOT NULL,
    player_id INTEGER NOT NULL,
    move_text TEXT NOT NULL,
    logged_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_logs_game ON game_logs(game_id, move_no);
"""

GAME_DETAIL_SQL = """
SELECT g.*, p1.name AS player1_name, p2.name AS player2_name
FROM games g
LEFT JOIN players p1 ON p1.player_id = g.player1_id
LEFT JOIN players p2 ON p2.player_id = g.player2_id
"""


class DatabaseManager:
    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self._conn = sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._create_tables()

    def _create_tables(self):
        self._conn.executescript(SCHEMA)
        self._conn.commit()

    def close(self):
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    # ---- low level helpers -------------------------------------------------
    def _execute(self, sql, params=()):
        """Run a single statement inside a transaction (commit or rollback)."""
        with self._conn:
            return self._conn.execute(sql, params)

    def fetch_all(self, sql, params=()):
        return self._conn.execute(sql, params).fetchall()

    def fetch_one(self, sql, params=()):
        return self._conn.execute(sql, params).fetchone()

    # ---- players -----------------------------------------------------------
    def create_player(self, name):
        """Insert a player. Returns the new player_id, or None if the name exists."""
        try:
            cursor = self._execute(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name, int(time.time())),
            )
            return cursor.lastrowid
        except sqlite3.IntegrityError:
            return None

    def get_player(self, player_id):
        row = self.fetch_one(
            "SELECT player_id, name FROM players WHERE player_id = ?", (player_id,)
        )
        return dict(row) if row else None

    def list_players(self):
        return [dict(r) for r in self.fetch_all(
            "SELECT player_id, name FROM players ORDER BY player_id")]

    def delete_player(self, player_id):
        cursor = self._execute("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cursor.rowcount > 0

    # ---- games -------------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unknown game type: {game_type}")
        cursor = self._execute(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, "
            "total_moves, move_sequence, status, created_at) "
            "VALUES (?, ?, ?, ?, 0, '', 'ongoing', ?)",
            (game_type, player1_id, player2_id, int(start_time), int(time.time())),
        )
        return cursor.lastrowid

    def append_game_logs(self, game_id, entries):
        """entries: iterable of (move_no, player_id, move_text, logged_at)."""
        rows = [(game_id,) + tuple(entry) for entry in entries]
        if not rows:
            return
        with self._conn:
            self._conn.executemany(
                "INSERT INTO game_logs (game_id, move_no, player_id, move_text, logged_at) "
                "VALUES (?, ?, ?, ?, ?)",
                rows,
            )

    def delete_game_log(self, game_id, move_no):
        """Delete log entries with move_no >= the given number (used by undo)."""
        self._execute(
            "DELETE FROM game_logs WHERE game_id = ? AND move_no >= ?",
            (game_id, move_no),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves,
                    move_sequence, result_type=None):
        if isinstance(move_sequence, (list, tuple)):
            sequence_text = " ".join(str(m) for m in move_sequence)
        else:
            sequence_text = str(move_sequence or "")
        self._execute(
            "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
            "move_sequence = ?, status = 'finished', result_type = ? "
            "WHERE game_id = ?",
            (winner_id, int(end_time), int(total_moves), sequence_text,
             result_type, game_id),
        )

    def get_game(self, game_id):
        row = self.fetch_one(GAME_DETAIL_SQL + " WHERE g.game_id = ?", (game_id,))
        return dict(row) if row else None

    def list_game_details(self):
        return [dict(r) for r in self.fetch_all(GAME_DETAIL_SQL + " ORDER BY g.game_id DESC")]

    def get_game_logs(self, game_id):
        return [dict(r) for r in self.fetch_all(
            "SELECT move_no, player_id, move_text, logged_at FROM game_logs "
            "WHERE game_id = ? ORDER BY move_no", (game_id,))]

    # ---- maintenance -------------------------------------------------------
    def clear_all(self):
        with self._conn:
            self._conn.execute("DELETE FROM game_logs")
            self._conn.execute("DELETE FROM games")
            self._conn.execute("DELETE FROM players")
            self._conn.execute("DELETE FROM sqlite_sequence")
