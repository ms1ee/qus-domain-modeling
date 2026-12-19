"""SQLite persistence layer for players, battles, and operation logs."""

import os
import sqlite3
import time
import uuid
from contextlib import contextmanager

VALID_GAME_TYPES = ("gomoku", "xiangqi")


class DatabaseManager:
    """Wraps a SQLite connection with automatic table creation and transactions."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self._conn = sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row
        self._create_tables()

    def close(self):
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    @contextmanager
    def _transaction(self):
        if self._conn is None:
            raise RuntimeError("数据库连接已关闭")
        cursor = self._conn.cursor()
        try:
            yield cursor
            self._conn.commit()
        except Exception:
            self._conn.rollback()
            raise
        finally:
            cursor.close()

    def _query_all(self, sql, params=()):
        with self._transaction() as cursor:
            cursor.execute(sql, params)
            return [dict(row) for row in cursor.fetchall()]

    def _query_one(self, sql, params=()):
        with self._transaction() as cursor:
            cursor.execute(sql, params)
            row = cursor.fetchone()
            return dict(row) if row is not None else None

    def _create_tables(self):
        with self._transaction() as cursor:
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS players (
                    player_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL UNIQUE,
                    created_at REAL NOT NULL
                )
                """
            )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS games (
                    game_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    game_type TEXT NOT NULL,
                    player1_id TEXT NOT NULL,
                    player2_id TEXT NOT NULL,
                    start_time REAL NOT NULL,
                    end_time REAL,
                    winner_id TEXT,
                    result TEXT NOT NULL DEFAULT 'UNFINISHED',
                    total_moves INTEGER NOT NULL DEFAULT 0,
                    move_sequence TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'IN_PROGRESS'
                )
                """
            )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS operation_logs (
                    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    game_id INTEGER NOT NULL,
                    operation_type TEXT NOT NULL,
                    timestamp REAL NOT NULL,
                    details TEXT NOT NULL DEFAULT ''
                )
                """
            )

    # ----- players -----

    def create_player(self, name):
        """Insert a player and return the generated player_id, or None on failure."""
        name = (name or "").strip()
        if not name:
            return None
        player_id = "P" + uuid.uuid4().hex[:8].upper()
        try:
            with self._transaction() as cursor:
                cursor.execute(
                    "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
                    (player_id, name, time.time()),
                )
        except sqlite3.IntegrityError:
            return None
        return player_id

    def get_player(self, player_id):
        return self._query_one("SELECT * FROM players WHERE player_id = ?", (str(player_id),))

    def list_players(self):
        return self._query_all("SELECT * FROM players ORDER BY created_at, name")

    def delete_player(self, player_id):
        with self._transaction() as cursor:
            cursor.execute("DELETE FROM players WHERE player_id = ?", (str(player_id),))
            return cursor.rowcount > 0

    # ----- games -----

    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Create a battle record and return its game_id."""
        if game_type not in VALID_GAME_TYPES:
            raise ValueError("未知的游戏类型: %s" % game_type)
        with self._transaction() as cursor:
            cursor.execute(
                """
                INSERT INTO games (game_type, player1_id, player2_id, start_time,
                                   result, total_moves, move_sequence, status)
                VALUES (?, ?, ?, ?, 'UNFINISHED', 0, '', 'IN_PROGRESS')
                """,
                (game_type, str(player1_id), str(player2_id), float(start_time)),
            )
            return cursor.lastrowid

    def _complete_game(self, game_id, winner_id, end_time, total_moves, move_sequence, result):
        with self._transaction() as cursor:
            cursor.execute(
                """
                UPDATE games
                SET winner_id = ?, end_time = ?, total_moves = ?, move_sequence = ?,
                    result = ?, status = 'FINISHED'
                WHERE game_id = ?
                """,
                (
                    None if winner_id is None else str(winner_id),
                    float(end_time),
                    int(total_moves),
                    move_sequence or "",
                    result,
                    int(game_id),
                ),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        """Finish a battle. winner_id None means a draw."""
        result = "DRAW" if winner_id is None else "WIN"
        self._complete_game(game_id, winner_id, end_time, total_moves, move_sequence, result)

    def mark_forfeit(self, game_id, winner_id, end_time, total_moves, move_sequence):
        """Finish a battle by forfeit; winner_id is the player who did not forfeit."""
        self._complete_game(game_id, winner_id, end_time, total_moves, move_sequence, "FORFEIT")

    def update_game_progress(self, game_id, total_moves, move_sequence):
        with self._transaction() as cursor:
            cursor.execute(
                "UPDATE games SET total_moves = ?, move_sequence = ? WHERE game_id = ?",
                (int(total_moves), move_sequence or "", int(game_id)),
            )

    def mark_recovered(self, game_id):
        with self._transaction() as cursor:
            cursor.execute(
                "UPDATE games SET status = 'RECOVERED' WHERE game_id = ? AND result = 'UNFINISHED'",
                (int(game_id),),
            )

    def get_game(self, game_id):
        try:
            game_id = int(game_id)
        except (TypeError, ValueError):
            return None
        return self._query_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def list_games(self):
        return self._query_all("SELECT * FROM games ORDER BY game_id")

    def list_unfinished_games(self):
        return self._query_all(
            "SELECT * FROM games WHERE result = 'UNFINISHED' "
            "AND status IN ('IN_PROGRESS', 'RECOVERED') ORDER BY game_id"
        )

    def list_finished_games(self, game_type=None):
        if game_type is None:
            return self._query_all("SELECT * FROM games WHERE result != 'UNFINISHED' ORDER BY game_id")
        return self._query_all(
            "SELECT * FROM games WHERE result != 'UNFINISHED' AND game_type = ? ORDER BY game_id",
            (game_type,),
        )

    # ----- operation logs -----

    def add_operation_log(self, game_id, operation_type, details="", timestamp=None):
        with self._transaction() as cursor:
            cursor.execute(
                "INSERT INTO operation_logs (game_id, operation_type, timestamp, details) "
                "VALUES (?, ?, ?, ?)",
                (
                    int(game_id),
                    str(operation_type),
                    float(time.time() if timestamp is None else timestamp),
                    str(details),
                ),
            )

    def get_operation_logs(self, game_id):
        return self._query_all(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id",
            (int(game_id),),
        )

    # ----- maintenance -----

    def clear_all_data(self):
        with self._transaction() as cursor:
            cursor.execute("DELETE FROM operation_logs")
            cursor.execute("DELETE FROM games")
            cursor.execute("DELETE FROM players")
