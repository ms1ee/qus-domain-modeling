"""SQLite persistence layer: players, battle records, move cache and operation logs."""
import sqlite3
import time
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")

SCHEMA = """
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
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS move_cache (
    game_id INTEGER NOT NULL,
    move_index INTEGER NOT NULL,
    move_text TEXT NOT NULL,
    PRIMARY KEY (game_id, move_index)
);
CREATE TABLE IF NOT EXISTS operation_logs (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id INTEGER NOT NULL,
    operation TEXT NOT NULL,
    detail TEXT,
    created_at INTEGER NOT NULL
);
"""


class DatabaseManager:
    """Wraps an SQLite connection with automatic schema creation and transactions."""

    def __init__(self, db_path):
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
        """Run a block inside a transaction; commit on success, roll back on error."""
        with self.conn:
            yield self.conn

    def _execute(self, sql, params=()):
        with self.conn:
            return self.conn.execute(sql, params)

    def fetch_all(self, sql, params=()):
        rows = self.conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def fetch_one(self, sql, params=()):
        row = self.conn.execute(sql, params).fetchone()
        return dict(row) if row is not None else None

    # ----- battles -------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        now = int(time.time())
        cur = self._execute(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, end_time, "
            "total_moves, winner_id, move_sequence, status, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, NULL, 0, NULL, '', 'ongoing', ?, ?)",
            (game_type, player1_id, player2_id, int(start_time), now, now),
        )
        return cur.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        if isinstance(move_sequence, str):
            sequence = move_sequence
        else:
            sequence = " ".join(move_sequence)
        now = int(time.time())
        with self.conn:
            self.conn.execute(
                "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
                "move_sequence = ?, status = 'finished', updated_at = ? WHERE game_id = ?",
                (winner_id, int(end_time), int(total_moves), sequence, now, game_id),
            )
            self.conn.execute("DELETE FROM move_cache WHERE game_id = ?", (game_id,))

    def mark_game_status(self, game_id, status):
        self._execute(
            "UPDATE games SET status = ?, updated_at = ? WHERE game_id = ?",
            (status, int(time.time()), game_id),
        )

    def replace_cache(self, game_id, moves):
        """Replace the cached move list of a game (written every few moves)."""
        with self.conn:
            self.conn.execute("DELETE FROM move_cache WHERE game_id = ?", (game_id,))
            self.conn.executemany(
                "INSERT INTO move_cache (game_id, move_index, move_text) VALUES (?, ?, ?)",
                [(game_id, idx, text) for idx, text in enumerate(moves)],
            )

    def get_cached_moves(self, game_id):
        rows = self.conn.execute(
            "SELECT move_text FROM move_cache WHERE game_id = ? ORDER BY move_index",
            (game_id,),
        ).fetchall()
        return [row["move_text"] for row in rows]

    def log_operation(self, game_id, operation, detail=""):
        self._execute(
            "INSERT INTO operation_logs (game_id, operation, detail, created_at) "
            "VALUES (?, ?, ?, ?)",
            (game_id, operation, detail, int(time.time())),
        )

    def get_game(self, game_id):
        if game_id is None:
            return None
        return self.fetch_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def list_games(self):
        return self.fetch_all("SELECT * FROM games ORDER BY game_id DESC")

    def get_unfinished_games(self):
        return self.fetch_all(
            "SELECT * FROM games WHERE status = 'ongoing' ORDER BY game_id"
        )

    # ----- players -------------------------------------------------------
    def insert_player(self, name):
        cur = self._execute(
            "INSERT INTO players (name, created_at) VALUES (?, ?)",
            (name, int(time.time())),
        )
        return cur.lastrowid

    def get_player(self, player_id):
        return self.fetch_one("SELECT * FROM players WHERE player_id = ?", (player_id,))

    def get_player_by_name(self, name):
        return self.fetch_one("SELECT * FROM players WHERE name = ?", (name,))

    def list_players(self):
        return self.fetch_all("SELECT * FROM players ORDER BY player_id")

    def count_players(self):
        row = self.conn.execute("SELECT COUNT(*) AS n FROM players").fetchone()
        return int(row["n"])

    def delete_player(self, player_id):
        cur = self._execute("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cur.rowcount > 0

    # ----- maintenance ---------------------------------------------------
    def clear_all(self):
        with self.conn:
            for table in ("move_cache", "operation_logs", "games", "players"):
                self.conn.execute(f"DELETE FROM {table}")
