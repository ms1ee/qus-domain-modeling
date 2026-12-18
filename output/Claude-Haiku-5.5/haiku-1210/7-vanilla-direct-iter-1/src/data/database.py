"""SQLite data layer: schema creation, transaction management, players and battle records."""

import sqlite3
import time
from contextlib import contextmanager

VALID_GAME_TYPES = ("gomoku", "xiangqi")
STATUS_ONGOING = "ongoing"
STATUS_FINISHED = "finished"
STATUS_ABANDONED = "abandoned"

_SCHEMA_STATEMENTS = (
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
        status TEXT NOT NULL DEFAULT 'ongoing',
        result_reason TEXT NOT NULL DEFAULT '',
        last_saved_at INTEGER
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
    "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
)


def _serialize_moves(moves):
    """Convert a move list (or string) into the stored space-separated text."""
    if moves is None:
        return ""
    if isinstance(moves, str):
        return moves.strip()
    return " ".join(str(move) for move in moves)


class DatabaseManager:
    """Owns the SQLite connection and provides all persistence operations."""

    def __init__(self, db_path):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    # ------------------------------------------------------------------
    # Infrastructure
    # ------------------------------------------------------------------
    @contextmanager
    def _transaction(self):
        """Yield a cursor inside a transaction; commit on success, roll back on error."""
        cursor = self.conn.cursor()
        try:
            yield cursor
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise
        finally:
            cursor.close()

    def _create_tables(self):
        with self._transaction() as cur:
            for statement in _SCHEMA_STATEMENTS:
                cur.execute(statement)

    def close(self):
        """Close the underlying connection (safe to call multiple times)."""
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    # ------------------------------------------------------------------
    # Players
    # ------------------------------------------------------------------
    def add_player(self, name):
        """Insert a player and return its id. Raises sqlite3.IntegrityError on duplicate names."""
        with self._transaction() as cur:
            cur.execute(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name, int(time.time())),
            )
            return cur.lastrowid

    def delete_player(self, player_id):
        with self._transaction() as cur:
            cur.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cur.rowcount > 0

    def get_players(self):
        cur = self.conn.execute(
            "SELECT player_id, name, created_at FROM players ORDER BY player_id"
        )
        return [dict(row) for row in cur.fetchall()]

    def get_player(self, player_id):
        cur = self.conn.execute(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (player_id,),
        )
        row = cur.fetchone()
        return dict(row) if row else None

    def get_player_name(self, player_id):
        cur = self.conn.execute("SELECT name FROM players WHERE player_id = ?", (player_id,))
        row = cur.fetchone()
        return row["name"] if row else None

    def get_player_count(self):
        cur = self.conn.execute("SELECT COUNT(*) AS cnt FROM players")
        return int(cur.fetchone()["cnt"])

    # ------------------------------------------------------------------
    # Battle records
    # ------------------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Create an ongoing battle record and return its game_id."""
        if game_type not in VALID_GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        with self._transaction() as cur:
            cur.execute(
                """
                INSERT INTO games (game_type, player1_id, player2_id, start_time,
                                   end_time, total_moves, winner_id, move_sequence,
                                   status, result_reason, last_saved_at)
                VALUES (?, ?, ?, ?, NULL, 0, NULL, '', ?, '', ?)
                """,
                (game_type, player1_id, player2_id, start_time, STATUS_ONGOING, start_time),
            )
            return cur.lastrowid

    def update_game_progress(self, game_id, total_moves, move_sequence, saved_at=None):
        """Cache the in-progress battle state (called every 5 moves and on exit)."""
        saved_at = int(time.time()) if saved_at is None else saved_at
        with self._transaction() as cur:
            cur.execute(
                """
                UPDATE games
                   SET total_moves = ?, move_sequence = ?, last_saved_at = ?
                 WHERE game_id = ? AND status = ?
                """,
                (total_moves, _serialize_moves(move_sequence), saved_at, game_id, STATUS_ONGOING),
            )
            return cur.rowcount > 0

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence, result_reason=""):
        """Mark a battle as finished. winner_id None means a draw."""
        with self._transaction() as cur:
            cur.execute(
                """
                UPDATE games
                   SET winner_id = ?, end_time = ?, total_moves = ?, move_sequence = ?,
                       status = ?, result_reason = ?, last_saved_at = ?
                 WHERE game_id = ?
                """,
                (
                    winner_id,
                    end_time,
                    total_moves,
                    _serialize_moves(move_sequence),
                    STATUS_FINISHED,
                    result_reason,
                    end_time,
                    game_id,
                ),
            )
            return cur.rowcount > 0

    def abandon_game(self, game_id):
        """Mark an unrecoverable battle as abandoned."""
        now = int(time.time())
        with self._transaction() as cur:
            cur.execute(
                "UPDATE games SET status = ?, end_time = ?, last_saved_at = ? WHERE game_id = ?",
                (STATUS_ABANDONED, now, now, game_id),
            )
            return cur.rowcount > 0

    def get_game(self, game_id):
        cur = self.conn.execute("SELECT * FROM games WHERE game_id = ?", (game_id,))
        row = cur.fetchone()
        return dict(row) if row else None

    def get_unfinished_game(self):
        """Return the most recent ongoing battle (used for recovery), or None."""
        cur = self.conn.execute(
            "SELECT * FROM games WHERE status = ? ORDER BY game_id DESC LIMIT 1",
            (STATUS_ONGOING,),
        )
        row = cur.fetchone()
        return dict(row) if row else None

    def query_games(self, game_type=None, finished_only=False, player_id=None, since=None):
        """Return battle records ordered by start time (ascending)."""
        clauses = []
        params = []
        if game_type is not None:
            clauses.append("game_type = ?")
            params.append(game_type)
        if finished_only:
            clauses.append("status = ?")
            params.append(STATUS_FINISHED)
        if player_id is not None:
            clauses.append("(player1_id = ? OR player2_id = ?)")
            params.extend([player_id, player_id])
        if since is not None:
            clauses.append("start_time >= ?")
            params.append(since)
        sql = "SELECT * FROM games"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY start_time ASC, game_id ASC"
        cur = self.conn.execute(sql, params)
        return [dict(row) for row in cur.fetchall()]

    # ------------------------------------------------------------------
    # Maintenance
    # ------------------------------------------------------------------
    def clear_all_data(self):
        """Delete every player and battle record."""
        with self._transaction() as cur:
            cur.execute("DELETE FROM games")
            cur.execute("DELETE FROM players")
            cur.execute("DELETE FROM sqlite_sequence WHERE name IN ('games', 'players')")
