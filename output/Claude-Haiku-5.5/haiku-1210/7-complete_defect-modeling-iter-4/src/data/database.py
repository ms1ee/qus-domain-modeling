"""SQLite persistence layer for players, battles, moves and operation logs."""
import sqlite3
import time
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")
KEY_MOVE_COUNT = 10

SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS players (
        player_id TEXT PRIMARY KEY,
        name TEXT NOT NULL UNIQUE,
        created_at REAL NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS games (
        game_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL,
        player1_id TEXT NOT NULL,
        player2_id TEXT NOT NULL,
        start_time REAL NOT NULL,
        end_time REAL,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id TEXT,
        result TEXT,
        key_move_sequence TEXT NOT NULL DEFAULT '',
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'in_progress'
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS moves (
        game_id INTEGER NOT NULL,
        move_number INTEGER NOT NULL,
        coordinate TEXT NOT NULL,
        player_id TEXT NOT NULL,
        timestamp REAL NOT NULL,
        is_undone INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (game_id, move_number)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER,
        operation_type TEXT NOT NULL,
        timestamp REAL NOT NULL,
        details TEXT NOT NULL DEFAULT ''
    )
    """,
)

BATTLE_SELECT = """
    SELECT g.*,
           COALESCE(p1.name, g.player1_id) AS player1_name,
           COALESCE(p2.name, g.player2_id) AS player2_name
    FROM games g
    LEFT JOIN players p1 ON p1.player_id = g.player1_id
    LEFT JOIN players p2 ON p2.player_id = g.player2_id
"""


class DatabaseManager:
    """Owns the SQLite connection and exposes the persistence operations."""

    def __init__(self, db_path=":memory:"):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.create_tables()

    def create_tables(self):
        with self.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)

    @contextmanager
    def transaction(self):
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

    # ------------------------------------------------------------ players
    def add_player(self, player_id, name, created_at):
        try:
            with self.transaction() as conn:
                conn.execute(
                    "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
                    (player_id, name, created_at),
                )
            return True
        except sqlite3.IntegrityError:
            return False

    def get_player(self, player_id):
        return self.fetch_one("SELECT * FROM players WHERE player_id = ?", (player_id,))

    def list_players(self):
        return self.fetch_all("SELECT * FROM players ORDER BY created_at, name")

    def delete_player(self, player_id):
        with self.transaction() as conn:
            cur = conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cur.rowcount > 0

    # ------------------------------------------------------------ games
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        with self.transaction() as conn:
            cur = conn.execute(
                "INSERT INTO games (game_type, player1_id, player2_id, start_time, status) "
                "VALUES (?, ?, ?, ?, 'in_progress')",
                (game_type, player1_id, player2_id, start_time),
            )
            return cur.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        moves = [m for m in (move_sequence or "").split(";") if m]
        key_moves = ";".join(moves[:KEY_MOVE_COUNT])
        result = "win" if winner_id else "draw"
        with self.transaction() as conn:
            conn.execute(
                "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
                "move_sequence = ?, key_move_sequence = ?, result = ?, status = 'finished' "
                "WHERE game_id = ?",
                (winner_id, end_time, total_moves, ";".join(moves), key_moves, result, game_id),
            )

    def get_game(self, game_id):
        return self.fetch_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def list_unfinished_games(self):
        return self.fetch_all(BATTLE_SELECT + " WHERE g.status = 'in_progress' ORDER BY g.start_time, g.game_id")

    def list_battles(self):
        return self.fetch_all(BATTLE_SELECT + " ORDER BY g.game_id")

    # ------------------------------------------------------------ moves
    def save_moves(self, game_id, moves):
        """moves: iterable of (move_number, coordinate, player_id, timestamp)."""
        rows = [(game_id, n, coord, pid, ts) for n, coord, pid, ts in moves]
        if not rows:
            return
        with self.transaction() as conn:
            conn.executemany(
                "INSERT OR REPLACE INTO moves (game_id, move_number, coordinate, player_id, timestamp, is_undone) "
                "VALUES (?, ?, ?, ?, ?, 0)",
                rows,
            )

    def mark_move_undone(self, game_id, move_number):
        with self.transaction() as conn:
            conn.execute(
                "UPDATE moves SET is_undone = 1 WHERE game_id = ? AND move_number = ?",
                (game_id, move_number),
            )

    def load_active_moves(self, game_id):
        return self.fetch_all(
            "SELECT * FROM moves WHERE game_id = ? AND is_undone = 0 ORDER BY move_number",
            (game_id,),
        )

    # ------------------------------------------------------------ logs
    def log_operation(self, game_id, operation_type, details="", timestamp=None):
        ts = time.time() if timestamp is None else timestamp
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO operation_logs (game_id, operation_type, timestamp, details) VALUES (?, ?, ?, ?)",
                (game_id, operation_type, ts, details),
            )

    def list_operation_logs(self, game_id=None):
        if game_id is None:
            return self.fetch_all("SELECT * FROM operation_logs ORDER BY log_id")
        return self.fetch_all(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    # ------------------------------------------------------------ maintenance
    def clear_all(self):
        with self.transaction() as conn:
            for table in ("moves", "operation_logs", "games", "players"):
                conn.execute(f"DELETE FROM {table}")
