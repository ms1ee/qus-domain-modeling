"""SQLite data access layer: schema creation, transactions and queries."""

import datetime
import sqlite3
import time

VALID_GAME_TYPES = ("gomoku", "xiangqi")
GAME_STATUS_ONGOING = "ongoing"
GAME_STATUS_FINISHED = "finished"

SCHEMA_SQL = """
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
    total_moves INTEGER NOT NULL DEFAULT 0,
    winner_id INTEGER,
    move_sequence TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'ongoing',
    last_updated INTEGER,
    result_note TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time);
CREATE INDEX IF NOT EXISTS idx_games_status ON games(status);
"""


def _to_timestamp(value):
    """Convert int/float/datetime/None to an integer Unix timestamp."""
    if value is None:
        return int(time.time())
    if isinstance(value, datetime.datetime):
        return int(value.timestamp())
    return int(value)


def _normalize_sequence(move_sequence):
    """Accept a space-separated string, or a list/tuple of move tokens."""
    if move_sequence is None:
        return ""
    if isinstance(move_sequence, (list, tuple)):
        return " ".join(str(token) for token in move_sequence)
    return str(move_sequence)


class DatabaseManager:
    """Owns the SQLite connection. Tables are created automatically."""

    def __init__(self, db_path="board_game.db"):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA_SQL)

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    # ------------------------------------------------------------------
    # low-level helpers (each write is one transaction)
    # ------------------------------------------------------------------
    def _write(self, sql, params=()):
        with self.conn:  # commit on success, rollback on exception
            cursor = self.conn.execute(sql, params)
        return cursor

    def _read(self, sql, params=()):
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    # ------------------------------------------------------------------
    # players
    # ------------------------------------------------------------------
    def add_player(self, name, created_at=None):
        ts = _to_timestamp(created_at)
        try:
            cursor = self._write(
                "INSERT INTO players (name, created_at) VALUES (?, ?)", (name, ts)
            )
        except sqlite3.IntegrityError:
            return None
        return cursor.lastrowid

    def count_players(self):
        return self._read("SELECT COUNT(*) AS n FROM players")[0]["n"]

    def list_players(self):
        return self._read(
            "SELECT player_id, name, created_at FROM players ORDER BY player_id"
        )

    def get_player(self, player_id):
        rows = self._read(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (player_id,),
        )
        return rows[0] if rows else None

    def delete_player(self, player_id):
        cursor = self._write("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cursor.rowcount > 0

    # ------------------------------------------------------------------
    # games
    # ------------------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in VALID_GAME_TYPES:
            raise ValueError(f"unknown game type: {game_type}")
        ts = _to_timestamp(start_time)
        cursor = self._write(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, "
            "total_moves, move_sequence, status, last_updated) "
            "VALUES (?, ?, ?, ?, 0, '', ?, ?)",
            (game_type, player1_id, player2_id, ts, GAME_STATUS_ONGOING, ts),
        )
        return cursor.lastrowid

    def update_game_progress(self, game_id, total_moves, move_sequence, timestamp=None):
        """Cache progress of an unfinished battle (used every 5 moves)."""
        ts = _to_timestamp(timestamp)
        self._write(
            "UPDATE games SET total_moves = ?, move_sequence = ?, last_updated = ? "
            "WHERE game_id = ? AND status = ?",
            (int(total_moves), _normalize_sequence(move_sequence), ts, game_id,
             GAME_STATUS_ONGOING),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence,
                    result_note=""):
        ts = _to_timestamp(end_time)
        self._write(
            "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
            "move_sequence = ?, status = ?, last_updated = ?, result_note = ? "
            "WHERE game_id = ?",
            (winner_id, ts, int(total_moves), _normalize_sequence(move_sequence),
             GAME_STATUS_FINISHED, ts, result_note or "", game_id),
        )

    def get_game(self, game_id):
        rows = self._read("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def get_ongoing_games(self):
        return self._read(
            "SELECT * FROM games WHERE status = ? ORDER BY game_id",
            (GAME_STATUS_ONGOING,),
        )

    def get_finished_games(self):
        return self._read(
            "SELECT * FROM games WHERE status = ? ORDER BY game_id",
            (GAME_STATUS_FINISHED,),
        )

    def get_games_since(self, since, game_type=None):
        """All games (any status) with start_time >= since."""
        if game_type is None:
            return self._read(
                "SELECT * FROM games WHERE start_time >= ? ORDER BY start_time",
                (int(since),),
            )
        return self._read(
            "SELECT * FROM games WHERE start_time >= ? AND game_type = ? "
            "ORDER BY start_time",
            (int(since), game_type),
        )

    def get_player_finished_games(self, player_id, game_type=None):
        sql = ("SELECT * FROM games WHERE status = ? "
               "AND (player1_id = ? OR player2_id = ?)")
        params = [GAME_STATUS_FINISHED, player_id, player_id]
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        sql += " ORDER BY start_time"
        return self._read(sql, tuple(params))

    # ------------------------------------------------------------------
    # maintenance
    # ------------------------------------------------------------------
    def clear_all(self):
        """Delete every player and battle record in one transaction."""
        with self.conn:
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
