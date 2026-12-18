"""SQLite persistence layer for players, battles and operation logs."""
import os
import sqlite3
import time

VALID_GAME_TYPES = ("gomoku", "xiangqi")
STATUS_ONGOING = "ongoing"
STATUS_UNFINISHED = "unfinished"
STATUS_FINISHED = "finished"
KEY_OPENING_MOVES = 6


def extract_key_moves(move_sequence):
    """Return the key move sequence: the opening moves plus the final move."""
    moves = move_sequence.split() if move_sequence else []
    if len(moves) <= KEY_OPENING_MOVES + 1:
        return " ".join(moves)
    return " ".join(moves[:KEY_OPENING_MOVES] + [moves[-1]])


def _to_timestamp(value):
    if value is None:
        return int(time.time())
    return int(value)


class DatabaseManager:
    """Owns the SQLite connection and exposes battle/player persistence helpers."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        statements = (
            """CREATE TABLE IF NOT EXISTS players (
                   player_id TEXT PRIMARY KEY,
                   name TEXT NOT NULL,
                   created_at INTEGER NOT NULL)""",
            """CREATE TABLE IF NOT EXISTS battles (
                   game_id INTEGER PRIMARY KEY AUTOINCREMENT,
                   game_type TEXT NOT NULL,
                   player1_id TEXT NOT NULL,
                   player2_id TEXT NOT NULL,
                   start_time INTEGER NOT NULL,
                   end_time INTEGER,
                   total_moves INTEGER NOT NULL DEFAULT 0,
                   winner_id TEXT,
                   result TEXT,
                   status TEXT NOT NULL,
                   move_sequence TEXT NOT NULL DEFAULT '',
                   key_move_sequence TEXT NOT NULL DEFAULT '')""",
            """CREATE TABLE IF NOT EXISTS operation_logs (
                   log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                   game_id INTEGER NOT NULL,
                   operation_type TEXT NOT NULL,
                   timestamp INTEGER NOT NULL,
                   description TEXT NOT NULL)""",
            "CREATE INDEX IF NOT EXISTS idx_battles_status ON battles(status)",
            "CREATE INDEX IF NOT EXISTS idx_battles_start ON battles(start_time)",
        )
        with self.conn:
            for statement in statements:
                self.conn.execute(statement)

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def query(self, sql, params=()):
        cursor = self.conn.execute(sql, params)
        return [dict(row) for row in cursor.fetchall()]

    # ---- battles -------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in VALID_GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        with self.conn:
            cursor = self.conn.execute(
                """INSERT INTO battles (game_type, player1_id, player2_id, start_time,
                       total_moves, status, move_sequence, key_move_sequence)
                   VALUES (?, ?, ?, ?, 0, ?, '', '')""",
                (game_type, player1_id, player2_id, _to_timestamp(start_time), STATUS_ONGOING),
            )
        return cursor.lastrowid

    def update_progress(self, game_id, total_moves, move_sequence):
        """Cache the current move sequence (called every 5 moves)."""
        with self.conn:
            self.conn.execute(
                """UPDATE battles SET total_moves = ?, move_sequence = ?
                   WHERE game_id = ? AND status != ?""",
                (int(total_moves), move_sequence, game_id, STATUS_FINISHED),
            )

    def suspend_game(self, game_id, total_moves, move_sequence):
        """Save progress and mark the battle as unfinished (paused)."""
        with self.conn:
            self.conn.execute(
                """UPDATE battles SET total_moves = ?, move_sequence = ?, status = ?
                   WHERE game_id = ? AND status != ?""",
                (int(total_moves), move_sequence, STATUS_UNFINISHED, game_id, STATUS_FINISHED),
            )

    def mark_ongoing(self, game_id):
        with self.conn:
            self.conn.execute(
                "UPDATE battles SET status = ? WHERE game_id = ? AND status != ?",
                (STATUS_ONGOING, game_id, STATUS_FINISHED),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        result = "draw" if winner_id is None else "win"
        key_moves = extract_key_moves(move_sequence)
        with self.conn:
            self.conn.execute(
                """UPDATE battles SET end_time = ?, total_moves = ?, winner_id = ?,
                       result = ?, status = ?, move_sequence = ?, key_move_sequence = ?
                   WHERE game_id = ?""",
                (_to_timestamp(end_time), int(total_moves), winner_id, result, STATUS_FINISHED,
                 move_sequence, key_moves, game_id),
            )

    def recover_interrupted_games(self):
        """Turn battles left 'ongoing' by an abnormal exit into recoverable ones."""
        with self.conn:
            cursor = self.conn.execute(
                "UPDATE battles SET status = ? WHERE status = ?",
                (STATUS_UNFINISHED, STATUS_ONGOING),
            )
        return cursor.rowcount

    def get_game(self, game_id):
        rows = self.query("SELECT * FROM battles WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def list_games(self):
        return self.query("SELECT * FROM battles ORDER BY start_time, game_id")

    def get_unfinished_games(self):
        return self.query(
            "SELECT * FROM battles WHERE status IN (?, ?) ORDER BY game_id",
            (STATUS_ONGOING, STATUS_UNFINISHED),
        )

    def add_operation_log(self, game_id, operation_type, description, timestamp=None):
        with self.conn:
            self.conn.execute(
                """INSERT INTO operation_logs (game_id, operation_type, timestamp, description)
                   VALUES (?, ?, ?, ?)""",
                (game_id, operation_type, _to_timestamp(timestamp), description),
            )

    def get_operation_logs(self, game_id):
        return self.query(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    # ---- players -------------------------------------------------------
    def add_player(self, player_id, name, created_at):
        with self.conn:
            self.conn.execute(
                "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
                (player_id, name, _to_timestamp(created_at)),
            )

    def list_players(self):
        return self.query("SELECT * FROM players ORDER BY player_id")

    def get_player(self, player_id):
        rows = self.query("SELECT * FROM players WHERE player_id = ?", (player_id,))
        return rows[0] if rows else None

    def delete_player(self, player_id):
        with self.conn:
            cursor = self.conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cursor.rowcount > 0

    # ---- maintenance ---------------------------------------------------
    def clear_all(self):
        with self.conn:
            self.conn.execute("DELETE FROM operation_logs")
            self.conn.execute("DELETE FROM battles")
            self.conn.execute("DELETE FROM players")
