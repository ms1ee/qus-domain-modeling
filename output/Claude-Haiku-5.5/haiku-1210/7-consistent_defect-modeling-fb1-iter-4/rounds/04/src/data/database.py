"""SQLite persistence layer for players and battle records."""
import os
import sqlite3
from contextlib import contextmanager

VALID_GAME_TYPES = ("gomoku", "xiangqi")
KEY_MOVE_COUNT = 10

SCHEMA = """
CREATE TABLE IF NOT EXISTS players (
    player_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS games (
    game_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_type TEXT NOT NULL,
    player1_id TEXT NOT NULL,
    player2_id TEXT NOT NULL,
    start_time REAL NOT NULL,
    end_time REAL,
    total_moves INTEGER NOT NULL DEFAULT 0,
    winner_id TEXT,
    victory_result TEXT,
    key_move_sequence TEXT,
    move_sequence TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'in_progress',
    last_saved_move_index INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time);
CREATE INDEX IF NOT EXISTS idx_games_status ON games(status);
"""


class DatabaseManager:
    """Owns the SQLite connection and provides transactional helpers."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self):
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    @contextmanager
    def transaction(self):
        """Commit on success, roll back on any exception."""
        try:
            yield self.conn
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

    def close(self):
        self.conn.close()

    def _execute(self, sql, params=()):
        with self.transaction() as conn:
            cur = conn.execute(sql, params)
            return cur.lastrowid, cur.rowcount

    def _fetchall(self, sql, params=()):
        with self.transaction() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def _fetchone(self, sql, params=()):
        rows = self._fetchall(sql, params)
        return rows[0] if rows else None

    # ----- battle records -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in VALID_GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        game_id, _ = self._execute(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, status) "
            "VALUES (?, ?, ?, ?, 'in_progress')",
            (game_type, player1_id, player2_id, start_time),
        )
        return game_id

    def save_progress(self, game_id, move_sequence, total_moves):
        """Cache flush: persist the move sequence written so far."""
        self._execute(
            "UPDATE games SET move_sequence = ?, total_moves = ?, last_saved_move_index = ? "
            "WHERE game_id = ?",
            (move_sequence, total_moves, total_moves, game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        tokens = move_sequence.split()
        key_sequence = " ".join(tokens[:KEY_MOVE_COUNT])
        victory_result = "win" if winner_id else "draw"
        self._execute(
            "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, move_sequence = ?, "
            "key_move_sequence = ?, victory_result = ?, status = 'finished', "
            "last_saved_move_index = ? WHERE game_id = ?",
            (winner_id, end_time, total_moves, move_sequence, key_sequence,
             victory_result, total_moves, game_id),
        )

    def set_victory_result(self, game_id, victory_result):
        self._execute(
            "UPDATE games SET victory_result = ? WHERE game_id = ?",
            (victory_result, game_id),
        )

    def get_game(self, game_id):
        return self._fetchone("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def list_games(self, game_type=None, status=None, since=None):
        clauses, params = [], []
        if game_type:
            clauses.append("game_type = ?")
            params.append(game_type)
        if status:
            clauses.append("status = ?")
            params.append(status)
        if since is not None:
            clauses.append("start_time >= ?")
            params.append(since)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        return self._fetchall(
            f"SELECT * FROM games{where} ORDER BY start_time ASC, game_id ASC", params
        )

    # ----- players -----
    def add_player(self, player_id, name, created_at):
        self._execute(
            "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
            (player_id, name, created_at),
        )

    def get_player(self, player_id):
        return self._fetchone("SELECT * FROM players WHERE player_id = ?", (player_id,))

    def list_players(self):
        return self._fetchall("SELECT * FROM players ORDER BY created_at ASC, player_id ASC")

    def delete_player(self, player_id):
        _, rowcount = self._execute("DELETE FROM players WHERE player_id = ?", (player_id,))
        return rowcount > 0

    def count_players(self):
        row = self._fetchone("SELECT COUNT(*) AS n FROM players")
        return int(row["n"]) if row else 0

    # ----- maintenance -----
    def clear_all_data(self):
        with self.transaction() as conn:
            conn.execute("DELETE FROM games")
            conn.execute("DELETE FROM players")
