"""SQLite persistence layer for players and battle records."""
import datetime
import os
import sqlite3
import time

GAME_TYPES = ("gomoku", "xiangqi")


def _to_player_id(value):
    """Accept a plain id or an object exposing player_id."""
    if hasattr(value, "player_id"):
        return value.player_id
    return value


def _to_timestamp(value):
    """Accept a Unix timestamp, datetime, or ISO-like string and return float seconds."""
    if isinstance(value, datetime.datetime):
        return value.timestamp()
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return datetime.datetime.fromisoformat(value).timestamp()
    return float(value)


class DatabaseManager:
    """Manages the SQLite database with automatic table creation."""

    def __init__(self, db_path=":memory:"):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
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
                    created_at REAL NOT NULL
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
                    start_time REAL NOT NULL,
                    end_time REAL,
                    total_moves INTEGER NOT NULL DEFAULT 0,
                    winner_id INTEGER,
                    move_sequence TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'ongoing',
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                )
                """
            )

    def close(self):
        """Close the database connection."""
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    # ----- players -------------------------------------------------------

    def add_player(self, name):
        """Insert a player. Returns the new player_id or None on failure."""
        try:
            with self.conn:
                cursor = self.conn.execute(
                    "INSERT INTO players (name, created_at) VALUES (?, ?)",
                    (name, time.time()),
                )
            return cursor.lastrowid
        except sqlite3.Error:
            return None

    def delete_player(self, player_id):
        """Delete a player. Returns True if a row was removed."""
        with self.conn:
            cursor = self.conn.execute(
                "DELETE FROM players WHERE player_id = ?", (_to_player_id(player_id),)
            )
        return cursor.rowcount > 0

    def list_players(self):
        """Return all players as a list of dicts ordered by id."""
        rows = self.conn.execute(
            "SELECT * FROM players ORDER BY player_id"
        ).fetchall()
        return [dict(row) for row in rows]

    def get_player(self, player_id):
        """Return one player as a dict or None."""
        row = self.conn.execute(
            "SELECT * FROM players WHERE player_id = ?", (_to_player_id(player_id),)
        ).fetchone()
        return dict(row) if row is not None else None

    def count_players(self):
        """Return the number of stored players."""
        row = self.conn.execute("SELECT COUNT(*) AS cnt FROM players").fetchone()
        return int(row["cnt"])

    # ----- games ---------------------------------------------------------

    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Create an ongoing battle record and return its game_id."""
        if isinstance(game_type, str):
            game_type = game_type.strip().lower()
        if game_type not in GAME_TYPES:
            raise ValueError("unsupported game type: %r" % (game_type,))
        now = time.time()
        with self.conn:
            cursor = self.conn.execute(
                """
                INSERT INTO games (game_type, player1_id, player2_id, start_time,
                                   end_time, total_moves, winner_id, move_sequence,
                                   status, created_at, updated_at)
                VALUES (?, ?, ?, ?, NULL, 0, NULL, '', 'ongoing', ?, ?)
                """,
                (
                    game_type,
                    _to_player_id(player1_id),
                    _to_player_id(player2_id),
                    _to_timestamp(start_time),
                    now,
                    now,
                ),
            )
        return cursor.lastrowid

    def save_progress(self, game_id, total_moves, move_sequence):
        """Cache-flush the current progress of an ongoing game."""
        with self.conn:
            self.conn.execute(
                """
                UPDATE games SET total_moves = ?, move_sequence = ?, updated_at = ?
                WHERE game_id = ? AND status = 'ongoing'
                """,
                (total_moves, move_sequence, time.time(), game_id),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        """Mark a battle as finished with its final result."""
        winner = None if winner_id is None else _to_player_id(winner_id)
        with self.conn:
            self.conn.execute(
                """
                UPDATE games
                SET status = 'finished', winner_id = ?, end_time = ?,
                    total_moves = ?, move_sequence = ?, updated_at = ?
                WHERE game_id = ?
                """,
                (
                    winner,
                    _to_timestamp(end_time),
                    int(total_moves),
                    move_sequence,
                    time.time(),
                    game_id,
                ),
            )

    def get_game(self, game_id):
        """Return one game record as a dict or None."""
        row = self.conn.execute(
            "SELECT * FROM games WHERE game_id = ?", (game_id,)
        ).fetchone()
        return dict(row) if row is not None else None

    def list_games(self, status=None):
        """Return game records, optionally filtered by status."""
        sql = "SELECT * FROM games"
        params = ()
        if status is not None:
            sql += " WHERE status = ?"
            params = (status,)
        sql += " ORDER BY game_id"
        rows = self.conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def get_unfinished_games(self):
        """Return battles that were not finished (for recovery)."""
        return self.list_games(status="ongoing")

    def clear_all(self):
        """Remove every player and battle record."""
        with self.conn:
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
