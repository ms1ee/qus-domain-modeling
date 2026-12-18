"""SQLite persistence layer with automatic table creation and transactions."""
import os
import sqlite3
import threading
from contextlib import contextmanager

VALID_GAME_TYPES = ("gomoku", "xiangqi")


class DatabaseManager:
    """All SQLite access goes through this class."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self._lock = threading.RLock()
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    @contextmanager
    def transaction(self):
        """Commit on success, roll back on failure."""
        with self._lock:
            try:
                yield self.conn
                self.conn.commit()
            except Exception:
                self.conn.rollback()
                raise

    def _create_tables(self):
        with self.transaction() as conn:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS players (
                    player_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    created_at REAL NOT NULL)"""
            )
            conn.execute(
                """CREATE TABLE IF NOT EXISTS games (
                    game_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    game_type TEXT NOT NULL,
                    player1_id TEXT NOT NULL,
                    player2_id TEXT NOT NULL,
                    start_time REAL NOT NULL,
                    end_time REAL,
                    winner_id TEXT,
                    victory_result TEXT,
                    total_moves INTEGER NOT NULL DEFAULT 0,
                    move_sequence TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'ongoing')"""
            )
            conn.execute(
                """CREATE TABLE IF NOT EXISTS operation_logs (
                    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    game_id INTEGER NOT NULL,
                    action TEXT NOT NULL,
                    timestamp REAL NOT NULL)"""
            )
            conn.execute(
                """CREATE TABLE IF NOT EXISTS recovery_snapshots (
                    snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    game_id INTEGER NOT NULL,
                    move_count INTEGER NOT NULL,
                    board_state TEXT NOT NULL,
                    saved_at REAL NOT NULL)"""
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)")

    def close(self):
        with self._lock:
            self.conn.close()

    # ----------------------------------------------------------- query helpers
    def _query(self, sql, params=()):
        with self._lock:
            return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    def _query_one(self, sql, params=()):
        rows = self._query(sql, params)
        return rows[0] if rows else None

    # ----------------------------------------------------------------- players
    def add_player(self, player_id, name, created_at):
        try:
            with self.transaction() as conn:
                conn.execute(
                    "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
                    (player_id, name, created_at),
                )
            return True
        except sqlite3.IntegrityError:
            return False

    def delete_player(self, player_id):
        with self.transaction() as conn:
            cur = conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cur.rowcount > 0

    def get_player(self, player_id):
        return self._query_one("SELECT * FROM players WHERE player_id = ?", (player_id,))

    def list_players(self):
        return self._query("SELECT * FROM players ORDER BY created_at, player_id")

    def count_players(self):
        return self._query_one("SELECT COUNT(*) AS n FROM players")["n"]

    # ------------------------------------------------------------------ games
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in VALID_GAME_TYPES:
            raise ValueError(f"unknown game type: {game_type}")
        with self.transaction() as conn:
            cur = conn.execute(
                """INSERT INTO games (game_type, player1_id, player2_id, start_time, status)
                   VALUES (?, ?, ?, ?, 'ongoing')""",
                (game_type, player1_id, player2_id, start_time),
            )
            return cur.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        with self.transaction() as conn:
            conn.execute(
                """UPDATE games SET winner_id = ?, victory_result = ?, end_time = ?,
                       total_moves = ?, move_sequence = ?, status = 'finished'
                   WHERE game_id = ?""",
                (winner_id, winner_id if winner_id else "draw", end_time,
                 total_moves, move_sequence, game_id),
            )

    def mark_game_status(self, game_id, status):
        with self.transaction() as conn:
            conn.execute("UPDATE games SET status = ? WHERE game_id = ?", (status, game_id))

    def get_game(self, game_id):
        return self._query_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def list_games(self, status=None, game_type=None, since=None):
        clauses, params = [], []
        if status is not None:
            clauses.append("status = ?")
            params.append(status)
        if game_type is not None:
            clauses.append("game_type = ?")
            params.append(game_type)
        if since is not None:
            clauses.append("start_time >= ?")
            params.append(since)
        sql = "SELECT * FROM games"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY game_id"
        return self._query(sql, params)

    # ------------------------------------------------------------- logs/snapshots
    def add_operation_log(self, game_id, action, timestamp):
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO operation_logs (game_id, action, timestamp) VALUES (?, ?, ?)",
                (game_id, action, timestamp),
            )

    def get_operation_logs(self, game_id):
        return self._query(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,))

    def save_snapshot(self, game_id, move_count, board_state, saved_at):
        with self.transaction() as conn:
            conn.execute(
                """INSERT INTO recovery_snapshots (game_id, move_count, board_state, saved_at)
                   VALUES (?, ?, ?, ?)""",
                (game_id, move_count, board_state, saved_at),
            )

    def get_latest_snapshot(self, game_id):
        return self._query_one(
            """SELECT * FROM recovery_snapshots WHERE game_id = ?
               ORDER BY snapshot_id DESC LIMIT 1""",
            (game_id,),
        )

    # ------------------------------------------------------------------ admin
    def clear_all_data(self):
        with self.transaction() as conn:
            conn.execute("DELETE FROM recovery_snapshots")
            conn.execute("DELETE FROM operation_logs")
            conn.execute("DELETE FROM games")
            conn.execute("DELETE FROM players")
