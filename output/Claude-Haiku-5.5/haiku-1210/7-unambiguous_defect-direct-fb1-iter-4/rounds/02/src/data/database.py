"""SQLite persistence layer for players, battle records and move logs."""

import os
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
    result_type TEXT,
    move_sequence TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'ongoing',
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS game_moves (
    game_id INTEGER NOT NULL,
    move_no INTEGER NOT NULL,
    move_text TEXT NOT NULL,
    PRIMARY KEY (game_id, move_no)
);

CREATE TABLE IF NOT EXISTS operation_logs (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id INTEGER NOT NULL,
    logged_at INTEGER NOT NULL,
    action TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time);
CREATE INDEX IF NOT EXISTS idx_games_status ON games(status);
"""


class DatabaseManager:
    """Owns the SQLite connection and exposes data operations."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            parent = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(parent, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self):
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    @contextmanager
    def _transaction(self):
        cursor = self.conn.cursor()
        try:
            yield cursor
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise
        finally:
            cursor.close()

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    # ----- players -----
    def create_player(self, name):
        """Insert a player. Returns the new player_id, or None on duplicate name."""
        try:
            with self._transaction() as cur:
                cur.execute(
                    "INSERT INTO players (name, created_at) VALUES (?, ?)",
                    (name, int(time.time())),
                )
                return cur.lastrowid
        except sqlite3.IntegrityError:
            return None

    def delete_player(self, player_id):
        with self._transaction() as cur:
            cur.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cur.rowcount > 0

    def get_players(self):
        rows = self.conn.execute(
            "SELECT player_id, name, created_at FROM players ORDER BY player_id"
        ).fetchall()
        return [dict(r) for r in rows]

    def get_player(self, player_id):
        row = self.conn.execute(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (player_id,),
        ).fetchone()
        return dict(row) if row else None

    def count_players(self):
        return self.conn.execute("SELECT COUNT(*) FROM players").fetchone()[0]

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Create an ongoing game record and return its game_id."""
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        with self._transaction() as cur:
            cur.execute(
                """INSERT INTO games (game_type, player1_id, player2_id, start_time,
                       total_moves, move_sequence, status, created_at)
                   VALUES (?, ?, ?, ?, 0, '', 'ongoing', ?)""",
                (game_type, player1_id, player2_id, int(start_time), int(time.time())),
            )
            return cur.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence, result_type=None):
        """Mark a game as finished and store its result."""
        if result_type is None:
            result_type = "draw" if winner_id is None else "win"
        with self._transaction() as cur:
            cur.execute(
                """UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?,
                       move_sequence = ?, result_type = ?, status = 'finished'
                   WHERE game_id = ?""",
                (winner_id, int(end_time), int(total_moves), move_sequence or "", result_type, game_id),
            )

    def save_moves(self, game_id, moves):
        """Replace the cached move list of a game (flushed every few moves)."""
        with self._transaction() as cur:
            cur.execute("DELETE FROM game_moves WHERE game_id = ?", (game_id,))
            cur.executemany(
                "INSERT INTO game_moves (game_id, move_no, move_text) VALUES (?, ?, ?)",
                [(game_id, i + 1, text) for i, text in enumerate(moves)],
            )
            cur.execute("UPDATE games SET total_moves = ? WHERE game_id = ?", (len(moves), game_id))

    def get_moves(self, game_id):
        rows = self.conn.execute(
            "SELECT move_text FROM game_moves WHERE game_id = ? ORDER BY move_no",
            (game_id,),
        ).fetchall()
        return [r["move_text"] for r in rows]

    def add_operation_log(self, game_id, action):
        with self._transaction() as cur:
            cur.execute(
                "INSERT INTO operation_logs (game_id, logged_at, action) VALUES (?, ?, ?)",
                (game_id, int(time.time()), action),
            )

    def get_operation_logs(self, game_id):
        rows = self.conn.execute(
            "SELECT logged_at, action FROM operation_logs WHERE game_id = ? ORDER BY log_id",
            (game_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    def get_game(self, game_id):
        row = self.conn.execute("SELECT * FROM games WHERE game_id = ?", (game_id,)).fetchone()
        return dict(row) if row else None

    def get_unfinished_games(self):
        rows = self.conn.execute(
            "SELECT * FROM games WHERE status = 'ongoing' ORDER BY start_time, game_id"
        ).fetchall()
        return [dict(r) for r in rows]

    def get_all_games(self):
        rows = self.conn.execute("SELECT * FROM games ORDER BY game_id").fetchall()
        return [dict(r) for r in rows]

    def get_games_for_analysis(self, game_type=None, status=None):
        sql = "SELECT * FROM games WHERE 1=1"
        params = []
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        if status:
            sql += " AND status = ?"
            params.append(status)
        sql += " ORDER BY game_id"
        rows = self.conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def clear_all_data(self):
        with self._transaction() as cur:
            for table in ("operation_logs", "game_moves", "games", "players"):
                cur.execute(f"DELETE FROM {table}")
