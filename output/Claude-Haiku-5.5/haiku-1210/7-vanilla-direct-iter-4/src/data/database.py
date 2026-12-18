"""SQLite persistence for players and battle records."""
import os
import sqlite3
import time

from utils.config import DEFAULT_DB_PATH

MAX_PLAYERS = 10
GAME_TYPES = ("gomoku", "xiangqi")


class DatabaseManager:
    """Manages the SQLite database, automatic table creation and transactions."""

    def __init__(self, db_path=None):
        self.db_path = db_path or DEFAULT_DB_PATH
        if self.db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(self.db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.create_tables()

    def create_tables(self):
        with self.conn:
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS players (
                    player_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    created_at REAL NOT NULL
                )
                """
            )
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS games (
                    game_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
                    player1_id INTEGER NOT NULL REFERENCES players(player_id) ON DELETE CASCADE,
                    player2_id INTEGER NOT NULL REFERENCES players(player_id) ON DELETE CASCADE,
                    start_time REAL NOT NULL,
                    end_time REAL,
                    total_moves INTEGER NOT NULL DEFAULT 0,
                    winner_id INTEGER REFERENCES players(player_id) ON DELETE SET NULL,
                    result TEXT,
                    move_sequence TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'ongoing',
                    created_at REAL NOT NULL
                )
                """
            )

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def query(self, sql, params=()):
        cursor = self.conn.execute(sql, params)
        return cursor.fetchall()

    def _write(self, sql, params=()):
        with self.conn:
            cursor = self.conn.execute(sql, params)
        return cursor

    # ----- players -----
    def count_players(self):
        return self.query("SELECT COUNT(*) AS c FROM players")[0]["c"]

    def add_player(self, name):
        """Insert a player. Returns the new player_id, or None if full or duplicate."""
        if self.count_players() >= MAX_PLAYERS:
            return None
        try:
            cursor = self._write(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name, time.time()),
            )
        except sqlite3.IntegrityError:
            return None
        return cursor.lastrowid

    def get_player(self, player_id):
        rows = self.query(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (player_id,),
        )
        return rows[0] if rows else None

    def list_players(self):
        return self.query(
            "SELECT player_id, name, created_at FROM players ORDER BY player_id"
        )

    def delete_player(self, player_id):
        cursor = self._write("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cursor.rowcount > 0

    def clear_all_data(self):
        with self.conn:
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        cursor = self._write(
            """
            INSERT INTO games (game_type, player1_id, player2_id, start_time,
                               total_moves, move_sequence, status, created_at)
            VALUES (?, ?, ?, ?, 0, '', 'ongoing', ?)
            """,
            (game_type, player1_id, player2_id, start_time, time.time()),
        )
        return cursor.lastrowid

    @staticmethod
    def _sequence_text(move_sequence):
        if isinstance(move_sequence, (list, tuple)):
            return " ".join(str(move) for move in move_sequence)
        return str(move_sequence or "")

    def update_game_moves(self, game_id, total_moves, move_sequence):
        """Real-time cache of the move sequence for an ongoing battle."""
        self._write(
            """
            UPDATE games SET total_moves = ?, move_sequence = ?
            WHERE game_id = ? AND status = 'ongoing'
            """,
            (total_moves, self._sequence_text(move_sequence), game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        result = "draw" if winner_id is None else "win"
        self._write(
            """
            UPDATE games
            SET winner_id = ?, end_time = ?, total_moves = ?, move_sequence = ?,
                status = 'finished', result = ?
            WHERE game_id = ?
            """,
            (
                winner_id,
                end_time,
                total_moves,
                self._sequence_text(move_sequence),
                result,
                game_id,
            ),
        )

    def set_game_result(self, game_id, result):
        self._write("UPDATE games SET result = ? WHERE game_id = ?", (result, game_id))

    def abandon_game(self, game_id):
        self._write(
            """
            UPDATE games SET status = 'abandoned', result = 'abandoned', end_time = ?
            WHERE game_id = ? AND status = 'ongoing'
            """,
            (time.time(), game_id),
        )

    def get_game(self, game_id):
        rows = self.query("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def get_unfinished_games(self):
        return self.query(
            "SELECT * FROM games WHERE status = 'ongoing' ORDER BY start_time DESC, game_id DESC"
        )

    def list_games(self):
        return self.query("SELECT * FROM games ORDER BY game_id")
