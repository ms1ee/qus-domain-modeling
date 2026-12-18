"""SQLite persistence for players and battle records."""
import os
import sqlite3
import time
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")

SCHEMA = [
    """
    CREATE TABLE IF NOT EXISTS players (
        player_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        created_at INTEGER NOT NULL
    )
    """,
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
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'ongoing'
            CHECK (status IN ('ongoing', 'finished', 'abandoned')),
        created_at INTEGER NOT NULL,
        last_saved_at INTEGER NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
    "CREATE INDEX IF NOT EXISTS idx_games_type ON games(game_type, status)",
]


def _pid(value):
    """Accept a plain player_id or a Player-like object."""
    if value is None:
        return None
    return int(getattr(value, "player_id", value))


def _moves_text(sequence):
    """Accept a move string or a list/tuple of move strings."""
    if sequence is None:
        return ""
    if isinstance(sequence, str):
        return sequence
    return " ".join(str(move) for move in sequence)


def _timestamp(value):
    """Accept a Unix timestamp number or a datetime."""
    if value is None:
        return None
    if hasattr(value, "timestamp"):
        return int(value.timestamp())
    return int(value)


def _game_type(value):
    text = str(getattr(value, "value", value)).strip().lower()
    return text


class DatabaseManager:
    """Owns the SQLite connection and exposes battle/player persistence."""

    def __init__(self, db_path=":memory:"):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        with self.transaction() as cursor:
            for statement in SCHEMA:
                cursor.execute(statement)

    @contextmanager
    def transaction(self):
        """Commit on success, roll back on any exception."""
        cursor = self.conn.cursor()
        try:
            yield cursor
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise
        finally:
            cursor.close()

    def fetchall(self, sql, params=()):
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    def fetchone(self, sql, params=()):
        row = self.conn.execute(sql, params).fetchone()
        return dict(row) if row is not None else None

    # ---- players
    def insert_player(self, name):
        """Insert a player. Returns the new player_id, or None if the name exists."""
        try:
            with self.transaction() as cursor:
                cursor.execute(
                    "INSERT INTO players (name, created_at) VALUES (?, ?)",
                    (name, int(time.time())),
                )
                return cursor.lastrowid
        except sqlite3.IntegrityError:
            return None

    def list_players(self):
        return self.fetchall("SELECT player_id, name FROM players ORDER BY player_id")

    def get_player_row(self, player_id):
        return self.fetchone(
            "SELECT player_id, name FROM players WHERE player_id = ?", (_pid(player_id),)
        )

    def count_players(self):
        row = self.fetchone("SELECT COUNT(*) AS cnt FROM players")
        return int(row["cnt"]) if row else 0

    def delete_player(self, player_id):
        with self.transaction() as cursor:
            cursor.execute("DELETE FROM players WHERE player_id = ?", (_pid(player_id),))
            return cursor.rowcount > 0

    # ---- games
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Create an ongoing battle record and return its game_id."""
        game_type = _game_type(game_type)
        if game_type not in GAME_TYPES:
            raise ValueError("unsupported game type: %s" % game_type)
        now = int(time.time())
        with self.transaction() as cursor:
            cursor.execute(
                """
                INSERT INTO games (game_type, player1_id, player2_id, start_time,
                                   total_moves, move_sequence, status,
                                   created_at, last_saved_at)
                VALUES (?, ?, ?, ?, 0, '', 'ongoing', ?, ?)
                """,
                (
                    game_type,
                    _pid(player1_id),
                    _pid(player2_id),
                    _timestamp(start_time),
                    now,
                    now,
                ),
            )
            return cursor.lastrowid

    def update_game_progress(self, game_id, total_moves, move_sequence):
        """Cache the in-progress move record (called every few moves)."""
        with self.transaction() as cursor:
            cursor.execute(
                """
                UPDATE games SET total_moves = ?, move_sequence = ?, last_saved_at = ?
                WHERE game_id = ? AND status = 'ongoing'
                """,
                (int(total_moves), _moves_text(move_sequence), int(time.time()), game_id),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        """Mark a battle as finished. winner_id None means a draw."""
        with self.transaction() as cursor:
            cursor.execute(
                """
                UPDATE games
                SET winner_id = ?, end_time = ?, total_moves = ?,
                    move_sequence = ?, status = 'finished', last_saved_at = ?
                WHERE game_id = ?
                """,
                (
                    _pid(winner_id),
                    _timestamp(end_time),
                    int(total_moves),
                    _moves_text(move_sequence),
                    int(time.time()),
                    game_id,
                ),
            )

    def mark_game_abandoned(self, game_id):
        with self.transaction() as cursor:
            cursor.execute(
                "UPDATE games SET status = 'abandoned', last_saved_at = ? "
                "WHERE game_id = ? AND status = 'ongoing'",
                (int(time.time()), game_id),
            )

    def get_game(self, game_id):
        return self.fetchone("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def list_games(self):
        return self.fetchall(
            """
            SELECT g.*, p1.name AS player1_name, p2.name AS player2_name,
                   w.name AS winner_name
            FROM games g
            LEFT JOIN players p1 ON p1.player_id = g.player1_id
            LEFT JOIN players p2 ON p2.player_id = g.player2_id
            LEFT JOIN players w ON w.player_id = g.winner_id
            ORDER BY g.game_id DESC
            """
        )

    def clear_all(self):
        """Remove all players and battle records."""
        with self.transaction() as cursor:
            cursor.execute("DELETE FROM games")
            cursor.execute("DELETE FROM players")
            cursor.execute("DELETE FROM sqlite_sequence")

    def close(self):
        self.conn.close()
