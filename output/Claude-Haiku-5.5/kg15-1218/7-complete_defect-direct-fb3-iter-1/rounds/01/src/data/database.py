"""SQLite data layer: players, battle records, real-time move logs and operation logs."""
import os
import sqlite3
import threading
import time
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")
STATUS_ONGOING = "ongoing"
STATUS_FINISHED = "finished"
MAX_PLAYER_PROFILES = 100

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS players (
    player_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS games (
    game_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_type TEXT NOT NULL,
    player1_id INTEGER NOT NULL,
    player2_id INTEGER NOT NULL,
    start_time INTEGER NOT NULL,
    end_time INTEGER,
    total_moves INTEGER NOT NULL DEFAULT 0,
    winner_id INTEGER,
    move_sequence TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'ongoing'
);
CREATE TABLE IF NOT EXISTS game_moves (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id INTEGER NOT NULL,
    move_index INTEGER NOT NULL,
    move_text TEXT NOT NULL,
    UNIQUE (game_id, move_index)
);
CREATE TABLE IF NOT EXISTS game_operations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id INTEGER NOT NULL,
    op_time INTEGER NOT NULL,
    description TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_games_start ON games (start_time);
"""

_GAME_SELECT = """
SELECT g.*, p1.name AS player1_name, p2.name AS player2_name, w.name AS winner_name
FROM games g
LEFT JOIN players p1 ON p1.player_id = g.player1_id
LEFT JOIN players p2 ON p2.player_id = g.player2_id
LEFT JOIN players w ON w.player_id = g.winner_id
"""


class DatabaseManager:
    """Owns the SQLite connection and provides all persistence operations."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.executescript(SCHEMA_SQL)
            self._conn.commit()

    def close(self):
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None

    @contextmanager
    def transaction(self):
        """Run a block inside a transaction; commit on success, roll back on error."""
        with self._lock:
            try:
                yield self._conn
                self._conn.commit()
            except BaseException:
                self._conn.rollback()
                raise

    def fetch_all(self, sql, params=()):
        with self._lock:
            rows = self._conn.execute(sql, tuple(params)).fetchall()
            return [dict(row) for row in rows]

    def fetch_one(self, sql, params=()):
        with self._lock:
            row = self._conn.execute(sql, tuple(params)).fetchone()
            return dict(row) if row is not None else None

    # ------------------------------------------------------------ players
    def add_player(self, name):
        """Insert a player. Returns the new player_id, or None if the name exists
        or the maximum number of player profiles has been reached."""
        try:
            with self.transaction() as conn:
                count = conn.execute("SELECT COUNT(*) FROM players").fetchone()[0]
                if count >= MAX_PLAYER_PROFILES:
                    return None
                cur = conn.execute(
                    "INSERT INTO players (name, created_at) VALUES (?, ?)",
                    (name, int(time.time())),
                )
                return cur.lastrowid
        except sqlite3.IntegrityError:
            return None

    def get_player(self, player_id):
        return self.fetch_one(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (player_id,),
        )

    def get_player_by_name(self, name):
        return self.fetch_one(
            "SELECT player_id, name, created_at FROM players WHERE name = ?",
            (name,),
        )

    def list_players(self):
        return self.fetch_all(
            "SELECT player_id, name, created_at FROM players ORDER BY player_id"
        )

    def delete_player(self, player_id):
        with self.transaction() as conn:
            cur = conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cur.rowcount > 0

    # -------------------------------------------------------------- games
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Create an ongoing battle record and return its game_id."""
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        with self.transaction() as conn:
            cur = conn.execute(
                "INSERT INTO games (game_type, player1_id, player2_id, start_time, "
                "total_moves, move_sequence, status) VALUES (?, ?, ?, ?, 0, '', ?)",
                (game_type, player1_id, player2_id, int(start_time), STATUS_ONGOING),
            )
            return cur.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        """Mark a battle as finished. move_sequence may be a list or a string."""
        if isinstance(move_sequence, str):
            sequence = move_sequence
        else:
            sequence = " ".join(str(move) for move in move_sequence)
        with self.transaction() as conn:
            conn.execute(
                "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
                "move_sequence = ?, status = ? WHERE game_id = ?",
                (winner_id, int(end_time), int(total_moves), sequence,
                 STATUS_FINISHED, game_id),
            )

    def set_game_status(self, game_id, status):
        with self.transaction() as conn:
            conn.execute("UPDATE games SET status = ? WHERE game_id = ?", (status, game_id))

    def get_game(self, game_id):
        return self.fetch_one(_GAME_SELECT + " WHERE g.game_id = ?", (game_id,))

    def list_games(self, status=None, game_type=None):
        conditions = []
        params = []
        if status is not None:
            conditions.append("g.status = ?")
            params.append(status)
        if game_type is not None:
            conditions.append("g.game_type = ?")
            params.append(game_type)
        sql = _GAME_SELECT
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY g.start_time DESC, g.game_id DESC"
        return self.fetch_all(sql, params)

    def get_ongoing_games(self):
        return self.list_games(status=STATUS_ONGOING)

    # ----------------------------------------------------- real-time logs
    def append_moves(self, game_id, moves):
        """Batch-save (move_index, move_text) pairs for a game."""
        if not moves:
            return
        with self.transaction() as conn:
            conn.executemany(
                "INSERT OR REPLACE INTO game_moves (game_id, move_index, move_text) "
                "VALUES (?, ?, ?)",
                [(game_id, index, text) for index, text in moves],
            )

    def delete_move(self, game_id, move_index):
        with self.transaction() as conn:
            conn.execute(
                "DELETE FROM game_moves WHERE game_id = ? AND move_index = ?",
                (game_id, move_index),
            )

    def get_game_moves(self, game_id):
        rows = self.fetch_all(
            "SELECT move_text FROM game_moves WHERE game_id = ? ORDER BY move_index",
            (game_id,),
        )
        return [row["move_text"] for row in rows]

    def log_operation(self, game_id, description):
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO game_operations (game_id, op_time, description) VALUES (?, ?, ?)",
                (game_id, int(time.time()), description),
            )

    def get_operations(self, game_id):
        return self.fetch_all(
            "SELECT op_time, description FROM game_operations WHERE game_id = ? ORDER BY id",
            (game_id,),
        )

    # -------------------------------------------------------------- admin
    def clear_all_data(self):
        """Delete every record and reset identifiers to the default state."""
        with self.transaction() as conn:
            for table in ("game_operations", "game_moves", "games", "players"):
                conn.execute(f"DELETE FROM {table}")
            conn.execute("DELETE FROM sqlite_sequence")
