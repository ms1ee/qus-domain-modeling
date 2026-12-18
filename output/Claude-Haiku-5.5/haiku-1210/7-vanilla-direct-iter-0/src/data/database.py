"""SQLite persistence: players, battle records and in-progress move caches."""
import os
import sqlite3
import time

VALID_GAME_TYPES = ("gomoku", "xiangqi")
STATUS_IN_PROGRESS = "in_progress"
STATUS_FINISHED = "finished"


def split_moves(text):
    """Convert a stored move sequence string into a list of move tokens."""
    if not text:
        return []
    return str(text).split()


def _join_moves(moves):
    if isinstance(moves, str):
        return moves.strip()
    return " ".join(moves)


class DatabaseManager:
    """Owns the SQLite connection, automatic table creation and all SQL statements."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            folder = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(folder, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        with self.conn:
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
                    move_sequence TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'in_progress',
                    created_at INTEGER NOT NULL,
                    updated_at INTEGER NOT NULL
                )
                """
            )
            self.conn.execute("CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)")
            self.conn.execute("CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)")

    def close(self):
        try:
            self.conn.close()
        except sqlite3.Error:
            pass

    def _write(self, sql, params=()):
        with self.conn:
            return self.conn.execute(sql, params)

    def _read(self, sql, params=()):
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    # ------------------------------------------------------------------ players
    def add_player(self, name, created_at):
        cursor = self._write(
            "INSERT INTO players (name, created_at) VALUES (?, ?)", (name, created_at)
        )
        return cursor.lastrowid

    def get_players(self):
        return self._read(
            "SELECT player_id, name, created_at FROM players ORDER BY player_id"
        )

    def get_player(self, player_id):
        rows = self._read(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (player_id,),
        )
        return rows[0] if rows else None

    def count_players(self):
        return self.conn.execute("SELECT COUNT(*) FROM players").fetchone()[0]

    def delete_player(self, player_id):
        cursor = self._write("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cursor.rowcount > 0

    # -------------------------------------------------------------------- games
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Insert a new in-progress game and return its game_id."""
        if game_type not in VALID_GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        now = int(time.time())
        cursor = self._write(
            """
            INSERT INTO games (game_type, player1_id, player2_id, start_time, end_time,
                               total_moves, winner_id, move_sequence, status,
                               created_at, updated_at)
            VALUES (?, ?, ?, ?, NULL, 0, NULL, '', ?, ?, ?)
            """,
            (game_type, player1_id, player2_id, start_time, STATUS_IN_PROGRESS, now, now),
        )
        return cursor.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        """Mark a game as finished. winner_id None means a draw."""
        self._write(
            """
            UPDATE games
               SET winner_id = ?, end_time = ?, total_moves = ?, move_sequence = ?,
                   status = ?, updated_at = ?
             WHERE game_id = ?
            """,
            (
                winner_id,
                end_time,
                int(total_moves),
                _join_moves(move_sequence),
                STATUS_FINISHED,
                int(time.time()),
                game_id,
            ),
        )

    def cache_moves(self, game_id, moves):
        """Persist the current move list of an in-progress game (recovery cache)."""
        sequence = _join_moves(moves)
        count = len(split_moves(sequence))
        self._write(
            """
            UPDATE games
               SET move_sequence = ?, total_moves = ?, updated_at = ?
             WHERE game_id = ? AND status = ?
            """,
            (sequence, count, int(time.time()), game_id, STATUS_IN_PROGRESS),
        )

    def get_game(self, game_id):
        rows = self._read("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def get_games(self, game_type=None, status=None):
        clauses = []
        params = []
        if game_type is not None:
            clauses.append("game_type = ?")
            params.append(game_type)
        if status is not None:
            clauses.append("status = ?")
            params.append(status)
        sql = "SELECT * FROM games"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY game_id"
        return self._read(sql, params)

    def get_unfinished_games(self):
        return self.get_games(status=STATUS_IN_PROGRESS)

    def clear_all(self):
        with self.conn:
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
            self.conn.execute("DELETE FROM sqlite_sequence")
