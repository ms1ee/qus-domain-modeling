"""SQLite persistence layer: players, battles, moves, battle cache and operation logs."""

import sqlite3
import time
import uuid
from contextlib import contextmanager

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS players (
        player_id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        created_at REAL NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS games (
        game_id TEXT PRIMARY KEY,
        game_type TEXT NOT NULL,
        player1_id TEXT NOT NULL,
        player2_id TEXT NOT NULL,
        start_time REAL NOT NULL,
        end_time REAL,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id TEXT,
        victory_result TEXT,
        key_move_sequence TEXT,
        status TEXT NOT NULL DEFAULT 'ongoing'
    )""",
    """CREATE TABLE IF NOT EXISTS moves (
        game_id TEXT NOT NULL,
        sequence_number INTEGER NOT NULL,
        player_id TEXT NOT NULL,
        notation TEXT NOT NULL,
        timestamp REAL NOT NULL,
        is_undone INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (game_id, sequence_number)
    )""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id TEXT NOT NULL,
        action TEXT NOT NULL,
        timestamp REAL NOT NULL,
        detail TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS battle_cache (
        game_id TEXT PRIMARY KEY,
        cached_move_count INTEGER NOT NULL,
        saved_at REAL NOT NULL
    )""",
]

TABLES = ("battle_cache", "operation_logs", "moves", "games", "players")


class DatabaseManager:
    """Owns the SQLite connection and exposes persistence operations."""

    def __init__(self, db_path):
        self.db_path = db_path
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self.transaction() as conn:
            for statement in SCHEMA:
                conn.execute(statement)

    # ------------------------------------------------------------------ infra
    @contextmanager
    def transaction(self):
        """Run a block inside a transaction; commit on success, rollback on error."""
        try:
            yield self._conn
            self._conn.commit()
        except BaseException:
            self._conn.rollback()
            raise

    def query(self, sql, params=()):
        rows = self._conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def close(self):
        try:
            self._conn.close()
        except sqlite3.ProgrammingError:
            pass

    # ---------------------------------------------------------------- players
    def add_player(self, player_id, name, created_at):
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
                (player_id, name, created_at))

    def get_player(self, player_id):
        rows = self.query("SELECT * FROM players WHERE player_id = ?", (player_id,))
        return rows[0] if rows else None

    def list_players(self):
        return self.query("SELECT * FROM players ORDER BY created_at, player_id")

    def delete_player(self, player_id):
        with self.transaction() as conn:
            cur = conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cur.rowcount > 0

    # ----------------------------------------------------------------- games
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Create a new ongoing battle record and return its game_id."""
        game_id = uuid.uuid4().hex
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO games (game_id, game_type, player1_id, player2_id, start_time, status) "
                "VALUES (?, ?, ?, ?, ?, 'ongoing')",
                (game_id, game_type, player1_id, player2_id, start_time))
        return game_id

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        """Mark a battle as finished. winner_id None means a draw."""
        victory = f"win:{winner_id}" if winner_id else "draw"
        with self.transaction() as conn:
            conn.execute(
                "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
                "key_move_sequence = ?, victory_result = ?, status = 'finished' "
                "WHERE game_id = ?",
                (winner_id, end_time, total_moves, move_sequence, victory, game_id))
            conn.execute("DELETE FROM battle_cache WHERE game_id = ?", (game_id,))

    def update_status(self, game_id, status):
        with self.transaction() as conn:
            conn.execute("UPDATE games SET status = ? WHERE game_id = ?", (status, game_id))

    def get_game(self, game_id):
        rows = self.query("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def get_unfinished_games(self):
        return self.query("SELECT * FROM games WHERE status = 'ongoing' ORDER BY start_time")

    def get_battle_history(self):
        return self.query(
            "SELECT g.*, p1.name AS player1_name, p2.name AS player2_name "
            "FROM games g "
            "LEFT JOIN players p1 ON g.player1_id = p1.player_id "
            "LEFT JOIN players p2 ON g.player2_id = p2.player_id "
            "ORDER BY g.start_time DESC")

    # ----------------------------------------------------------------- moves
    def append_moves(self, game_id, records):
        """records: iterable of (sequence_number, player_id, notation, timestamp)."""
        records = list(records)
        if not records:
            return
        with self.transaction() as conn:
            conn.executemany(
                "INSERT OR REPLACE INTO moves (game_id, sequence_number, player_id, notation, timestamp) "
                "VALUES (?, ?, ?, ?, ?)",
                [(game_id, seq, pid, notation, ts) for seq, pid, notation, ts in records])
            last_seq = records[-1][0]
            conn.execute(
                "INSERT INTO battle_cache (game_id, cached_move_count, saved_at) VALUES (?, ?, ?) "
                "ON CONFLICT(game_id) DO UPDATE SET cached_move_count = excluded.cached_move_count, "
                "saved_at = excluded.saved_at",
                (game_id, last_seq, time.time()))

    def delete_moves_from(self, game_id, sequence_number):
        """Remove stored moves with sequence_number >= the given value (used by undo)."""
        with self.transaction() as conn:
            conn.execute(
                "DELETE FROM moves WHERE game_id = ? AND sequence_number >= ?",
                (game_id, sequence_number))
            conn.execute(
                "UPDATE battle_cache SET cached_move_count = ?, saved_at = ? WHERE game_id = ?",
                (max(0, sequence_number - 1), time.time(), game_id))

    def get_moves(self, game_id):
        return self.query(
            "SELECT * FROM moves WHERE game_id = ? ORDER BY sequence_number", (game_id,))

    def get_battle_cache(self, game_id):
        rows = self.query("SELECT * FROM battle_cache WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    # ------------------------------------------------------------------ logs
    def log_operation(self, game_id, action, detail=""):
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO operation_logs (game_id, action, timestamp, detail) VALUES (?, ?, ?, ?)",
                (game_id, action, time.time(), detail))

    def get_operation_logs(self, game_id):
        return self.query(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,))

    # ---------------------------------------------------------------- admin
    def clear_all_data(self):
        with self.transaction() as conn:
            for table in TABLES:
                conn.execute(f"DELETE FROM {table}")
