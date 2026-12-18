"""SQLite persistence layer with automatic table creation and transaction management."""

import os
import sqlite3
import time
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")

_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS players (
        player_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        created_at INTEGER NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS games (
        game_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL,
        player1_id INTEGER NOT NULL,
        player2_id INTEGER NOT NULL,
        start_time REAL NOT NULL,
        end_time REAL,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id INTEGER,
        result TEXT,
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'in_progress',
        created_at INTEGER NOT NULL
    )""",
    "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
)


class DatabaseManager:
    """Owns the SQLite connection and exposes battle and player persistence."""

    def __init__(self, db_path=":memory:"):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        with self.transaction():
            for statement in _SCHEMA:
                self.conn.execute(statement)

    @contextmanager
    def transaction(self):
        """Commit on normal exit, roll back when an exception escapes."""
        try:
            yield self.conn
        except Exception:
            self.conn.rollback()
            raise
        else:
            self.conn.commit()

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def fetch_all(self, sql, params=()):
        cur = self.conn.execute(sql, params)
        return [dict(row) for row in cur.fetchall()]

    def fetch_one(self, sql, params=()):
        cur = self.conn.execute(sql, params)
        row = cur.fetchone()
        return dict(row) if row is not None else None

    # ----- battle records -------------------------------------------------

    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Create an in-progress battle record and return its game_id."""
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        now = int(time.time())
        with self.transaction():
            cur = self.conn.execute(
                "INSERT INTO games (game_type, player1_id, player2_id, start_time, end_time, "
                "total_moves, winner_id, result, move_sequence, status, created_at) "
                "VALUES (?, ?, ?, ?, NULL, 0, NULL, NULL, '', 'in_progress', ?)",
                (game_type, int(player1_id), int(player2_id), float(start_time), now),
            )
            return cur.lastrowid

    def save_progress(self, game_id, total_moves, move_sequence):
        """Flush the cached move sequence of an unfinished battle (recovery snapshot)."""
        with self.transaction():
            self.conn.execute(
                "UPDATE games SET total_moves = ?, move_sequence = ? "
                "WHERE game_id = ? AND status = 'in_progress'",
                (int(total_moves), move_sequence, int(game_id)),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        """Mark a battle as finished. A None winner_id means a draw."""
        result = "draw" if winner_id is None else "win"
        with self.transaction():
            self.conn.execute(
                "UPDATE games SET end_time = ?, total_moves = ?, winner_id = ?, result = ?, "
                "move_sequence = ?, status = 'finished' WHERE game_id = ?",
                (
                    float(end_time),
                    int(total_moves),
                    None if winner_id is None else int(winner_id),
                    result,
                    move_sequence,
                    int(game_id),
                ),
            )

    def get_game(self, game_id):
        return self.fetch_one("SELECT * FROM games WHERE game_id = ?", (int(game_id),))

    def get_unfinished_games(self):
        return self.fetch_all(
            "SELECT * FROM games WHERE status = 'in_progress' ORDER BY game_id"
        )

    def get_all_games(self):
        """All battle records with player names resolved, ordered by game_id."""
        return self.fetch_all(
            "SELECT g.*, p1.name AS player1_name, p2.name AS player2_name, "
            "w.name AS winner_name "
            "FROM games g "
            "LEFT JOIN players p1 ON p1.player_id = g.player1_id "
            "LEFT JOIN players p2 ON p2.player_id = g.player2_id "
            "LEFT JOIN players w ON w.player_id = g.winner_id "
            "ORDER BY g.game_id"
        )

    # ----- players --------------------------------------------------------

    def add_player(self, name):
        """Insert a player profile. Returns the new player_id or None on duplicate name."""
        try:
            with self.transaction():
                cur = self.conn.execute(
                    "INSERT INTO players (name, created_at) VALUES (?, ?)",
                    (name, int(time.time())),
                )
                return cur.lastrowid
        except sqlite3.IntegrityError:
            return None

    def get_player(self, player_id):
        return self.fetch_one(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (int(player_id),),
        )

    def list_players(self):
        return self.fetch_all(
            "SELECT player_id, name, created_at FROM players ORDER BY player_id"
        )

    def count_players(self):
        row = self.fetch_one("SELECT COUNT(*) AS n FROM players")
        return int(row["n"]) if row else 0

    def delete_player(self, player_id):
        with self.transaction():
            cur = self.conn.execute(
                "DELETE FROM players WHERE player_id = ?", (int(player_id),)
            )
            return cur.rowcount > 0

    def clear_all(self):
        """Remove every stored record and reset identifiers."""
        with self.transaction():
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
            self.conn.execute("DELETE FROM sqlite_sequence")
