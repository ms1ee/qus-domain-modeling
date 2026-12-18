"""SQLite persistence layer with automatic table creation and transactions."""

import sqlite3
import time

GAME_TYPES = ("gomoku", "xiangqi")
UNFINISHED_STATUSES = ("in_progress", "interrupted")

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS players (
        player_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        created_at INTEGER NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS games (
        game_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
        player1_id INTEGER NOT NULL,
        player2_id INTEGER NOT NULL,
        start_time INTEGER NOT NULL,
        end_time INTEGER,
        winner_id INTEGER,
        result TEXT,
        total_moves INTEGER NOT NULL DEFAULT 0,
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'in_progress')""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        operation_type TEXT NOT NULL,
        timestamp INTEGER NOT NULL,
        details TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS recovery_records (
        game_id INTEGER PRIMARY KEY,
        last_cached_move_index INTEGER NOT NULL,
        cache_timestamp INTEGER NOT NULL)""",
)


def _pid(value):
    """Accept either a raw ID or an object exposing player_id."""
    if value is None:
        return None
    return getattr(value, "player_id", value)


class DatabaseManager:
    """Thin transactional wrapper around an SQLite connection."""

    def __init__(self, db_path="board_game.db"):
        self.db_path = db_path
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._create_tables()

    def close(self):
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def _create_tables(self):
        with self._conn:
            for statement in SCHEMA:
                self._conn.execute(statement)

    def _write(self, sql, params=()):
        with self._conn:
            cursor = self._conn.execute(sql, params)
            return cursor.lastrowid, cursor.rowcount

    def _read(self, sql, params=()):
        return [dict(row) for row in self._conn.execute(sql, params).fetchall()]

    def _read_one(self, sql, params=()):
        rows = self._read(sql, params)
        return rows[0] if rows else None

    def _resolve_winner(self, winner_id):
        """If a winner was given by player name, map it to the stored player ID."""
        winner_id = _pid(winner_id)
        if isinstance(winner_id, str) and not winner_id.lstrip("-").isdigit():
            record = self._read_one("SELECT player_id FROM players WHERE name = ?",
                                    (winner_id,))
            if record is not None:
                return record["player_id"]
        return winner_id

    # ----- players -------------------------------------------------------
    def create_player_record(self, name, created_at=None):
        ts = int(time.time()) if created_at is None else int(created_at)
        try:
            row_id, _ = self._write(
                "INSERT INTO players (name, created_at) VALUES (?, ?)", (name, ts))
        except sqlite3.IntegrityError:
            return None
        return row_id

    def list_player_records(self):
        return self._read("SELECT * FROM players ORDER BY player_id")

    def get_player_record(self, player_id):
        return self._read_one("SELECT * FROM players WHERE player_id = ?",
                              (_pid(player_id),))

    def find_player_record_by_name(self, name):
        return self._read_one("SELECT * FROM players WHERE name = ?", (name,))

    def delete_player_record(self, player_id):
        _, rowcount = self._write("DELETE FROM players WHERE player_id = ?",
                                  (_pid(player_id),))
        return rowcount > 0

    # ----- games ---------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError("unknown game type: " + str(game_type))
        game_id, _ = self._write(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, "
            "total_moves, move_sequence, status) VALUES (?, ?, ?, ?, 0, '', 'in_progress')",
            (game_type, self._resolve_winner(player1_id), self._resolve_winner(player2_id),
             int(start_time)))
        return game_id

    def update_game_progress(self, game_id, total_moves, move_sequence, cache_time=None):
        ts = int(time.time()) if cache_time is None else int(cache_time)
        with self._conn:
            self._conn.execute(
                "UPDATE games SET total_moves = ?, move_sequence = ? WHERE game_id = ?",
                (int(total_moves), move_sequence, game_id))
            self._conn.execute(
                "INSERT OR REPLACE INTO recovery_records "
                "(game_id, last_cached_move_index, cache_timestamp) VALUES (?, ?, ?)",
                (game_id, int(total_moves), ts))

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        winner_id = self._resolve_winner(winner_id)
        result = "draw" if winner_id is None else "win"
        self._write(
            "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
            "move_sequence = ?, result = ?, status = 'finished' WHERE game_id = ?",
            (winner_id, int(end_time), int(total_moves), move_sequence, result, game_id))

    def set_game_status(self, game_id, status):
        self._write("UPDATE games SET status = ? WHERE game_id = ?", (status, game_id))

    def mark_game_interrupted(self, game_id, end_time=None):
        self._write(
            "UPDATE games SET status = 'interrupted', end_time = ? WHERE game_id = ?",
            (None if end_time is None else int(end_time), game_id))

    def recover_interrupted_games(self):
        """Mark games left 'in_progress' by an abnormal exit as interrupted."""
        _, rowcount = self._write(
            "UPDATE games SET status = 'interrupted' WHERE status = 'in_progress'")
        return rowcount

    def get_game(self, game_id):
        return self._read_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def get_games(self, game_type=None, since=None, finished_only=False):
        clauses, params = [], []
        if game_type:
            clauses.append("game_type = ?")
            params.append(game_type)
        if since is not None:
            clauses.append("start_time >= ?")
            params.append(int(since))
        if finished_only:
            clauses.append("status = 'finished'")
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        return self._read(f"SELECT * FROM games{where} ORDER BY game_id", tuple(params))

    def get_unfinished_games(self):
        return self._read(
            "SELECT * FROM games WHERE status IN (?, ?) ORDER BY game_id", UNFINISHED_STATUSES)

    # ----- logs and recovery ---------------------------------------------
    def add_operation_log(self, game_id, operation_type, timestamp, details=""):
        self._write(
            "INSERT INTO operation_logs (game_id, operation_type, timestamp, details) "
            "VALUES (?, ?, ?, ?)",
            (game_id, operation_type, int(timestamp), details))

    def get_operation_logs(self, game_id):
        return self._read(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,))

    def get_recovery_record(self, game_id):
        return self._read_one(
            "SELECT * FROM recovery_records WHERE game_id = ?", (game_id,))

    def clear_all(self):
        with self._conn:
            for table in ("operation_logs", "recovery_records", "games", "players"):
                self._conn.execute(f"DELETE FROM {table}")
