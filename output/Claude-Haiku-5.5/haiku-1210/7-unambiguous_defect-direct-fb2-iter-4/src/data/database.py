"""SQLite persistence layer: players, battle records, move cache and operation logs."""

import os
import sqlite3
import time
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")
UNFINISHED_STATUS = "ongoing"
FINISHED_STATUS = "finished"
DRAW_STATUS = "draw"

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
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS game_moves (
    game_id INTEGER NOT NULL,
    move_index INTEGER NOT NULL,
    notation TEXT NOT NULL,
    PRIMARY KEY (game_id, move_index)
);
CREATE TABLE IF NOT EXISTS operation_log (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id INTEGER,
    timestamp INTEGER NOT NULL,
    action TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT ''
);
"""


class DatabaseManager:
    """Owns the SQLite connection and exposes the persistence operations."""

    def __init__(self, db_path=":memory:"):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA_SQL)
        self.conn.commit()

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    @contextmanager
    def transaction(self):
        """Run a block inside a transaction; commit on success, roll back on error."""
        cursor = self.conn.cursor()
        try:
            yield cursor
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise
        finally:
            cursor.close()

    def query(self, sql, params=()):
        cursor = self.conn.cursor()
        try:
            cursor.execute(sql, params)
            return cursor.fetchall()
        finally:
            cursor.close()

    # ------------------------------------------------------------------ games
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Insert a new unfinished battle and return its game_id."""
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        now = int(time.time())
        with self.transaction() as cur:
            cur.execute(
                "INSERT INTO games (game_type, player1_id, player2_id, start_time, "
                "total_moves, move_sequence, status, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, 0, '', ?, ?, ?)",
                (game_type, player1_id, player2_id, int(start_time),
                 UNFINISHED_STATUS, now, now),
            )
            game_id = cur.lastrowid
        return game_id

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        """Mark a battle as finished. winner_id None means a draw."""
        if not isinstance(move_sequence, str):
            move_sequence = " ".join(str(m) for m in move_sequence)
        status = FINISHED_STATUS if winner_id is not None else DRAW_STATUS
        with self.transaction() as cur:
            cur.execute(
                "UPDATE games SET winner_id=?, end_time=?, total_moves=?, "
                "move_sequence=?, status=?, updated_at=? WHERE game_id=?",
                (winner_id, int(end_time), int(total_moves), move_sequence,
                 status, int(time.time()), game_id),
            )
            updated = cur.rowcount > 0
        return updated

    def get_game(self, game_id):
        rows = self.query("SELECT * FROM games WHERE game_id=?", (game_id,))
        return dict(rows[0]) if rows else None

    def list_games(self, status=None):
        if status is None:
            rows = self.query("SELECT * FROM games ORDER BY start_time DESC, game_id DESC")
        else:
            rows = self.query(
                "SELECT * FROM games WHERE status=? ORDER BY start_time DESC, game_id DESC",
                (status,),
            )
        return [dict(r) for r in rows]

    def list_unfinished_games(self):
        rows = self.query(
            "SELECT * FROM games WHERE status=? ORDER BY start_time, game_id",
            (UNFINISHED_STATUS,),
        )
        return [dict(r) for r in rows]

    # ------------------------------------------------------------- move cache
    def cache_moves(self, game_id, notations):
        """Replace the cached move list of a battle and refresh its progress fields."""
        notations = list(notations)
        now = int(time.time())
        with self.transaction() as cur:
            cur.execute("DELETE FROM game_moves WHERE game_id=?", (game_id,))
            cur.executemany(
                "INSERT INTO game_moves (game_id, move_index, notation) VALUES (?, ?, ?)",
                [(game_id, i, n) for i, n in enumerate(notations)],
            )
            cur.execute(
                "UPDATE games SET total_moves=?, move_sequence=?, updated_at=? "
                "WHERE game_id=?",
                (len(notations), " ".join(notations), now, game_id),
            )

    def load_move_cache(self, game_id):
        rows = self.query(
            "SELECT notation FROM game_moves WHERE game_id=? ORDER BY move_index",
            (game_id,),
        )
        return [r["notation"] for r in rows]

    def clear_move_cache(self, game_id):
        with self.transaction() as cur:
            cur.execute("DELETE FROM game_moves WHERE game_id=?", (game_id,))

    # ---------------------------------------------------------------- players
    def add_player(self, name):
        """Insert a player; returns player_id or None if the name already exists."""
        try:
            with self.transaction() as cur:
                cur.execute(
                    "INSERT INTO players (name, created_at) VALUES (?, ?)",
                    (name, int(time.time())),
                )
                player_id = cur.lastrowid
            return player_id
        except sqlite3.IntegrityError:
            return None

    def get_player(self, player_id):
        rows = self.query("SELECT * FROM players WHERE player_id=?", (player_id,))
        return dict(rows[0]) if rows else None

    def list_players(self):
        rows = self.query("SELECT * FROM players ORDER BY player_id")
        return [dict(r) for r in rows]

    def count_players(self):
        rows = self.query("SELECT COUNT(*) AS cnt FROM players")
        return rows[0]["cnt"]

    def delete_player(self, player_id):
        with self.transaction() as cur:
            cur.execute("DELETE FROM players WHERE player_id=?", (player_id,))
            return cur.rowcount > 0

    # ------------------------------------------------------------------- logs
    def add_log(self, game_id, action, detail=""):
        with self.transaction() as cur:
            cur.execute(
                "INSERT INTO operation_log (game_id, timestamp, action, detail) "
                "VALUES (?, ?, ?, ?)",
                (game_id, int(time.time()), action, str(detail)),
            )

    def list_logs(self, game_id=None):
        if game_id is None:
            rows = self.query("SELECT * FROM operation_log ORDER BY log_id")
        else:
            rows = self.query(
                "SELECT * FROM operation_log WHERE game_id=? ORDER BY log_id",
                (game_id,),
            )
        return [dict(r) for r in rows]

    # ------------------------------------------------------------------ admin
    def clear_all(self):
        """Delete every record, restoring the database to its empty default state."""
        with self.transaction() as cur:
            cur.execute("DELETE FROM game_moves")
            cur.execute("DELETE FROM operation_log")
            cur.execute("DELETE FROM games")
            cur.execute("DELETE FROM players")
            cur.execute("DELETE FROM sqlite_sequence")
