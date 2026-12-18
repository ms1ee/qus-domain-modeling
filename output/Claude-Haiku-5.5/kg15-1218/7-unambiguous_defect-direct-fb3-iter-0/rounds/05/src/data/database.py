"""SQLite storage for players and battle records."""
import os
import sqlite3
import time

from utils.config import DATA_DIR

GAME_TYPES = ("gomoku", "xiangqi")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "game_data.db")

SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS players (
        player_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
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
        created_at INTEGER NOT NULL,
        updated_at INTEGER NOT NULL
    )""",
    "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
)


class DatabaseManager:
    """Thin SQLite wrapper with automatic schema creation and transactional writes."""

    def __init__(self, db_path=None):
        self.db_path = db_path or DEFAULT_DB_PATH
        if self.db_path != ":memory:":
            directory = os.path.dirname(self.db_path)
            if directory:
                os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self):
        with self.conn:
            for statement in SCHEMA_STATEMENTS:
                self.conn.execute(statement)

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    # ---- low-level helpers (each call is one transaction) ----
    def _write(self, sql, params=()):
        with self.conn:
            cur = self.conn.execute(sql, params)
            return cur.lastrowid, cur.rowcount

    def _fetchall(self, sql, params=()):
        with self.conn:
            return self.conn.execute(sql, params).fetchall()

    def _fetchone(self, sql, params=()):
        rows = self._fetchall(sql, params)
        return rows[0] if rows else None

    # ---- players ----
    def add_player(self, name, created_at):
        try:
            lastrowid, _ = self._write(
                "INSERT INTO players (name, created_at) VALUES (?, ?)", (name, created_at))
        except sqlite3.IntegrityError:
            return None
        return lastrowid

    def delete_player(self, player_id):
        _, rowcount = self._write("DELETE FROM players WHERE player_id = ?", (player_id,))
        return rowcount > 0

    def get_players(self):
        rows = self._fetchall("SELECT player_id, name FROM players ORDER BY player_id")
        return [(row["player_id"], row["name"]) for row in rows]

    def get_player_name(self, player_id):
        row = self._fetchone("SELECT name FROM players WHERE player_id = ?", (player_id,))
        return row["name"] if row else None

    def count_players(self):
        row = self._fetchone("SELECT COUNT(*) AS n FROM players")
        return row["n"]

    # ---- games ----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unknown game type: {game_type}")
        now = int(time.time())
        lastrowid, _ = self._write(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, total_moves, "
            "move_sequence, status, created_at, updated_at) VALUES (?, ?, ?, ?, 0, '', 'ongoing', ?, ?)",
            (game_type, player1_id, player2_id, start_time, now, now),
        )
        return lastrowid

    def update_game_moves(self, game_id, total_moves, move_sequence):
        self._write(
            "UPDATE games SET total_moves = ?, move_sequence = ?, updated_at = ? WHERE game_id = ?",
            (total_moves, move_sequence, int(time.time()), game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        self._write(
            "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, move_sequence = ?, "
            "status = 'finished', updated_at = ? WHERE game_id = ?",
            (winner_id, end_time, total_moves, move_sequence, int(time.time()), game_id),
        )

    def get_game(self, game_id):
        row = self._fetchone("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return dict(row) if row else None

    def query_games(self, status=None, game_type=None):
        sql = "SELECT * FROM games WHERE 1 = 1"
        params = []
        if status:
            sql += " AND status = ?"
            params.append(status)
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        sql += " ORDER BY start_time, game_id"
        return [dict(row) for row in self._fetchall(sql, params)]

    def get_all_games(self):
        return self.query_games()

    def get_finished_games(self, game_type=None):
        return self.query_games(status="finished", game_type=game_type)

    def get_ongoing_games(self):
        return self.query_games(status="ongoing")

    def clear_all_data(self):
        with self.conn:
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
            self.conn.execute("DELETE FROM sqlite_sequence")
