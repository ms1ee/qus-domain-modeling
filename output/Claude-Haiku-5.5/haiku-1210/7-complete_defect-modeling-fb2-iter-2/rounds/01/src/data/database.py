"""SQLite persistence layer: players, battle records, operation logs and settings."""

import os
import sqlite3
import time

GAME_TYPES = ("gomoku", "xiangqi")
KEY_MOVE_COUNT = 3


class DatabaseManager:
    """Manages the SQLite database. Tables are created automatically on construction."""

    def __init__(self, db_path=":memory:"):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.is_initialized = False
        self._create_tables()

    def _create_tables(self):
        statements = [
            """CREATE TABLE IF NOT EXISTS players (
                player_id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                created_time REAL NOT NULL)""",
            """CREATE TABLE IF NOT EXISTS games (
                game_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_type TEXT NOT NULL,
                player1_id INTEGER NOT NULL,
                player2_id INTEGER NOT NULL,
                start_time REAL NOT NULL,
                end_time REAL,
                total_moves INTEGER NOT NULL DEFAULT 0,
                winner_id INTEGER,
                victory_result TEXT,
                key_move_sequence TEXT NOT NULL DEFAULT '',
                move_sequence TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'in_progress')""",
            """CREATE TABLE IF NOT EXISTS operation_logs (
                log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_id INTEGER NOT NULL,
                operation_type TEXT NOT NULL,
                timestamp REAL NOT NULL,
                description TEXT NOT NULL DEFAULT '')""",
            """CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT)""",
        ]
        with self.conn:
            for statement in statements:
                self.conn.execute(statement)
        self.is_initialized = True

    # ----- low-level helpers -------------------------------------------------
    def _write(self, sql, params=()):
        with self.conn:
            return self.conn.execute(sql, params)

    def fetch_all(self, sql, params=()):
        rows = self.conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def fetch_one(self, sql, params=()):
        row = self.conn.execute(sql, params).fetchone()
        return dict(row) if row is not None else None

    # ----- players -----------------------------------------------------------
    def add_player(self, name, created_time=None):
        created_time = time.time() if created_time is None else created_time
        try:
            cur = self._write(
                "INSERT INTO players (name, created_time) VALUES (?, ?)",
                (name, created_time),
            )
        except sqlite3.IntegrityError:
            return None
        return cur.lastrowid

    def get_player(self, player_id):
        return self.fetch_one(
            "SELECT player_id, name, created_time FROM players WHERE player_id = ?",
            (player_id,),
        )

    def list_players(self):
        return self.fetch_all(
            "SELECT player_id, name, created_time FROM players ORDER BY player_id"
        )

    def delete_player(self, player_id):
        cur = self._write("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cur.rowcount > 0

    # ----- games -------------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        cur = self._write(
            """INSERT INTO games (game_type, player1_id, player2_id, start_time, status)
               VALUES (?, ?, ?, ?, 'in_progress')""",
            (game_type, player1_id, player2_id, start_time),
        )
        return cur.lastrowid

    def update_game_progress(self, game_id, total_moves, move_sequence):
        self._write(
            """UPDATE games SET total_moves = ?, move_sequence = ?
               WHERE game_id = ? AND status = 'in_progress'""",
            (total_moves, move_sequence or "", game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence,
                    victory_result=None):
        if victory_result is None:
            victory_result = "draw" if winner_id is None else "win"
        moves = [m for m in (move_sequence or "").split(";") if m]
        key_sequence = ";".join(moves[-KEY_MOVE_COUNT:])
        self._write(
            """UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?,
                   move_sequence = ?, key_move_sequence = ?, victory_result = ?,
                   status = 'finished'
               WHERE game_id = ?""",
            (winner_id, end_time, total_moves, move_sequence or "", key_sequence,
             victory_result, game_id),
        )

    _GAME_QUERY = """
        SELECT g.*, p1.name AS player1_name, p2.name AS player2_name, w.name AS winner_name
        FROM games g
        LEFT JOIN players p1 ON p1.player_id = g.player1_id
        LEFT JOIN players p2 ON p2.player_id = g.player2_id
        LEFT JOIN players w ON w.player_id = g.winner_id
    """

    def get_game(self, game_id):
        return self.fetch_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def list_games(self):
        return self.fetch_all(self._GAME_QUERY + " ORDER BY g.game_id")

    def get_unfinished_games(self):
        return self.fetch_all(
            self._GAME_QUERY + " WHERE g.status = 'in_progress' ORDER BY g.game_id"
        )

    # ----- operation logs ----------------------------------------------------
    def add_operation_log(self, game_id, operation_type, description, timestamp=None):
        timestamp = time.time() if timestamp is None else timestamp
        self._write(
            """INSERT INTO operation_logs (game_id, operation_type, timestamp, description)
               VALUES (?, ?, ?, ?)""",
            (game_id, operation_type, timestamp, description or ""),
        )

    def get_operation_logs(self, game_id):
        return self.fetch_all(
            """SELECT operation_type, timestamp, description FROM operation_logs
               WHERE game_id = ? ORDER BY log_id""",
            (game_id,),
        )

    # ----- settings ----------------------------------------------------------
    def get_setting(self, key, default=None):
        row = self.fetch_one("SELECT value FROM settings WHERE key = ?", (key,))
        return row["value"] if row is not None else default

    def set_setting(self, key, value):
        self._write(
            "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
            (key, str(value)),
        )

    # ----- maintenance -------------------------------------------------------
    def clear_all_data(self):
        with self.conn:
            for table in ("operation_logs", "games", "players", "settings"):
                self.conn.execute(f"DELETE FROM {table}")
            try:
                self.conn.execute("DELETE FROM sqlite_sequence")
            except sqlite3.OperationalError:
                pass

    def close(self):
        self.conn.close()
