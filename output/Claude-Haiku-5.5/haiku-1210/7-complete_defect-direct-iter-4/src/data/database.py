"""SQLite persistence layer for players, battles and move logs."""
import os
import sqlite3
import time
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")
STATUS_ONGOING = "ongoing"
STATUS_FINISHED = "finished"

SCHEMA_STATEMENTS = [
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
        result TEXT,
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'ongoing',
        created_at INTEGER NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS game_moves (
        game_id INTEGER NOT NULL,
        move_index INTEGER NOT NULL,
        move_text TEXT NOT NULL,
        player_id INTEGER NOT NULL,
        PRIMARY KEY (game_id, move_index)
    )""",
    """CREATE TABLE IF NOT EXISTS operation_log (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER,
        operation TEXT NOT NULL,
        detail TEXT NOT NULL DEFAULT '',
        timestamp INTEGER NOT NULL
    )""",
]


class DatabaseManager:
    """Thin transactional wrapper around an SQLite database."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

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

    def _query(self, sql, params=()):
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    def _query_one(self, sql, params=()):
        row = self.conn.execute(sql, params).fetchone()
        return dict(row) if row else None

    # ------------------------------------------------------------ players
    def create_player(self, name):
        """Insert a player; return the new player_id or None if the name exists."""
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
        return self._query_one("SELECT * FROM players WHERE player_id = ?", (player_id,))

    def get_player_by_name(self, name):
        return self._query_one("SELECT * FROM players WHERE name = ?", (name,))

    def list_players(self):
        return self._query("SELECT * FROM players ORDER BY player_id")

    # -------------------------------------------------------------- games
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        with self.transaction() as conn:
            cur = conn.execute(
                "INSERT INTO games (game_type, player1_id, player2_id, start_time, "
                "status, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (
                    game_type,
                    player1_id,
                    player2_id,
                    int(start_time),
                    STATUS_ONGOING,
                    int(time.time()),
                ),
            )
            return cur.lastrowid

    def cache_moves(self, game_id, move_records):
        """Persist the full move list (cached every few moves and on exit).

        move_records: list of (move_text, player_id).
        """
        with self.transaction() as conn:
            conn.execute("DELETE FROM game_moves WHERE game_id = ?", (game_id,))
            conn.executemany(
                "INSERT INTO game_moves (game_id, move_index, move_text, player_id) "
                "VALUES (?, ?, ?, ?)",
                [
                    (game_id, index, text, pid)
                    for index, (text, pid) in enumerate(move_records)
                ],
            )
            conn.execute(
                "UPDATE games SET total_moves = ?, move_sequence = ? WHERE game_id = ?",
                (
                    len(move_records),
                    ";".join(text for text, _ in move_records),
                    game_id,
                ),
            )

    def load_moves(self, game_id):
        """Return list of (move_text, player_id) ordered by move index."""
        rows = self._query(
            "SELECT move_text, player_id FROM game_moves WHERE game_id = ? "
            "ORDER BY move_index",
            (game_id,),
        )
        return [(row["move_text"], row["player_id"]) for row in rows]

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        result = "win" if winner_id is not None else "draw"
        with self.transaction() as conn:
            conn.execute(
                "UPDATE games SET end_time = ?, winner_id = ?, result = ?, "
                "total_moves = ?, move_sequence = ?, status = ? WHERE game_id = ?",
                (
                    int(end_time),
                    winner_id,
                    result,
                    int(total_moves),
                    move_sequence,
                    STATUS_FINISHED,
                    game_id,
                ),
            )

    def get_game(self, game_id):
        return self._query_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def list_games(self):
        return self._query("SELECT * FROM games ORDER BY game_id")

    def list_finished_games(self):
        return self._query(
            "SELECT * FROM games WHERE status = ? ORDER BY start_time, game_id",
            (STATUS_FINISHED,),
        )

    def get_unfinished_games(self):
        return self._query(
            "SELECT * FROM games WHERE status = ? ORDER BY game_id",
            (STATUS_ONGOING,),
        )

    # ---------------------------------------------------------------- logs
    def log_operation(self, game_id, operation, detail=""):
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO operation_log (game_id, operation, detail, timestamp) "
                "VALUES (?, ?, ?, ?)",
                (game_id, operation, detail, int(time.time())),
            )

    def get_operation_logs(self, game_id=None):
        if game_id is None:
            return self._query("SELECT * FROM operation_log ORDER BY log_id")
        return self._query(
            "SELECT * FROM operation_log WHERE game_id = ? ORDER BY log_id",
            (game_id,),
        )

    # --------------------------------------------------------------- admin
    def clear_all(self):
        with self.transaction() as conn:
            for table in ("game_moves", "operation_log", "games", "players"):
                conn.execute(f"DELETE FROM {table}")
            conn.execute("DELETE FROM sqlite_sequence")
