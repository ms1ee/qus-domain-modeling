"""SQLite persistence layer for players and battle records."""
import os
import sqlite3
import time

GAME_TYPES = ("gomoku", "xiangqi")
GAME_STATUSES = ("ongoing", "finished", "abandoned")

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
        status TEXT NOT NULL DEFAULT 'ongoing'
            CHECK (status IN ('ongoing', 'finished', 'abandoned')),
        created_at INTEGER NOT NULL,
        updated_at INTEGER NOT NULL
    )""",
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
    "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
)


def _pid(value):
    """Accept either a player id or a Player-like object and return the id."""
    if value is None:
        return None
    return getattr(value, "player_id", value)


class DatabaseManager:
    """Owns the SQLite connection and exposes table-level operations.

    Every write runs inside a transaction: committed on success, rolled back on error.
    """

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._create_tables()

    def _create_tables(self):
        with self._conn:
            for statement in SCHEMA_STATEMENTS:
                self._conn.execute(statement)

    def _write(self, sql, params=()):
        with self._conn:
            cursor = self._conn.execute(sql, params)
            return cursor.lastrowid, cursor.rowcount

    def _read(self, sql, params=()):
        with self._conn:
            rows = self._conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def close(self):
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    # ----- players -----
    def insert_player(self, name, created_at):
        try:
            lastrowid, _ = self._write(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name, created_at),
            )
        except sqlite3.IntegrityError:
            return None
        return lastrowid

    def delete_player(self, player_id):
        _, count = self._write("DELETE FROM players WHERE player_id = ?", (_pid(player_id),))
        return count > 0

    def fetch_players(self):
        return self._read(
            "SELECT player_id, name, created_at FROM players ORDER BY player_id"
        )

    def fetch_player(self, player_id):
        rows = self._read(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (_pid(player_id),),
        )
        return rows[0] if rows else None

    def count_players(self):
        rows = self._read("SELECT COUNT(*) AS n FROM players")
        return rows[0]["n"]

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        now = int(time.time())
        lastrowid, _ = self._write(
            """INSERT INTO games (game_type, player1_id, player2_id, start_time,
               total_moves, move_sequence, status, created_at, updated_at)
               VALUES (?, ?, ?, ?, 0, '', 'ongoing', ?, ?)""",
            (game_type, _pid(player1_id), _pid(player2_id), start_time, now, now),
        )
        return lastrowid

    def update_game_progress(self, game_id, total_moves, move_sequence):
        self._write(
            """UPDATE games SET total_moves = ?, move_sequence = ?, updated_at = ?
               WHERE game_id = ? AND status = 'ongoing'""",
            (total_moves, move_sequence, int(time.time()), game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        self._write(
            """UPDATE games SET status = 'finished', winner_id = ?, end_time = ?,
               total_moves = ?, move_sequence = ?, updated_at = ?
               WHERE game_id = ?""",
            (_pid(winner_id), end_time, total_moves, move_sequence, int(time.time()), game_id),
        )

    def abandon_game(self, game_id, end_time=None):
        now = int(time.time())
        self._write(
            """UPDATE games SET status = 'abandoned', end_time = ?, updated_at = ?
               WHERE game_id = ?""",
            (end_time or now, now, game_id),
        )

    def fetch_game(self, game_id):
        rows = self._read("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def fetch_ongoing_games(self):
        return self._read(
            "SELECT * FROM games WHERE status = 'ongoing' ORDER BY start_time, game_id"
        )

    def fetch_all_games(self):
        return self._read("SELECT * FROM games ORDER BY start_time DESC, game_id DESC")

    def fetch_games_since(self, cutoff):
        return self._read(
            """SELECT game_id, game_type, player1_id, player2_id, start_time
               FROM games WHERE start_time >= ?""",
            (cutoff,),
        )

    def fetch_finished_games(self, game_type=None, player_id=None):
        sql = "SELECT * FROM games WHERE status = 'finished'"
        params = []
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        pid = _pid(player_id)
        if pid is not None:
            sql += " AND (player1_id = ? OR player2_id = ?)"
            params.extend([pid, pid])
        sql += " ORDER BY end_time, game_id"
        return self._read(sql, tuple(params))

    def count_finished_games(self, player_id):
        pid = _pid(player_id)
        rows = self._read(
            """SELECT COUNT(*) AS n FROM games WHERE status = 'finished'
               AND (player1_id = ? OR player2_id = ?)""",
            (pid, pid),
        )
        return rows[0]["n"]

    def clear_all(self):
        with self._conn:
            self._conn.execute("DELETE FROM games")
            self._conn.execute("DELETE FROM players")
