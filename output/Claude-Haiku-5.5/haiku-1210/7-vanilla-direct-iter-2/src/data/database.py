"""SQLite persistence layer for players and battle records."""

import os
import sqlite3
import threading
import time

GAME_TYPES = ("gomoku", "xiangqi")
GAME_STATUS_ONGOING = "ongoing"
GAME_STATUS_FINISHED = "finished"


class DatabaseManager:
    """Manages the SQLite connection, automatic table creation and transactions."""

    def __init__(self, db_path="game_records.db"):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self._lock = threading.RLock()
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    # ------------------------------------------------------------------
    # Schema and low-level helpers
    # ------------------------------------------------------------------
    def _create_tables(self):
        statements = [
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
            "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
            "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
        ]
        with self._lock, self.conn:
            for statement in statements:
                self.conn.execute(statement)

    def _execute(self, sql, params=()):
        """Execute a write statement inside a transaction and return the cursor."""
        with self._lock, self.conn:
            return self.conn.execute(sql, params)

    def fetch_all(self, sql, params=()):
        """Run a query and return all rows as dictionaries."""
        with self._lock:
            cursor = self.conn.execute(sql, params)
            return [dict(row) for row in cursor.fetchall()]

    def fetch_one(self, sql, params=()):
        """Run a query and return the first row as a dictionary, or None."""
        with self._lock:
            cursor = self.conn.execute(sql, params)
            row = cursor.fetchone()
            return dict(row) if row is not None else None

    def close(self):
        """Close the database connection."""
        with self._lock:
            self.conn.close()

    # ------------------------------------------------------------------
    # Player operations
    # ------------------------------------------------------------------
    def insert_player(self, name):
        """Insert a player. Returns the new player_id, or None if the name exists."""
        try:
            cursor = self._execute(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name, int(time.time())),
            )
        except sqlite3.IntegrityError:
            return None
        return cursor.lastrowid

    def count_players(self):
        """Return the number of stored players."""
        row = self.fetch_one("SELECT COUNT(*) AS n FROM players")
        return row["n"] if row else 0

    def get_players(self):
        """Return all players ordered by player_id."""
        return self.fetch_all(
            "SELECT player_id, name, created_at FROM players ORDER BY player_id"
        )

    def get_player_row(self, player_id):
        """Return one player row or None."""
        return self.fetch_one(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (player_id,),
        )

    def delete_player(self, player_id):
        """Delete a player profile. Returns True if a row was removed."""
        cursor = self._execute("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cursor.rowcount > 0

    # ------------------------------------------------------------------
    # Battle record operations
    # ------------------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Create an ongoing battle record and return its game_id."""
        if game_type not in GAME_TYPES:
            raise ValueError(f"不支持的游戏类型: {game_type}")
        now = int(time.time())
        cursor = self._execute(
            """INSERT INTO games (game_type, player1_id, player2_id, start_time,
                   end_time, total_moves, winner_id, move_sequence, status,
                   created_at, updated_at)
               VALUES (?, ?, ?, ?, NULL, 0, NULL, '', ?, ?, ?)""",
            (
                game_type,
                player1_id,
                player2_id,
                int(start_time),
                GAME_STATUS_ONGOING,
                now,
                now,
            ),
        )
        return cursor.lastrowid

    def update_game_progress(self, game_id, total_moves, move_sequence):
        """Cache the current progress of an ongoing battle."""
        self._execute(
            """UPDATE games SET total_moves = ?, move_sequence = ?, updated_at = ?
               WHERE game_id = ?""",
            (int(total_moves), move_sequence, int(time.time()), game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        """Mark a battle as finished. winner_id may be None for a draw."""
        self._execute(
            """UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?,
                   move_sequence = ?, status = ?, updated_at = ?
               WHERE game_id = ?""",
            (
                winner_id,
                int(end_time),
                int(total_moves),
                move_sequence,
                GAME_STATUS_FINISHED,
                int(time.time()),
                game_id,
            ),
        )

    def get_game(self, game_id):
        """Return one battle record or None."""
        return self.fetch_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def get_unfinished_games(self):
        """Return battles that were not finished (used for recovery)."""
        return self.fetch_all(
            "SELECT * FROM games WHERE status = ? ORDER BY start_time DESC, game_id DESC",
            (GAME_STATUS_ONGOING,),
        )

    def get_all_games(self):
        """Return all battle records, newest first."""
        return self.fetch_all("SELECT * FROM games ORDER BY game_id DESC")

    # ------------------------------------------------------------------
    # Maintenance
    # ------------------------------------------------------------------
    def clear_all_data(self):
        """Delete all players and battle records."""
        with self._lock, self.conn:
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
            self.conn.execute(
                "DELETE FROM sqlite_sequence WHERE name IN ('games', 'players')"
            )
