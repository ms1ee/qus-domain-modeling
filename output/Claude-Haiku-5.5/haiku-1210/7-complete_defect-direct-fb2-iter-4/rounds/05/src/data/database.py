"""SQLite persistence layer for players, battle records and operation logs."""

import os
import sqlite3
import time
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")
MOVE_SEPARATOR = ";"

_SCHEMA = [
    """CREATE TABLE IF NOT EXISTS players (
        player_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        created_at INTEGER NOT NULL)""",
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
        status TEXT NOT NULL DEFAULT 'in_progress',
        result_reason TEXT,
        created_at INTEGER NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER,
        timestamp INTEGER NOT NULL,
        action TEXT NOT NULL,
        detail TEXT NOT NULL DEFAULT '')""",
]

_DATA_TABLES = ("operation_logs", "games", "players")


class DatabaseManager:
    """Owns the SQLite connection and provides all persistence operations."""

    def __init__(self, db_path=":memory:"):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    @contextmanager
    def transaction(self):
        """Run a block inside a transaction: commit on success, rollback on error."""
        try:
            yield self.conn
        except Exception:
            self.conn.rollback()
            raise
        else:
            self.conn.commit()

    def _create_tables(self):
        with self.transaction() as conn:
            for statement in _SCHEMA:
                conn.execute(statement)

    def close(self):
        if self.conn is not None:
            try:
                self.conn.close()
            finally:
                self.conn = None

    # ----- players -----
    def create_player(self, name):
        try:
            with self.transaction() as conn:
                cursor = conn.execute(
                    "INSERT INTO players (name, created_at) VALUES (?, ?)",
                    (name, int(time.time())),
                )
                return cursor.lastrowid
        except sqlite3.IntegrityError:
            return None

    def delete_player(self, player_id):
        with self.transaction() as conn:
            cursor = conn.execute(
                "DELETE FROM players WHERE player_id = ?", (player_id,)
            )
            return cursor.rowcount > 0

    def list_players(self):
        rows = self.conn.execute(
            "SELECT player_id, name FROM players ORDER BY player_id"
        ).fetchall()
        return [dict(r) for r in rows]

    def get_player(self, player_id):
        row = self.conn.execute(
            "SELECT player_id, name FROM players WHERE player_id = ?", (player_id,)
        ).fetchone()
        return dict(row) if row else None

    def get_player_name(self, player_id):
        if player_id is None:
            return "-"
        row = self.get_player(player_id)
        return row["name"] if row else f"未知玩家({player_id})"

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type!r}")
        with self.transaction() as conn:
            cursor = conn.execute(
                """INSERT INTO games (game_type, player1_id, player2_id, start_time,
                       total_moves, move_sequence, status, created_at)
                   VALUES (?, ?, ?, ?, 0, '', 'in_progress', ?)""",
                (game_type, player1_id, player2_id, start_time, int(time.time())),
            )
            return cursor.lastrowid

    def save_moves(self, game_id, moves):
        """Cache the move sequence of an unfinished game (moves: list or ';' string)."""
        if isinstance(moves, str):
            sequence = moves
            total = len([t for t in moves.split(MOVE_SEPARATOR) if t])
        else:
            tokens = [str(m) for m in (moves or [])]
            sequence = MOVE_SEPARATOR.join(tokens)
            total = len(tokens)
        with self.transaction() as conn:
            conn.execute(
                "UPDATE games SET move_sequence = ?, total_moves = ? WHERE game_id = ?",
                (sequence, total, game_id),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        if isinstance(move_sequence, str):
            sequence = move_sequence
        else:
            sequence = MOVE_SEPARATOR.join(str(m) for m in (move_sequence or []))
        with self.transaction() as conn:
            conn.execute(
                """UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?,
                       move_sequence = ?, status = 'finished'
                   WHERE game_id = ?""",
                (winner_id, end_time, total_moves, sequence, game_id),
            )

    def set_result_reason(self, game_id, reason):
        with self.transaction() as conn:
            conn.execute(
                "UPDATE games SET result_reason = ? WHERE game_id = ?",
                (reason, game_id),
            )

    def get_game(self, game_id):
        row = self.conn.execute(
            "SELECT * FROM games WHERE game_id = ?", (game_id,)
        ).fetchone()
        return dict(row) if row else None

    def get_games(self, game_type=None, status=None):
        sql = "SELECT * FROM games WHERE 1 = 1"
        params = []
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        if status is not None:
            sql += " AND status = ?"
            params.append(status)
        sql += " ORDER BY game_id"
        rows = self.conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def get_unfinished_games(self):
        return self.get_games(status="in_progress")

    # ----- operation logs -----
    def log_operation(self, game_id, action, detail=""):
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO operation_logs (game_id, timestamp, action, detail) "
                "VALUES (?, ?, ?, ?)",
                (game_id, int(time.time()), action, str(detail)),
            )

    def get_operation_logs(self, game_id=None):
        if game_id is None:
            rows = self.conn.execute(
                "SELECT * FROM operation_logs ORDER BY log_id"
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id",
                (game_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    # ----- maintenance -----
    def clear_all_data(self):
        with self.transaction() as conn:
            for table in _DATA_TABLES:
                conn.execute(f"DELETE FROM {table}")
            try:
                conn.execute("DELETE FROM sqlite_sequence")
            except sqlite3.OperationalError:
                pass
