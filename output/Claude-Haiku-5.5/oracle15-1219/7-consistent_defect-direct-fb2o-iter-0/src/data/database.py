"""SQLite persistence layer with automatic table creation and transactions."""

from __future__ import annotations

import os
import sqlite3
import time

GAME_TYPES = ("gomoku", "xiangqi")
STATUS_IN_PROGRESS = "in_progress"
STATUS_FINISHED = "finished"

SCHEMA_STATEMENTS = (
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
        status TEXT NOT NULL DEFAULT 'in_progress'
            CHECK (status IN ('in_progress', 'finished')),
        updated_at INTEGER,
        created_at INTEGER NOT NULL
    )""",
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
    "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
)


def _int_or_now(value):
    return int(value) if value is not None else int(time.time())


def _normalize_sequence(move_sequence):
    """Accept a ';'-joined string, or a list/tuple of moves, and return a string."""
    if move_sequence is None:
        return ""
    if isinstance(move_sequence, (list, tuple)):
        return ";".join(str(move) for move in move_sequence)
    return str(move_sequence)


class DatabaseManager:
    """Thin wrapper around sqlite3 for players and battle records."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        with self.conn:
            for statement in SCHEMA_STATEMENTS:
                self.conn.execute(statement)

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    # ----- players -----
    def insert_player(self, name, created_at=None):
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO players(name, created_at) VALUES (?, ?)",
                (name, _int_or_now(created_at)),
            )
            return cur.lastrowid

    def get_players(self):
        rows = self.conn.execute(
            "SELECT player_id, name, created_at FROM players ORDER BY player_id"
        ).fetchall()
        return [dict(row) for row in rows]

    def get_player(self, player_id):
        row = self.conn.execute(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (player_id,),
        ).fetchone()
        return dict(row) if row else None

    def get_player_name(self, player_id):
        row = self.conn.execute(
            "SELECT name FROM players WHERE player_id = ?", (player_id,)
        ).fetchone()
        return row["name"] if row else f"Player{player_id}"

    def count_players(self):
        return self.conn.execute("SELECT COUNT(*) FROM players").fetchone()[0]

    def delete_player(self, player_id):
        with self.conn:
            cur = self.conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cur.rowcount > 0

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"Unknown game type: {game_type}")
        now = int(time.time())
        with self.conn:
            cur = self.conn.execute(
                """INSERT INTO games(game_type, player1_id, player2_id, start_time,
                       end_time, total_moves, winner_id, move_sequence, status,
                       updated_at, created_at)
                   VALUES (?, ?, ?, ?, NULL, 0, NULL, '', ?, ?, ?)""",
                (game_type, player1_id, player2_id, _int_or_now(start_time),
                 STATUS_IN_PROGRESS, now, now),
            )
            return cur.lastrowid

    def update_game_progress(self, game_id, total_moves, move_sequence):
        """Cache the current state of an unfinished battle."""
        sequence = _normalize_sequence(move_sequence)
        with self.conn:
            self.conn.execute(
                """UPDATE games SET total_moves = ?, move_sequence = ?, updated_at = ?
                   WHERE game_id = ? AND status = ?""",
                (int(total_moves), sequence, int(time.time()), game_id, STATUS_IN_PROGRESS),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        sequence = _normalize_sequence(move_sequence)
        if total_moves is None:
            total_moves = len([m for m in sequence.split(";") if m])
        with self.conn:
            self.conn.execute(
                """UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?,
                       move_sequence = ?, status = ?, updated_at = ?
                   WHERE game_id = ?""",
                (winner_id, _int_or_now(end_time), int(total_moves), sequence,
                 STATUS_FINISHED, int(time.time()), game_id),
            )

    def get_game(self, game_id):
        row = self.conn.execute("SELECT * FROM games WHERE game_id = ?", (game_id,)).fetchone()
        return dict(row) if row else None

    def get_games(self, game_type=None, status=None, since=None, player_id=None):
        conditions = []
        params = []
        if game_type is not None:
            conditions.append("game_type = ?")
            params.append(game_type)
        if status is not None:
            conditions.append("status = ?")
            params.append(status)
        if since is not None:
            conditions.append("start_time >= ?")
            params.append(int(since))
        if player_id is not None:
            conditions.append("(player1_id = ? OR player2_id = ?)")
            params.extend([player_id, player_id])
        sql = "SELECT * FROM games"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY start_time, game_id"
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    def clear_all(self):
        with self.conn:
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
            self.conn.execute("DELETE FROM sqlite_sequence")
