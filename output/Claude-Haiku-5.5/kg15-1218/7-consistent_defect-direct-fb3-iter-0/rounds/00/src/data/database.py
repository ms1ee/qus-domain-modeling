"""SQLite persistence layer with automatic table creation and transactions."""

import os
import sqlite3
import time
from contextlib import contextmanager

from utils.config import DEFAULT_DB_PATH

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
        duration INTEGER,
        created_at INTEGER NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS game_moves (
        game_id INTEGER NOT NULL,
        move_no INTEGER NOT NULL,
        move_text TEXT NOT NULL,
        PRIMARY KEY (game_id, move_no)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
    "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
)


class DatabaseManager:
    """Owns the SQLite connection and exposes data access helpers."""

    def __init__(self, db_path=DEFAULT_DB_PATH):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        with self.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)

    @contextmanager
    def transaction(self):
        """Commit on success, roll back on any exception."""
        try:
            yield self.conn
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

    def close(self):
        self.conn.close()

    def fetch_all(self, sql, params=()):
        return self.conn.execute(sql, params).fetchall()

    def fetch_one(self, sql, params=()):
        return self.conn.execute(sql, params).fetchone()

    # ----- players -----
    def create_player(self, name, created_at=None):
        timestamp = int(created_at if created_at is not None else time.time())
        with self.transaction() as conn:
            cursor = conn.execute(
                "INSERT INTO players (name, created_at) VALUES (?, ?)", (name, timestamp)
            )
            return cursor.lastrowid

    def get_player(self, player_id):
        return self.fetch_one("SELECT * FROM players WHERE player_id = ?", (player_id,))

    def list_players(self):
        return self.fetch_all("SELECT * FROM players ORDER BY player_id")

    def delete_player(self, player_id):
        with self.transaction() as conn:
            cursor = conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cursor.rowcount > 0

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in ("gomoku", "xiangqi"):
            raise ValueError(f"unknown game type: {game_type}")
        with self.transaction() as conn:
            cursor = conn.execute(
                "INSERT INTO games (game_type, player1_id, player2_id, start_time, status, created_at) "
                "VALUES (?, ?, ?, ?, 'ongoing', ?)",
                (game_type, player1_id, player2_id, int(start_time), int(time.time())),
            )
            return cursor.lastrowid

    def cache_moves(self, game_id, moves):
        """Store the full move list of a game (called every few moves for recovery)."""
        moves = list(moves)
        with self.transaction() as conn:
            conn.execute("DELETE FROM game_moves WHERE game_id = ?", (game_id,))
            conn.executemany(
                "INSERT INTO game_moves (game_id, move_no, move_text) VALUES (?, ?, ?)",
                [(game_id, index + 1, text) for index, text in enumerate(moves)],
            )
            conn.execute(
                "UPDATE games SET total_moves = ?, move_sequence = ? WHERE game_id = ?",
                (len(moves), " ".join(moves), game_id),
            )

    def get_moves(self, game_id):
        rows = self.fetch_all(
            "SELECT move_text FROM game_moves WHERE game_id = ? ORDER BY move_no", (game_id,)
        )
        return [row["move_text"] for row in rows]

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        if isinstance(move_sequence, (list, tuple)):
            sequence_text = " ".join(str(item) for item in move_sequence)
        else:
            sequence_text = str(move_sequence)
        with self.transaction() as conn:
            row = conn.execute(
                "SELECT start_time FROM games WHERE game_id = ?", (game_id,)
            ).fetchone()
            if row is None:
                raise ValueError(f"game {game_id} does not exist")
            end = int(end_time)
            conn.execute(
                "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
                "move_sequence = ?, status = 'finished', duration = ? WHERE game_id = ?",
                (winner_id, end, int(total_moves), sequence_text, end - row["start_time"], game_id),
            )

    def get_game(self, game_id):
        return self.fetch_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def get_unfinished_games(self):
        return self.fetch_all(
            "SELECT * FROM games WHERE status = 'ongoing' ORDER BY start_time DESC, game_id DESC"
        )

    def list_games(self):
        return self.fetch_all("SELECT * FROM games ORDER BY start_time DESC, game_id DESC")

    def clear_all_data(self):
        with self.transaction() as conn:
            conn.execute("DELETE FROM game_moves")
            conn.execute("DELETE FROM games")
            conn.execute("DELETE FROM players")
            conn.execute("DELETE FROM sqlite_sequence")
