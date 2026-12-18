"""SQLite data access layer: players, battles, moves and operation logs."""
import os
import sqlite3
import time
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")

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
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'in_progress')""",
    """CREATE TABLE IF NOT EXISTS moves (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        move_no INTEGER NOT NULL,
        notation TEXT NOT NULL,
        timestamp REAL NOT NULL,
        UNIQUE (game_id, move_no))""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER,
        operation_type TEXT NOT NULL,
        timestamp REAL NOT NULL,
        details TEXT NOT NULL DEFAULT '')""",
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
    "CREATE INDEX IF NOT EXISTS idx_moves_game ON moves(game_id, move_no)",
]


def _to_id(value):
    """Normalizes an identifier to int when it looks like one."""
    if value is None:
        return None
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    try:
        return int(str(value).strip())
    except ValueError:
        return value


class DatabaseManager:
    """Owns the SQLite connection and exposes CRUD helpers."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        with self.transaction() as cursor:
            for statement in SCHEMA:
                cursor.execute(statement)

    @contextmanager
    def transaction(self):
        """Commit on success, roll back on any exception."""
        cursor = self.conn.cursor()
        try:
            yield cursor
            self.conn.commit()
        except BaseException:
            self.conn.rollback()
            raise
        finally:
            cursor.close()

    def close(self):
        self.conn.close()

    def fetch_all(self, sql, params=()):
        cursor = self.conn.execute(sql, params)
        return [dict(row) for row in cursor.fetchall()]

    def fetch_one(self, sql, params=()):
        cursor = self.conn.execute(sql, params)
        row = cursor.fetchone()
        return dict(row) if row is not None else None

    # ----------------------------------------------------------- players
    def create_player(self, name):
        """Insert a player; returns the new id, or None if the name already exists."""
        try:
            with self.transaction() as cursor:
                cursor.execute("INSERT INTO players (name, created_at) VALUES (?, ?)",
                               (name, time.time()))
                return cursor.lastrowid
        except sqlite3.IntegrityError:
            return None

    def get_player(self, player_id):
        return self.fetch_one("SELECT * FROM players WHERE player_id = ?", (_to_id(player_id),))

    def get_player_by_name(self, name):
        return self.fetch_one("SELECT * FROM players WHERE name = ?", (name,))

    def list_players(self):
        return self.fetch_all("SELECT * FROM players ORDER BY player_id")

    def delete_player(self, player_id):
        with self.transaction() as cursor:
            cursor.execute("DELETE FROM players WHERE player_id = ?", (_to_id(player_id),))
            return cursor.rowcount > 0

    # ------------------------------------------------------------- games
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        with self.transaction() as cursor:
            cursor.execute(
                "INSERT INTO games (game_type, player1_id, player2_id, start_time, status) "
                "VALUES (?, ?, ?, ?, 'in_progress')",
                (game_type, _to_id(player1_id), _to_id(player2_id), start_time))
            return cursor.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        with self.transaction() as cursor:
            cursor.execute(
                "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
                "move_sequence = ?, status = 'finished' WHERE game_id = ?",
                (_to_id(winner_id), end_time, total_moves, move_sequence, game_id))

    def update_game_status(self, game_id, status):
        with self.transaction() as cursor:
            cursor.execute("UPDATE games SET status = ? WHERE game_id = ?", (status, game_id))

    def get_game(self, game_id):
        return self.fetch_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def list_games(self, status=None, game_type=None, ascending=False):
        clauses, params = [], []
        if status is not None:
            clauses.append("status = ?")
            params.append(status)
        if game_type is not None:
            clauses.append("game_type = ?")
            params.append(game_type)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        order = "ASC" if ascending else "DESC"
        return self.fetch_all(
            f"SELECT * FROM games{where} ORDER BY start_time {order}, game_id {order}", tuple(params))

    # ------------------------------------------------------------- moves
    def save_moves(self, game_id, moves):
        """moves: iterable of (move_no, notation, timestamp)."""
        rows = [(game_id, move_no, notation, ts) for move_no, notation, ts in moves]
        if not rows:
            return
        with self.transaction() as cursor:
            cursor.executemany(
                "INSERT OR REPLACE INTO moves (game_id, move_no, notation, timestamp) VALUES (?, ?, ?, ?)",
                rows)

    def get_moves(self, game_id):
        rows = self.fetch_all(
            "SELECT notation FROM moves WHERE game_id = ? ORDER BY move_no", (game_id,))
        return [row["notation"] for row in rows]

    def delete_moves_from(self, game_id, move_no):
        with self.transaction() as cursor:
            cursor.execute("DELETE FROM moves WHERE game_id = ? AND move_no >= ?", (game_id, move_no))

    # -------------------------------------------------------- operation log
    def add_operation_log(self, game_id, operation_type, timestamp, details=""):
        with self.transaction() as cursor:
            cursor.execute(
                "INSERT INTO operation_logs (game_id, operation_type, timestamp, details) VALUES (?, ?, ?, ?)",
                (game_id, operation_type, timestamp, details))

    def get_operation_logs(self, game_id):
        return self.fetch_all(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,))

    # ------------------------------------------------------------ admin
    def clear_all(self):
        with self.transaction() as cursor:
            for table in ("moves", "operation_logs", "games", "players"):
                cursor.execute(f"DELETE FROM {table}")
            try:
                cursor.execute("DELETE FROM sqlite_sequence")
            except sqlite3.OperationalError:
                pass
