"""SQLite persistence for players and battle records."""

import os
import sqlite3
import time

from utils.config import DEFAULT_DB_PATH

GAME_TYPES = ("gomoku", "xiangqi")
STATUS_IN_PROGRESS = "in_progress"
STATUS_FINISHED = "finished"


class DatabaseManager:
    """Owns the SQLite connection, creates tables and manages transactions."""

    def __init__(self, db_path=DEFAULT_DB_PATH):
        self.db_path = db_path
        if db_path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        with self.conn:
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS players (
                    player_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    created_at INTEGER NOT NULL
                )
                """
            )
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS games (
                    game_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
                    player1_id INTEGER NOT NULL,
                    player2_id INTEGER NOT NULL,
                    start_time INTEGER NOT NULL,
                    end_time INTEGER,
                    total_moves INTEGER NOT NULL DEFAULT 0,
                    winner_id INTEGER,
                    result TEXT,
                    move_sequence TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'in_progress',
                    updated_at INTEGER NOT NULL
                )
                """
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)"
            )

    def close(self):
        self.conn.close()

    def _fetch_all(self, sql, params=()):
        rows = self.conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def _fetch_one(self, sql, params=()):
        row = self.conn.execute(sql, params).fetchone()
        return dict(row) if row is not None else None

    # ----- battle records -------------------------------------------------

    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Insert a new in-progress battle record and return its game_id."""
        if game_type not in GAME_TYPES:
            raise ValueError("unsupported game type: %s" % game_type)
        start_time = int(start_time)
        with self.conn:
            cursor = self.conn.execute(
                """
                INSERT INTO games (game_type, player1_id, player2_id, start_time,
                                   end_time, total_moves, winner_id, result,
                                   move_sequence, status, updated_at)
                VALUES (?, ?, ?, ?, NULL, 0, NULL, NULL, '', ?, ?)
                """,
                (game_type, player1_id, player2_id, start_time,
                 STATUS_IN_PROGRESS, start_time),
            )
        return cursor.lastrowid

    def update_game_progress(self, game_id, total_moves, move_sequence):
        """Cache the current battle progress (used every 5 moves and on exit)."""
        with self.conn:
            self.conn.execute(
                """
                UPDATE games SET total_moves = ?, move_sequence = ?, updated_at = ?
                WHERE game_id = ? AND status = ?
                """,
                (int(total_moves), move_sequence or "", int(time.time()),
                 game_id, STATUS_IN_PROGRESS),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves,
                    move_sequence, result=None):
        """Mark a battle as finished. result defaults to 'win' or 'draw'."""
        if result is None:
            result = "win" if winner_id is not None else "draw"
        with self.conn:
            self.conn.execute(
                """
                UPDATE games
                SET winner_id = ?, end_time = ?, total_moves = ?, move_sequence = ?,
                    result = ?, status = ?, updated_at = ?
                WHERE game_id = ?
                """,
                (winner_id, int(end_time), int(total_moves), move_sequence or "",
                 result, STATUS_FINISHED, int(time.time()), game_id),
            )

    def get_game(self, game_id):
        return self._fetch_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def get_unfinished_games(self):
        return self._fetch_all(
            "SELECT * FROM games WHERE status = ? ORDER BY start_time ASC, game_id ASC",
            (STATUS_IN_PROGRESS,),
        )

    def list_games(self, status=None):
        if status is None:
            return self._fetch_all("SELECT * FROM games ORDER BY game_id ASC")
        return self._fetch_all(
            "SELECT * FROM games WHERE status = ? ORDER BY game_id ASC", (status,)
        )

    # ----- player profiles ------------------------------------------------

    def create_player_row(self, name, created_at):
        with self.conn:
            cursor = self.conn.execute(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name, int(created_at)),
            )
        return cursor.lastrowid

    def get_player_row(self, player_id):
        return self._fetch_one(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (player_id,),
        )

    def list_player_rows(self):
        return self._fetch_all(
            "SELECT player_id, name, created_at FROM players ORDER BY player_id ASC"
        )

    def delete_player_row(self, player_id):
        with self.conn:
            cursor = self.conn.execute(
                "DELETE FROM players WHERE player_id = ?", (player_id,)
            )
        return cursor.rowcount > 0

    # ----- maintenance ----------------------------------------------------

    def clear_all_data(self):
        """Remove all players and battle records (transactional)."""
        with self.conn:
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
            try:
                self.conn.execute("DELETE FROM sqlite_sequence")
            except sqlite3.OperationalError:
                pass
