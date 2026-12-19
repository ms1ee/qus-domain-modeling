"""SQLite persistence for player profiles and battle records."""
import datetime
import os
import sqlite3
import time

GAME_TYPES = ("gomoku", "xiangqi")
STATUS_ONGOING = "ongoing"
STATUS_FINISHED = "finished"

SCHEMA = """
CREATE TABLE IF NOT EXISTS players (
    player_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS games (
    game_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
    player1_id INTEGER NOT NULL,
    player2_id INTEGER NOT NULL,
    start_time INTEGER NOT NULL,
    end_time INTEGER,
    duration INTEGER,
    total_moves INTEGER NOT NULL DEFAULT 0,
    winner_id INTEGER,
    move_sequence TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'ongoing' CHECK (status IN ('ongoing', 'finished')),
    last_saved_at INTEGER
);
CREATE INDEX IF NOT EXISTS idx_games_status ON games (status);
CREATE INDEX IF NOT EXISTS idx_games_start_time ON games (start_time);
"""


def _to_id(value):
    """Accept a raw id or a Player-like object and return the id (or None)."""
    if value is None:
        return None
    return getattr(value, "player_id", value)


def _to_timestamp(value):
    """Accept a Unix timestamp, float, or datetime and return an int Unix timestamp."""
    if isinstance(value, datetime.datetime):
        return int(value.timestamp())
    return int(value)


def _to_sequence(value):
    """Accept a space-separated string or a list/tuple of moves and return a string."""
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return " ".join(str(item) for item in value)
    return str(value)


class DatabaseManager:
    """Thin transactional wrapper around an SQLite database."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)

    def close(self):
        self.conn.close()

    # ----- low level helpers -------------------------------------------------
    def _execute(self, sql, params=()):
        """Run a write statement inside a transaction; commit or roll back."""
        with self.conn:
            cursor = self.conn.execute(sql, params)
            return cursor.lastrowid

    def _fetchall(self, sql, params=()):
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    def _fetchone(self, sql, params=()):
        row = self.conn.execute(sql, params).fetchone()
        return dict(row) if row is not None else None

    # ----- players -----------------------------------------------------------
    def insert_player(self, name):
        """Insert a player profile. Returns the new id, or None if the name exists."""
        try:
            return self._execute(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name, int(time.time())),
            )
        except sqlite3.IntegrityError:
            return None

    def get_player(self, player_id):
        return self._fetchone("SELECT * FROM players WHERE player_id = ?", (_to_id(player_id),))

    def list_players(self):
        return self._fetchall("SELECT * FROM players ORDER BY player_id")

    def delete_player(self, player_id):
        with self.conn:
            cursor = self.conn.execute("DELETE FROM players WHERE player_id = ?", (_to_id(player_id),))
            return cursor.rowcount > 0

    # ----- games -------------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"Unsupported game type: {game_type}")
        return self._execute(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, "
            "total_moves, move_sequence, status, last_saved_at) "
            "VALUES (?, ?, ?, ?, 0, '', ?, ?)",
            (game_type, _to_id(player1_id), _to_id(player2_id), _to_timestamp(start_time),
             STATUS_ONGOING, int(time.time())),
        )

    def update_game_progress(self, game_id, total_moves, move_sequence, saved_at=None):
        """Cache the current progress of an unfinished battle."""
        saved_at = int(time.time()) if saved_at is None else _to_timestamp(saved_at)
        self._execute(
            "UPDATE games SET total_moves = ?, move_sequence = ?, last_saved_at = ? "
            "WHERE game_id = ? AND status = ?",
            (int(total_moves), _to_sequence(move_sequence), saved_at, game_id, STATUS_ONGOING),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        game = self.get_game(game_id)
        if game is None:
            raise ValueError(f"Unknown game id: {game_id}")
        end_time = _to_timestamp(end_time)
        duration = max(0, end_time - int(game["start_time"]))
        self._execute(
            "UPDATE games SET winner_id = ?, end_time = ?, duration = ?, total_moves = ?, "
            "move_sequence = ?, status = ?, last_saved_at = ? WHERE game_id = ?",
            (
                _to_id(winner_id),
                end_time,
                duration,
                int(total_moves),
                _to_sequence(move_sequence),
                STATUS_FINISHED,
                int(time.time()),
                game_id,
            ),
        )

    def get_game(self, game_id):
        return self._fetchone("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def list_games(self, status=None, game_type=None):
        clauses = []
        params = []
        if status is not None:
            clauses.append("status = ?")
            params.append(status)
        if game_type is not None:
            clauses.append("game_type = ?")
            params.append(game_type)
        sql = "SELECT * FROM games"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY game_id"
        return self._fetchall(sql, params)

    def clear_all_data(self):
        """Delete every player and battle record."""
        with self.conn:
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
            self.conn.execute("DELETE FROM sqlite_sequence")
