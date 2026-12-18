"""SQLite persistence layer for players, battles, caches and operation logs."""
import sqlite3
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")
KEY_MOVE_COUNT = 10

SCHEMA = """
CREATE TABLE IF NOT EXISTS players (
    player_id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS games (
    game_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
    player1_id TEXT NOT NULL,
    player2_id TEXT NOT NULL,
    start_time REAL NOT NULL,
    end_time REAL,
    total_moves INTEGER NOT NULL DEFAULT 0,
    winner_id TEXT,
    move_sequence TEXT NOT NULL DEFAULT '',
    key_move_sequence TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'in_progress',
    last_flushed_move INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS battle_cache (
    game_id INTEGER PRIMARY KEY,
    batch_size INTEGER NOT NULL DEFAULT 5,
    last_flushed_move INTEGER NOT NULL DEFAULT 0,
    snapshot TEXT NOT NULL DEFAULT '',
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS operation_logs (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id INTEGER,
    operation_type TEXT NOT NULL,
    timestamp REAL NOT NULL,
    description TEXT NOT NULL DEFAULT ''
);
"""


class DatabaseManager:
    """Thin wrapper around sqlite3 with automatic table creation."""

    def __init__(self, db_path="boardgame.db"):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    @contextmanager
    def transaction(self):
        """Commit on success, roll back on any exception."""
        try:
            yield self.conn
            self.conn.commit()
        except BaseException:
            self.conn.rollback()
            raise

    def _query(self, sql, params=()):
        cur = self.conn.execute(sql, params)
        return [dict(row) for row in cur.fetchall()]

    def _query_one(self, sql, params=()):
        rows = self._query(sql, params)
        return rows[0] if rows else None

    # ----- players -----
    def insert_player(self, player_id, name, created_at):
        try:
            with self.transaction() as conn:
                conn.execute(
                    "INSERT INTO players(player_id, name, created_at) VALUES (?, ?, ?)",
                    (player_id, name, created_at),
                )
        except sqlite3.IntegrityError:
            return False
        return True

    def fetch_players(self):
        return self._query(
            "SELECT player_id, name, created_at FROM players ORDER BY created_at, name"
        )

    def get_player_row(self, player_id):
        return self._query_one(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (player_id,),
        )

    def player_name_exists(self, name):
        return self._query_one("SELECT 1 AS found FROM players WHERE name = ?", (name,)) is not None

    def remove_player(self, player_id):
        with self.transaction() as conn:
            cur = conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cur.rowcount > 0

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unknown game type: {game_type}")
        with self.transaction() as conn:
            cur = conn.execute(
                "INSERT INTO games(game_type, player1_id, player2_id, start_time, status) "
                "VALUES (?, ?, ?, ?, 'in_progress')",
                (game_type, player1_id, player2_id, start_time),
            )
            game_id = cur.lastrowid
        return game_id

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        tokens = move_sequence.split() if move_sequence else []
        key_sequence = " ".join(tokens[:KEY_MOVE_COUNT])
        with self.transaction() as conn:
            conn.execute(
                "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
                "move_sequence = ?, key_move_sequence = ?, status = 'finished', "
                "last_flushed_move = ? WHERE game_id = ?",
                (winner_id, end_time, total_moves, move_sequence, key_sequence,
                 total_moves, game_id),
            )
            conn.execute("DELETE FROM battle_cache WHERE game_id = ?", (game_id,))

    def save_cache(self, game_id, last_flushed_move, snapshot, timestamp):
        """Flush a batch of moves: update the game and its battle cache."""
        with self.transaction() as conn:
            conn.execute(
                "UPDATE games SET move_sequence = ?, total_moves = ?, last_flushed_move = ? "
                "WHERE game_id = ? AND status = 'in_progress'",
                (snapshot, last_flushed_move, last_flushed_move, game_id),
            )
            conn.execute(
                "INSERT OR REPLACE INTO battle_cache(game_id, batch_size, last_flushed_move, "
                "snapshot, updated_at) VALUES (?, 5, ?, ?, ?)",
                (game_id, last_flushed_move, snapshot, timestamp),
            )

    def get_game(self, game_id):
        return self._query_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def get_cache(self, game_id):
        return self._query_one("SELECT * FROM battle_cache WHERE game_id = ?", (game_id,))

    def get_unfinished_games(self):
        return self._query(
            "SELECT * FROM games WHERE status = 'in_progress' ORDER BY game_id"
        )

    def list_games(self):
        return self._query("SELECT * FROM games ORDER BY game_id")

    def fetch_games(self, game_type=None, since=None, finished_only=False):
        sql = "SELECT * FROM games WHERE 1 = 1"
        params = []
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        if since is not None:
            sql += " AND start_time >= ?"
            params.append(since)
        if finished_only:
            sql += " AND status = 'finished'"
        sql += " ORDER BY game_id"
        return self._query(sql, params)

    # ----- logs -----
    def add_operation_log(self, game_id, operation_type, description, timestamp=None):
        import time as _time

        ts = timestamp if timestamp is not None else _time.time()
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO operation_logs(game_id, operation_type, timestamp, description) "
                "VALUES (?, ?, ?, ?)",
                (game_id, operation_type, ts, description),
            )

    def get_operation_logs(self, game_id=None):
        if game_id is None:
            return self._query("SELECT * FROM operation_logs ORDER BY log_id")
        return self._query(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    # ----- maintenance -----
    def clear_all_data(self):
        with self.transaction() as conn:
            conn.execute("DELETE FROM operation_logs")
            conn.execute("DELETE FROM battle_cache")
            conn.execute("DELETE FROM games")
            conn.execute("DELETE FROM players")
