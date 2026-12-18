"""SQLite persistence layer for players, battles and operation logs."""

import os
import sqlite3
import time

GAME_TYPES = ("gomoku", "xiangqi")
STATUS_ONGOING = "ongoing"
STATUS_FINISHED = "finished"


def _normalize_id(value):
    """Accept either a raw id or a Player-like object with a player_id attribute."""
    if value is None:
        return None
    if hasattr(value, "player_id"):
        return value.player_id
    return value


def _normalize_moves(move_sequence):
    """Convert a move sequence (string, list or tuple) into a space-separated string."""
    if move_sequence is None:
        return ""
    if isinstance(move_sequence, str):
        return move_sequence
    if isinstance(move_sequence, (list, tuple)):
        parts = []
        for move in move_sequence:
            if isinstance(move, str):
                parts.append(move)
            elif isinstance(move, (list, tuple)) and len(move) >= 2:
                parts.append(f"{move[0]},{move[1]}")
            else:
                parts.append(str(move))
        return " ".join(parts)
    return str(move_sequence)


class DatabaseManager:
    """Owns the SQLite connection and exposes CRUD helpers with transactions."""

    def __init__(self, db_path=":memory:"):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._create_tables()

    # ------------------------------------------------------------------
    # Schema and connection management
    # ------------------------------------------------------------------
    def _create_tables(self):
        statements = [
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
                total_moves INTEGER NOT NULL DEFAULT 0,
                winner_id INTEGER,
                move_sequence TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'ongoing',
                last_updated INTEGER NOT NULL,
                created_at INTEGER NOT NULL)""",
            """CREATE TABLE IF NOT EXISTS operation_log (
                log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_id INTEGER NOT NULL,
                timestamp INTEGER NOT NULL,
                action TEXT NOT NULL,
                detail TEXT NOT NULL DEFAULT '')""",
        ]
        with self._conn:
            for sql in statements:
                self._conn.execute(sql)

    def close(self):
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def _write(self, sql, params=()):
        """Execute a write statement inside a transaction; returns lastrowid."""
        with self._conn:
            cursor = self._conn.execute(sql, params)
            return cursor.lastrowid

    def _read_all(self, sql, params=()):
        return [dict(row) for row in self._conn.execute(sql, params).fetchall()]

    # ------------------------------------------------------------------
    # Players
    # ------------------------------------------------------------------
    def insert_player(self, name):
        """Insert a player. Returns the new player_id or None if the name exists."""
        try:
            return self._write(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name, int(time.time())),
            )
        except sqlite3.IntegrityError:
            return None

    def delete_player(self, player_id):
        with self._conn:
            cursor = self._conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cursor.rowcount > 0

    def get_player_row(self, player_id):
        row = self._conn.execute(
            "SELECT player_id, name FROM players WHERE player_id = ?", (player_id,)
        ).fetchone()
        return (row["player_id"], row["name"]) if row else None

    def list_player_rows(self):
        rows = self._conn.execute(
            "SELECT player_id, name FROM players ORDER BY player_id"
        ).fetchall()
        return [(row["player_id"], row["name"]) for row in rows]

    def count_players(self):
        return self._conn.execute("SELECT COUNT(*) AS n FROM players").fetchone()["n"]

    def get_player_names(self):
        return {pid: name for pid, name in self.list_player_rows()}

    # ------------------------------------------------------------------
    # Battles
    # ------------------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"Unsupported game type: {game_type}")
        now = int(time.time())
        return self._write(
            """INSERT INTO games (game_type, player1_id, player2_id, start_time, end_time,
                 total_moves, winner_id, move_sequence, status, last_updated, created_at)
               VALUES (?, ?, ?, ?, NULL, 0, NULL, '', ?, ?, ?)""",
            (game_type, _normalize_id(player1_id), _normalize_id(player2_id),
             int(start_time), STATUS_ONGOING, now, now),
        )

    def update_game_progress(self, game_id, total_moves, move_sequence, timestamp=None):
        """Cache the current move sequence of an ongoing battle."""
        now = int(timestamp if timestamp is not None else time.time())
        self._write(
            """UPDATE games SET total_moves = ?, move_sequence = ?, last_updated = ?
               WHERE game_id = ?""",
            (int(total_moves), _normalize_moves(move_sequence), now, game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        self._write(
            """UPDATE games SET status = ?, winner_id = ?, end_time = ?, total_moves = ?,
                 move_sequence = ?, last_updated = ?
               WHERE game_id = ?""",
            (STATUS_FINISHED, _normalize_id(winner_id), int(end_time), int(total_moves),
             _normalize_moves(move_sequence), int(time.time()), game_id),
        )

    def get_game(self, game_id):
        rows = self._read_all("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def list_games(self, status=None, game_type=None):
        sql = "SELECT * FROM games WHERE 1 = 1"
        params = []
        if status is not None:
            sql += " AND status = ?"
            params.append(status)
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        sql += " ORDER BY start_time, game_id"
        return self._read_all(sql, params)

    def get_ongoing_games(self):
        return self.list_games(status=STATUS_ONGOING)

    # ------------------------------------------------------------------
    # Operation log
    # ------------------------------------------------------------------
    def log_operation(self, game_id, action, detail=""):
        self._write(
            "INSERT INTO operation_log (game_id, timestamp, action, detail) VALUES (?, ?, ?, ?)",
            (game_id, int(time.time()), action, str(detail)),
        )

    def get_operation_logs(self, game_id):
        return self._read_all(
            "SELECT * FROM operation_log WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    # ------------------------------------------------------------------
    # Maintenance
    # ------------------------------------------------------------------
    def clear_all_data(self):
        with self._conn:
            self._conn.execute("DELETE FROM operation_log")
            self._conn.execute("DELETE FROM games")
            self._conn.execute("DELETE FROM players")
            try:
                self._conn.execute("DELETE FROM sqlite_sequence")
            except sqlite3.OperationalError:
                pass
