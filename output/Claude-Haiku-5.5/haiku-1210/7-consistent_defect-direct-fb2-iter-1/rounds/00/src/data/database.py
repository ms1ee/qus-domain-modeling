"""SQLite storage layer for players and battle records."""

import os
import sqlite3
import time

GAME_TYPES = ("gomoku", "xiangqi")
STATUS_ONGOING = "ongoing"
STATUS_FINISHED = "finished"
STATUS_ABANDONED = "abandoned"

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS players (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        created_at INTEGER NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS games (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
        player1_id INTEGER NOT NULL,
        player2_id INTEGER NOT NULL,
        start_time INTEGER NOT NULL,
        end_time INTEGER,
        winner_id INTEGER,
        total_moves INTEGER NOT NULL DEFAULT 0,
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'ongoing',
        result_reason TEXT NOT NULL DEFAULT '',
        updated_at INTEGER NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
    "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
]


def _serialize_moves(move_sequence):
    if move_sequence is None:
        return ""
    if isinstance(move_sequence, (list, tuple)):
        return ";".join(str(m) for m in move_sequence)
    return str(move_sequence)


class DatabaseManager:
    """Owns the SQLite connection and all SQL statements."""

    def __init__(self, db_path=":memory:"):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self):
        with self.conn:
            for statement in SCHEMA:
                self.conn.execute(statement)

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def _write(self, sql, params=()):
        with self.conn:
            cursor = self.conn.execute(sql, tuple(params))
        return cursor

    def query(self, sql, params=()):
        cursor = self.conn.execute(sql, tuple(params))
        return [dict(row) for row in cursor.fetchall()]

    # ----------------------------------------------------------- players
    def create_player(self, name, created_at=None):
        if created_at is None:
            created_at = int(time.time())
        cursor = self._write(
            "INSERT INTO players (name, created_at) VALUES (?, ?)", (name, created_at))
        return cursor.lastrowid

    def get_player(self, player_id):
        rows = self.query("SELECT id, name, created_at FROM players WHERE id = ?", (player_id,))
        return rows[0] if rows else None

    def list_players(self):
        return self.query("SELECT id, name, created_at FROM players ORDER BY id")

    def delete_player(self, player_id):
        cursor = self._write("DELETE FROM players WHERE id = ?", (player_id,))
        return cursor.rowcount > 0

    # ------------------------------------------------------------- games
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        cursor = self._write(
            """INSERT INTO games (game_type, player1_id, player2_id, start_time,
               status, updated_at) VALUES (?, ?, ?, ?, ?, ?)""",
            (game_type, player1_id, player2_id, int(start_time), STATUS_ONGOING,
             int(time.time())))
        return cursor.lastrowid

    def update_game_progress(self, game_id, total_moves, move_sequence):
        self._write(
            """UPDATE games SET total_moves = ?, move_sequence = ?, updated_at = ?
               WHERE id = ? AND status = ?""",
            (int(total_moves), _serialize_moves(move_sequence), int(time.time()),
             game_id, STATUS_ONGOING))

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence, reason=""):
        self._write(
            """UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?,
               move_sequence = ?, status = ?, result_reason = ?, updated_at = ?
               WHERE id = ?""",
            (winner_id, int(end_time), int(total_moves), _serialize_moves(move_sequence),
             STATUS_FINISHED, reason or "", int(time.time()), game_id))

    def mark_game_abandoned(self, game_id, end_time=None):
        self._write(
            """UPDATE games SET status = ?, end_time = ?, updated_at = ?
               WHERE id = ? AND status = ?""",
            (STATUS_ABANDONED, int(end_time or time.time()), int(time.time()),
             game_id, STATUS_ONGOING))

    def get_game(self, game_id):
        rows = self.query("SELECT * FROM games WHERE id = ?", (game_id,))
        return rows[0] if rows else None

    def list_games(self, status=None):
        if status is None:
            return self.query("SELECT * FROM games ORDER BY start_time DESC, id DESC")
        return self.query(
            "SELECT * FROM games WHERE status = ? ORDER BY start_time DESC, id DESC", (status,))

    def get_unfinished_games(self):
        return self.query(
            "SELECT * FROM games WHERE status = ? ORDER BY start_time, id", (STATUS_ONGOING,))

    def clear_all(self):
        with self.conn:
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
            self.conn.execute("DELETE FROM sqlite_sequence")
