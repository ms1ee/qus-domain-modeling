"""SQLite persistence layer: players, battle records, active snapshots and logs."""
import os
import sqlite3
import time
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")
MOVE_LOG_BATCH_SIZE = 5

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS players (
        player_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        created_at REAL NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS games (
        game_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL,
        player1_id INTEGER NOT NULL,
        player2_id INTEGER NOT NULL,
        start_time REAL NOT NULL,
        end_time REAL,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id INTEGER,
        result TEXT NOT NULL DEFAULT 'in_progress',
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'in_progress',
        created_at REAL NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS active_games (
        game_id INTEGER PRIMARY KEY,
        game_type TEXT NOT NULL,
        player1_id INTEGER NOT NULL,
        player2_id INTEGER NOT NULL,
        move_sequence TEXT NOT NULL DEFAULT '',
        start_time REAL NOT NULL,
        current_side INTEGER NOT NULL,
        saved_at REAL NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS move_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        move_index INTEGER NOT NULL,
        player_id INTEGER NOT NULL,
        move_text TEXT NOT NULL,
        created_at REAL NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        content TEXT NOT NULL,
        created_at REAL NOT NULL)""",
]


def _pid(value):
    """Normalize a Player object or an id into an integer player id (None kept)."""
    if value is None:
        return None
    return int(getattr(value, "player_id", value))


class DatabaseManager:
    """Owns the SQLite connection and all SQL operations."""

    def __init__(self, db_path="data/battle.db"):
        self.db_path = db_path
        if db_path != ":memory:":
            folder = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(folder, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._pending_moves = []
        self._create_tables()

    @contextmanager
    def transaction(self):
        """Run statements in one transaction; commit on success, rollback on error."""
        cursor = self.conn.cursor()
        try:
            yield cursor
            self.conn.commit()
        except BaseException:
            self.conn.rollback()
            raise
        finally:
            cursor.close()

    def _create_tables(self):
        with self.transaction() as cur:
            for statement in SCHEMA:
                cur.execute(statement)

    def close(self):
        """Flush buffered move logs and close the connection."""
        try:
            self.flush_move_logs()
        finally:
            self.conn.close()

    # ----- players -------------------------------------------------------
    def add_player(self, name):
        """Insert a player. Returns the new player_id or None if the name exists."""
        try:
            with self.transaction() as cur:
                cur.execute("INSERT INTO players (name, created_at) VALUES (?, ?)",
                            (name, time.time()))
                return cur.lastrowid
        except sqlite3.IntegrityError:
            return None

    def get_player(self, player_id):
        row = self.conn.execute("SELECT * FROM players WHERE player_id = ?",
                                (_pid(player_id),)).fetchone()
        return dict(row) if row else None

    def list_players(self):
        rows = self.conn.execute("SELECT * FROM players ORDER BY player_id").fetchall()
        return [dict(row) for row in rows]

    def count_players(self):
        row = self.conn.execute("SELECT COUNT(*) AS n FROM players").fetchone()
        return int(row["n"])

    def delete_player(self, player_id):
        with self.transaction() as cur:
            cur.execute("DELETE FROM players WHERE player_id = ?", (_pid(player_id),))
            return cur.rowcount > 0

    def get_player_names(self):
        return {row["player_id"]: row["name"] for row in self.list_players()}

    # ----- games ---------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Insert a new in-progress battle. Returns game_id."""
        if game_type not in GAME_TYPES:
            raise ValueError(f"unknown game type: {game_type}")
        with self.transaction() as cur:
            cur.execute(
                "INSERT INTO games (game_type, player1_id, player2_id, start_time, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (game_type, _pid(player1_id), _pid(player2_id), float(start_time), time.time()))
            return cur.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        """Mark a battle as finished and remove its active snapshot."""
        winner = _pid(winner_id)
        result = "draw" if winner is None else "win"
        with self.transaction() as cur:
            cur.execute(
                "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
                "move_sequence = ?, result = ?, status = 'finished' WHERE game_id = ?",
                (winner, end_time, total_moves, move_sequence, result, game_id))
            cur.execute("DELETE FROM active_games WHERE game_id = ?", (game_id,))

    def get_game(self, game_id):
        row = self.conn.execute("SELECT * FROM games WHERE game_id = ?", (game_id,)).fetchone()
        return dict(row) if row else None

    def list_games(self, game_type=None, status=None):
        """Return battle records (with player names) ordered by start time."""
        conditions, params = [], []
        if game_type:
            conditions.append("g.game_type = ?")
            params.append(game_type)
        if status:
            conditions.append("g.status = ?")
            params.append(status)
        where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
        sql = (
            "SELECT g.*, p1.name AS player1_name, p2.name AS player2_name "
            "FROM games g "
            "LEFT JOIN players p1 ON g.player1_id = p1.player_id "
            "LEFT JOIN players p2 ON g.player2_id = p2.player_id "
            f"{where} ORDER BY g.start_time, g.game_id"
        )
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    def get_win_stats(self, player_id, game_type=None):
        """Return (wins, total_finished_games) for a player."""
        pid = _pid(player_id)
        sql = ("SELECT COUNT(*) AS total, "
               "COALESCE(SUM(CASE WHEN winner_id = ? THEN 1 ELSE 0 END), 0) AS wins "
               "FROM games WHERE status = 'finished' AND (player1_id = ? OR player2_id = ?)")
        params = [pid, pid, pid]
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        row = self.conn.execute(sql, params).fetchone()
        return int(row["wins"]), int(row["total"])

    # ----- active snapshots (recovery) ------------------------------------
    def save_active_game(self, game_id, game_type, player1_id, player2_id,
                         move_sequence, start_time, current_side):
        with self.transaction() as cur:
            cur.execute(
                "INSERT OR REPLACE INTO active_games (game_id, game_type, player1_id, player2_id, "
                "move_sequence, start_time, current_side, saved_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (game_id, game_type, _pid(player1_id), _pid(player2_id), move_sequence,
                 start_time, current_side, time.time()))

    def load_active_games(self):
        rows = self.conn.execute(
            "SELECT * FROM active_games ORDER BY saved_at DESC, game_id DESC").fetchall()
        return [dict(row) for row in rows]

    def delete_active_game(self, game_id):
        with self.transaction() as cur:
            cur.execute("DELETE FROM active_games WHERE game_id = ?", (game_id,))

    # ----- logs ----------------------------------------------------------
    def append_move_log(self, game_id, move_index, player_id, move_text):
        """Buffer a move log entry; flushed every MOVE_LOG_BATCH_SIZE entries."""
        self._pending_moves.append((game_id, move_index, _pid(player_id), move_text, time.time()))
        if len(self._pending_moves) >= MOVE_LOG_BATCH_SIZE:
            self.flush_move_logs()

    def flush_move_logs(self):
        if not self._pending_moves:
            return
        batch = self._pending_moves
        self._pending_moves = []
        with self.transaction() as cur:
            cur.executemany(
                "INSERT INTO move_logs (game_id, move_index, player_id, move_text, created_at) "
                "VALUES (?, ?, ?, ?, ?)", batch)

    def add_operation_log(self, game_id, content):
        with self.transaction() as cur:
            cur.execute("INSERT INTO operation_logs (game_id, content, created_at) VALUES (?, ?, ?)",
                        (game_id, content, time.time()))

    def get_operation_logs(self, game_id):
        rows = self.conn.execute(
            "SELECT content, created_at FROM operation_logs WHERE game_id = ? ORDER BY log_id",
            (game_id,)).fetchall()
        return [dict(row) for row in rows]

    # ----- maintenance ---------------------------------------------------
    def clear_all(self):
        """Delete every record and reset identifiers."""
        self._pending_moves = []
        with self.transaction() as cur:
            for table in ("move_logs", "operation_logs", "active_games", "games", "players"):
                cur.execute(f"DELETE FROM {table}")
            cur.execute("DELETE FROM sqlite_sequence")
