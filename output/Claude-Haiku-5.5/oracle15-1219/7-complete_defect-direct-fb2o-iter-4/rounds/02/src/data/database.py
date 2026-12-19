"""SQLite persistence layer for players, battles, moves and operation logs."""

import os
import sqlite3
import time

GAME_TYPES = ("gomoku", "xiangqi")

_SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS players (
        player_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        created_at INTEGER NOT NULL
    )
    """,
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
        result TEXT,
        key_moves TEXT,
        status TEXT NOT NULL DEFAULT 'unfinished',
        created_at INTEGER NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS moves (
        game_id INTEGER NOT NULL,
        move_index INTEGER NOT NULL,
        player_id INTEGER NOT NULL,
        move_text TEXT NOT NULL,
        timestamp INTEGER NOT NULL,
        PRIMARY KEY (game_id, move_index)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        operation TEXT NOT NULL,
        detail TEXT,
        timestamp INTEGER NOT NULL
    )
    """,
)

_GAME_SELECT = """
    SELECT g.*, p1.name AS player1_name, p2.name AS player2_name
    FROM games g
    LEFT JOIN players p1 ON p1.player_id = g.player1_id
    LEFT JOIN players p2 ON p2.player_id = g.player2_id
"""


class DatabaseManager:
    """Owns the SQLite connection and exposes all persistence operations."""

    def __init__(self, db_path=":memory:"):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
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

    # ----- low level helpers (each write is one transaction) -----
    def _execute(self, sql, params=()):
        with self.conn:
            return self.conn.execute(sql, params)

    def _executemany(self, sql, rows):
        with self.conn:
            self.conn.executemany(sql, rows)

    def _query(self, sql, params=()):
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    # ----- players -----
    def insert_player(self, name):
        """Insert a player. Returns the new player_id or None if name exists."""
        try:
            cursor = self._execute(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name, int(time.time())),
            )
        except sqlite3.IntegrityError:
            return None
        return cursor.lastrowid

    def get_players(self):
        return self._query("SELECT player_id, name, created_at FROM players ORDER BY player_id")

    def get_player(self, player_id):
        rows = self._query(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (player_id,),
        )
        return rows[0] if rows else None

    def delete_player(self, player_id):
        cursor = self._execute("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cursor.rowcount > 0

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"Unsupported game type: {game_type}")
        cursor = self._execute(
            """
            INSERT INTO games (game_type, player1_id, player2_id, start_time,
                               total_moves, status, created_at)
            VALUES (?, ?, ?, ?, 0, 'unfinished', ?)
            """,
            (game_type, player1_id, player2_id, start_time, int(time.time())),
        )
        return cursor.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        if isinstance(move_sequence, (list, tuple)):
            move_sequence = " ".join(str(move) for move in move_sequence)
        result = "draw" if winner_id is None else "win"
        self._execute(
            """
            UPDATE games
            SET end_time = ?, total_moves = ?, winner_id = ?, result = ?,
                key_moves = ?, status = 'finished'
            WHERE game_id = ?
            """,
            (end_time, total_moves, winner_id, result, move_sequence or "", game_id),
        )

    def update_total_moves(self, game_id, total_moves):
        self._execute("UPDATE games SET total_moves = ? WHERE game_id = ?", (total_moves, game_id))

    def save_moves(self, game_id, records):
        """Batch-save moves. records: iterable of (move_index, player_id, text, timestamp)."""
        self._executemany(
            "INSERT OR REPLACE INTO moves (game_id, move_index, player_id, move_text, timestamp) "
            "VALUES (?, ?, ?, ?, ?)",
            [(game_id,) + tuple(record) for record in records],
        )

    def delete_move(self, game_id, move_index):
        self._execute(
            "DELETE FROM moves WHERE game_id = ? AND move_index = ?",
            (game_id, move_index),
        )

    def get_moves(self, game_id):
        return self._query(
            "SELECT game_id, move_index, player_id, move_text, timestamp "
            "FROM moves WHERE game_id = ? ORDER BY move_index",
            (game_id,),
        )

    def get_game(self, game_id):
        rows = self._query(_GAME_SELECT + " WHERE g.game_id = ?", (game_id,))
        return rows[0] if rows else None

    def list_games(self, status=None, game_type=None):
        clauses, params = [], []
        if status:
            clauses.append("g.status = ?")
            params.append(status)
        if game_type:
            clauses.append("g.game_type = ?")
            params.append(game_type)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        return self._query(_GAME_SELECT + where + " ORDER BY g.game_id", params)

    def get_all_games(self):
        return self.list_games()

    def get_unfinished_games(self):
        return self.list_games(status="unfinished")

    def get_finished_games(self, game_type=None):
        return self.list_games(status="finished", game_type=game_type)

    # ----- operation logs -----
    def add_operation_log(self, game_id, operation, detail, timestamp):
        self._execute(
            "INSERT INTO operation_logs (game_id, operation, detail, timestamp) VALUES (?, ?, ?, ?)",
            (game_id, operation, detail or "", timestamp),
        )

    def get_operation_logs(self, game_id):
        return self._query(
            "SELECT operation, detail, timestamp FROM operation_logs "
            "WHERE game_id = ? ORDER BY log_id",
            (game_id,),
        )

    # ----- maintenance -----
    def clear_all(self):
        with self.conn:
            for table in ("operation_logs", "moves", "games", "players"):
                self.conn.execute(f"DELETE FROM {table}")
