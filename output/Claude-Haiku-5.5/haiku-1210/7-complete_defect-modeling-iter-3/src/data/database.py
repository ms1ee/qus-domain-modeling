"""SQLite persistence layer: players, battles, operation logs and system state."""

import os
import sqlite3
import time

GAME_TYPES = ("gomoku", "xiangqi")
STATUS_IN_PROGRESS = "in_progress"
STATUS_FINISHED = "finished"

SCHEMA = """
CREATE TABLE IF NOT EXISTS players (
    player_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS games (
    game_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_type TEXT NOT NULL,
    player1_id INTEGER NOT NULL,
    player2_id INTEGER NOT NULL,
    start_time REAL NOT NULL,
    end_time REAL,
    winner_id INTEGER,
    victory_result TEXT,
    total_moves INTEGER NOT NULL DEFAULT 0,
    move_sequence TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'in_progress'
);
CREATE TABLE IF NOT EXISTS operation_logs (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id INTEGER,
    operation_type TEXT NOT NULL,
    timestamp REAL NOT NULL,
    details TEXT
);
CREATE TABLE IF NOT EXISTS system_state (
    state_id INTEGER PRIMARY KEY CHECK (state_id = 1),
    last_exit_time REAL,
    unfinished_game_id INTEGER
);
"""

GAME_SELECT = """
SELECT g.game_id, g.game_type, g.player1_id, g.player2_id, g.start_time, g.end_time,
       g.winner_id, g.victory_result, g.total_moves, g.move_sequence, g.status,
       p1.name AS player1_name, p2.name AS player2_name, pw.name AS winner_name
FROM games g
LEFT JOIN players p1 ON p1.player_id = g.player1_id
LEFT JOIN players p2 ON p2.player_id = g.player2_id
LEFT JOIN players pw ON pw.player_id = g.winner_id
"""


class DatabaseManager:
    """Owns the SQLite connection. All writes run inside transactions."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self):
        self.conn.executescript(SCHEMA)
        with self.conn:
            self.conn.execute(
                "INSERT OR IGNORE INTO system_state (state_id, last_exit_time, unfinished_game_id) "
                "VALUES (1, NULL, NULL)"
            )

    # ----- low level helpers -------------------------------------------------
    def query(self, sql, params=()):
        with self.conn:
            return self.conn.execute(sql, params).fetchall()

    def _write(self, sql, params=()):
        with self.conn:
            cursor = self.conn.execute(sql, params)
            return cursor.lastrowid

    def _affected(self, sql, params=()):
        with self.conn:
            cursor = self.conn.execute(sql, params)
            return cursor.rowcount

    def _run_transaction(self, statements):
        with self.conn:
            for sql, params in statements:
                self.conn.execute(sql, params)

    def close(self):
        self.conn.close()

    # ----- players -----------------------------------------------------------
    def add_player(self, name, created_at=None):
        timestamp = time.time() if created_at is None else created_at
        try:
            return self._write(
                "INSERT INTO players (name, created_at) VALUES (?, ?)", (name, timestamp)
            )
        except sqlite3.IntegrityError:
            return None

    def get_player(self, player_id):
        rows = self.query("SELECT * FROM players WHERE player_id = ?", (player_id,))
        return rows[0] if rows else None

    def list_players(self):
        return self.query("SELECT * FROM players ORDER BY player_id")

    def delete_player(self, player_id):
        """Delete a player. Refused while the player is in an unfinished battle."""
        busy = self.query(
            "SELECT 1 FROM games WHERE status = ? AND (player1_id = ? OR player2_id = ?) LIMIT 1",
            (STATUS_IN_PROGRESS, player_id, player_id),
        )
        if busy:
            return False
        return self._affected("DELETE FROM players WHERE player_id = ?", (player_id,)) > 0

    # ----- games -------------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        return self._write(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, status) "
            "VALUES (?, ?, ?, ?, ?)",
            (game_type, player1_id, player2_id, start_time, STATUS_IN_PROGRESS),
        )

    def update_game_progress(self, game_id, total_moves, move_sequence):
        """Flush the move cache of an unfinished game."""
        self._run_transaction([(
            "UPDATE games SET total_moves = ?, move_sequence = ? WHERE game_id = ?",
            (total_moves, move_sequence, game_id),
        )])

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        result = "draw" if winner_id is None else "win"
        self._run_transaction([(
            "UPDATE games SET winner_id = ?, victory_result = ?, end_time = ?, "
            "total_moves = ?, move_sequence = ?, status = ? WHERE game_id = ?",
            (winner_id, result, end_time, total_moves, move_sequence, STATUS_FINISHED, game_id),
        )])

    def get_game(self, game_id):
        rows = self.query(GAME_SELECT + " WHERE g.game_id = ?", (game_id,))
        return rows[0] if rows else None

    def list_games(self):
        return self.query(GAME_SELECT + " ORDER BY g.start_time DESC, g.game_id DESC")

    def list_unfinished_games(self):
        return self.query(
            GAME_SELECT + " WHERE g.status = ? ORDER BY g.start_time DESC, g.game_id DESC",
            (STATUS_IN_PROGRESS,),
        )

    # ----- logs and system state ----------------------------------------------
    def add_operation_log(self, game_id, operation_type, details="", timestamp=None):
        moment = time.time() if timestamp is None else timestamp
        self._write(
            "INSERT INTO operation_logs (game_id, operation_type, timestamp, details) "
            "VALUES (?, ?, ?, ?)",
            (game_id, operation_type, moment, details),
        )

    def set_unfinished_game(self, game_id):
        """Record the unfinished battle present at the time of exit (None if none)."""
        self._run_transaction([(
            "UPDATE system_state SET last_exit_time = ?, unfinished_game_id = ? WHERE state_id = 1",
            (time.time(), game_id),
        )])

    def clear_unfinished_game(self, game_id):
        self._run_transaction([(
            "UPDATE system_state SET unfinished_game_id = NULL WHERE state_id = 1 "
            "AND unfinished_game_id = ?",
            (game_id,),
        )])

    def get_system_state(self):
        rows = self.query("SELECT * FROM system_state WHERE state_id = 1")
        if not rows:
            return {"last_exit_time": None, "unfinished_game_id": None}
        return {
            "last_exit_time": rows[0]["last_exit_time"],
            "unfinished_game_id": rows[0]["unfinished_game_id"],
        }

    def clear_all_data(self):
        """Remove every stored record and revert system state to defaults."""
        self._run_transaction([
            ("DELETE FROM operation_logs", ()),
            ("DELETE FROM games", ()),
            ("DELETE FROM players", ()),
            ("UPDATE system_state SET last_exit_time = NULL, unfinished_game_id = NULL "
             "WHERE state_id = 1", ()),
        ])
