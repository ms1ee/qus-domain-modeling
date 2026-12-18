"""SQLite persistence layer.

Tables:
  players      - player profiles
  games        - battle records (12 metadata fields)
  game_cache   - periodically cached move lists used for recovery
  game_logs    - operation log of every battle
"""
import json
import os
import sqlite3
import time

GAME_TYPES = ("gomoku", "xiangqi")


class DatabaseManager:
    def __init__(self, db_path=":memory:"):
        self.db_path = db_path
        if db_path != ":memory:":
            folder = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(folder, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        statements = [
            """CREATE TABLE IF NOT EXISTS players (
                   player_id INTEGER PRIMARY KEY AUTOINCREMENT,
                   name TEXT NOT NULL UNIQUE,
                   created_at INTEGER NOT NULL)""",
            """CREATE TABLE IF NOT EXISTS games (
                   game_id INTEGER PRIMARY KEY AUTOINCREMENT,
                   game_type TEXT NOT NULL,
                   player1_id INTEGER NOT NULL,
                   player2_id INTEGER NOT NULL,
                   start_time INTEGER NOT NULL,
                   end_time INTEGER,
                   total_moves INTEGER NOT NULL DEFAULT 0,
                   winner_id INTEGER,
                   result TEXT NOT NULL DEFAULT 'unfinished',
                   move_sequence TEXT NOT NULL DEFAULT '',
                   status TEXT NOT NULL DEFAULT 'unfinished',
                   created_at INTEGER NOT NULL)""",
            """CREATE TABLE IF NOT EXISTS game_cache (
                   game_id INTEGER PRIMARY KEY,
                   moves TEXT NOT NULL,
                   updated_at INTEGER NOT NULL)""",
            """CREATE TABLE IF NOT EXISTS game_logs (
                   log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                   game_id INTEGER NOT NULL,
                   timestamp INTEGER NOT NULL,
                   operation TEXT NOT NULL)""",
        ]
        with self.conn:
            for sql in statements:
                self.conn.execute(sql)

    def _execute(self, sql, params=()):
        """Run a write statement inside a transaction."""
        with self.conn:
            cursor = self.conn.execute(sql, params)
        return cursor

    def _query(self, sql, params=()):
        rows = self.conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def close(self):
        self.conn.close()

    # ----- battle records -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError("unknown game type: %s" % game_type)
        cursor = self._execute(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, "
            "status, result, created_at) VALUES (?, ?, ?, ?, 'unfinished', "
            "'unfinished', ?)",
            (game_type, player1_id, player2_id, int(start_time), int(time.time())),
        )
        return cursor.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        if isinstance(move_sequence, (list, tuple)):
            sequence = " ".join(str(move) for move in move_sequence)
        else:
            sequence = str(move_sequence or "")
        result = "draw" if winner_id is None else "win"
        self._execute(
            "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
            "move_sequence = ?, result = ?, status = 'finished' WHERE game_id = ?",
            (winner_id, int(end_time), int(total_moves), sequence, result, game_id),
        )
        self.clear_cache(game_id)

    def get_game(self, game_id):
        rows = self._query("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def list_games(self):
        return self._query("SELECT * FROM games ORDER BY game_id")

    def get_unfinished_games(self):
        return self._query("SELECT * FROM games WHERE status != 'finished' "
                           "ORDER BY game_id")

    # ----- move cache / recovery -----
    def cache_moves(self, game_id, moves):
        self._execute(
            "INSERT OR REPLACE INTO game_cache (game_id, moves, updated_at) "
            "VALUES (?, ?, ?)",
            (game_id, json.dumps(list(moves), ensure_ascii=False), int(time.time())),
        )

    def load_cached_moves(self, game_id):
        rows = self._query("SELECT moves FROM game_cache WHERE game_id = ?",
                           (game_id,))
        if not rows:
            return []
        try:
            moves = json.loads(rows[0]["moves"])
        except ValueError:
            return []
        return [str(move) for move in moves] if isinstance(moves, list) else []

    def clear_cache(self, game_id):
        self._execute("DELETE FROM game_cache WHERE game_id = ?", (game_id,))

    # ----- operation logs -----
    def add_operation_log(self, game_id, operation):
        self._execute(
            "INSERT INTO game_logs (game_id, timestamp, operation) VALUES (?, ?, ?)",
            (game_id, int(time.time()), operation),
        )

    def list_operation_logs(self, game_id):
        return self._query("SELECT * FROM game_logs WHERE game_id = ? "
                           "ORDER BY log_id", (game_id,))

    # ----- players -----
    def add_player(self, name):
        try:
            cursor = self._execute(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name, int(time.time())),
            )
        except sqlite3.IntegrityError:
            return None
        return cursor.lastrowid

    def list_players(self):
        return self._query("SELECT * FROM players ORDER BY player_id")

    def get_player(self, player_id):
        rows = self._query("SELECT * FROM players WHERE player_id = ?", (player_id,))
        return rows[0] if rows else None

    def count_players(self):
        return self._query("SELECT COUNT(*) AS n FROM players")[0]["n"]

    def delete_player(self, player_id):
        cursor = self._execute("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cursor.rowcount > 0

    # ----- maintenance -----
    def clear_all(self):
        with self.conn:
            for table in ("game_logs", "game_cache", "games", "players"):
                self.conn.execute("DELETE FROM %s" % table)
