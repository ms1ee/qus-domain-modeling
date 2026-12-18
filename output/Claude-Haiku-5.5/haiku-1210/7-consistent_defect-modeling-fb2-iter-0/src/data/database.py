"""SQLite persistence layer for players, battles, moves, logs and snapshots."""

import os
import sqlite3
import time

VALID_GAME_TYPES = ("gomoku", "xiangqi")
STATUS_IN_PROGRESS = "in_progress"
STATUS_UNFINISHED = "unfinished"
STATUS_FINISHED = "finished"

_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS players (
        player_id TEXT PRIMARY KEY,
        name TEXT NOT NULL UNIQUE,
        created_at REAL NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS games (
        game_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL,
        player1_id TEXT NOT NULL,
        player2_id TEXT NOT NULL,
        start_time REAL NOT NULL,
        end_time REAL,
        status TEXT NOT NULL,
        winner_id TEXT,
        total_moves INTEGER NOT NULL DEFAULT 0,
        victory_result TEXT NOT NULL DEFAULT '',
        move_sequence TEXT NOT NULL DEFAULT '',
        key_move_sequence TEXT NOT NULL DEFAULT ''
    )""",
    """CREATE TABLE IF NOT EXISTS moves (
        move_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL REFERENCES games(game_id),
        move_index INTEGER NOT NULL,
        coordinate TEXT NOT NULL,
        player_side TEXT NOT NULL,
        timestamp REAL NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL REFERENCES games(game_id),
        operation_type TEXT NOT NULL,
        timestamp REAL NOT NULL,
        detail TEXT NOT NULL DEFAULT ''
    )""",
    """CREATE TABLE IF NOT EXISTS snapshots (
        snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL REFERENCES games(game_id),
        move_count INTEGER NOT NULL,
        move_sequence TEXT NOT NULL DEFAULT '',
        saved_at REAL NOT NULL
    )""",
)

_CLEAR_ORDER = ("moves", "snapshots", "operation_logs", "games", "players")


def _player_id_of(value):
    """Accept a player_id string or an object exposing `player_id`."""
    if value is None:
        return None
    if hasattr(value, "player_id"):
        return str(value.player_id)
    return str(value)


def _sequence_text(value):
    """Accept a space-separated string or a list/tuple of coordinates."""
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return " ".join(str(item) for item in value)
    return str(value)


class DatabaseManager:
    """Owns the SQLite connection, creates tables and wraps transactions."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            folder = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(folder, exist_ok=True)
        self._conn = sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._create_tables()

    # ------------------------------------------------------------------
    # low-level helpers
    # ------------------------------------------------------------------
    def _create_tables(self):
        with self._conn:
            for statement in _SCHEMA:
                self._conn.execute(statement)

    def _write(self, sql, params=()):
        """Execute a write statement inside a transaction (commit or rollback)."""
        with self._conn:
            return self._conn.execute(sql, params)

    def _write_many(self, sql, rows):
        with self._conn:
            self._conn.executemany(sql, rows)

    def fetch_all(self, sql, params=()):
        return [dict(row) for row in self._conn.execute(sql, params).fetchall()]

    def fetch_one(self, sql, params=()):
        row = self._conn.execute(sql, params).fetchone()
        return dict(row) if row is not None else None

    def close(self):
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    # ------------------------------------------------------------------
    # players
    # ------------------------------------------------------------------
    def create_player(self, player_id, name, created_at):
        self._write(
            "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
            (player_id, name, created_at),
        )

    def delete_player(self, player_id):
        cur = self._write("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cur.rowcount > 0

    def get_player_row(self, player_id):
        return self.fetch_one(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (player_id,),
        )

    def get_player_row_by_name(self, name):
        return self.fetch_one(
            "SELECT player_id, name, created_at FROM players WHERE name = ?", (name,)
        )

    def list_player_rows(self):
        return self.fetch_all(
            "SELECT player_id, name, created_at FROM players ORDER BY created_at, name"
        )

    def count_players(self):
        row = self.fetch_one("SELECT COUNT(*) AS cnt FROM players")
        return row["cnt"] if row else 0

    # ------------------------------------------------------------------
    # games
    # ------------------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in VALID_GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type!r}")
        if start_time is None:
            start_time = time.time()
        cur = self._write(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, status, total_moves)"
            " VALUES (?, ?, ?, ?, ?, 0)",
            (game_type, _player_id_of(player1_id), _player_id_of(player2_id),
             float(start_time), STATUS_IN_PROGRESS),
        )
        return cur.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        winner = _player_id_of(winner_id)
        sequence = _sequence_text(move_sequence)
        if end_time is None:
            end_time = time.time()
        if total_moves is None:
            total_moves = len(sequence.split())
        victory = f"WIN:{winner}" if winner else "DRAW"
        key_sequence = " ".join(sequence.split()[:10])
        self._write(
            "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, move_sequence = ?,"
            " key_move_sequence = ?, victory_result = ?, status = ? WHERE game_id = ?",
            (winner, float(end_time), int(total_moves), sequence, key_sequence,
             victory, STATUS_FINISHED, game_id),
        )

    def update_game_progress(self, game_id, status, total_moves, move_sequence, end_time=None):
        self._write(
            "UPDATE games SET status = ?, total_moves = ?, move_sequence = ?, end_time = ?"
            " WHERE game_id = ?",
            (status, total_moves, _sequence_text(move_sequence), end_time, game_id),
        )

    def get_game(self, game_id):
        return self.fetch_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def list_games(self):
        return self.fetch_all("SELECT * FROM games ORDER BY start_time DESC, game_id DESC")

    def list_unfinished_games(self):
        return self.fetch_all(
            "SELECT * FROM games WHERE status IN (?, ?) ORDER BY start_time DESC, game_id DESC",
            (STATUS_IN_PROGRESS, STATUS_UNFINISHED),
        )

    def get_latest_unfinished_game(self):
        rows = self.list_unfinished_games()
        return rows[0] if rows else None

    # ------------------------------------------------------------------
    # moves / snapshots / logs
    # ------------------------------------------------------------------
    def save_moves(self, game_id, rows):
        """rows: iterable of (move_index, coordinate, player_side, timestamp)."""
        payload = [(game_id, r[0], r[1], r[2], r[3]) for r in rows]
        if payload:
            self._write_many(
                "INSERT INTO moves (game_id, move_index, coordinate, player_side, timestamp)"
                " VALUES (?, ?, ?, ?, ?)",
                payload,
            )

    def delete_moves_from(self, game_id, move_index):
        self._write(
            "DELETE FROM moves WHERE game_id = ? AND move_index >= ?", (game_id, move_index)
        )

    def get_moves(self, game_id):
        return self.fetch_all(
            "SELECT move_index, coordinate, player_side, timestamp FROM moves"
            " WHERE game_id = ? ORDER BY move_index",
            (game_id,),
        )

    def save_snapshot(self, game_id, move_count, move_sequence, saved_at):
        self._write(
            "INSERT INTO snapshots (game_id, move_count, move_sequence, saved_at)"
            " VALUES (?, ?, ?, ?)",
            (game_id, move_count, _sequence_text(move_sequence), saved_at),
        )

    def get_latest_snapshot(self, game_id):
        return self.fetch_one(
            "SELECT * FROM snapshots WHERE game_id = ? ORDER BY snapshot_id DESC LIMIT 1",
            (game_id,),
        )

    def log_operation(self, game_id, operation_type, timestamp, detail):
        self._write(
            "INSERT INTO operation_logs (game_id, operation_type, timestamp, detail)"
            " VALUES (?, ?, ?, ?)",
            (game_id, operation_type, timestamp, str(detail)),
        )

    def list_operation_logs(self, game_id):
        return self.fetch_all(
            "SELECT operation_type, timestamp, detail FROM operation_logs"
            " WHERE game_id = ? ORDER BY log_id",
            (game_id,),
        )

    # ------------------------------------------------------------------
    # maintenance
    # ------------------------------------------------------------------
    def clear_all_data(self):
        with self._conn:
            for table in _CLEAR_ORDER:
                self._conn.execute(f"DELETE FROM {table}")
