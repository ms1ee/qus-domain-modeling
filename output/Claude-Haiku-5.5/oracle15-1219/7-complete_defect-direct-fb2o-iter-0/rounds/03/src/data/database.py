"""SQLite persistence layer: players, battle records, and operation logs."""

import os
import sqlite3
import time
from contextlib import contextmanager

VALID_GAME_TYPES = ("gomoku", "xiangqi")
STATUS_ONGOING = "ongoing"
STATUS_FINISHED = "finished"


class DatabaseManager:
    """Manages the SQLite database with automatic table creation and transactions."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    @contextmanager
    def transaction(self):
        """Yield a cursor inside a transaction; commit on success, rollback on error."""
        cursor = self.conn.cursor()
        try:
            yield cursor
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise
        finally:
            cursor.close()

    def _create_tables(self):
        with self.transaction() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS players (
                    player_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    created_at INTEGER NOT NULL
                )""")
            cur.execute("""
                CREATE TABLE IF NOT EXISTS game_records (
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
                    last_saved_at INTEGER
                )""")
            cur.execute("""
                CREATE TABLE IF NOT EXISTS operation_logs (
                    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    game_id INTEGER NOT NULL,
                    operation TEXT NOT NULL,
                    timestamp INTEGER NOT NULL
                )""")

    def _fetch_all(self, sql, params=()):
        cur = self.conn.cursor()
        try:
            cur.execute(sql, params)
            return [dict(row) for row in cur.fetchall()]
        finally:
            cur.close()

    def _fetch_one(self, sql, params=()):
        rows = self._fetch_all(sql, params)
        return rows[0] if rows else None

    def close(self):
        self.conn.close()

    # ----- players -----
    def insert_player(self, name):
        """Insert a player. Returns the new player_id, or None if the name exists."""
        try:
            with self.transaction() as cur:
                cur.execute("INSERT INTO players (name, created_at) VALUES (?, ?)",
                            (name, int(time.time())))
                return cur.lastrowid
        except sqlite3.IntegrityError:
            return None

    def delete_player(self, player_id):
        with self.transaction() as cur:
            cur.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cur.rowcount > 0

    def get_players(self):
        return self._fetch_all("SELECT * FROM players ORDER BY player_id")

    def get_player(self, player_id):
        return self._fetch_one("SELECT * FROM players WHERE player_id = ?", (player_id,))

    # ----- game records -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Create an ongoing game record and return its game_id."""
        if game_type not in VALID_GAME_TYPES:
            raise ValueError(f"Unknown game type: {game_type}")
        with self.transaction() as cur:
            cur.execute(
                """INSERT INTO game_records
                   (game_type, player1_id, player2_id, start_time, total_moves,
                    move_sequence, status, created_at, last_saved_at)
                   VALUES (?, ?, ?, ?, 0, '', ?, ?, ?)""",
                (game_type, player1_id, player2_id, int(start_time), STATUS_ONGOING,
                 int(time.time()), int(start_time)))
            return cur.lastrowid

    def save_progress(self, game_id, move_sequence, total_moves):
        """Cache-flush of an ongoing game's moves."""
        with self.transaction() as cur:
            cur.execute(
                """UPDATE game_records SET move_sequence = ?, total_moves = ?, last_saved_at = ?
                   WHERE game_id = ? AND status = ?""",
                (move_sequence, int(total_moves), int(time.time()), game_id, STATUS_ONGOING))

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        """Mark a game as finished. winner_id None means draw."""
        with self.transaction() as cur:
            cur.execute(
                """UPDATE game_records
                   SET winner_id = ?, end_time = ?, total_moves = ?, move_sequence = ?, status = ?
                   WHERE game_id = ?""",
                (winner_id, int(end_time), int(total_moves), move_sequence,
                 STATUS_FINISHED, game_id))

    def get_game(self, game_id):
        return self._fetch_one("SELECT * FROM game_records WHERE game_id = ?", (game_id,))

    def get_unfinished_games(self):
        return self._fetch_all(
            "SELECT * FROM game_records WHERE status = ? ORDER BY game_id", (STATUS_ONGOING,))

    def get_games(self, game_type=None, status=None):
        clauses, params = [], []
        if game_type:
            clauses.append("game_type = ?")
            params.append(game_type)
        if status:
            clauses.append("status = ?")
            params.append(status)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        return self._fetch_all(f"SELECT * FROM game_records{where} ORDER BY game_id", params)

    # ----- operation logs -----
    def add_operation_logs(self, game_id, entries):
        """entries: iterable of (operation_text, unix_timestamp)."""
        rows = [(game_id, op, int(ts)) for op, ts in entries]
        if not rows:
            return
        with self.transaction() as cur:
            cur.executemany(
                "INSERT INTO operation_logs (game_id, operation, timestamp) VALUES (?, ?, ?)",
                rows)

    def get_operation_logs(self, game_id):
        return self._fetch_all(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,))

    # ----- maintenance -----
    def clear_all_data(self):
        with self.transaction() as cur:
            cur.execute("DELETE FROM operation_logs")
            cur.execute("DELETE FROM game_records")
            cur.execute("DELETE FROM players")
