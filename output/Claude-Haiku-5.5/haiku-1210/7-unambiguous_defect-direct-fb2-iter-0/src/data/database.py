"""SQLite persistence layer for players and battle records."""

import os
import sqlite3
import time
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")
STATUS_ONGOING = "ongoing"
STATUS_FINISHED = "finished"


def _as_id(value):
    """Accept either a raw id or an object exposing player_id."""
    return getattr(value, "player_id", value)


class DatabaseManager:
    """Owns the SQLite connection, schema creation and all data access."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            folder = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(folder, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    @contextmanager
    def transaction(self):
        """Commit when the block succeeds, roll back when it raises."""
        try:
            yield self.conn
        except Exception:
            self.conn.rollback()
            raise
        else:
            self.conn.commit()

    def _create_tables(self):
        with self.transaction():
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS players (
                    player_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    created_at INTEGER NOT NULL
                )
                """
            )
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS games (
                    game_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
                    player1_id INTEGER NOT NULL,
                    player2_id INTEGER NOT NULL,
                    start_time INTEGER NOT NULL,
                    end_time INTEGER,
                    total_moves INTEGER NOT NULL DEFAULT 0,
                    winner_id INTEGER,
                    result TEXT,
                    status TEXT NOT NULL DEFAULT 'ongoing',
                    move_sequence TEXT NOT NULL DEFAULT '',
                    last_saved_time INTEGER
                )
                """
            )
            self.conn.execute("CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)")
            self.conn.execute("CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)")

    def close(self):
        """Close the database connection."""
        self.conn.close()

    # ------------------------------------------------------------------
    # Generic query helper
    # ------------------------------------------------------------------
    def fetch_all(self, sql, params=()):
        """Run a SELECT statement and return rows as dictionaries."""
        rows = self.conn.execute(sql, tuple(params)).fetchall()
        return [dict(row) for row in rows]

    # ------------------------------------------------------------------
    # Battle records
    # ------------------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Insert an ongoing game record and return its game_id."""
        if game_type not in GAME_TYPES:
            raise ValueError(f"unknown game type: {game_type}")
        start = int(start_time)
        with self.transaction():
            cursor = self.conn.execute(
                """
                INSERT INTO games (game_type, player1_id, player2_id, start_time,
                                   end_time, total_moves, winner_id, result,
                                   status, move_sequence, last_saved_time)
                VALUES (?, ?, ?, ?, NULL, 0, NULL, NULL, ?, '', ?)
                """,
                (game_type, _as_id(player1_id), _as_id(player2_id), start, STATUS_ONGOING, start),
            )
            return cursor.lastrowid

    def update_game_progress(self, game_id, total_moves, move_sequence):
        """Cache the current progress of an ongoing game."""
        with self.transaction():
            self.conn.execute(
                """
                UPDATE games
                SET total_moves = ?, move_sequence = ?, last_saved_time = ?
                WHERE game_id = ? AND status = ?
                """,
                (int(total_moves), self._sequence_text(move_sequence), int(time.time()),
                 game_id, STATUS_ONGOING),
            )

    @staticmethod
    def _sequence_text(move_sequence):
        if move_sequence is None:
            return ""
        if isinstance(move_sequence, (list, tuple)):
            return " ".join(str(item) for item in move_sequence)
        return str(move_sequence)

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        """Mark a game as finished. winner_id None means a draw."""
        winner = _as_id(winner_id) if winner_id is not None else None
        result = "draw" if winner is None else "win"
        end = int(end_time) if end_time is not None else int(time.time())
        with self.transaction():
            self.conn.execute(
                """
                UPDATE games
                SET winner_id = ?, end_time = ?, total_moves = ?, move_sequence = ?,
                    result = ?, status = ?, last_saved_time = ?
                WHERE game_id = ?
                """,
                (
                    winner,
                    end,
                    int(total_moves),
                    self._sequence_text(move_sequence),
                    result,
                    STATUS_FINISHED,
                    int(time.time()),
                    game_id,
                ),
            )

    def get_game(self, game_id):
        """Return one game record as a dict, or None."""
        rows = self.fetch_all("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def get_all_games(self, game_type=None, status=None):
        """Return game records, optionally filtered by type and status."""
        sql = "SELECT * FROM games"
        clauses = []
        params = []
        if game_type:
            clauses.append("game_type = ?")
            params.append(game_type)
        if status:
            clauses.append("status = ?")
            params.append(status)
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY game_id"
        return self.fetch_all(sql, params)

    def get_unfinished_games(self):
        """Return all games still marked as ongoing."""
        return self.get_all_games(status=STATUS_ONGOING)

    # ------------------------------------------------------------------
    # Players
    # ------------------------------------------------------------------
    def insert_player(self, name, created_at):
        """Insert a player and return its id. Raises IntegrityError on duplicates."""
        with self.transaction():
            cursor = self.conn.execute(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name, int(created_at)),
            )
            return cursor.lastrowid

    def delete_player(self, player_id):
        """Delete a player unless they are part of an ongoing game."""
        player_id = _as_id(player_id)
        busy = self.fetch_all(
            """
            SELECT COUNT(*) AS cnt FROM games
            WHERE status = ? AND (player1_id = ? OR player2_id = ?)
            """,
            (STATUS_ONGOING, player_id, player_id),
        )
        if busy and busy[0]["cnt"] > 0:
            return False
        with self.transaction():
            cursor = self.conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cursor.rowcount > 0

    def get_player(self, player_id):
        """Return one player row as a dict, or None."""
        rows = self.fetch_all("SELECT * FROM players WHERE player_id = ?", (_as_id(player_id),))
        return rows[0] if rows else None

    def list_players(self):
        """Return all player rows ordered by id."""
        return self.fetch_all("SELECT * FROM players ORDER BY player_id")

    def count_players(self):
        """Return the number of stored players."""
        rows = self.fetch_all("SELECT COUNT(*) AS cnt FROM players")
        return rows[0]["cnt"] if rows else 0

    def get_player_name(self, player_id):
        """Return a player's name, or a placeholder if the player is missing."""
        player = self.get_player(player_id)
        return player["name"] if player else f"已删除玩家#{player_id}"

    # ------------------------------------------------------------------
    # Maintenance
    # ------------------------------------------------------------------
    def clear_all_data(self):
        """Remove every player and battle record."""
        with self.transaction():
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
            self.conn.execute(
                "DELETE FROM sqlite_sequence WHERE name IN ('players', 'games')"
            )
