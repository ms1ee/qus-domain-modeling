"""SQLite persistence layer: player profiles and battle records."""

import sqlite3
import time

GAME_TYPES = ("gomoku", "xiangqi")

SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS players (
        player_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        created_at INTEGER NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS game_records (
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
        saved_moves INTEGER NOT NULL DEFAULT 0,
        updated_at INTEGER
    )""",
    "CREATE INDEX IF NOT EXISTS idx_games_status ON game_records(status)",
    "CREATE INDEX IF NOT EXISTS idx_games_start ON game_records(start_time)",
)

_GAME_QUERY = """
SELECT g.game_id, g.game_type, g.player1_id, g.player2_id, g.start_time,
       g.end_time, g.total_moves, g.winner_id, g.move_sequence, g.status,
       g.saved_moves, g.updated_at,
       p1.name AS player1_name, p2.name AS player2_name, w.name AS winner_name
FROM game_records g
LEFT JOIN players p1 ON p1.player_id = g.player1_id
LEFT JOIN players p2 ON p2.player_id = g.player2_id
LEFT JOIN players w ON w.player_id = g.winner_id
"""


def _sequence_to_text(move_sequence):
    if move_sequence is None:
        return ""
    if isinstance(move_sequence, (list, tuple)):
        return " ".join(str(move) for move in move_sequence)
    return str(move_sequence)


class DatabaseManager:
    """Owns the SQLite connection and exposes CRUD helpers with transactions."""

    def __init__(self, db_path):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        with self.conn:
            for statement in SCHEMA_STATEMENTS:
                self.conn.execute(statement)

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def _execute_write(self, sql, params=()):
        # The context manager commits on success and rolls back on error.
        with self.conn:
            return self.conn.execute(sql, params)

    def fetch_all(self, sql, params=()):
        return self.conn.execute(sql, params).fetchall()

    def fetch_one(self, sql, params=()):
        return self.conn.execute(sql, params).fetchone()

    # ------------------------------------------------------------------
    # Players
    # ------------------------------------------------------------------
    def insert_player(self, name):
        try:
            cursor = self._execute_write(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name, int(time.time())),
            )
        except sqlite3.IntegrityError:
            return None
        return cursor.lastrowid

    def fetch_players(self):
        return self.fetch_all("SELECT player_id, name, created_at FROM players ORDER BY player_id")

    def fetch_player(self, player_id):
        return self.fetch_one(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?", (player_id,)
        )

    def delete_player(self, player_id):
        cursor = self._execute_write("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cursor.rowcount > 0

    def count_players(self):
        row = self.fetch_one("SELECT COUNT(*) AS total FROM players")
        return row["total"] if row else 0

    # ------------------------------------------------------------------
    # Game records
    # ------------------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        cursor = self._execute_write(
            """INSERT INTO game_records
               (game_type, player1_id, player2_id, start_time, updated_at)
               VALUES (?, ?, ?, ?, ?)""",
            (game_type, player1_id, player2_id, start_time, start_time),
        )
        return cursor.lastrowid

    def save_progress(self, game_id, move_sequence):
        """Cache the in-progress move sequence (called every few moves for recovery)."""
        text = _sequence_to_text(move_sequence)
        count = len(text.split())
        self._execute_write(
            """UPDATE game_records
               SET move_sequence = ?, total_moves = ?, saved_moves = ?, updated_at = ?
               WHERE game_id = ? AND status = 'ongoing'""",
            (text, count, count, int(time.time()), game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        text = _sequence_to_text(move_sequence)
        self._execute_write(
            """UPDATE game_records
               SET status = 'finished', winner_id = ?, end_time = ?, total_moves = ?,
                   move_sequence = ?, saved_moves = ?, updated_at = ?
               WHERE game_id = ?""",
            (winner_id, end_time, total_moves, text, total_moves, end_time, game_id),
        )

    def fetch_game(self, game_id):
        return self.fetch_one(_GAME_QUERY + " WHERE g.game_id = ?", (game_id,))

    def fetch_unfinished_games(self):
        return self.fetch_all(
            _GAME_QUERY + " WHERE g.status = 'ongoing' ORDER BY g.start_time, g.game_id"
        )

    def fetch_games(self, game_type=None, status=None):
        clauses = []
        params = []
        if game_type:
            clauses.append("g.game_type = ?")
            params.append(game_type)
        if status:
            clauses.append("g.status = ?")
            params.append(status)
        sql = _GAME_QUERY
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY g.start_time, g.game_id"
        return self.fetch_all(sql, params)

    def clear_all_data(self):
        with self.conn:
            self.conn.execute("DELETE FROM game_records")
            self.conn.execute("DELETE FROM players")
            self.conn.execute("DELETE FROM sqlite_sequence")
