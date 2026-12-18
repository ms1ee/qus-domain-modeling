"""SQLite storage for players, battle records and operation logs."""

import os
import sqlite3
import time
from datetime import datetime

VALID_GAME_TYPES = ("gomoku", "xiangqi")
STATUS_ONGOING = "ongoing"
STATUS_FINISHED = "finished"

_SCHEMA = [
    """
    CREATE TABLE IF NOT EXISTS players (
        player_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        created_at INTEGER NOT NULL
    )
    """,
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
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'ongoing',
        created_at INTEGER NOT NULL,
        updated_at INTEGER NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
    "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
    """
    CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        step INTEGER NOT NULL,
        action TEXT NOT NULL,
        created_at INTEGER NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_logs_game ON operation_logs(game_id)",
]


def _to_id(value):
    """Accept a raw id or an object exposing a player_id attribute."""
    if value is None:
        return None
    return int(getattr(value, "player_id", value))


def _to_timestamp(value):
    if value is None:
        return int(time.time())
    if isinstance(value, datetime):
        return int(value.timestamp())
    return int(value)


def _to_move_text(value):
    """Accept a ';'-joined string, or an iterable of moves (strings, tuples or ints)."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    parts = []
    for item in value:
        if isinstance(item, (tuple, list)):
            parts.append(",".join(str(x) for x in item))
        else:
            parts.append(str(item))
    return ";".join(parts)


class DatabaseManager:
    """Owns the SQLite connection. Every write runs inside a transaction."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self._create_tables()

    def _create_tables(self):
        with self.conn:
            for statement in _SCHEMA:
                self.conn.execute(statement)

    def _execute(self, sql, params=()):
        with self.conn:  # commits on success, rolls back on exception
            return self.conn.execute(sql, params)

    def _fetch_all(self, sql, params=()):
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    def _fetch_one(self, sql, params=()):
        row = self.conn.execute(sql, params).fetchone()
        return dict(row) if row is not None else None

    def close(self):
        self.conn.close()

    # ----- players -----
    def create_player(self, name, created_at=None):
        ts = _to_timestamp(created_at)
        cur = self._execute(
            "INSERT INTO players (name, created_at) VALUES (?, ?)", (str(name), ts)
        )
        return cur.lastrowid

    def get_player(self, player_id):
        return self._fetch_one(
            "SELECT * FROM players WHERE player_id = ?", (_to_id(player_id),)
        )

    def list_players(self):
        return self._fetch_all("SELECT * FROM players ORDER BY player_id ASC")

    def delete_player(self, player_id):
        cur = self._execute("DELETE FROM players WHERE player_id = ?", (_to_id(player_id),))
        return cur.rowcount > 0

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in VALID_GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        now = int(time.time())
        cur = self._execute(
            """
            INSERT INTO games (game_type, player1_id, player2_id, start_time, end_time,
                               total_moves, winner_id, move_sequence, status,
                               created_at, updated_at)
            VALUES (?, ?, ?, ?, NULL, 0, NULL, '', ?, ?, ?)
            """,
            (
                game_type,
                _to_id(player1_id),
                _to_id(player2_id),
                _to_timestamp(start_time),
                STATUS_ONGOING,
                now,
                now,
            ),
        )
        return cur.lastrowid

    def save_progress(self, game_id, total_moves, move_sequence):
        self._execute(
            """
            UPDATE games SET total_moves = ?, move_sequence = ?, updated_at = ?
            WHERE game_id = ?
            """,
            (int(total_moves), _to_move_text(move_sequence), int(time.time()), game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        self._execute(
            """
            UPDATE games
               SET status = ?, winner_id = ?, end_time = ?, total_moves = ?,
                   move_sequence = ?, updated_at = ?
             WHERE game_id = ?
            """,
            (
                STATUS_FINISHED,
                _to_id(winner_id),
                _to_timestamp(end_time),
                int(total_moves),
                _to_move_text(move_sequence),
                int(time.time()),
                game_id,
            ),
        )

    def get_game(self, game_id):
        return self._fetch_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def list_games(self, game_type=None, status=None):
        sql = "SELECT * FROM games"
        clauses = []
        params = []
        if game_type is not None:
            clauses.append("game_type = ?")
            params.append(game_type)
        if status is not None:
            clauses.append("status = ?")
            params.append(status)
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY start_time ASC, game_id ASC"
        return self._fetch_all(sql, params)

    def list_ongoing_games(self):
        return self.list_games(status=STATUS_ONGOING)

    # ----- operation logs -----
    def log_operation(self, game_id, step, action):
        self._execute(
            "INSERT INTO operation_logs (game_id, step, action, created_at) VALUES (?, ?, ?, ?)",
            (game_id, int(step), action, int(time.time())),
        )

    def get_operation_logs(self, game_id):
        return self._fetch_all(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id ASC", (game_id,)
        )

    # ----- maintenance -----
    def clear_all(self):
        with self.conn:
            self.conn.execute("DELETE FROM operation_logs")
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
            try:
                self.conn.execute("DELETE FROM sqlite_sequence")
            except sqlite3.OperationalError:
                pass
