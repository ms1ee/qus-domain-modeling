"""SQLite persistence layer for players, battle records and operation logs."""

import os
import sqlite3


class DatabaseManager:
    """Owns the SQLite connection, creates tables automatically and manages transactions."""

    GAME_TYPES = ("gomoku", "xiangqi")
    STATUS_ONGOING = "ongoing"
    STATUS_FINISHED = "finished"
    STATUS_ABANDONED = "abandoned"
    KEY_MOVE_COUNT = 10

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.create_tables()

    def create_tables(self):
        """Create all tables if they do not exist yet."""
        statements = [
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
                   result TEXT,
                   status TEXT NOT NULL DEFAULT 'ongoing',
                   move_sequence TEXT NOT NULL DEFAULT '',
                   key_move_sequence TEXT NOT NULL DEFAULT ''
               )""",
            """CREATE TABLE IF NOT EXISTS operation_logs (
                   log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                   game_id INTEGER,
                   operation_type TEXT NOT NULL,
                   timestamp REAL NOT NULL,
                   details TEXT NOT NULL DEFAULT ''
               )""",
            "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
            "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
        ]
        with self.conn:
            for statement in statements:
                self.conn.execute(statement)

    def _write(self, sql, params=()):
        """Execute a write statement inside a transaction (commit or rollback)."""
        with self.conn:
            return self.conn.execute(sql, params)

    def _read(self, sql, params=()):
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    def close(self):
        try:
            self.conn.close()
        except sqlite3.Error:
            pass

    @classmethod
    def _key_sequence(cls, move_sequence):
        return " ".join(move_sequence.split()[:cls.KEY_MOVE_COUNT])

    # ----- players -----
    def add_player(self, player_id, name, created_at):
        try:
            self._write(
                "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
                (player_id, name, created_at),
            )
        except sqlite3.IntegrityError:
            return False
        return True

    def delete_player(self, player_id):
        cursor = self._write("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cursor.rowcount > 0

    def get_player(self, player_id):
        rows = self._read("SELECT * FROM players WHERE player_id = ?", (player_id,))
        return rows[0] if rows else None

    def get_player_by_name(self, name):
        rows = self._read("SELECT * FROM players WHERE name = ?", (name,))
        return rows[0] if rows else None

    def list_players(self):
        return self._read("SELECT * FROM players ORDER BY player_id")

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Insert a new ongoing battle and return its game_id."""
        if game_type not in self.GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        cursor = self._write(
            """INSERT INTO games (game_type, player1_id, player2_id, start_time, status)
               VALUES (?, ?, ?, ?, 'ongoing')""",
            (game_type, player1_id, player2_id, start_time),
        )
        return cursor.lastrowid

    def update_game_progress(self, game_id, total_moves, move_sequence):
        """Cache-flush of the move list for an unfinished battle (used for recovery)."""
        self._write(
            """UPDATE games SET total_moves = ?, move_sequence = ?, key_move_sequence = ?
               WHERE game_id = ?""",
            (total_moves, move_sequence, self._key_sequence(move_sequence), game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence, result=None):
        """Mark a battle as finished. winner_id None means a draw."""
        if result is None:
            result = "win" if winner_id else "draw"
        self._write(
            """UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, move_sequence = ?,
                   key_move_sequence = ?, result = ?, status = 'finished'
               WHERE game_id = ?""",
            (winner_id, end_time, total_moves, move_sequence,
             self._key_sequence(move_sequence), result, game_id),
        )

    def abandon_game(self, game_id):
        self._write(
            "UPDATE games SET status = 'abandoned', end_time = COALESCE(end_time, strftime('%s','now')) "
            "WHERE game_id = ?",
            (game_id,),
        )

    def get_game(self, game_id):
        rows = self._read("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def list_games(self, status=None, game_type=None, since=None):
        """List battles, optionally filtered by status, game type and minimum start time."""
        clauses = []
        params = []
        if status is not None:
            clauses.append("status = ?")
            params.append(status)
        if game_type is not None:
            clauses.append("game_type = ?")
            params.append(game_type)
        if since is not None:
            clauses.append("start_time >= ?")
            params.append(since)
        sql = "SELECT * FROM games"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY game_id"
        return self._read(sql, params)

    def get_unfinished_games(self):
        return self.list_games(status=self.STATUS_ONGOING)

    # ----- operation logs -----
    def log_operation(self, game_id, operation_type, details="", timestamp=None):
        import time
        cursor = self._write(
            "INSERT INTO operation_logs (game_id, operation_type, timestamp, details) VALUES (?, ?, ?, ?)",
            (game_id, operation_type, time.time() if timestamp is None else timestamp, details),
        )
        return cursor.lastrowid

    def get_operation_logs(self, game_id):
        return self._read(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    # ----- maintenance -----
    def clear_all(self):
        """Remove all players, battles and logs (revert to a clean state)."""
        with self.conn:
            self.conn.execute("DELETE FROM operation_logs")
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
