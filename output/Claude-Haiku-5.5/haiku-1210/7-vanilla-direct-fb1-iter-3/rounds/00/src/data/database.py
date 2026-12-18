"""SQLite persistence layer."""

import sqlite3
import threading
import time
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS players (
        player_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        created_at REAL NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS games (
        game_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL,
        player1_id INTEGER NOT NULL,
        player2_id INTEGER NOT NULL,
        start_time REAL NOT NULL,
        end_time REAL,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id INTEGER,
        result TEXT,
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'in_progress',
        created_at REAL NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS game_moves (
        game_id INTEGER NOT NULL,
        move_no INTEGER NOT NULL,
        move_text TEXT NOT NULL,
        PRIMARY KEY (game_id, move_no)
    )""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER,
        created_at REAL NOT NULL,
        action TEXT NOT NULL,
        detail TEXT
    )""",
]


class DatabaseManager:
    """Owns the SQLite connection, schema creation and transactions."""

    def __init__(self, db_path):
        self.db_path = db_path
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        with self.transaction() as cur:
            for statement in SCHEMA:
                cur.execute(statement)

    @contextmanager
    def transaction(self):
        """Context manager that commits on success and rolls back on error."""
        with self._lock:
            cur = self._conn.cursor()
            try:
                yield cur
                self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise
            finally:
                cur.close()

    def query(self, sql, params=()):
        with self._lock:
            return self._conn.execute(sql, tuple(params)).fetchall()

    def close(self):
        with self._lock:
            self._conn.close()

    # ---------------- players ----------------
    def insert_player(self, name):
        """Insert a player. Returns the new player_id, or None if the name already exists."""
        try:
            with self.transaction() as cur:
                cur.execute(
                    "INSERT INTO players (name, created_at) VALUES (?, ?)",
                    (name, time.time()),
                )
                return cur.lastrowid
        except sqlite3.IntegrityError:
            return None

    def count_players(self):
        return self.query("SELECT COUNT(*) AS n FROM players")[0]["n"]

    def list_players(self):
        return self.query("SELECT player_id, name FROM players ORDER BY player_id")

    def get_player_row(self, player_id):
        rows = self.query(
            "SELECT player_id, name FROM players WHERE player_id = ?", (player_id,)
        )
        return rows[0] if rows else None

    def delete_player(self, player_id):
        with self.transaction() as cur:
            cur.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cur.rowcount > 0

    # ---------------- games ----------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Create an in-progress game record and return its game_id."""
        if game_type not in GAME_TYPES:
            raise ValueError(f"unknown game type: {game_type}")
        with self.transaction() as cur:
            cur.execute(
                """INSERT INTO games (game_type, player1_id, player2_id, start_time,
                       total_moves, move_sequence, status, created_at)
                   VALUES (?, ?, ?, ?, 0, '', 'in_progress', ?)""",
                (game_type, player1_id, player2_id, start_time, time.time()),
            )
            return cur.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        """Mark a game as finished. winner_id None means a draw."""
        if isinstance(move_sequence, (list, tuple)):
            move_sequence = " ".join(move_sequence)
        moves = move_sequence.split() if move_sequence else []
        result = "win" if winner_id is not None else "draw"
        with self.transaction() as cur:
            cur.execute(
                """UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?,
                       move_sequence = ?, result = ?, status = 'finished'
                   WHERE game_id = ?""",
                (winner_id, end_time, len(moves), " ".join(moves), result, game_id),
            )
            if cur.rowcount == 0:
                raise ValueError(f"game {game_id} not found")
            cur.execute("DELETE FROM game_moves WHERE game_id = ?", (game_id,))
            cur.executemany(
                "INSERT INTO game_moves (game_id, move_no, move_text) VALUES (?, ?, ?)",
                [(game_id, i, m) for i, m in enumerate(moves, 1)],
            )

    def save_moves(self, game_id, moves):
        """Cache the current move list of an in-progress game."""
        with self.transaction() as cur:
            cur.execute("DELETE FROM game_moves WHERE game_id = ?", (game_id,))
            cur.executemany(
                "INSERT INTO game_moves (game_id, move_no, move_text) VALUES (?, ?, ?)",
                [(game_id, i, m) for i, m in enumerate(moves, 1)],
            )
            cur.execute(
                "UPDATE games SET total_moves = ?, move_sequence = ? WHERE game_id = ?",
                (len(moves), " ".join(moves), game_id),
            )

    def get_moves(self, game_id):
        rows = self.query(
            "SELECT move_text FROM game_moves WHERE game_id = ? ORDER BY move_no",
            (game_id,),
        )
        if rows:
            return [r["move_text"] for r in rows]
        game = self.get_game(game_id)
        if game and game["move_sequence"]:
            return game["move_sequence"].split()
        return []

    def get_game(self, game_id):
        rows = self.query("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def list_games(self, status=None):
        if status is None:
            return self.query("SELECT * FROM games ORDER BY game_id DESC")
        return self.query(
            "SELECT * FROM games WHERE status = ? ORDER BY game_id DESC", (status,)
        )

    def get_unfinished_games(self):
        return self.query(
            "SELECT * FROM games WHERE status = 'in_progress' ORDER BY game_id ASC"
        )

    # ---------------- logs ----------------
    def add_log(self, game_id, action, detail=""):
        with self.transaction() as cur:
            cur.execute(
                "INSERT INTO operation_logs (game_id, created_at, action, detail) VALUES (?, ?, ?, ?)",
                (game_id, time.time(), action, detail),
            )

    def get_logs(self, game_id):
        return self.query(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    # ---------------- maintenance ----------------
    def clear_all_data(self):
        with self.transaction() as cur:
            for table in ("operation_logs", "game_moves", "games", "players"):
                cur.execute(f"DELETE FROM {table}")
