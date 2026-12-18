"""SQLite persistence layer with automatic table creation and transactions."""
import os
import sqlite3
import time
from contextlib import contextmanager

from utils.config import DEFAULT_DB_PATH

GAME_TYPES = ("gomoku", "xiangqi")

SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS players (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        created_at INTEGER NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS games (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL,
        player1_id INTEGER NOT NULL,
        player2_id INTEGER NOT NULL,
        start_time INTEGER NOT NULL,
        end_time INTEGER,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id INTEGER,
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'in_progress',
        result_reason TEXT,
        created_at INTEGER NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS game_moves (
        game_id INTEGER NOT NULL,
        move_index INTEGER NOT NULL,
        token TEXT NOT NULL,
        PRIMARY KEY (game_id, move_index)
    )""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        timestamp INTEGER NOT NULL,
        operation TEXT NOT NULL,
        detail TEXT
    )""",
)


class DatabaseManager:
    """Owns the SQLite connection and exposes data access helpers."""

    def __init__(self, db_path=None):
        self.db_path = db_path if db_path is not None else DEFAULT_DB_PATH
        if self.db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(self.db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        with self.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)

    @contextmanager
    def transaction(self):
        """Commit on success, roll back on any exception."""
        try:
            yield self.conn
        except Exception:
            self.conn.rollback()
            raise
        else:
            self.conn.commit()

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    # ----- low-level helpers -------------------------------------------------
    def _execute(self, sql, params=()):
        with self.transaction() as conn:
            return conn.execute(sql, params)

    def _query(self, sql, params=()):
        cur = self.conn.execute(sql, params)
        return [dict(row) for row in cur.fetchall()]

    def _query_scalar(self, sql, params=()):
        row = self.conn.execute(sql, params).fetchone()
        return row[0] if row else None

    # ----- players -----------------------------------------------------------
    def insert_player(self, name, created_at=None):
        """Insert a player. Returns the new id, or None if the name is taken."""
        try:
            cur = self._execute(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name, int(created_at or time.time())),
            )
            return cur.lastrowid
        except sqlite3.IntegrityError:
            return None

    def delete_player(self, player_id):
        cur = self._execute("DELETE FROM players WHERE id = ?", (player_id,))
        return cur.rowcount > 0

    def get_player(self, player_id):
        rows = self._query("SELECT id, name, created_at FROM players WHERE id = ?", (player_id,))
        return rows[0] if rows else None

    def list_players(self):
        return self._query("SELECT id, name, created_at FROM players ORDER BY id")

    def count_players(self):
        return self._query_scalar("SELECT COUNT(*) FROM players") or 0

    # ----- games -------------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"Unknown game type: {game_type}")
        cur = self._execute(
            """INSERT INTO games (game_type, player1_id, player2_id, start_time, end_time,
                   total_moves, winner_id, move_sequence, status, result_reason, created_at)
               VALUES (?, ?, ?, ?, NULL, 0, NULL, '', 'in_progress', NULL, ?)""",
            (game_type, player1_id, player2_id, int(start_time), int(time.time())),
        )
        return cur.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence, reason=None):
        """Mark a game finished. winner_id None means a draw."""
        self._execute(
            """UPDATE games SET end_time = ?, winner_id = ?, total_moves = ?,
                   move_sequence = ?, status = 'finished', result_reason = ?
               WHERE id = ?""",
            (int(end_time), winner_id, int(total_moves), move_sequence, reason, game_id),
        )

    def get_game(self, game_id):
        rows = self._query("SELECT * FROM games WHERE id = ?", (game_id,))
        return rows[0] if rows else None

    def list_games(self, game_type=None, status=None):
        sql = "SELECT * FROM games"
        clauses, params = [], []
        if game_type is not None:
            clauses.append("game_type = ?")
            params.append(game_type)
        if status is not None:
            clauses.append("status = ?")
            params.append(status)
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY start_time, id"
        return self._query(sql, params)

    def list_unfinished_games(self):
        return self.list_games(status="in_progress")

    def _sync_game_row(self, conn, game_id):
        rows = conn.execute(
            "SELECT token FROM game_moves WHERE game_id = ? ORDER BY move_index", (game_id,)
        ).fetchall()
        tokens = [row["token"] for row in rows]
        conn.execute(
            "UPDATE games SET total_moves = ?, move_sequence = ? WHERE id = ?",
            (len(tokens), ";".join(tokens), game_id),
        )

    def save_move_tokens(self, game_id, start_index, tokens):
        """Cache a batch of moves (real-time logging)."""
        if not tokens:
            return
        with self.transaction() as conn:
            conn.executemany(
                "INSERT OR REPLACE INTO game_moves (game_id, move_index, token) VALUES (?, ?, ?)",
                [(game_id, start_index + i, tok) for i, tok in enumerate(tokens)],
            )
            self._sync_game_row(conn, game_id)

    def delete_moves_from(self, game_id, start_index):
        """Remove cached moves at or after start_index (used by undo)."""
        with self.transaction() as conn:
            conn.execute(
                "DELETE FROM game_moves WHERE game_id = ? AND move_index >= ?",
                (game_id, start_index),
            )
            self._sync_game_row(conn, game_id)

    def load_moves(self, game_id):
        rows = self._query(
            "SELECT token FROM game_moves WHERE game_id = ? ORDER BY move_index", (game_id,)
        )
        return [row["token"] for row in rows]

    # ----- operation logs ----------------------------------------------------
    def add_operation_log(self, game_id, operation, detail=""):
        self._execute(
            "INSERT INTO operation_logs (game_id, timestamp, operation, detail) VALUES (?, ?, ?, ?)",
            (game_id, int(time.time()), operation, detail or ""),
        )

    def get_operation_logs(self, game_id):
        return self._query(
            "SELECT timestamp, operation, detail FROM operation_logs WHERE game_id = ? ORDER BY id",
            (game_id,),
        )

    # ----- maintenance -------------------------------------------------------
    def clear_all_data(self):
        with self.transaction() as conn:
            for table in ("operation_logs", "game_moves", "games", "players"):
                conn.execute(f"DELETE FROM {table}")
            conn.execute("DELETE FROM sqlite_sequence")
