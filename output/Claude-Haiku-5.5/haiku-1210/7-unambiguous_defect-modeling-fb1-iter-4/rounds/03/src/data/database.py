"""SQLite persistence layer for players, battle records and operation logs."""

import sqlite3
import time

GAME_TYPES = ("gomoku", "xiangqi")
STATUS_IN_PROGRESS = "inProgress"
STATUS_FINISHED = "finished"
STATUS_ABANDONED = "abandoned"

_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS players (
        player_id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        created_at REAL NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS games (
        game_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL,
        player1_id TEXT NOT NULL,
        player2_id TEXT NOT NULL,
        start_time REAL NOT NULL,
        end_time REAL,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id TEXT,
        victory_result TEXT,
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'inProgress')""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER,
        action TEXT NOT NULL,
        timestamp REAL NOT NULL,
        details TEXT NOT NULL DEFAULT '')""",
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
    "CREATE INDEX IF NOT EXISTS idx_logs_game ON operation_logs(game_id)",
)


class DatabaseManager:
    """Thin transactional wrapper around a SQLite database."""

    def __init__(self, db_path="boardgame.db"):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        with self.conn:
            for statement in _SCHEMA:
                self.conn.execute(statement)

    def _write(self, sql, params=()):
        # Each write runs in its own transaction: commit on success, rollback on error.
        with self.conn:
            return self.conn.execute(sql, params)

    def _query(self, sql, params=()):
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    def close(self):
        self.conn.close()

    # ----- players -----------------------------------------------------------
    def create_player(self, player_id, name, created_at=None):
        if created_at is None:
            created_at = time.time()
        try:
            self._write(
                "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
                (player_id, name, float(created_at)),
            )
        except sqlite3.IntegrityError:
            return False
        return True

    def delete_player(self, player_id):
        cur = self._write("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cur.rowcount > 0

    def get_player(self, player_id):
        rows = self._query("SELECT * FROM players WHERE player_id = ?", (player_id,))
        return rows[0] if rows else None

    def list_players(self):
        return self._query("SELECT * FROM players ORDER BY player_id")

    def count_players(self):
        return self.conn.execute("SELECT COUNT(*) FROM players").fetchone()[0]

    # ----- games -------------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unknown game type: {game_type}")
        cur = self._write(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, status) "
            "VALUES (?, ?, ?, ?, ?)",
            (game_type, player1_id, player2_id, float(start_time), STATUS_IN_PROGRESS),
        )
        return cur.lastrowid

    def update_game_progress(self, game_id, total_moves, move_sequence):
        self._write(
            "UPDATE games SET total_moves = ?, move_sequence = ? WHERE game_id = ?",
            (int(total_moves), move_sequence, game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence, reason=""):
        result = f"{winner_id} wins" if winner_id else "draw"
        if reason:
            result = f"{result} ({reason})"
        self._write(
            "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
            "move_sequence = ?, victory_result = ?, status = ? WHERE game_id = ?",
            (winner_id, float(end_time), int(total_moves), move_sequence,
             result, STATUS_FINISHED, game_id),
        )

    def mark_abandoned(self, game_id, end_time):
        self._write(
            "UPDATE games SET end_time = ?, victory_result = ?, status = ? WHERE game_id = ?",
            (float(end_time), "abandoned", STATUS_ABANDONED, game_id),
        )

    def get_game(self, game_id):
        rows = self._query("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def list_games(self, game_type=None, status=None):
        sql = "SELECT * FROM games WHERE 1 = 1"
        params = []
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        if status:
            sql += " AND status = ?"
            params.append(status)
        sql += " ORDER BY start_time, game_id"
        return self._query(sql, tuple(params))

    def get_in_progress_games(self):
        return self.list_games(status=STATUS_IN_PROGRESS)

    def recover_unfinished_games(self):
        """Return unfinished battles so they can be restored after an abnormal exit."""
        return self.get_in_progress_games()

    # ----- operation logs ----------------------------------------------------
    def add_operation_log(self, game_id, action, details="", timestamp=None):
        if timestamp is None:
            timestamp = time.time()
        self._write(
            "INSERT INTO operation_logs (game_id, action, timestamp, details) VALUES (?, ?, ?, ?)",
            (game_id, action, float(timestamp), details),
        )

    def get_operation_logs(self, game_id):
        return self._query(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    # ----- maintenance -------------------------------------------------------
    def clear_all_data(self):
        with self.conn:
            self.conn.execute("DELETE FROM operation_logs")
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
