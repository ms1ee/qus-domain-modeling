"""SQLite persistence for players, battles and operation logs."""
import os
import sqlite3
import threading
import time
from contextlib import contextmanager

VALID_GAME_TYPES = ("gomoku", "xiangqi")


class DatabaseManager:
    """Owns the SQLite connection, creates tables and wraps writes in transactions."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._create_tables()

    @contextmanager
    def _transaction(self):
        """Yield a cursor inside a transaction; commit on success, roll back on error."""
        with self._lock:
            cursor = self._conn.cursor()
            try:
                yield cursor
                self._conn.commit()
            except BaseException:
                self._conn.rollback()
                raise
            finally:
                cursor.close()

    def _create_tables(self):
        statements = [
            """CREATE TABLE IF NOT EXISTS players (
                player_id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                created_at REAL NOT NULL,
                level INTEGER NOT NULL DEFAULT 1)""",
            """CREATE TABLE IF NOT EXISTS games (
                game_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_type TEXT NOT NULL,
                player1_id INTEGER NOT NULL,
                player2_id INTEGER NOT NULL,
                start_time REAL NOT NULL,
                end_time REAL,
                winner_id INTEGER,
                result TEXT,
                total_moves INTEGER NOT NULL DEFAULT 0,
                move_sequence TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'in_progress')""",
            """CREATE TABLE IF NOT EXISTS operation_logs (
                log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_id INTEGER NOT NULL,
                operation_type TEXT NOT NULL,
                description TEXT NOT NULL,
                timestamp REAL NOT NULL)""",
            "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
            "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
            "CREATE INDEX IF NOT EXISTS idx_logs_game ON operation_logs(game_id)",
        ]
        with self._transaction() as cur:
            for statement in statements:
                cur.execute(statement)

    def close(self):
        with self._lock:
            self._conn.close()

    # ----- players -------------------------------------------------------
    def create_player(self, name, created_at=None, level=1):
        """Insert a player. Returns the new player_id, or None if the name already exists."""
        created_at = time.time() if created_at is None else created_at
        try:
            with self._transaction() as cur:
                cur.execute(
                    "INSERT INTO players(name, created_at, level) VALUES (?, ?, ?)",
                    (name, created_at, level),
                )
                return cur.lastrowid
        except sqlite3.IntegrityError:
            return None

    def get_players(self):
        with self._transaction() as cur:
            cur.execute("SELECT * FROM players ORDER BY player_id")
            return [dict(row) for row in cur.fetchall()]

    def get_player(self, player_id):
        with self._transaction() as cur:
            cur.execute("SELECT * FROM players WHERE player_id = ?", (player_id,))
            row = cur.fetchone()
            return dict(row) if row else None

    def get_player_by_name(self, name):
        with self._transaction() as cur:
            cur.execute("SELECT * FROM players WHERE name = ?", (name,))
            row = cur.fetchone()
            return dict(row) if row else None

    def count_players(self):
        with self._transaction() as cur:
            cur.execute("SELECT COUNT(*) AS n FROM players")
            return cur.fetchone()["n"]

    def delete_player(self, player_id):
        with self._transaction() as cur:
            cur.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cur.rowcount > 0

    def set_player_level(self, player_id, level):
        with self._transaction() as cur:
            cur.execute("UPDATE players SET level = ? WHERE player_id = ?", (level, player_id))
            return cur.rowcount > 0

    # ----- games ---------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Create an in-progress battle record and return its game_id."""
        if game_type not in VALID_GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        with self._transaction() as cur:
            cur.execute(
                "INSERT INTO games(game_type, player1_id, player2_id, start_time, status) "
                "VALUES (?, ?, ?, ?, 'in_progress')",
                (game_type, player1_id, player2_id, start_time),
            )
            return cur.lastrowid

    def update_game_progress(self, game_id, total_moves, move_sequence):
        """Cache flush: store the current move sequence of an in-progress battle."""
        with self._transaction() as cur:
            cur.execute(
                "UPDATE games SET total_moves = ?, move_sequence = ? "
                "WHERE game_id = ? AND status = 'in_progress'",
                (total_moves, move_sequence, game_id),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        """Mark a battle as finished. winner_id None means a draw."""
        result = "draw" if winner_id is None else "win"
        with self._transaction() as cur:
            cur.execute(
                "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
                "move_sequence = ?, result = ?, status = 'finished' WHERE game_id = ?",
                (winner_id, end_time, total_moves, move_sequence, result, game_id),
            )

    def get_game(self, game_id):
        with self._transaction() as cur:
            cur.execute("SELECT * FROM games WHERE game_id = ?", (game_id,))
            row = cur.fetchone()
            return dict(row) if row else None

    def query_games(self, status=None, game_type=None, since=None):
        """Return battle records joined with player names and levels, newest first."""
        sql = (
            "SELECT g.*, p1.name AS player1_name, p2.name AS player2_name, "
            "p1.level AS player1_level, p2.level AS player2_level "
            "FROM games g "
            "LEFT JOIN players p1 ON p1.player_id = g.player1_id "
            "LEFT JOIN players p2 ON p2.player_id = g.player2_id WHERE 1 = 1"
        )
        params = []
        if status:
            sql += " AND g.status = ?"
            params.append(status)
        if game_type:
            sql += " AND g.game_type = ?"
            params.append(game_type)
        if since is not None:
            sql += " AND g.start_time >= ?"
            params.append(since)
        sql += " ORDER BY g.start_time DESC, g.game_id DESC"
        with self._transaction() as cur:
            cur.execute(sql, params)
            return [dict(row) for row in cur.fetchall()]

    def get_unfinished_games(self):
        return self.query_games(status="in_progress")

    # ----- operation logs ------------------------------------------------
    def add_operation_log(self, game_id, operation_type, description, timestamp=None):
        timestamp = time.time() if timestamp is None else timestamp
        with self._transaction() as cur:
            cur.execute(
                "INSERT INTO operation_logs(game_id, operation_type, description, timestamp) "
                "VALUES (?, ?, ?, ?)",
                (game_id, operation_type, description, timestamp),
            )
            return cur.lastrowid

    def get_operation_logs(self, game_id):
        with self._transaction() as cur:
            cur.execute(
                "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
            )
            return [dict(row) for row in cur.fetchall()]

    # ----- maintenance ---------------------------------------------------
    def clear_all_data(self):
        """Delete every record and reset identifier counters."""
        with self._transaction() as cur:
            cur.execute("DELETE FROM operation_logs")
            cur.execute("DELETE FROM games")
            cur.execute("DELETE FROM players")
            cur.execute("DELETE FROM sqlite_sequence")
