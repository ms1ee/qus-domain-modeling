"""SQLite persistence layer with automatic table creation and transactional writes."""

import os
import sqlite3

SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS players (
        player_id TEXT PRIMARY KEY,
        name TEXT NOT NULL UNIQUE,
        created_at REAL NOT NULL,
        level INTEGER NOT NULL DEFAULT 1)""",
    """CREATE TABLE IF NOT EXISTS games (
        battle_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL,
        player1_id TEXT NOT NULL,
        player2_id TEXT NOT NULL,
        start_time REAL NOT NULL,
        end_time REAL,
        total_moves INTEGER NOT NULL DEFAULT 0,
        victory_result TEXT,
        key_move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'ongoing',
        current_turn TEXT,
        is_finished INTEGER NOT NULL DEFAULT 0)""",
    """CREATE TABLE IF NOT EXISTS game_moves (
        battle_id INTEGER NOT NULL,
        move_number INTEGER NOT NULL,
        player_id TEXT NOT NULL,
        notation TEXT NOT NULL,
        timestamp REAL NOT NULL,
        PRIMARY KEY (battle_id, move_number))""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        battle_id INTEGER,
        timestamp REAL NOT NULL,
        operation_type TEXT NOT NULL,
        details TEXT NOT NULL DEFAULT '')""",
)

TABLES = ("operation_logs", "game_moves", "games", "players")


class DatabaseManager:
    """Owns the SQLite connection and exposes all persistence operations."""

    GAME_TYPES = ("gomoku", "xiangqi")

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            parent = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(parent, exist_ok=True)
        self._conn = sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row
        self.is_connected = True
        self._create_tables()

    def _create_tables(self):
        with self._conn:
            for statement in SCHEMA_STATEMENTS:
                self._conn.execute(statement)

    def close(self):
        if self.is_connected:
            self._conn.close()
            self.is_connected = False

    def _execute(self, sql, params=()):
        with self._conn:
            return self._conn.execute(sql, params)

    def _executemany(self, sql, rows):
        with self._conn:
            self._conn.executemany(sql, rows)

    def _fetch(self, sql, params=()):
        return [dict(row) for row in self._conn.execute(sql, params).fetchall()]

    # ------------------------------------------------------------ players
    def insert_player(self, player_id, name, created_at, level=1):
        try:
            self._execute(
                "INSERT INTO players (player_id, name, created_at, level) VALUES (?, ?, ?, ?)",
                (player_id, name, created_at, level),
            )
            return True
        except sqlite3.IntegrityError:
            return False

    def get_player(self, player_id):
        rows = self._fetch("SELECT * FROM players WHERE player_id = ?", (player_id,))
        return rows[0] if rows else None

    def get_player_by_name(self, name):
        rows = self._fetch("SELECT * FROM players WHERE name = ?", (name,))
        return rows[0] if rows else None

    def list_players(self):
        return self._fetch("SELECT * FROM players ORDER BY created_at, player_id")

    def count_players(self):
        return self._fetch("SELECT COUNT(*) AS cnt FROM players")[0]["cnt"]

    def delete_player(self, player_id):
        cursor = self._execute("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cursor.rowcount > 0

    def get_player_names(self):
        return {row["player_id"]: row["name"] for row in self.list_players()}

    # -------------------------------------------------------------- games
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in self.GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        cursor = self._execute(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, status, is_finished) "
            "VALUES (?, ?, ?, ?, 'ongoing', 0)",
            (game_type, player1_id, player2_id, start_time),
        )
        return cursor.lastrowid

    def update_game_progress(self, game_id, total_moves, current_turn):
        self._execute(
            "UPDATE games SET total_moves = ?, current_turn = ? WHERE battle_id = ?",
            (total_moves, current_turn, game_id),
        )

    def append_moves(self, game_id, moves):
        """moves: iterable of (move_number, player_id, notation, timestamp)."""
        rows = [(game_id, n, pid, notation, ts) for (n, pid, notation, ts) in moves]
        if rows:
            self._executemany(
                "INSERT OR REPLACE INTO game_moves (battle_id, move_number, player_id, notation, timestamp) "
                "VALUES (?, ?, ?, ?, ?)",
                rows,
            )

    def delete_move(self, game_id, move_number):
        self._execute(
            "DELETE FROM game_moves WHERE battle_id = ? AND move_number = ?",
            (game_id, move_number),
        )

    def get_moves(self, game_id):
        return self._fetch(
            "SELECT * FROM game_moves WHERE battle_id = ? ORDER BY move_number", (game_id,)
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        victory = winner_id if winner_id else "draw"
        self._execute(
            "UPDATE games SET end_time = ?, total_moves = ?, victory_result = ?, "
            "key_move_sequence = ?, status = 'finished', is_finished = 1, current_turn = NULL "
            "WHERE battle_id = ?",
            (end_time, total_moves, victory, move_sequence or "", game_id),
        )

    def get_game(self, game_id):
        rows = self._fetch("SELECT * FROM games WHERE battle_id = ?", (game_id,))
        return rows[0] if rows else None

    def list_games(self):
        return self._fetch("SELECT * FROM games ORDER BY battle_id")

    def list_unfinished_games(self):
        return self._fetch("SELECT * FROM games WHERE is_finished = 0 ORDER BY battle_id")

    def list_finished_games(self, game_type=None):
        if game_type:
            return self._fetch(
                "SELECT * FROM games WHERE is_finished = 1 AND game_type = ? ORDER BY start_time",
                (game_type,),
            )
        return self._fetch("SELECT * FROM games WHERE is_finished = 1 ORDER BY start_time")

    def list_games_since(self, since_ts, game_type=None):
        if game_type:
            return self._fetch(
                "SELECT * FROM games WHERE start_time >= ? AND game_type = ? ORDER BY start_time",
                (since_ts, game_type),
            )
        return self._fetch("SELECT * FROM games WHERE start_time >= ? ORDER BY start_time", (since_ts,))

    # ------------------------------------------------------- operation logs
    def add_operation_log(self, game_id, operation_type, details, timestamp):
        self._execute(
            "INSERT INTO operation_logs (battle_id, timestamp, operation_type, details) VALUES (?, ?, ?, ?)",
            (game_id, timestamp, operation_type, details or ""),
        )

    def get_operation_logs(self, game_id):
        return self._fetch(
            "SELECT * FROM operation_logs WHERE battle_id = ? ORDER BY log_id", (game_id,)
        )

    # ----------------------------------------------------------- maintenance
    def clear_all_data(self):
        with self._conn:
            for table in TABLES:
                self._conn.execute(f"DELETE FROM {table}")
