"""SQLite data access layer with automatic table creation and transaction management."""

import os
import sqlite3
import time
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")
STATUS_ONGOING = "ongoing"
STATUS_FINISHED = "finished"


def _join_moves(move_sequence):
    if move_sequence is None:
        return ""
    if isinstance(move_sequence, str):
        return move_sequence.strip()
    return " ".join(str(move) for move in move_sequence)


class DatabaseManager:
    """Owns the SQLite connection and exposes CRUD helpers for players, games and logs."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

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

    def _create_tables(self):
        with self.transaction() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS players (
                    player_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    created_at INTEGER NOT NULL
                )
                """
            )
            conn.execute(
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
                    result_reason TEXT,
                    created_at INTEGER NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS operation_logs (
                    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    game_id INTEGER NOT NULL,
                    action TEXT NOT NULL,
                    detail TEXT NOT NULL DEFAULT '',
                    timestamp INTEGER NOT NULL
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_logs_game ON operation_logs(game_id)")

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    # ----- players -----
    def create_player_row(self, name):
        try:
            with self.transaction() as conn:
                cur = conn.execute(
                    "INSERT INTO players (name, created_at) VALUES (?, ?)",
                    (name, int(time.time())),
                )
                return cur.lastrowid
        except sqlite3.IntegrityError:
            return None

    def get_player_row(self, player_id):
        row = self.conn.execute(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (player_id,),
        ).fetchone()
        return dict(row) if row else None

    def get_player_row_by_name(self, name):
        row = self.conn.execute(
            "SELECT player_id, name, created_at FROM players WHERE name = ?",
            (name,),
        ).fetchone()
        return dict(row) if row else None

    def list_player_rows(self):
        rows = self.conn.execute(
            "SELECT player_id, name, created_at FROM players ORDER BY player_id"
        ).fetchall()
        return [dict(row) for row in rows]

    def delete_player_row(self, player_id):
        with self.transaction() as conn:
            cur = conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cur.rowcount > 0

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        with self.transaction() as conn:
            cur = conn.execute(
                """
                INSERT INTO games (game_type, player1_id, player2_id, start_time,
                                   total_moves, move_sequence, status, created_at)
                VALUES (?, ?, ?, ?, 0, '', ?, ?)
                """,
                (game_type, player1_id, player2_id, int(start_time), STATUS_ONGOING,
                 int(time.time())),
            )
            return cur.lastrowid

    def save_progress(self, game_id, total_moves, move_sequence):
        """Cache the current move list of an ongoing game (used every few moves)."""
        with self.transaction() as conn:
            conn.execute(
                "UPDATE games SET total_moves = ?, move_sequence = ? WHERE game_id = ?",
                (int(total_moves), _join_moves(move_sequence), game_id),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence,
                    result_reason=None):
        with self.transaction() as conn:
            conn.execute(
                """
                UPDATE games
                SET winner_id = ?, end_time = ?, total_moves = ?, move_sequence = ?,
                    status = ?, result_reason = ?
                WHERE game_id = ?
                """,
                (winner_id, int(end_time), int(total_moves), _join_moves(move_sequence),
                 STATUS_FINISHED, result_reason, game_id),
            )

    def add_log(self, game_id, action, detail="", timestamp=None):
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO operation_logs (game_id, action, detail, timestamp) "
                "VALUES (?, ?, ?, ?)",
                (game_id, action, detail, int(timestamp or time.time())),
            )

    def get_game(self, game_id):
        row = self.conn.execute("SELECT * FROM games WHERE game_id = ?", (game_id,)).fetchone()
        return dict(row) if row else None

    def list_games(self, status=None, game_type=None):
        clauses = []
        params = []
        if status is not None:
            clauses.append("status = ?")
            params.append(status)
        if game_type is not None:
            clauses.append("game_type = ?")
            params.append(game_type)
        sql = "SELECT * FROM games"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY start_time, game_id"
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    def get_game_logs(self, game_id):
        rows = self.conn.execute(
            "SELECT log_id, game_id, action, detail, timestamp FROM operation_logs "
            "WHERE game_id = ? ORDER BY log_id",
            (game_id,),
        ).fetchall()
        return [dict(row) for row in rows]

    def clear_all_data(self):
        with self.transaction() as conn:
            conn.execute("DELETE FROM operation_logs")
            conn.execute("DELETE FROM games")
            conn.execute("DELETE FROM players")
