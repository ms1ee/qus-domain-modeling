"""SQLite persistence layer for players, battle records and battle logs."""

import os
import sqlite3
import time
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")

SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS players (
        player_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        created_at INTEGER NOT NULL
    )""",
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
        result TEXT NOT NULL DEFAULT '',
        created_at INTEGER NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS game_moves (
        game_id INTEGER NOT NULL,
        move_index INTEGER NOT NULL,
        move_text TEXT NOT NULL,
        PRIMARY KEY (game_id, move_index)
    )""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        created_at INTEGER NOT NULL,
        message TEXT NOT NULL
    )""",
)


class DatabaseManager:
    """Owns the SQLite connection and exposes all persistence operations."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    # ------------------------------------------------------------------ core
    def _create_tables(self):
        with self.transaction():
            for statement in SCHEMA_STATEMENTS:
                self.conn.execute(statement)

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

    def close(self):
        self.conn.close()

    def _fetch_all(self, sql, params=()):
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    def _fetch_one(self, sql, params=()):
        row = self.conn.execute(sql, params).fetchone()
        return dict(row) if row is not None else None

    # --------------------------------------------------------------- players
    def create_player(self, name):
        """Insert a player. Returns the new player_id, or None if name exists."""
        try:
            with self.transaction() as conn:
                cur = conn.execute(
                    "INSERT INTO players (name, created_at) VALUES (?, ?)",
                    (name, int(time.time())),
                )
                return cur.lastrowid
        except sqlite3.IntegrityError:
            return None

    def delete_player(self, player_id):
        with self.transaction() as conn:
            cur = conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cur.rowcount > 0

    def get_player(self, player_id):
        return self._fetch_one(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (player_id,),
        )

    def list_players(self):
        return self._fetch_all(
            "SELECT player_id, name, created_at FROM players ORDER BY player_id"
        )

    def count_players(self):
        row = self._fetch_one("SELECT COUNT(*) AS cnt FROM players")
        return row["cnt"] if row else 0

    def player_names(self):
        """Mapping of player_id -> name."""
        return {p["player_id"]: p["name"] for p in self.list_players()}

    # ----------------------------------------------------------------- games
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Create an ongoing battle record and return its game_id."""
        if game_type not in GAME_TYPES:
            raise ValueError("unsupported game type: %r" % (game_type,))
        with self.transaction() as conn:
            cur = conn.execute(
                """INSERT INTO games (game_type, player1_id, player2_id, start_time,
                       total_moves, move_sequence, status, result, created_at)
                   VALUES (?, ?, ?, ?, 0, '', 'ongoing', '', ?)""",
                (game_type, player1_id, player2_id, int(start_time), int(time.time())),
            )
            return cur.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves,
                    move_sequence, result=None):
        """Mark a battle as finished and store its outcome."""
        if isinstance(move_sequence, (list, tuple)):
            move_sequence = " ".join(move_sequence)
        if result is None:
            result = "draw" if winner_id is None else "win"
        with self.transaction() as conn:
            conn.execute(
                """UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?,
                       move_sequence = ?, status = 'finished', result = ?
                   WHERE game_id = ?""",
                (winner_id, int(end_time), int(total_moves), move_sequence,
                 result, game_id),
            )

    def save_moves(self, game_id, moves):
        """Replace the cached move list of a game (used for periodic flushing)."""
        moves = list(moves)
        with self.transaction() as conn:
            conn.execute("DELETE FROM game_moves WHERE game_id = ?", (game_id,))
            conn.executemany(
                "INSERT INTO game_moves (game_id, move_index, move_text) VALUES (?, ?, ?)",
                [(game_id, idx, text) for idx, text in enumerate(moves)],
            )
            conn.execute(
                "UPDATE games SET total_moves = ?, move_sequence = ? WHERE game_id = ?",
                (len(moves), " ".join(moves), game_id),
            )

    def get_game_moves(self, game_id):
        rows = self._fetch_all(
            "SELECT move_text FROM game_moves WHERE game_id = ? ORDER BY move_index",
            (game_id,),
        )
        return [row["move_text"] for row in rows]

    def get_game(self, game_id):
        return self._fetch_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def get_unfinished_games(self):
        return self._fetch_all(
            "SELECT * FROM games WHERE status = 'ongoing' ORDER BY game_id"
        )

    def abandon_game(self, game_id):
        with self.transaction() as conn:
            cur = conn.execute(
                "UPDATE games SET status = 'abandoned' WHERE game_id = ? AND status = 'ongoing'",
                (game_id,),
            )
            return cur.rowcount > 0

    def list_games(self):
        return self._fetch_all("SELECT * FROM games ORDER BY game_id")

    def fetch_games(self, game_type=None, finished_only=False):
        sql = "SELECT * FROM games WHERE 1 = 1"
        params = []
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        if finished_only:
            sql += " AND status = 'finished'"
        sql += " ORDER BY game_id"
        return self._fetch_all(sql, params)

    # ------------------------------------------------------------ operation log
    def add_operation_log(self, game_id, message):
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO operation_logs (game_id, created_at, message) VALUES (?, ?, ?)",
                (game_id, int(time.time()), message),
            )

    def get_operation_logs(self, game_id):
        rows = self._fetch_all(
            "SELECT message FROM operation_logs WHERE game_id = ? ORDER BY log_id",
            (game_id,),
        )
        return [row["message"] for row in rows]

    # ------------------------------------------------------------- maintenance
    def clear_all(self):
        """Delete every record from every table."""
        with self.transaction() as conn:
            for table in ("operation_logs", "game_moves", "games", "players"):
                conn.execute("DELETE FROM %s" % table)
            conn.execute("DELETE FROM sqlite_sequence")
