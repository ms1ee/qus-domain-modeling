"""SQLite persistence layer for players, battles and operation logs."""

import sqlite3
import time

GAME_TYPES = ("gomoku", "xiangqi")
KEY_MOVE_COUNT = 10

SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS players (
        player_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        created_at REAL NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS games (
        game_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL,
        player1_id INTEGER NOT NULL,
        player2_id INTEGER NOT NULL,
        start_time REAL NOT NULL,
        end_time REAL,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id INTEGER,
        victory_result TEXT,
        key_move_sequence TEXT,
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'in_progress'
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER,
        operation TEXT NOT NULL,
        timestamp REAL NOT NULL,
        details TEXT
    )
    """,
)

_GAME_QUERY = """
SELECT g.*,
       p1.name AS player1_name,
       p2.name AS player2_name,
       w.name AS winner_name
FROM games g
LEFT JOIN players p1 ON p1.player_id = g.player1_id
LEFT JOIN players p2 ON p2.player_id = g.player2_id
LEFT JOIN players w ON w.player_id = g.winner_id
"""


class DatabaseManager:
    """Owns the SQLite connection and exposes transactional helpers."""

    def __init__(self, db_path):
        self.db_path = db_path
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

    def _write(self, sql, params=()):
        """Execute a write statement inside a transaction (commit or rollback)."""
        with self.conn:
            cursor = self.conn.execute(sql, params)
        return cursor

    def fetch_all(self, sql, params=()):
        cursor = self.conn.execute(sql, params)
        return [dict(row) for row in cursor.fetchall()]

    def fetch_one(self, sql, params=()):
        cursor = self.conn.execute(sql, params)
        row = cursor.fetchone()
        return dict(row) if row is not None else None

    # ----- battles -------------------------------------------------------

    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError("unsupported game type: %s" % game_type)
        cursor = self._write(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, status) "
            "VALUES (?, ?, ?, ?, 'in_progress')",
            (game_type, player1_id, player2_id, start_time),
        )
        return cursor.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        move_sequence = move_sequence or ""
        key_moves = " ".join(move_sequence.split()[:KEY_MOVE_COUNT])
        victory = "win" if winner_id is not None else "draw"
        self._write(
            "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
            "move_sequence = ?, key_move_sequence = ?, victory_result = ?, "
            "status = 'finished' WHERE game_id = ?",
            (winner_id, end_time, total_moves, move_sequence, key_moves, victory, game_id),
        )

    def save_progress(self, game_id, total_moves, move_sequence):
        """Flush the in-memory move cache of an unfinished battle."""
        self._write(
            "UPDATE games SET total_moves = ?, move_sequence = ? WHERE game_id = ?",
            (total_moves, move_sequence or "", game_id),
        )

    def abandon_game(self, game_id):
        self._write(
            "UPDATE games SET status = 'interrupted' WHERE game_id = ?", (game_id,)
        )

    def get_game(self, game_id):
        return self.fetch_one(_GAME_QUERY + " WHERE g.game_id = ?", (game_id,))

    def get_unfinished_games(self):
        return self.fetch_all(
            _GAME_QUERY + " WHERE g.status = 'in_progress' ORDER BY g.start_time DESC"
        )

    def list_games(self):
        return self.fetch_all(_GAME_QUERY + " ORDER BY g.game_id DESC")

    # ----- operation logs -------------------------------------------------

    def add_operation_log(self, game_id, operation, details=""):
        self._write(
            "INSERT INTO operation_logs (game_id, operation, timestamp, details) "
            "VALUES (?, ?, ?, ?)",
            (game_id, operation, time.time(), details),
        )

    def get_operation_logs(self, game_id):
        return self.fetch_all(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id",
            (game_id,),
        )

    # ----- players --------------------------------------------------------

    def create_player_record(self, name, created_at=None):
        try:
            cursor = self._write(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name, created_at if created_at is not None else time.time()),
            )
        except sqlite3.IntegrityError:
            return None
        return cursor.lastrowid

    def list_players(self):
        return self.fetch_all(
            "SELECT player_id, name, created_at FROM players ORDER BY player_id"
        )

    def get_player(self, player_id):
        return self.fetch_one(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (player_id,),
        )

    def count_players(self):
        row = self.fetch_one("SELECT COUNT(*) AS cnt FROM players")
        return int(row["cnt"]) if row else 0

    def delete_player(self, player_id):
        cursor = self._write("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cursor.rowcount > 0

    # ----- maintenance ----------------------------------------------------

    def clear_all(self):
        with self.conn:
            self.conn.execute("DELETE FROM operation_logs")
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
