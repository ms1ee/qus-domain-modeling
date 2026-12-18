"""SQLite persistence layer for players, battle records, operation logs and recovery snapshots."""
import os
import sqlite3
import time
import uuid
from contextlib import contextmanager

SUPPORTED_GAME_TYPES = ("gomoku", "xiangqi")

SCHEMA_STATEMENTS = [
    """CREATE TABLE IF NOT EXISTS players (
        player_id TEXT PRIMARY KEY,
        name TEXT NOT NULL UNIQUE,
        created_at REAL NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS games (
        game_id INTEGER PRIMARY KEY AUTOINCREMENT,
        battle_id TEXT NOT NULL UNIQUE,
        game_type TEXT NOT NULL,
        player1_id TEXT NOT NULL,
        player2_id TEXT NOT NULL,
        start_time REAL NOT NULL,
        end_time REAL,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id TEXT,
        result TEXT,
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'in_progress',
        is_unfinished INTEGER NOT NULL DEFAULT 1,
        last_cached_at REAL
    )""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        timestamp REAL NOT NULL,
        operation_type TEXT NOT NULL,
        description TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS recovery_snapshots (
        snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        snapshot_time REAL NOT NULL,
        cached_move_count INTEGER NOT NULL,
        serialized_state TEXT NOT NULL
    )""",
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
    "CREATE INDEX IF NOT EXISTS idx_games_unfinished ON games(is_unfinished)",
]


def _normalize_moves(move_sequence):
    """Accept a space-separated string or an iterable of moves; return a string."""
    if move_sequence is None:
        return ""
    if isinstance(move_sequence, (list, tuple)):
        return " ".join(str(move) for move in move_sequence)
    return str(move_sequence)


class DatabaseManager:
    """Owns the SQLite connection and exposes table-level operations."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        with self.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)

    @contextmanager
    def transaction(self):
        """Run a block inside a transaction: commit on success, rollback on error."""
        try:
            yield self.conn
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def _query(self, sql, params=()):
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    def _query_one(self, sql, params=()):
        rows = self._query(sql, params)
        return rows[0] if rows else None

    # ----- players -----
    def insert_player(self, player_id, name, created_at=None):
        created_at = time.time() if created_at is None else created_at
        try:
            with self.transaction() as conn:
                conn.execute(
                    "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
                    (player_id, name, created_at),
                )
        except sqlite3.IntegrityError:
            return False
        return True

    def delete_player(self, player_id):
        with self.transaction() as conn:
            cursor = conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cursor.rowcount > 0

    def get_player(self, player_id):
        return self._query_one("SELECT * FROM players WHERE player_id = ?", (player_id,))

    def find_player_by_name(self, name):
        return self._query_one("SELECT * FROM players WHERE name = ?", (name,))

    def list_players(self):
        return self._query("SELECT * FROM players ORDER BY created_at, name")

    def count_players(self):
        row = self._query_one("SELECT COUNT(*) AS cnt FROM players")
        return int(row["cnt"]) if row else 0

    def get_player_name(self, player_id):
        row = self.get_player(player_id)
        return row["name"] if row else str(player_id)

    def has_unfinished_game(self, player_id):
        row = self._query_one(
            "SELECT COUNT(*) AS cnt FROM games WHERE is_unfinished = 1 "
            "AND (player1_id = ? OR player2_id = ?)",
            (player_id, player_id),
        )
        return bool(row and row["cnt"] > 0)

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Insert a new in-progress battle record and return its game_id."""
        game_type = str(game_type).strip().lower()
        if game_type not in SUPPORTED_GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        start_time = time.time() if start_time is None else start_time
        with self.transaction() as conn:
            cursor = conn.execute(
                """INSERT INTO games (battle_id, game_type, player1_id, player2_id, start_time,
                       total_moves, move_sequence, status, is_unfinished, last_cached_at)
                   VALUES (?, ?, ?, ?, ?, 0, '', 'in_progress', 1, ?)""",
                (uuid.uuid4().hex, game_type, player1_id, player2_id, start_time, start_time),
            )
            return cursor.lastrowid

    def cache_game_progress(self, game_id, move_sequence, total_moves, cached_at=None,
                            serialized_state=""):
        """Persist cached moves and a recovery snapshot in one transaction."""
        cached_at = time.time() if cached_at is None else cached_at
        move_sequence = _normalize_moves(move_sequence)
        with self.transaction() as conn:
            conn.execute(
                "UPDATE games SET move_sequence = ?, total_moves = ?, last_cached_at = ? "
                "WHERE game_id = ?",
                (move_sequence, total_moves, cached_at, game_id),
            )
            conn.execute(
                "INSERT INTO recovery_snapshots (game_id, snapshot_time, cached_move_count, "
                "serialized_state) VALUES (?, ?, ?, ?)",
                (game_id, cached_at, total_moves, serialized_state),
            )

    def append_operation_log(self, game_id, timestamp, operation_type, description):
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO operation_logs (game_id, timestamp, operation_type, description) "
                "VALUES (?, ?, ?, ?)",
                (game_id, timestamp, operation_type, description),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        """Mark a battle as finished. winner_id None means a draw."""
        end_time = time.time() if end_time is None else end_time
        move_sequence = _normalize_moves(move_sequence)
        if total_moves is None:
            total_moves = len(move_sequence.split())
        result = "draw" if winner_id is None else "win"
        with self.transaction() as conn:
            conn.execute(
                """UPDATE games SET end_time = ?, total_moves = ?, winner_id = ?, result = ?,
                       move_sequence = ?, status = 'finished', is_unfinished = 0, last_cached_at = ?
                   WHERE game_id = ?""",
                (end_time, int(total_moves), winner_id, result, move_sequence, end_time, game_id),
            )

    def get_unfinished_game(self):
        return self._query_one(
            "SELECT * FROM games WHERE is_unfinished = 1 ORDER BY start_time DESC, game_id DESC LIMIT 1"
        )

    def get_game(self, game_id):
        return self._query_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def get_latest_snapshot(self, game_id):
        return self._query_one(
            "SELECT * FROM recovery_snapshots WHERE game_id = ? ORDER BY snapshot_id DESC LIMIT 1",
            (game_id,),
        )

    def list_games(self, game_type=None, since=None, player_id=None, finished_only=False):
        clauses = []
        params = []
        if game_type:
            clauses.append("game_type = ?")
            params.append(game_type)
        if since is not None:
            clauses.append("start_time >= ?")
            params.append(since)
        if player_id:
            clauses.append("(player1_id = ? OR player2_id = ?)")
            params.extend([player_id, player_id])
        if finished_only:
            clauses.append("status = 'finished'")
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        return self._query(f"SELECT * FROM games{where} ORDER BY game_id", tuple(params))

    def list_finished_games(self, game_type=None, player_id=None, since=None):
        return self.list_games(game_type=game_type, since=since, player_id=player_id,
                               finished_only=True)

    def clear_all(self):
        with self.transaction() as conn:
            for table in ("recovery_snapshots", "operation_logs", "games", "players"):
                conn.execute(f"DELETE FROM {table}")
