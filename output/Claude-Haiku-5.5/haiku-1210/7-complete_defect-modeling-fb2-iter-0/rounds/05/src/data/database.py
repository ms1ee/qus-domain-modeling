"""SQLite persistence layer: players, battles, moves, operation logs, cache and exports."""
import os
import sqlite3
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")
STATUS_IN_PROGRESS = "in_progress"
STATUS_FINISHED = "finished"

SCHEMA_STATEMENTS = (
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
        status TEXT NOT NULL DEFAULT 'in_progress')""",
    """CREATE TABLE IF NOT EXISTS moves (
        game_id INTEGER NOT NULL,
        move_number INTEGER NOT NULL,
        player_id TEXT NOT NULL,
        coordinate TEXT NOT NULL,
        PRIMARY KEY (game_id, move_number))""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER,
        operation_type TEXT NOT NULL,
        content TEXT NOT NULL,
        timestamp REAL NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS battle_cache (
        game_id INTEGER PRIMARY KEY,
        cached_move_count INTEGER NOT NULL DEFAULT 0,
        last_flushed_at REAL)""",
    """CREATE TABLE IF NOT EXISTS exports (
        file_id INTEGER PRIMARY KEY AUTOINCREMENT,
        file_path TEXT NOT NULL,
        format TEXT NOT NULL,
        exported_at REAL NOT NULL)""",
)

_CLEARABLE_TABLES = ("moves", "operation_logs", "battle_cache", "exports", "games", "players")


class DatabaseManager:
    """Owns the SQLite connection and exposes transactional data operations."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    @contextmanager
    def transaction(self):
        if self.conn is None:
            raise RuntimeError("database connection is closed")
        try:
            yield self.conn
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

    def _create_tables(self):
        with self.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)

    def close(self):
        if self.conn is not None:
            self.conn.commit()
            self.conn.close()
            self.conn = None

    def _fetch_all(self, sql, params=()):
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    def _fetch_one(self, sql, params=()):
        row = self.conn.execute(sql, params).fetchone()
        return dict(row) if row is not None else None

    # ----- players -----
    def add_player(self, player_id, name, created_at):
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
                (player_id, name, created_at))

    def get_player(self, player_id):
        return self._fetch_one("SELECT * FROM players WHERE player_id = ?", (player_id,))

    def player_name_exists(self, name):
        return self._fetch_one("SELECT 1 AS found FROM players WHERE name = ?", (name,)) is not None

    def list_players(self):
        return self._fetch_all("SELECT * FROM players ORDER BY created_at, player_id")

    def delete_player(self, player_id):
        with self.transaction() as conn:
            cursor = conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cursor.rowcount > 0

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        with self.transaction() as conn:
            cursor = conn.execute(
                "INSERT INTO games (game_type, player1_id, player2_id, start_time, status) "
                "VALUES (?, ?, ?, ?, ?)",
                (game_type, player1_id, player2_id, start_time, STATUS_IN_PROGRESS))
            return cursor.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        victory = f"WIN:{winner_id}" if winner_id else "DRAW"
        with self.transaction() as conn:
            conn.execute(
                "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
                "move_sequence = ?, victory_result = ?, status = ? WHERE game_id = ?",
                (winner_id, end_time, total_moves, move_sequence, victory,
                 STATUS_FINISHED, game_id))

    def get_game(self, game_id):
        return self._fetch_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def list_games(self, status=None, game_type=None):
        clauses = []
        params = []
        if status is not None:
            clauses.append("status = ?")
            params.append(status)
        if game_type is not None:
            clauses.append("game_type = ?")
            params.append(game_type)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        return self._fetch_all(f"SELECT * FROM games{where} ORDER BY start_time, game_id", params)

    # ----- moves -----
    def save_moves(self, game_id, moves):
        """moves: iterable of (move_number, player_id, coordinate)."""
        rows = [(game_id, number, player_id, coordinate) for number, player_id, coordinate in moves]
        with self.transaction() as conn:
            conn.executemany(
                "INSERT OR REPLACE INTO moves (game_id, move_number, player_id, coordinate) "
                "VALUES (?, ?, ?, ?)", rows)

    def delete_move(self, game_id, move_number):
        with self.transaction() as conn:
            cursor = conn.execute(
                "DELETE FROM moves WHERE game_id = ? AND move_number = ?",
                (game_id, move_number))
            return cursor.rowcount > 0

    def get_moves(self, game_id):
        rows = self._fetch_all(
            "SELECT move_number, player_id, coordinate FROM moves WHERE game_id = ? "
            "ORDER BY move_number", (game_id,))
        return [(r["move_number"], r["player_id"], r["coordinate"]) for r in rows]

    # ----- operation logs -----
    def add_operation_log(self, game_id, operation_type, content, timestamp):
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO operation_logs (game_id, operation_type, content, timestamp) "
                "VALUES (?, ?, ?, ?)", (game_id, operation_type, content, timestamp))

    def get_operation_logs(self, game_id):
        return self._fetch_all(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,))

    # ----- cache -----
    def update_battle_cache(self, game_id, cached_move_count, flushed_at):
        with self.transaction() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO battle_cache (game_id, cached_move_count, last_flushed_at) "
                "VALUES (?, ?, ?)", (game_id, cached_move_count, flushed_at))

    def get_battle_cache(self, game_id):
        return self._fetch_one("SELECT * FROM battle_cache WHERE game_id = ?", (game_id,))

    # ----- exports -----
    def record_export(self, file_path, file_format, exported_at):
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO exports (file_path, format, exported_at) VALUES (?, ?, ?)",
                (file_path, file_format, exported_at))

    # ----- maintenance -----
    def clear_all_data(self):
        with self.transaction() as conn:
            for table in _CLEARABLE_TABLES:
                conn.execute(f"DELETE FROM {table}")
