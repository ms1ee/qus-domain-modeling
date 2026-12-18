"""SQLite data access layer: players, battle records and resumable snapshots."""
import json
import os
import sqlite3
import time

from utils.config import DEFAULT_DB_PATH

GAME_TYPES = ("gomoku", "xiangqi")
STATUS_ONGOING = "ongoing"
STATUS_FINISHED = "finished"


class DatabaseManager:
    """Owns the SQLite connection; every write runs inside a transaction."""

    def __init__(self, db_path=DEFAULT_DB_PATH):
        self.db_path = db_path
        if db_path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        statements = (
            """CREATE TABLE IF NOT EXISTS players (
                player_id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                created_at INTEGER NOT NULL)""",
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
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL)""",
            """CREATE TABLE IF NOT EXISTS snapshots (
                game_id INTEGER PRIMARY KEY,
                state TEXT NOT NULL,
                updated_at INTEGER NOT NULL)""",
        )
        with self.conn:
            for sql in statements:
                self.conn.execute(sql)

    def _execute(self, sql, params=()):
        with self.conn:
            cursor = self.conn.execute(sql, params)
        return cursor

    def _fetch_all(self, sql, params=()):
        rows = self.conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def _fetch_one(self, sql, params=()):
        rows = self._fetch_all(sql, params)
        return rows[0] if rows else None

    def close(self):
        self.conn.close()

    # ----------------------------------------------------------------- players
    def add_player(self, name):
        try:
            cursor = self._execute(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name, int(time.time())))
        except sqlite3.IntegrityError:
            return None
        return cursor.lastrowid

    def get_player(self, player_id):
        return self._fetch_one(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?", (player_id,))

    def list_players(self):
        return self._fetch_all(
            "SELECT player_id, name, created_at FROM players ORDER BY player_id")

    def count_players(self):
        return self._fetch_one("SELECT COUNT(*) AS n FROM players")["n"]

    def delete_player(self, player_id):
        cursor = self._execute("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cursor.rowcount > 0

    # ------------------------------------------------------------------- games
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        now = int(time.time())
        cursor = self._execute(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, end_time, "
            "total_moves, winner_id, move_sequence, status, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, NULL, 0, NULL, '', ?, ?, ?)",
            (game_type, player1_id, player2_id, int(start_time), STATUS_ONGOING, now, now))
        return cursor.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        if isinstance(move_sequence, (list, tuple)):
            move_sequence = " ".join(str(move) for move in move_sequence)
        now = int(time.time())
        with self.conn:
            self.conn.execute(
                "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
                "move_sequence = ?, status = ?, updated_at = ? WHERE game_id = ?",
                (winner_id, int(end_time), int(total_moves), move_sequence,
                 STATUS_FINISHED, now, game_id))
            self.conn.execute("DELETE FROM snapshots WHERE game_id = ?", (game_id,))

    def get_game(self, game_id):
        return self._fetch_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def list_games(self, game_type=None):
        if game_type:
            return self._fetch_all(
                "SELECT * FROM games WHERE game_type = ? ORDER BY game_id", (game_type,))
        return self._fetch_all("SELECT * FROM games ORDER BY game_id")

    def list_finished_games(self, game_type=None):
        if game_type:
            return self._fetch_all(
                "SELECT * FROM games WHERE status = ? AND game_type = ? ORDER BY game_id",
                (STATUS_FINISHED, game_type))
        return self._fetch_all(
            "SELECT * FROM games WHERE status = ? ORDER BY game_id", (STATUS_FINISHED,))

    # --------------------------------------------------------------- snapshots
    def save_snapshot(self, game_id, state):
        payload = json.dumps(state, ensure_ascii=False)
        with self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO snapshots (game_id, state, updated_at) VALUES (?, ?, ?)",
                (game_id, payload, int(time.time())))

    def load_snapshot(self, game_id):
        row = self._fetch_one("SELECT state FROM snapshots WHERE game_id = ?", (game_id,))
        return json.loads(row["state"]) if row else None

    def delete_snapshot(self, game_id):
        with self.conn:
            self.conn.execute("DELETE FROM snapshots WHERE game_id = ?", (game_id,))

    def list_unfinished_games(self):
        rows = self._fetch_all(
            "SELECT g.*, s.state AS state_json FROM games g "
            "JOIN snapshots s ON s.game_id = g.game_id "
            "WHERE g.status = ? ORDER BY g.game_id", (STATUS_ONGOING,))
        for row in rows:
            row["state"] = json.loads(row.pop("state_json"))
        return rows

    # ------------------------------------------------------------------- admin
    def clear_all_data(self):
        with self.conn:
            self.conn.execute("DELETE FROM snapshots")
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
            try:
                self.conn.execute("DELETE FROM sqlite_sequence")
            except sqlite3.OperationalError:
                pass
