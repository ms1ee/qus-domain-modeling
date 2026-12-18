"""SQLite persistence layer with automatic table creation and transactions."""

import sqlite3
import time
from datetime import datetime

GAME_TYPES = ("gomoku", "xiangqi")

_GAME_TYPE_ALIASES = {
    "gomoku": "gomoku",
    "five_in_a_row": "gomoku",
    "五子棋": "gomoku",
    "xiangqi": "xiangqi",
    "chinese_chess": "xiangqi",
    "chinese chess": "xiangqi",
    "中国象棋": "xiangqi",
}

_SCHEMA = [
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
        result_type TEXT,
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'ongoing',
        last_saved_at INTEGER)""",
    """CREATE TABLE IF NOT EXISTS game_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        timestamp INTEGER NOT NULL,
        operation TEXT NOT NULL,
        detail TEXT)""",
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
    "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
]


def _as_player_id(value):
    """Accept a Player object, a numeric string or an int and return an int id."""
    if value is None:
        return None
    if hasattr(value, "player_id"):
        value = value.player_id
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        return int(value.strip())
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def _as_timestamp(value):
    """Accept int/float Unix timestamps, numeric strings or datetime objects."""
    if isinstance(value, datetime):
        return int(value.timestamp())
    if isinstance(value, str):
        return int(float(value.strip()))
    return int(value)


def _normalize_game_type(game_type):
    key = str(game_type).strip().lower()
    normalized = _GAME_TYPE_ALIASES.get(key, _GAME_TYPE_ALIASES.get(str(game_type).strip()))
    if normalized not in GAME_TYPES:
        raise ValueError(f"unknown game type: {game_type}")
    return normalized


class DatabaseManager:
    """Thin wrapper around sqlite3 handling schema, transactions and queries."""

    def __init__(self, db_path="gomoku_battle.db"):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        with self.conn:
            for statement in _SCHEMA:
                self.conn.execute(statement)

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def query(self, sql, params=()):
        return self.conn.execute(sql, tuple(params)).fetchall()

    def _write(self, sql, params=()):
        """Execute one write statement inside a transaction (commit or rollback)."""
        with self.conn:
            return self.conn.execute(sql, tuple(params))

    # ----------------------------------------------------------- players
    def insert_player(self, name):
        try:
            cursor = self._write(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name, int(time.time())),
            )
        except sqlite3.IntegrityError:
            return None
        return cursor.lastrowid

    def get_players(self):
        return self.query(
            "SELECT player_id, name, created_at FROM players ORDER BY player_id"
        )

    def get_player(self, player_id):
        rows = self.query(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (_as_player_id(player_id),),
        )
        return rows[0] if rows else None

    def delete_player(self, player_id):
        """Delete a player together with all games they took part in."""
        pid = _as_player_id(player_id)
        with self.conn:
            self.conn.execute(
                """DELETE FROM game_logs WHERE game_id IN (
                       SELECT game_id FROM games WHERE player1_id = ? OR player2_id = ?)""",
                (pid, pid),
            )
            self.conn.execute(
                "DELETE FROM games WHERE player1_id = ? OR player2_id = ?",
                (pid, pid),
            )
            cursor = self.conn.execute(
                "DELETE FROM players WHERE player_id = ?", (pid,)
            )
        return cursor.rowcount > 0

    # ------------------------------------------------------------- games
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        game_type = _normalize_game_type(game_type)
        cursor = self._write(
            """INSERT INTO games (game_type, player1_id, player2_id, start_time,
               total_moves, move_sequence, status, last_saved_at)
               VALUES (?, ?, ?, ?, 0, '', 'ongoing', ?)""",
            (
                game_type,
                _as_player_id(player1_id),
                _as_player_id(player2_id),
                _as_timestamp(start_time),
                int(time.time()),
            ),
        )
        return cursor.lastrowid

    def update_move_sequence(self, game_id, move_sequence, total_moves, saved_at):
        """Flush cached moves of an unfinished game."""
        self._write(
            """UPDATE games SET move_sequence = ?, total_moves = ?, last_saved_at = ?
               WHERE game_id = ? AND status = 'ongoing'""",
            (move_sequence, int(total_moves), int(saved_at), game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        winner = _as_player_id(winner_id)
        result_type = "win" if winner is not None else "draw"
        self._write(
            """UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?,
               move_sequence = ?, status = 'finished', result_type = ?, last_saved_at = ?
               WHERE game_id = ?""",
            (
                winner,
                _as_timestamp(end_time),
                int(total_moves),
                move_sequence,
                result_type,
                int(time.time()),
                game_id,
            ),
        )

    def set_result_type(self, game_id, result_type):
        self._write(
            "UPDATE games SET result_type = ? WHERE game_id = ?",
            (result_type, game_id),
        )

    def get_game(self, game_id):
        rows = self.query("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def list_games(self, status=None, game_type=None, player_id=None):
        sql = """SELECT g.*, p1.name AS player1_name, p2.name AS player2_name,
                        w.name AS winner_name
                 FROM games g
                 LEFT JOIN players p1 ON p1.player_id = g.player1_id
                 LEFT JOIN players p2 ON p2.player_id = g.player2_id
                 LEFT JOIN players w ON w.player_id = g.winner_id"""
        clauses = []
        params = []
        if status is not None:
            clauses.append("g.status = ?")
            params.append(status)
        if game_type is not None:
            clauses.append("g.game_type = ?")
            params.append(_normalize_game_type(game_type))
        if player_id is not None:
            pid = _as_player_id(player_id)
            clauses.append("(g.player1_id = ? OR g.player2_id = ?)")
            params.extend([pid, pid])
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY g.game_id"
        return self.query(sql, params)

    # -------------------------------------------------------------- logs
    def add_operation_log(self, game_id, operation, detail=""):
        self._write(
            "INSERT INTO game_logs (game_id, timestamp, operation, detail) VALUES (?, ?, ?, ?)",
            (game_id, int(time.time()), operation, detail),
        )

    def get_operation_logs(self, game_id):
        return self.query(
            "SELECT * FROM game_logs WHERE game_id = ? ORDER BY log_id",
            (game_id,),
        )

    # ------------------------------------------------------------ system
    def clear_all_data(self):
        with self.conn:
            self.conn.execute("DELETE FROM game_logs")
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
