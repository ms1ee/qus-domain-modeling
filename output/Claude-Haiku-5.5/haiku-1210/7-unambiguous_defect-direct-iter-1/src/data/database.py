"""SQLite data access layer with automatic table creation and transactions."""
import os
import sqlite3
import time

GAME_TYPES = ("gomoku", "xiangqi")

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS players (
        player_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        created_at INTEGER NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS games (
        game_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
        player1_id INTEGER NOT NULL,
        player2_id INTEGER NOT NULL,
        start_time INTEGER NOT NULL,
        end_time INTEGER,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id INTEGER,
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'ongoing',
        result TEXT,
        last_saved_at INTEGER
    )""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        timestamp INTEGER NOT NULL,
        action TEXT NOT NULL,
        detail TEXT
    )""",
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
    "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
]


class DatabaseManager:
    """Manages the SQLite connection and all persistence operations."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        with self.conn:
            for statement in SCHEMA:
                self.conn.execute(statement)

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    # ----- generic helpers -------------------------------------------------
    def _write(self, sql, params=()):
        with self.conn:  # commits on success, rolls back on error
            cursor = self.conn.execute(sql, params)
        return cursor

    def fetch_all(self, sql, params=()):
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    def fetch_one(self, sql, params=()):
        row = self.conn.execute(sql, params).fetchone()
        return dict(row) if row is not None else None

    # ----- players -----------------------------------------------------------
    def create_player(self, name):
        cursor = self._write(
            "INSERT INTO players (name, created_at) VALUES (?, ?)",
            (name, int(time.time())),
        )
        return cursor.lastrowid

    def get_players(self):
        return self.fetch_all("SELECT player_id, name, created_at FROM players ORDER BY player_id")

    def get_player(self, player_id):
        return self.fetch_one(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?", (player_id,)
        )

    def count_players(self):
        row = self.fetch_one("SELECT COUNT(*) AS cnt FROM players")
        return row["cnt"] if row else 0

    def delete_player(self, player_id):
        cursor = self._write("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cursor.rowcount > 0

    # ----- games -------------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError("unsupported game type: %r" % (game_type,))
        cursor = self._write(
            """INSERT INTO games (game_type, player1_id, player2_id, start_time,
                                  total_moves, move_sequence, status, last_saved_at)
               VALUES (?, ?, ?, ?, 0, '', 'ongoing', ?)""",
            (game_type, player1_id, player2_id, int(start_time), int(start_time)),
        )
        return cursor.lastrowid

    def update_game_progress(self, game_id, total_moves, move_sequence, timestamp=None):
        if timestamp is None:
            timestamp = int(time.time())
        self._write(
            """UPDATE games SET total_moves = ?, move_sequence = ?, last_saved_at = ?
               WHERE game_id = ?""",
            (int(total_moves), move_sequence, int(timestamp), game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        result = "draw" if winner_id is None else "win"
        self._write(
            """UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?,
                                move_sequence = ?, status = 'finished', result = ?,
                                last_saved_at = ?
               WHERE game_id = ?""",
            (winner_id, int(end_time), int(total_moves), move_sequence, result,
             int(end_time), game_id),
        )

    def get_game(self, game_id):
        return self.fetch_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def get_games(self, limit=None):
        sql = "SELECT * FROM games ORDER BY start_time DESC, game_id DESC"
        params = ()
        if limit:
            sql += " LIMIT ?"
            params = (int(limit),)
        return self.fetch_all(sql, params)

    def get_ongoing_games(self):
        return self.fetch_all(
            "SELECT * FROM games WHERE status = 'ongoing' ORDER BY start_time DESC, game_id DESC"
        )

    def recover_unfinished_games(self):
        """Return unfinished battles left behind by an abnormal exit (data recovery)."""
        return self.get_ongoing_games()

    # ----- operation logs ----------------------------------------------------
    def append_log(self, game_id, action, detail=""):
        self._write(
            "INSERT INTO operation_logs (game_id, timestamp, action, detail) VALUES (?, ?, ?, ?)",
            (game_id, int(time.time()), action, detail),
        )

    def get_logs(self, game_id):
        return self.fetch_all(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    # ----- maintenance -------------------------------------------------------
    def clear_all(self):
        with self.conn:
            for table in ("operation_logs", "games", "players"):
                self.conn.execute("DELETE FROM %s" % table)
