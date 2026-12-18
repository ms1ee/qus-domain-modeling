"""SQLite persistence layer: players, battles, moves and operation logs."""

import os
import sqlite3
import time

VALID_GAME_TYPES = ("gomoku", "xiangqi")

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
        result_type TEXT,
        key_move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'in_progress',
        last_cached_move_index INTEGER NOT NULL DEFAULT 0
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS moves (
        game_id INTEGER NOT NULL,
        move_index INTEGER NOT NULL,
        player_id TEXT NOT NULL,
        coordinate TEXT NOT NULL,
        from_coordinate TEXT,
        to_coordinate TEXT,
        timestamp REAL NOT NULL,
        PRIMARY KEY (game_id, move_index)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        operation_type TEXT NOT NULL,
        timestamp REAL NOT NULL,
        details TEXT NOT NULL DEFAULT ''
    )
    """,
)


class DatabaseManager:
    """Owns the SQLite connection and exposes typed data operations."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.is_initialized = False
        self.initialize_schema()

    # ------------------------------------------------------------------
    # infrastructure
    # ------------------------------------------------------------------
    def initialize_schema(self):
        with self.conn:
            for statement in SCHEMA_STATEMENTS:
                self.conn.execute(statement)
        self.is_initialized = True

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None
            self.is_initialized = False

    def _execute(self, sql, params=()):
        """Executes a write statement inside a transaction (commit or rollback)."""
        with self.conn:
            return self.conn.execute(sql, params)

    def _executemany(self, sql, rows):
        with self.conn:
            self.conn.executemany(sql, rows)

    def _query(self, sql, params=()):
        with self.conn:
            rows = self.conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def _query_one(self, sql, params=()):
        rows = self._query(sql, params)
        return rows[0] if rows else None

    # ------------------------------------------------------------------
    # games
    # ------------------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in VALID_GAME_TYPES:
            raise ValueError(f"未知的游戏类型: {game_type}")
        cur = self._execute(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, status) "
            "VALUES (?, ?, ?, ?, 'in_progress')",
            (game_type, player1_id, player2_id, start_time),
        )
        return cur.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        self._execute(
            """
            UPDATE games
            SET winner_id = ?, end_time = ?, total_moves = ?, key_move_sequence = ?,
                status = 'finished',
                result_type = COALESCE(result_type, CASE WHEN ? IS NULL THEN 'draw' ELSE 'win' END)
            WHERE game_id = ?
            """,
            (winner_id, end_time, total_moves, move_sequence, winner_id, game_id),
        )

    def set_result_type(self, game_id, result_type):
        self._execute("UPDATE games SET result_type = ? WHERE game_id = ?", (result_type, game_id))

    def update_game_progress(self, game_id, total_moves, last_cached_move_index):
        self._execute(
            "UPDATE games SET total_moves = ?, last_cached_move_index = ? WHERE game_id = ?",
            (total_moves, last_cached_move_index, game_id),
        )

    def get_game(self, game_id):
        return self._query_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def get_unfinished_games(self):
        return self._query("SELECT * FROM games WHERE status = 'in_progress' ORDER BY start_time ASC")

    def get_all_games(self):
        return self._query("SELECT * FROM games ORDER BY game_id ASC")

    def get_finished_games(self):
        return self._query("SELECT * FROM games WHERE status = 'finished' ORDER BY start_time ASC")

    # ------------------------------------------------------------------
    # moves
    # ------------------------------------------------------------------
    def save_moves(self, game_id, moves):
        rows = [
            (
                game_id,
                m["move_index"],
                m["player_id"],
                m["coordinate"],
                m.get("from_coordinate"),
                m.get("to_coordinate"),
                m["timestamp"],
            )
            for m in moves
        ]
        if rows:
            self._executemany(
                "INSERT OR REPLACE INTO moves (game_id, move_index, player_id, coordinate, "
                "from_coordinate, to_coordinate, timestamp) VALUES (?, ?, ?, ?, ?, ?, ?)",
                rows,
            )

    def delete_moves_from(self, game_id, move_index):
        self._execute(
            "DELETE FROM moves WHERE game_id = ? AND move_index >= ?",
            (game_id, move_index),
        )

    def get_moves(self, game_id):
        return self._query(
            "SELECT move_index, player_id, coordinate, from_coordinate, to_coordinate, timestamp "
            "FROM moves WHERE game_id = ? ORDER BY move_index ASC",
            (game_id,),
        )

    def get_move_sequences(self, game_type):
        """Returns {game_id: [coordinate, ...]} for finished games of a type."""
        rows = self._query(
            "SELECT m.game_id AS game_id, m.coordinate AS coordinate "
            "FROM moves m JOIN games g ON g.game_id = m.game_id "
            "WHERE g.game_type = ? AND g.status = 'finished' "
            "ORDER BY m.game_id ASC, m.move_index ASC",
            (game_type,),
        )
        sequences = {}
        for row in rows:
            sequences.setdefault(row["game_id"], []).append(row["coordinate"])
        return sequences

    # ------------------------------------------------------------------
    # operation logs
    # ------------------------------------------------------------------
    def add_operation_log(self, game_id, operation_type, details, timestamp=None):
        ts = time.time() if timestamp is None else timestamp
        self._execute(
            "INSERT INTO operation_logs (game_id, operation_type, timestamp, details) VALUES (?, ?, ?, ?)",
            (game_id, operation_type, ts, details),
        )

    def get_operation_logs(self, game_id):
        return self._query(
            "SELECT operation_type, timestamp, details FROM operation_logs "
            "WHERE game_id = ? ORDER BY log_id ASC",
            (game_id,),
        )

    # ------------------------------------------------------------------
    # players
    # ------------------------------------------------------------------
    def add_player(self, player_id, name, created_at):
        try:
            self._execute(
                "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
                (player_id, name, created_at),
            )
            return True
        except sqlite3.IntegrityError:
            return False

    def delete_player(self, player_id):
        cur = self._execute("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cur.rowcount > 0

    def get_player(self, player_id):
        return self._query_one("SELECT * FROM players WHERE player_id = ?", (player_id,))

    def list_players(self):
        return self._query("SELECT * FROM players ORDER BY created_at ASC, name ASC")

    def count_players(self):
        row = self._query_one("SELECT COUNT(*) AS n FROM players")
        return int(row["n"]) if row else 0

    def name_exists(self, name):
        return self._query_one("SELECT 1 AS x FROM players WHERE name = ?", (name,)) is not None

    # ------------------------------------------------------------------
    # maintenance
    # ------------------------------------------------------------------
    def clear_all_data(self):
        with self.conn:
            for table in ("operation_logs", "moves", "games", "players"):
                self.conn.execute(f"DELETE FROM {table}")
