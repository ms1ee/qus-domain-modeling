"""SQLite storage for players and battle records."""

import os
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime

GAME_TYPES = ("gomoku", "xiangqi")
UNFINISHED = "unfinished"

PLAYERS_SQL = """
CREATE TABLE IF NOT EXISTS players (
    player_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    created_at REAL NOT NULL
)
"""

GAME_RECORDS_SQL = """
CREATE TABLE IF NOT EXISTS game_records (
    game_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
    player1_id INTEGER NOT NULL,
    player2_id INTEGER NOT NULL,
    start_time REAL NOT NULL,
    end_time REAL,
    total_moves INTEGER NOT NULL DEFAULT 0,
    winner_id INTEGER,
    result TEXT NOT NULL DEFAULT 'unfinished',
    move_sequence TEXT NOT NULL DEFAULT '',
    last_saved_time REAL,
    duration REAL
)
"""

GAME_INDEX_SQL = "CREATE INDEX IF NOT EXISTS idx_games_start ON game_records(start_time)"


def _pid(value):
    """Accept a raw player_id or an object exposing player_id."""
    if value is None:
        return None
    return getattr(value, "player_id", value)


def _ts(value):
    """Accept a Unix timestamp or a datetime."""
    if isinstance(value, datetime):
        return value.timestamp()
    return value


def _seq(value):
    """Accept a move sequence as a string or a list of tokens."""
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return ";".join(str(item) for item in value)
    return str(value)


class DatabaseManager:
    """Owns the SQLite connection and exposes persistence operations."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    @contextmanager
    def transaction(self):
        """Run a block inside a transaction; commit on success, rollback on error."""
        cursor = self.conn.cursor()
        try:
            yield cursor
            self.conn.commit()
        except BaseException:
            self.conn.rollback()
            raise
        finally:
            cursor.close()

    def _create_tables(self):
        with self.transaction() as cur:
            cur.execute(PLAYERS_SQL)
            cur.execute(GAME_RECORDS_SQL)
            cur.execute(GAME_INDEX_SQL)

    def _query(self, sql, params=()):
        cursor = self.conn.execute(sql, params)
        rows = [dict(row) for row in cursor.fetchall()]
        cursor.close()
        return rows

    # ----- players -----
    def create_player(self, name):
        """Insert a player. Returns the new player_id, or None if the name exists."""
        with self.transaction() as cur:
            try:
                cur.execute(
                    "INSERT INTO players (name, created_at) VALUES (?, ?)",
                    (name, time.time()),
                )
            except sqlite3.IntegrityError:
                return None
            return cur.lastrowid

    def get_player(self, player_id):
        rows = self._query("SELECT * FROM players WHERE player_id = ?", (_pid(player_id),))
        return rows[0] if rows else None

    def list_players(self):
        return self._query("SELECT * FROM players ORDER BY player_id")

    def delete_player(self, player_id):
        with self.transaction() as cur:
            cur.execute("DELETE FROM players WHERE player_id = ?", (_pid(player_id),))
            return cur.rowcount > 0

    # ----- game records -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        start_time = _ts(start_time)
        with self.transaction() as cur:
            cur.execute(
                """
                INSERT INTO game_records
                    (game_type, player1_id, player2_id, start_time, end_time,
                     total_moves, winner_id, result, move_sequence,
                     last_saved_time, duration)
                VALUES (?, ?, ?, ?, NULL, 0, NULL, 'unfinished', '', ?, NULL)
                """,
                (game_type, _pid(player1_id), _pid(player2_id), start_time, start_time),
            )
            return cur.lastrowid

    def update_progress(self, game_id, total_moves, move_sequence, saved_time=None):
        """Cache-style progress save for an unfinished game."""
        saved_time = time.time() if saved_time is None else _ts(saved_time)
        with self.transaction() as cur:
            cur.execute(
                """
                UPDATE game_records
                SET total_moves = ?, move_sequence = ?, last_saved_time = ?
                WHERE game_id = ? AND result = 'unfinished'
                """,
                (total_moves, _seq(move_sequence), saved_time, game_id),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        end_time = _ts(end_time)
        winner_id = _pid(winner_id)
        with self.transaction() as cur:
            cur.execute("SELECT start_time FROM game_records WHERE game_id = ?", (game_id,))
            row = cur.fetchone()
            if row is None:
                raise ValueError(f"对局不存在: {game_id}")
            duration = end_time - row["start_time"]
            result = "draw" if winner_id is None else "win"
            cur.execute(
                """
                UPDATE game_records
                SET end_time = ?, winner_id = ?, result = ?, total_moves = ?,
                    move_sequence = ?, last_saved_time = ?, duration = ?
                WHERE game_id = ?
                """,
                (end_time, winner_id, result, total_moves, _seq(move_sequence),
                 end_time, duration, game_id),
            )

    def get_game(self, game_id):
        rows = self._query("SELECT * FROM game_records WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def list_games(self, game_type=None, status=None):
        """status: None (all), 'unfinished', or 'finished'."""
        sql = "SELECT * FROM game_records"
        conditions = []
        params = []
        if game_type is not None:
            conditions.append("game_type = ?")
            params.append(game_type)
        if status == "unfinished":
            conditions.append("result = 'unfinished'")
        elif status == "finished":
            conditions.append("result != 'unfinished'")
        elif status is not None:
            raise ValueError(f"unknown status: {status}")
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY game_id"
        return self._query(sql, tuple(params))

    def list_finished_games(self, game_type=None):
        return self.list_games(game_type=game_type, status="finished")

    def clear_all(self):
        """Delete all players and battle records."""
        with self.transaction() as cur:
            cur.execute("DELETE FROM game_records")
            cur.execute("DELETE FROM players")
            cur.execute(
                "DELETE FROM sqlite_sequence WHERE name IN ('players', 'game_records')"
            )
