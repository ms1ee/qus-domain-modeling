"""SQLite persistence layer: players, battles, moves and operation logs."""

import os
import sqlite3
import threading
import time
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")
KEY_MOVE_COUNT = 10

SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS players (
        player_id TEXT PRIMARY KEY,
        name TEXT NOT NULL UNIQUE,
        created_at REAL NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS battles (
        battle_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL,
        player1_id TEXT NOT NULL,
        player2_id TEXT NOT NULL,
        start_time REAL NOT NULL,
        end_time REAL,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id TEXT,
        result TEXT,
        key_move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'in_progress',
        updated_at REAL NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS moves (
        move_id INTEGER PRIMARY KEY AUTOINCREMENT,
        battle_id INTEGER NOT NULL REFERENCES battles(battle_id),
        move_number INTEGER NOT NULL,
        coordinate TEXT NOT NULL,
        side TEXT NOT NULL,
        timestamp REAL NOT NULL,
        is_undone INTEGER NOT NULL DEFAULT 0)""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        battle_id INTEGER NOT NULL REFERENCES battles(battle_id),
        operation_type TEXT NOT NULL,
        timestamp REAL NOT NULL,
        details TEXT NOT NULL DEFAULT '')""",
    "CREATE INDEX IF NOT EXISTS idx_moves_battle ON moves(battle_id, move_id)",
)


class DatabaseManager:
    """Thin wrapper around sqlite3 with automatic schema creation and transactions."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        with self._transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)

    @contextmanager
    def _transaction(self):
        with self._lock:
            try:
                yield self._conn
                self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise

    def _query(self, sql, params=()):
        with self._lock:
            return [dict(row) for row in self._conn.execute(sql, params).fetchall()]

    def _query_one(self, sql, params=()):
        rows = self._query(sql, params)
        return rows[0] if rows else None

    def close(self):
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None

    # ----- players -----
    def insert_player(self, player_id, name, created_at):
        try:
            with self._transaction() as conn:
                conn.execute(
                    "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
                    (player_id, name, created_at),
                )
            return True
        except sqlite3.IntegrityError:
            return False

    def get_player(self, player_id):
        return self._query_one("SELECT * FROM players WHERE player_id = ?", (player_id,))

    def list_players(self):
        return self._query("SELECT * FROM players ORDER BY player_id")

    def delete_player(self, player_id):
        with self._transaction() as conn:
            cur = conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cur.rowcount > 0

    def next_player_number(self):
        numbers = []
        for row in self._query("SELECT player_id FROM players"):
            digits = row["player_id"][1:]
            if digits.isdigit():
                numbers.append(int(digits))
        return max(numbers, default=0) + 1

    # ----- battles -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError("unsupported game type: %s" % game_type)
        with self._transaction() as conn:
            cur = conn.execute(
                """INSERT INTO battles (game_type, player1_id, player2_id, start_time,
                   total_moves, status, updated_at) VALUES (?, ?, ?, ?, 0, 'in_progress', ?)""",
                (game_type, player1_id, player2_id, start_time, start_time),
            )
            return cur.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        tokens = move_sequence.split() if move_sequence else []
        key_sequence = " ".join(tokens[:KEY_MOVE_COUNT])
        result = "win" if winner_id else "draw"
        with self._transaction() as conn:
            conn.execute(
                """UPDATE battles SET end_time = ?, total_moves = ?, winner_id = ?, result = ?,
                   key_move_sequence = ?, status = 'finished', updated_at = ?
                   WHERE battle_id = ?""",
                (end_time, total_moves, winner_id, result, key_sequence, end_time, game_id),
            )

    def update_battle_progress(self, game_id, status, total_moves, end_time=None):
        now = time.time()
        with self._transaction() as conn:
            conn.execute(
                """UPDATE battles SET status = ?, total_moves = ?, updated_at = ?,
                   end_time = COALESCE(?, end_time) WHERE battle_id = ?""",
                (status, total_moves, now, end_time, game_id),
            )

    def get_battle(self, game_id):
        return self._query_one("SELECT * FROM battles WHERE battle_id = ?", (game_id,))

    def find_open_battle(self):
        """Return the most recent battle that was not finished (for recovery)."""
        return self._query_one(
            """SELECT * FROM battles WHERE status IN ('in_progress', 'unfinished')
               ORDER BY battle_id DESC LIMIT 1"""
        )

    def list_battles(self):
        return self._query(
            """SELECT b.*, p1.name AS player1_name, p2.name AS player2_name
               FROM battles b
               LEFT JOIN players p1 ON p1.player_id = b.player1_id
               LEFT JOIN players p2 ON p2.player_id = b.player2_id
               ORDER BY b.battle_id"""
        )

    # ----- moves -----
    def write_moves(self, game_id, records):
        """Insert new move records (db_id is None) or update undo flags. Returns ids in order."""
        ids = []
        with self._transaction() as conn:
            for rec in records:
                undone = int(bool(rec["is_undone"]))
                if rec.get("db_id") is None:
                    cur = conn.execute(
                        """INSERT INTO moves (battle_id, move_number, coordinate, side,
                           timestamp, is_undone) VALUES (?, ?, ?, ?, ?, ?)""",
                        (game_id, rec["move_number"], rec["coordinate"], rec["side"],
                         rec["timestamp"], undone),
                    )
                    ids.append(cur.lastrowid)
                else:
                    conn.execute("UPDATE moves SET is_undone = ? WHERE move_id = ?",
                                 (undone, rec["db_id"]))
                    ids.append(rec["db_id"])
        return ids

    def get_active_moves(self, game_id):
        return self._query(
            """SELECT move_id, move_number, coordinate, side, timestamp FROM moves
               WHERE battle_id = ? AND is_undone = 0 ORDER BY move_id""",
            (game_id,),
        )

    # ----- logs -----
    def add_operation_log(self, battle_id, operation_type, timestamp, details):
        with self._transaction() as conn:
            conn.execute(
                """INSERT INTO operation_logs (battle_id, operation_type, timestamp, details)
                   VALUES (?, ?, ?, ?)""",
                (battle_id, operation_type, timestamp, details),
            )

    # ----- maintenance -----
    def clear_all(self):
        with self._transaction() as conn:
            conn.execute("DELETE FROM operation_logs")
            conn.execute("DELETE FROM moves")
            conn.execute("DELETE FROM battles")
            conn.execute("DELETE FROM players")
