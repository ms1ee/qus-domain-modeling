"""SQLite persistence layer for players, battle records, operation logs and system state."""

import datetime as _dt
import os
import sqlite3
import time

VALID_GAME_TYPES = ("gomoku", "xiangqi")
KEY_MOVE_COUNT = 10


class DatabaseManager:
    """Owns the SQLite connection and all SQL statements used by the application."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._create_tables()

    # ------------------------------------------------------------------
    # Schema and low-level helpers
    # ------------------------------------------------------------------
    def _create_tables(self):
        statements = (
            """
            CREATE TABLE IF NOT EXISTS players (
                player_id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                created_at REAL NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS games (
                game_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
                player1_id INTEGER NOT NULL,
                player2_id INTEGER NOT NULL,
                start_time REAL NOT NULL,
                end_time REAL,
                total_moves INTEGER NOT NULL DEFAULT 0,
                winner_id INTEGER,
                victory_result TEXT,
                key_move_sequence TEXT NOT NULL DEFAULT '',
                move_sequence TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'ongoing',
                created_at REAL NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS operation_logs (
                log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_id INTEGER NOT NULL,
                operation_type TEXT NOT NULL,
                timestamp REAL NOT NULL,
                details TEXT NOT NULL DEFAULT ''
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS system_state (
                state_key TEXT PRIMARY KEY,
                state_value TEXT
            )
            """,
        )
        with self._conn:
            for statement in statements:
                self._conn.execute(statement)

    def _write(self, sql, params=()):
        """Run a write statement inside a transaction (commit on success, rollback on error)."""
        with self._conn:
            return self._conn.execute(sql, params)

    def query(self, sql, params=()):
        """Run a read-only query and return all rows."""
        return self._conn.execute(sql, params).fetchall()

    @staticmethod
    def _to_int(value):
        if hasattr(value, "player_id"):
            value = value.player_id
        try:
            return int(value)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _to_timestamp(value):
        if value is None:
            return None
        if isinstance(value, _dt.datetime):
            return value.timestamp()
        return float(value)

    @staticmethod
    def _to_move_text(move_sequence):
        if move_sequence is None:
            return ""
        if isinstance(move_sequence, (list, tuple)):
            return " ".join(str(move) for move in move_sequence)
        return str(move_sequence)

    def close(self):
        self._conn.close()

    # ------------------------------------------------------------------
    # Players
    # ------------------------------------------------------------------
    def create_player(self, name):
        """Insert a player; returns the new integer id or None if the name already exists."""
        try:
            cursor = self._write(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name, time.time()),
            )
        except sqlite3.IntegrityError:
            return None
        return cursor.lastrowid

    def get_player(self, player_id):
        pid = self._to_int(player_id)
        if pid is None:
            return None
        rows = self.query(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?", (pid,)
        )
        return dict(rows[0]) if rows else None

    def list_players(self):
        rows = self.query("SELECT player_id, name, created_at FROM players ORDER BY player_id")
        return [dict(row) for row in rows]

    def delete_player(self, player_id):
        pid = self._to_int(player_id)
        if pid is None:
            return False
        cursor = self._write("DELETE FROM players WHERE player_id = ?", (pid,))
        return cursor.rowcount > 0

    # ------------------------------------------------------------------
    # Battles
    # ------------------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Create an ongoing battle record and return its game_id."""
        if game_type not in VALID_GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        p1 = self._to_int(player1_id)
        p2 = self._to_int(player2_id)
        if p1 is None or p2 is None:
            raise ValueError("invalid player id")
        start = self._to_timestamp(start_time)
        cursor = self._write(
            """
            INSERT INTO games (game_type, player1_id, player2_id, start_time,
                               status, created_at)
            VALUES (?, ?, ?, ?, 'ongoing', ?)
            """,
            (game_type, p1, p2, start, time.time()),
        )
        return cursor.lastrowid

    def update_game_progress(self, game_id, total_moves, move_sequence):
        """Flush the real-time battle log cache for an ongoing battle."""
        self._write(
            """
            UPDATE games SET total_moves = ?, move_sequence = ?
            WHERE game_id = ? AND status = 'ongoing'
            """,
            (int(total_moves), self._to_move_text(move_sequence), int(game_id)),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        """Mark a battle as finished and store its result. winner_id None means a draw."""
        game = self.get_game(game_id)
        if game is None:
            raise ValueError(f"unknown game id: {game_id}")
        winner = None if winner_id is None else self._to_int(winner_id)
        if winner_id is not None and winner is None:
            raise ValueError("invalid winner id")
        if winner is None:
            result = "draw"
        elif winner == game["player1_id"]:
            result = "player1_win"
        elif winner == game["player2_id"]:
            result = "player2_win"
        else:
            raise ValueError("winner must be one of the battle participants")
        moves_text = self._to_move_text(move_sequence)
        moves = moves_text.split()
        key_sequence = " ".join(moves[:KEY_MOVE_COUNT])
        end = self._to_timestamp(end_time)
        if end is None:
            end = time.time()
        self._write(
            """
            UPDATE games
            SET end_time = ?, total_moves = ?, winner_id = ?, victory_result = ?,
                key_move_sequence = ?, move_sequence = ?, status = 'finished'
            WHERE game_id = ?
            """,
            (end, int(total_moves if total_moves is not None else len(moves)), winner,
             result, key_sequence, moves_text, int(game_id)),
        )

    def get_game(self, game_id):
        rows = self.query("SELECT * FROM games WHERE game_id = ?", (int(game_id),))
        return dict(rows[0]) if rows else None

    def list_games(self):
        """All battles with player names, newest first."""
        rows = self.query(
            """
            SELECT g.*, p1.name AS player1_name, p2.name AS player2_name
            FROM games g
            LEFT JOIN players p1 ON p1.player_id = g.player1_id
            LEFT JOIN players p2 ON p2.player_id = g.player2_id
            ORDER BY g.start_time DESC, g.game_id DESC
            """
        )
        return [dict(row) for row in rows]

    def list_unfinished_games(self):
        rows = self.query(
            """
            SELECT g.*, p1.name AS player1_name, p2.name AS player2_name
            FROM games g
            LEFT JOIN players p1 ON p1.player_id = g.player1_id
            LEFT JOIN players p2 ON p2.player_id = g.player2_id
            WHERE g.status = 'ongoing'
            ORDER BY g.start_time ASC, g.game_id ASC
            """
        )
        return [dict(row) for row in rows]

    # ------------------------------------------------------------------
    # Operation logs
    # ------------------------------------------------------------------
    def add_operation_log(self, game_id, operation_type, details, timestamp=None):
        cursor = self._write(
            """
            INSERT INTO operation_logs (game_id, operation_type, timestamp, details)
            VALUES (?, ?, ?, ?)
            """,
            (int(game_id), operation_type,
             float(timestamp if timestamp is not None else time.time()), details or ""),
        )
        return cursor.lastrowid

    def get_operation_logs(self, game_id):
        rows = self.query(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id",
            (int(game_id),),
        )
        return [dict(row) for row in rows]

    # ------------------------------------------------------------------
    # System state and maintenance
    # ------------------------------------------------------------------
    def set_state(self, key, value):
        self._write(
            """
            INSERT INTO system_state (state_key, state_value) VALUES (?, ?)
            ON CONFLICT(state_key) DO UPDATE SET state_value = excluded.state_value
            """,
            (key, str(value)),
        )

    def get_state(self, key, default=None):
        rows = self.query("SELECT state_value FROM system_state WHERE state_key = ?", (key,))
        return rows[0]["state_value"] if rows else default

    def clear_all_data(self):
        """Remove every record from every table."""
        with self._conn:
            for table in ("operation_logs", "games", "players", "system_state"):
                self._conn.execute(f"DELETE FROM {table}")
            try:
                self._conn.execute(
                    "DELETE FROM sqlite_sequence WHERE name IN "
                    "('operation_logs', 'games', 'players')"
                )
            except sqlite3.OperationalError:
                pass
