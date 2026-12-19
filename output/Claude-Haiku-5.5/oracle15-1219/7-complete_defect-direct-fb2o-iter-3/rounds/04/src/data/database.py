"""SQLite persistence layer: players, games, and operation logs."""
import os
import sqlite3
import time

VALID_GAME_TYPES = ("gomoku", "xiangqi")

SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS players (
        player_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        created_at INTEGER NOT NULL
    )""",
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
        end_reason TEXT,
        last_saved_time INTEGER,
        created_at INTEGER
    )""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        timestamp INTEGER NOT NULL,
        operation TEXT NOT NULL,
        detail TEXT NOT NULL DEFAULT ''
    )""",
    "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
)


def _id(value):
    """Accept either a raw player/game ID or a Player-like object (with .player_id)."""
    if value is None:
        return None
    return getattr(value, "player_id", value)


class DatabaseManager:
    """Owns the SQLite connection and exposes all persistence operations."""

    def __init__(self, db_path="data/battles.db"):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self._conn = sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        with self._conn:
            for statement in SCHEMA_STATEMENTS:
                self._conn.execute(statement)

    def close(self):
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def _execute(self, sql, params=()):
        """Execute a write statement inside a transaction (commit or roll back)."""
        with self._conn:
            return self._conn.execute(sql, params)

    def fetch_all(self, sql, params=()):
        rows = self._conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    # ----- players -------------------------------------------------------
    def insert_player(self, name):
        """Insert a player profile and return its new player_id.

        Each profile gets its own ID; names are labels and need not be unique.
        """
        cursor = self._execute(
            "INSERT INTO players (name, created_at) VALUES (?, ?)",
            (name, int(time.time())),
        )
        return cursor.lastrowid

    def get_player(self, player_id):
        rows = self.fetch_all(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (_id(player_id),),
        )
        return rows[0] if rows else None

    def get_player_by_name(self, name):
        rows = self.fetch_all(
            "SELECT player_id, name, created_at FROM players WHERE name = ? "
            "ORDER BY player_id LIMIT 1",
            (name,),
        )
        return rows[0] if rows else None

    def list_players(self):
        return self.fetch_all(
            "SELECT player_id, name, created_at FROM players ORDER BY player_id"
        )

    def delete_player(self, player_id):
        """Delete a player together with the battles they took part in."""
        pid = _id(player_id)
        with self._conn:
            self._conn.execute(
                "DELETE FROM operation_logs WHERE game_id IN "
                "(SELECT game_id FROM games WHERE player1_id = ? OR player2_id = ?)",
                (pid, pid),
            )
            self._conn.execute(
                "DELETE FROM games WHERE player1_id = ? OR player2_id = ?",
                (pid, pid),
            )
            cursor = self._conn.execute(
                "DELETE FROM players WHERE player_id = ?", (pid,)
            )
            return cursor.rowcount > 0

    # ----- games ---------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        game_type = str(game_type).strip().lower()
        if game_type not in VALID_GAME_TYPES:
            raise ValueError("unsupported game type: %s" % game_type)
        cursor = self._execute(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, "
            "total_moves, move_sequence, status, last_saved_time, created_at) "
            "VALUES (?, ?, ?, ?, 0, '', 'ongoing', ?, ?)",
            (game_type, _id(player1_id), _id(player2_id), int(start_time),
             int(start_time), int(time.time())),
        )
        return cursor.lastrowid

    def update_game_moves(self, game_id, move_sequence, total_moves):
        """Cache the current move list (used every few moves for crash recovery)."""
        self._execute(
            "UPDATE games SET move_sequence = ?, total_moves = ?, last_saved_time = ? "
            "WHERE game_id = ?",
            (move_sequence, int(total_moves), int(time.time()), game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence,
                    end_reason=None):
        self._execute(
            "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
            "move_sequence = ?, status = 'finished', end_reason = ?, last_saved_time = ? "
            "WHERE game_id = ?",
            (_id(winner_id), int(end_time), int(total_moves), move_sequence, end_reason,
             int(time.time()), game_id),
        )

    _GAME_SELECT = (
        "SELECT g.*, p1.name AS player1_name, p2.name AS player2_name, "
        "w.name AS winner_name FROM games g "
        "LEFT JOIN players p1 ON p1.player_id = g.player1_id "
        "LEFT JOIN players p2 ON p2.player_id = g.player2_id "
        "LEFT JOIN players w ON w.player_id = g.winner_id"
    )

    def get_game(self, game_id):
        rows = self.fetch_all(self._GAME_SELECT + " WHERE g.game_id = ?", (game_id,))
        return rows[0] if rows else None

    def list_games(self):
        return self.fetch_all(self._GAME_SELECT + " ORDER BY g.game_id")

    def get_unfinished_games(self):
        return self.fetch_all(
            self._GAME_SELECT + " WHERE g.status = 'ongoing' ORDER BY g.game_id DESC"
        )

    # ----- logs ----------------------------------------------------------
    def add_operation_log(self, game_id, operation, detail=""):
        self._execute(
            "INSERT INTO operation_logs (game_id, timestamp, operation, detail) "
            "VALUES (?, ?, ?, ?)",
            (game_id, int(time.time()), operation, detail),
        )

    def get_operation_logs(self, game_id):
        return self.fetch_all(
            "SELECT log_id, game_id, timestamp, operation, detail FROM operation_logs "
            "WHERE game_id = ? ORDER BY log_id",
            (game_id,),
        )

    # ----- maintenance ---------------------------------------------------
    def clear_all_data(self):
        with self._conn:
            self._conn.execute("DELETE FROM operation_logs")
            self._conn.execute("DELETE FROM games")
            self._conn.execute("DELETE FROM players")
            self._conn.execute("DELETE FROM sqlite_sequence")
