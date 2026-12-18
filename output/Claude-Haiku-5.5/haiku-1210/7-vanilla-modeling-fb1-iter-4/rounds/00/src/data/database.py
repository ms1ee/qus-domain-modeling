"""SQLite persistence layer with automatic table creation and transactions."""
import sqlite3
import time
import uuid


GAME_TYPES = ("gomoku", "xiangqi")

_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS players (
        player_id TEXT PRIMARY KEY,
        name TEXT NOT NULL UNIQUE,
        created_at REAL NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS battle_records (
        battle_id TEXT PRIMARY KEY,
        game_type TEXT NOT NULL,
        player1_id TEXT NOT NULL,
        player2_id TEXT NOT NULL,
        start_time REAL NOT NULL,
        end_time REAL,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id TEXT,
        result TEXT NOT NULL DEFAULT 'ongoing',
        key_move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'ongoing',
        updated_at REAL
    )""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id TEXT PRIMARY KEY,
        battle_id TEXT NOT NULL,
        operation_type TEXT NOT NULL,
        content TEXT NOT NULL,
        timestamp REAL NOT NULL
    )""",
)


class DatabaseManager:
    """Wraps a SQLite connection and exposes the persistence operations used by the system."""

    def __init__(self, db_path="board_game.db"):
        self.db_path = db_path
        self._conn = sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        with self._conn:
            for statement in _SCHEMA:
                self._conn.execute(statement)

    def close(self):
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def _write(self, sql, params=()):
        with self._conn:
            return self._conn.execute(sql, params)

    def _read(self, sql, params=()):
        cursor = self._conn.execute(sql, params)
        return [dict(row) for row in cursor.fetchall()]

    def fetch_all(self, sql, params=()):
        return self._read(sql, params)

    # ---------- players ----------
    def create_player(self, player_id, name, created_at=None):
        self._write(
            "INSERT INTO players(player_id, name, created_at) VALUES (?, ?, ?)",
            (player_id, name, created_at if created_at is not None else time.time()),
        )

    def delete_player(self, player_id):
        cursor = self._write("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cursor.rowcount > 0

    def list_players(self):
        return self._read("SELECT player_id, name, created_at FROM players ORDER BY created_at, name")

    def get_player(self, player_id):
        rows = self._read("SELECT player_id, name, created_at FROM players WHERE player_id = ?", (player_id,))
        return rows[0] if rows else None

    def get_player_by_name(self, name):
        rows = self._read("SELECT player_id, name, created_at FROM players WHERE name = ?", (name,))
        return rows[0] if rows else None

    def count_players(self):
        return self._read("SELECT COUNT(*) AS n FROM players")[0]["n"]

    # ---------- battles ----------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        game_id = uuid.uuid4().hex
        self._write(
            """INSERT INTO battle_records(battle_id, game_type, player1_id, player2_id, start_time,
               total_moves, winner_id, result, key_move_sequence, status, updated_at)
               VALUES (?, ?, ?, ?, ?, 0, NULL, 'ongoing', '', 'ongoing', ?)""",
            (game_id, game_type, player1_id, player2_id, start_time, time.time()),
        )
        return game_id

    def update_game_progress(self, game_id, total_moves, move_sequence):
        """Real-time cache flush: stores the current move sequence of an ongoing battle."""
        self._write(
            """UPDATE battle_records SET total_moves = ?, key_move_sequence = ?, updated_at = ?
               WHERE battle_id = ? AND status = 'ongoing'""",
            (total_moves, move_sequence, time.time(), game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        result = winner_id if winner_id else "draw"
        self._write(
            """UPDATE battle_records SET winner_id = ?, result = ?, end_time = ?, total_moves = ?,
               key_move_sequence = ?, status = 'finished', updated_at = ?
               WHERE battle_id = ?""",
            (winner_id, result, end_time, total_moves, move_sequence, time.time(), game_id),
        )

    def get_game(self, game_id):
        rows = self._read("SELECT * FROM battle_records WHERE battle_id = ?", (game_id,))
        return rows[0] if rows else None

    def get_unfinished_games(self):
        return self._read("SELECT * FROM battle_records WHERE status = 'ongoing' ORDER BY start_time")

    def list_battles(self):
        return self._read(
            """SELECT b.battle_id, b.game_type, b.player1_id, b.player2_id, b.start_time, b.end_time,
                      b.total_moves, b.winner_id, b.result, b.key_move_sequence, b.status,
                      b.updated_at, p1.name AS player1_name, p2.name AS player2_name
               FROM battle_records b
               LEFT JOIN players p1 ON p1.player_id = b.player1_id
               LEFT JOIN players p2 ON p2.player_id = b.player2_id
               ORDER BY b.start_time DESC"""
        )

    # ---------- operation logs ----------
    def log_operation(self, battle_id, operation_type, content, timestamp=None):
        self._write(
            """INSERT INTO operation_logs(log_id, battle_id, operation_type, content, timestamp)
               VALUES (?, ?, ?, ?, ?)""",
            (uuid.uuid4().hex, battle_id, operation_type, content,
             timestamp if timestamp is not None else time.time()),
        )

    def get_operation_logs(self, battle_id):
        return self._read(
            "SELECT operation_type, content, timestamp FROM operation_logs WHERE battle_id = ? ORDER BY timestamp",
            (battle_id,),
        )

    # ---------- maintenance ----------
    def clear_all(self):
        with self._conn:
            for table in ("operation_logs", "battle_records", "players"):
                self._conn.execute(f"DELETE FROM {table}")
