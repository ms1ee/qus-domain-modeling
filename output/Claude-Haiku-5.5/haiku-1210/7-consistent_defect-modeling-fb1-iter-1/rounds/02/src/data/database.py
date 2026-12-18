"""SQLite persistence: players, battle records, operation logs and transactions."""
import os
import sqlite3
import time

VALID_GAME_TYPES = ("gomoku", "xiangqi")
KEY_MOVE_COUNT = 10


def _normalize_sequence(move_sequence):
    if move_sequence is None:
        return ""
    if isinstance(move_sequence, (list, tuple)):
        return " ".join(str(item) for item in move_sequence)
    return str(move_sequence)


class DatabaseManager:
    """Owns the SQLite connection and exposes the battle data operations."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    # ------------------------------------------------------------------ helpers
    def _create_tables(self):
        statements = [
            """CREATE TABLE IF NOT EXISTS players (
                   player_id TEXT PRIMARY KEY,
                   name TEXT NOT NULL UNIQUE,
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
                   move_sequence TEXT NOT NULL DEFAULT '',
                   status TEXT NOT NULL DEFAULT 'in_progress')""",
            """CREATE TABLE IF NOT EXISTS operation_logs (
                   log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                   game_id INTEGER NOT NULL,
                   operation_type TEXT NOT NULL,
                   timestamp REAL NOT NULL,
                   description TEXT NOT NULL DEFAULT '')""",
            "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
            "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
        ]
        with self.conn:
            for statement in statements:
                self.conn.execute(statement)

    def _write(self, sql, params=()):
        """Run a write statement inside a transaction (commit on success, rollback on error)."""
        with self.conn:
            return self.conn.execute(sql, params)

    def _read(self, sql, params=()):
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    def _read_one(self, sql, params=()):
        rows = self._read(sql, params)
        return rows[0] if rows else None

    # ----------------------------------------------------------------- players
    def create_player(self, player_id, name, created_at=None):
        try:
            self._write(
                "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
                (player_id, name, created_at if created_at is not None else time.time()),
            )
        except sqlite3.IntegrityError:
            return False
        return True

    def get_player(self, player_id):
        return self._read_one("SELECT * FROM players WHERE player_id = ?", (player_id,))

    def get_player_by_name(self, name):
        return self._read_one("SELECT * FROM players WHERE name = ?", (name,))

    def list_players(self):
        return self._read("SELECT * FROM players ORDER BY created_at, player_id")

    def count_players(self):
        row = self._read_one("SELECT COUNT(*) AS n FROM players")
        return row["n"] if row else 0

    def delete_player(self, player_id):
        cursor = self._write("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cursor.rowcount > 0

    # ------------------------------------------------------------------ games
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Create an in-progress game record and return its integer game_id."""
        if game_type not in VALID_GAME_TYPES:
            raise ValueError("unknown game type: %r" % (game_type,))
        cursor = self._write(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, status) "
            "VALUES (?, ?, ?, ?, 'in_progress')",
            (game_type, player1_id, player2_id, start_time),
        )
        return cursor.lastrowid

    def update_game_progress(self, game_id, total_moves, move_sequence):
        """Flush cached moves for an in-progress game (real-time battle logging)."""
        self._write(
            "UPDATE games SET total_moves = ?, move_sequence = ? "
            "WHERE game_id = ? AND status = 'in_progress'",
            (total_moves, _normalize_sequence(move_sequence), game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        """Mark a game as finished. winner_id None means a draw."""
        sequence = _normalize_sequence(move_sequence)
        key_sequence = " ".join(sequence.split()[:KEY_MOVE_COUNT])
        result = winner_id if winner_id else "draw"
        self._write(
            "UPDATE games SET end_time = ?, total_moves = ?, winner_id = ?, result = ?, "
            "key_move_sequence = ?, move_sequence = ?, status = 'finished' "
            "WHERE game_id = ?",
            (
                end_time if end_time is not None else time.time(),
                total_moves,
                winner_id,
                result,
                key_sequence,
                sequence,
                game_id,
            ),
        )

    def get_game(self, game_id):
        return self._read_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def get_unfinished_games(self):
        return self._read("SELECT * FROM games WHERE status = 'in_progress' ORDER BY game_id")

    def list_games(self):
        return self._read("SELECT * FROM games ORDER BY start_time, game_id")

    def list_finished_games(self, game_type=None):
        if game_type is None:
            return self._read(
                "SELECT * FROM games WHERE status = 'finished' ORDER BY start_time, game_id"
            )
        return self._read(
            "SELECT * FROM games WHERE status = 'finished' AND game_type = ? "
            "ORDER BY start_time, game_id",
            (game_type,),
        )

    # ------------------------------------------------------------- op logs
    def add_operation_log(self, game_id, operation_type, description, timestamp=None):
        self._write(
            "INSERT INTO operation_logs (game_id, operation_type, timestamp, description) "
            "VALUES (?, ?, ?, ?)",
            (
                game_id,
                operation_type,
                timestamp if timestamp is not None else time.time(),
                description or "",
            ),
        )

    def get_operation_logs(self, game_id):
        return self._read(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    # ---------------------------------------------------------------- admin
    def clear_all_data(self):
        """Delete every stored player, game and log in one transaction."""
        with self.conn:
            self.conn.execute("DELETE FROM operation_logs")
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
