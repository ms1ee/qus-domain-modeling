"""SQLite data access layer with automatic table creation and transaction management."""
import os
import sqlite3
import time
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")
STATUS_ONGOING = "ongoing"
STATUS_FINISHED = "finished"

GAME_SELECT = """
SELECT g.game_id, g.game_type, g.player1_id, g.player2_id, g.start_time, g.end_time,
       g.total_moves, g.winner_id, g.move_sequence, g.status, g.created_at,
       p1.name AS player1_name, p2.name AS player2_name, w.name AS winner_name
FROM games g
LEFT JOIN players p1 ON p1.player_id = g.player1_id
LEFT JOIN players p2 ON p2.player_id = g.player2_id
LEFT JOIN players w ON w.player_id = g.winner_id
"""


class DatabaseManager:
    """Owns the SQLite connection and exposes persistence helpers."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self._create_tables()

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    @contextmanager
    def transaction(self):
        """Commit on success, roll back on any exception."""
        try:
            yield self.conn
        except Exception:
            self.conn.rollback()
            raise
        else:
            self.conn.commit()

    def _create_tables(self):
        with self.transaction() as conn:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS players (
                    player_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    created_at INTEGER NOT NULL)"""
            )
            conn.execute(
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
                    created_at INTEGER NOT NULL)"""
            )
            conn.execute(
                """CREATE TABLE IF NOT EXISTS battle_logs (
                    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    game_id INTEGER NOT NULL REFERENCES games(game_id) ON DELETE CASCADE,
                    move_no INTEGER,
                    log_type TEXT NOT NULL,
                    content TEXT NOT NULL,
                    timestamp INTEGER NOT NULL)"""
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_logs_game ON battle_logs(game_id)")

    def query(self, sql, params=()):
        rows = self.conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    # ------------------------------------------------------------------ players
    def insert_player(self, name, created_at=None):
        ts = int(created_at if created_at is not None else time.time())
        try:
            with self.transaction() as conn:
                cur = conn.execute(
                    "INSERT INTO players (name, created_at) VALUES (?, ?)", (name, ts)
                )
                return cur.lastrowid
        except sqlite3.IntegrityError:
            return None

    def get_player(self, player_id):
        rows = self.query(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?", (player_id,)
        )
        return rows[0] if rows else None

    def get_player_by_name(self, name):
        rows = self.query(
            "SELECT player_id, name, created_at FROM players WHERE name = ?", (name,)
        )
        return rows[0] if rows else None

    def list_players(self):
        return self.query("SELECT player_id, name, created_at FROM players ORDER BY player_id")

    def player_has_games(self, player_id):
        rows = self.query(
            "SELECT COUNT(*) AS cnt FROM games WHERE player1_id = ? OR player2_id = ?",
            (player_id, player_id),
        )
        return rows[0]["cnt"] > 0

    def delete_player(self, player_id):
        if self.player_has_games(player_id):
            return False
        with self.transaction() as conn:
            cur = conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cur.rowcount > 0

    # ------------------------------------------------------------------ games
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        with self.transaction() as conn:
            cur = conn.execute(
                """INSERT INTO games (game_type, player1_id, player2_id, start_time,
                   status, created_at) VALUES (?, ?, ?, ?, ?, ?)""",
                (game_type, player1_id, player2_id, int(start_time),
                 STATUS_ONGOING, int(time.time())),
            )
            return cur.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        if isinstance(move_sequence, (list, tuple)):
            move_sequence = " ".join(move_sequence)
        with self.transaction() as conn:
            conn.execute(
                """UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?,
                   move_sequence = ?, status = ? WHERE game_id = ?""",
                (winner_id, int(end_time), int(total_moves), move_sequence,
                 STATUS_FINISHED, game_id),
            )

    def get_game(self, game_id):
        rows = self.query(GAME_SELECT + " WHERE g.game_id = ?", (game_id,))
        return rows[0] if rows else None

    def list_games(self):
        return self.query(GAME_SELECT + " ORDER BY g.game_id")

    # ------------------------------------------------------------------ battle logs
    def save_move_logs(self, game_id, start_move_no, moves):
        """Append moves; start_move_no is the number of moves already stored before this batch."""
        if not moves:
            return
        now = int(time.time())
        rows = [(game_id, start_move_no + i + 1, "move", text, now) for i, text in enumerate(moves)]
        with self.transaction() as conn:
            conn.executemany(
                """INSERT INTO battle_logs (game_id, move_no, log_type, content, timestamp)
                   VALUES (?, ?, ?, ?, ?)""",
                rows,
            )

    def replace_move_logs(self, game_id, moves):
        """Rewrite the complete move list of a game (used for recovery and undo)."""
        now = int(time.time())
        rows = [(game_id, i + 1, "move", text, now) for i, text in enumerate(moves)]
        with self.transaction() as conn:
            conn.execute(
                "DELETE FROM battle_logs WHERE game_id = ? AND log_type = 'move'", (game_id,)
            )
            if rows:
                conn.executemany(
                    """INSERT INTO battle_logs (game_id, move_no, log_type, content, timestamp)
                       VALUES (?, ?, ?, ?, ?)""",
                    rows,
                )

    def add_operation_log(self, game_id, content, timestamp=None):
        ts = int(timestamp if timestamp is not None else time.time())
        with self.transaction() as conn:
            conn.execute(
                """INSERT INTO battle_logs (game_id, move_no, log_type, content, timestamp)
                   VALUES (?, NULL, 'operation', ?, ?)""",
                (game_id, content, ts),
            )

    def get_move_logs(self, game_id):
        rows = self.query(
            """SELECT content FROM battle_logs WHERE game_id = ? AND log_type = 'move'
               ORDER BY move_no""",
            (game_id,),
        )
        return [r["content"] for r in rows]

    def get_operation_logs(self, game_id):
        rows = self.query(
            "SELECT content FROM battle_logs WHERE game_id = ? AND log_type = 'operation' "
            "ORDER BY log_id",
            (game_id,),
        )
        return [r["content"] for r in rows]

    # ------------------------------------------------------------------ maintenance
    def clear_all(self):
        with self.transaction() as conn:
            conn.execute("DELETE FROM battle_logs")
            conn.execute("DELETE FROM games")
            conn.execute("DELETE FROM players")
