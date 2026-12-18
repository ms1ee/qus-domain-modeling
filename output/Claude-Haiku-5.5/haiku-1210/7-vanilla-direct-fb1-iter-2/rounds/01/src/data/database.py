"""SQLite data access layer for players and battle records."""
import os
import sqlite3
import time

GAME_TYPES = ("gomoku", "xiangqi")

_SCHEMA = [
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
        duration INTEGER,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id INTEGER,
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'ongoing',
        updated_time INTEGER NOT NULL
    )""",
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
    "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
]


class DatabaseManager:
    """Manages the SQLite connection, schema creation and transactions."""

    def __init__(self, db_path=":memory:"):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        with self.conn:
            for statement in _SCHEMA:
                self.conn.execute(statement)

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def _execute(self, sql, params=()):
        """Run a write statement inside a transaction (commit on success, rollback on error)."""
        with self.conn:
            return self.conn.execute(sql, params)

    def query(self, sql, params=()):
        return self.conn.execute(sql, params).fetchall()

    # ----- players -----
    def insert_player(self, name):
        try:
            cur = self._execute(
                "INSERT INTO players(name, created_at) VALUES (?, ?)",
                (name, int(time.time())),
            )
            return cur.lastrowid
        except sqlite3.IntegrityError:
            return None

    def delete_player(self, player_id):
        cur = self._execute("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cur.rowcount > 0

    def get_players(self):
        return self.query("SELECT player_id, name, created_at FROM players ORDER BY player_id")

    def get_player_row(self, player_id):
        rows = self.query(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (player_id,),
        )
        return rows[0] if rows else None

    def count_players(self):
        return self.query("SELECT COUNT(*) AS n FROM players")[0]["n"]

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unknown game type: {game_type}")
        now = int(time.time())
        cur = self._execute(
            """INSERT INTO games(game_type, player1_id, player2_id, start_time,
               total_moves, move_sequence, status, updated_time)
               VALUES (?, ?, ?, ?, 0, '', 'ongoing', ?)""",
            (game_type, player1_id, player2_id, int(start_time), now),
        )
        return cur.lastrowid

    def save_progress(self, game_id, move_sequence, total_moves, status="ongoing"):
        """Cache the in-progress move sequence (used every 5 moves and on suspend)."""
        self._execute(
            """UPDATE games SET move_sequence = ?, total_moves = ?, status = ?,
               updated_time = ? WHERE game_id = ?""",
            (move_sequence, int(total_moves), status, int(time.time()), game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        row = self.get_game(game_id)
        start = row["start_time"] if row is not None else int(end_time)
        duration = int(end_time) - int(start)
        self._execute(
            """UPDATE games SET end_time = ?, duration = ?, total_moves = ?,
               winner_id = ?, move_sequence = ?, status = 'finished', updated_time = ?
               WHERE game_id = ?""",
            (int(end_time), duration, int(total_moves), winner_id, move_sequence,
             int(time.time()), game_id),
        )

    def get_game(self, game_id):
        rows = self.query("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def get_unfinished_games(self):
        return self.query(
            """SELECT * FROM games WHERE status IN ('ongoing', 'suspended')
               ORDER BY updated_time DESC, game_id DESC"""
        )

    def get_all_games(self):
        return self.query(
            """SELECT g.*, p1.name AS p1_name, p2.name AS p2_name, w.name AS winner_name
               FROM games g
               LEFT JOIN players p1 ON p1.player_id = g.player1_id
               LEFT JOIN players p2 ON p2.player_id = g.player2_id
               LEFT JOIN players w ON w.player_id = g.winner_id
               ORDER BY g.game_id"""
        )

    def clear_all(self):
        """Delete every player and game record, resetting the ID counters."""
        with self.conn:
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
            try:
                self.conn.execute("DELETE FROM sqlite_sequence")
            except sqlite3.OperationalError:
                pass
