"""SQLite persistence: players, battle records, operation logs and battle snapshots."""

import sqlite3
import time
from contextlib import contextmanager

VALID_GAME_TYPES = ("gomoku", "xiangqi")
KEY_MOVE_COUNT = 10
DATA_TABLES = ("battle_snapshots", "operation_logs", "games", "players")


def _normalize_sequence(move_sequence):
    if move_sequence is None:
        return ""
    if isinstance(move_sequence, (list, tuple)):
        return " ".join(str(item) for item in move_sequence)
    return " ".join(str(move_sequence).split())


class DatabaseManager:
    """Owns the SQLite connection and exposes the persistence operations."""

    def __init__(self, db_path):
        self.db_path = db_path
        self.connection = sqlite3.connect(db_path)
        self.connection.row_factory = sqlite3.Row
        self._create_tables()

    def close(self):
        if self.connection is not None:
            self.connection.close()
            self.connection = None

    @contextmanager
    def _transaction(self):
        """Run a block inside a transaction: commit on success, rollback on error."""
        try:
            yield self.connection
            self.connection.commit()
        except Exception:
            self.connection.rollback()
            raise

    def _create_tables(self):
        statements = [
            """CREATE TABLE IF NOT EXISTS players (
                player_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                created_at REAL NOT NULL
            )""",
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
                key_move_sequence TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'in_progress',
                last_cached_move_number INTEGER NOT NULL DEFAULT 0
            )""",
            """CREATE TABLE IF NOT EXISTS operation_logs (
                log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_id INTEGER NOT NULL,
                operation_type TEXT NOT NULL,
                timestamp REAL NOT NULL,
                detail TEXT NOT NULL DEFAULT ''
            )""",
            """CREATE TABLE IF NOT EXISTS battle_snapshots (
                snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_id INTEGER NOT NULL,
                move_number INTEGER NOT NULL,
                board_state TEXT NOT NULL DEFAULT '',
                saved_at REAL NOT NULL
            )""",
            "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
            "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
        ]
        with self._transaction() as conn:
            for statement in statements:
                conn.execute(statement)

    # ------------------------------------------------------------------ generic
    def query(self, sql, params=()):
        cursor = self.connection.execute(sql, tuple(params))
        return [dict(row) for row in cursor.fetchall()]

    def _scalar(self, sql, params=()):
        row = self.connection.execute(sql, tuple(params)).fetchone()
        return row[0] if row else None

    # ------------------------------------------------------------------ players
    def insert_player(self, player_id, name, created_at=None):
        with self._transaction() as conn:
            conn.execute(
                "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
                (player_id, name, float(created_at or time.time())),
            )

    def delete_player(self, player_id):
        with self._transaction() as conn:
            cursor = conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cursor.rowcount > 0

    def get_player_row(self, player_id):
        rows = self.query("SELECT * FROM players WHERE player_id = ?", (player_id,))
        return rows[0] if rows else None

    def list_players(self):
        return self.query("SELECT * FROM players ORDER BY created_at, player_id")

    def count_players(self):
        return int(self._scalar("SELECT COUNT(*) FROM players") or 0)

    def player_name_exists(self, name):
        return self._scalar("SELECT COUNT(*) FROM players WHERE name = ?", (name,)) > 0

    def count_unfinished_games_for_player(self, player_id):
        return int(self._scalar(
            "SELECT COUNT(*) FROM games WHERE status = 'in_progress' "
            "AND (player1_id = ? OR player2_id = ?)",
            (player_id, player_id),
        ) or 0)

    # ------------------------------------------------------------------ games
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Create an in-progress battle record and return its game_id."""
        if game_type not in VALID_GAME_TYPES:
            raise ValueError(f"unknown game type: {game_type}")
        with self._transaction() as conn:
            cursor = conn.execute(
                "INSERT INTO games (game_type, player1_id, player2_id, start_time, status) "
                "VALUES (?, ?, ?, ?, 'in_progress')",
                (game_type, player1_id, player2_id, float(start_time)),
            )
            return cursor.lastrowid

    def cache_game_progress(self, game_id, move_sequence, total_moves, board_state=None):
        """Cache the move list (every 5 moves / on pause) and save a snapshot."""
        sequence = _normalize_sequence(move_sequence)
        now = time.time()
        with self._transaction() as conn:
            conn.execute(
                "UPDATE games SET move_sequence = ?, total_moves = ?, "
                "last_cached_move_number = ? WHERE game_id = ?",
                (sequence, int(total_moves), int(total_moves), game_id),
            )
            conn.execute(
                "INSERT INTO battle_snapshots (game_id, move_number, board_state, saved_at) "
                "VALUES (?, ?, ?, ?)",
                (game_id, int(total_moves), board_state or "", now),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        sequence = _normalize_sequence(move_sequence)
        key_sequence = " ".join(sequence.split()[:KEY_MOVE_COUNT])
        victory_result = "win" if winner_id else "draw"
        with self._transaction() as conn:
            conn.execute(
                "UPDATE games SET end_time = ?, total_moves = ?, winner_id = ?, "
                "victory_result = ?, move_sequence = ?, key_move_sequence = ?, "
                "status = 'finished', last_cached_move_number = ? WHERE game_id = ?",
                (
                    float(end_time),
                    int(total_moves),
                    winner_id,
                    victory_result,
                    sequence,
                    key_sequence,
                    int(total_moves),
                    game_id,
                ),
            )

    def get_game(self, game_id):
        rows = self.query("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def list_games(self, status=None, game_type=None):
        clauses = []
        params = []
        if status:
            clauses.append("status = ?")
            params.append(status)
        if game_type:
            clauses.append("game_type = ?")
            params.append(game_type)
        sql = "SELECT * FROM games"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY start_time, game_id"
        return self.query(sql, params)

    def get_unfinished_games(self):
        return self.list_games(status="in_progress")

    def get_finished_games(self, game_type=None):
        return self.list_games(status="finished", game_type=game_type)

    # ------------------------------------------------------------------ logs/snapshots
    def log_operation(self, game_id, operation_type, detail="", timestamp=None):
        with self._transaction() as conn:
            conn.execute(
                "INSERT INTO operation_logs (game_id, operation_type, timestamp, detail) "
                "VALUES (?, ?, ?, ?)",
                (game_id, operation_type, float(timestamp or time.time()), detail),
            )

    def get_operation_logs(self, game_id):
        return self.query(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    def get_snapshots(self, game_id):
        return self.query(
            "SELECT * FROM battle_snapshots WHERE game_id = ? ORDER BY snapshot_id", (game_id,)
        )

    # ------------------------------------------------------------------ maintenance
    def clear_all_data(self):
        """Delete every record in every table."""
        with self._transaction() as conn:
            for table in DATA_TABLES:
                conn.execute(f"DELETE FROM {table}")
