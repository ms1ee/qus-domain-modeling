"""SQLite persistence layer: players, battles, moves, operation logs and system state."""

import sqlite3
import time
from contextlib import contextmanager

VALID_GAME_TYPES = ("gomoku", "xiangqi")
KEY_MOVE_COUNT = 10

_SCHEMA = [
    """CREATE TABLE IF NOT EXISTS players (
        player_id TEXT PRIMARY KEY,
        name TEXT NOT NULL UNIQUE,
        created_at REAL NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS games (
        game_id INTEGER PRIMARY KEY AUTOINCREMENT,
        battle_id TEXT,
        game_type TEXT NOT NULL,
        player1_id TEXT NOT NULL,
        player2_id TEXT NOT NULL,
        start_time REAL NOT NULL,
        end_time REAL,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id TEXT,
        result TEXT,
        key_move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL,
        last_cached_move_number INTEGER NOT NULL DEFAULT 0,
        is_unfinished INTEGER NOT NULL DEFAULT 1,
        created_at REAL NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS moves (
        game_id INTEGER NOT NULL,
        move_number INTEGER NOT NULL,
        notation TEXT NOT NULL,
        timestamp REAL NOT NULL,
        PRIMARY KEY (game_id, move_number))""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        operation TEXT NOT NULL,
        description TEXT NOT NULL,
        timestamp REAL NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS system_state (
        key TEXT PRIMARY KEY,
        value TEXT)""",
]


class DatabaseManager:
    """Wraps a SQLite connection and exposes the persistence operations used by the system."""

    def __init__(self, db_path):
        self.db_path = db_path
        self._conn = sqlite3.connect(db_path, check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        self._create_tables()

    # ----- infrastructure ----------------------------------------------
    def _create_tables(self):
        for statement in _SCHEMA:
            self._conn.execute(statement)

    @contextmanager
    def transaction(self):
        cursor = self._conn.cursor()
        cursor.execute("BEGIN")
        try:
            yield cursor
        except BaseException:
            self._conn.execute("ROLLBACK")
            raise
        else:
            self._conn.execute("COMMIT")
        finally:
            cursor.close()

    def close(self):
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def _query(self, sql, params=()):
        return [dict(row) for row in self._conn.execute(sql, params).fetchall()]

    def _query_one(self, sql, params=()):
        row = self._conn.execute(sql, params).fetchone()
        return dict(row) if row is not None else None

    # ----- battles -----------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in VALID_GAME_TYPES:
            raise ValueError("unsupported game type: %s" % game_type)
        now = time.time()
        with self.transaction() as cur:
            cur.execute(
                "INSERT INTO games (game_type, player1_id, player2_id, start_time, total_moves, "
                "status, last_cached_move_number, is_unfinished, created_at) "
                "VALUES (?, ?, ?, ?, 0, 'in_progress', 0, 1, ?)",
                (game_type, player1_id, player2_id, float(start_time), now),
            )
            game_id = cur.lastrowid
            cur.execute(
                "UPDATE games SET battle_id = ? WHERE game_id = ?",
                ("B%06d" % game_id, game_id),
            )
        return game_id

    def cache_moves(self, game_id, moves):
        """moves: iterable of (move_number, notation, timestamp)."""
        moves = list(moves)
        if not moves:
            return
        last_number = max(item[0] for item in moves)
        with self.transaction() as cur:
            cur.executemany(
                "INSERT OR REPLACE INTO moves (game_id, move_number, notation, timestamp) "
                "VALUES (?, ?, ?, ?)",
                [(game_id, n, notation, float(ts)) for n, notation, ts in moves],
            )
            cur.execute(
                "UPDATE games SET last_cached_move_number = ? WHERE game_id = ?",
                (last_number, game_id),
            )

    def truncate_moves(self, game_id, keep_count):
        with self.transaction() as cur:
            cur.execute(
                "DELETE FROM moves WHERE game_id = ? AND move_number > ?",
                (game_id, keep_count),
            )
            cur.execute(
                "UPDATE games SET last_cached_move_number = MIN(last_cached_move_number, ?) "
                "WHERE game_id = ?",
                (keep_count, game_id),
            )

    def mark_unfinished(self, game_id, total_moves):
        with self.transaction() as cur:
            cur.execute(
                "UPDATE games SET total_moves = ?, status = 'unfinished', is_unfinished = 1 "
                "WHERE game_id = ?",
                (int(total_moves), game_id),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence, result=None):
        if isinstance(move_sequence, (list, tuple)):
            notations = [str(item) for item in move_sequence]
        else:
            notations = str(move_sequence or "").split()
        if result is None:
            result = "win" if winner_id else "draw"
        key_sequence = " ".join(notations[:KEY_MOVE_COUNT])
        with self.transaction() as cur:
            cur.execute(
                "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, result = ?, "
                "key_move_sequence = ?, status = 'finished', is_unfinished = 0, "
                "last_cached_move_number = ? WHERE game_id = ?",
                (
                    winner_id,
                    float(end_time),
                    int(total_moves),
                    result,
                    key_sequence,
                    len(notations),
                    game_id,
                ),
            )
            cur.executemany(
                "INSERT OR IGNORE INTO moves (game_id, move_number, notation, timestamp) "
                "VALUES (?, ?, ?, ?)",
                [(game_id, i, notation, float(end_time)) for i, notation in enumerate(notations, 1)],
            )

    def log_operation(self, game_id, operation, description, timestamp=None):
        ts = time.time() if timestamp is None else float(timestamp)
        with self.transaction() as cur:
            cur.execute(
                "INSERT INTO operation_logs (game_id, operation, description, timestamp) "
                "VALUES (?, ?, ?, ?)",
                (game_id, operation, description, ts),
            )

    def get_unfinished_game(self):
        return self._query_one(
            "SELECT * FROM games WHERE is_unfinished = 1 ORDER BY game_id DESC LIMIT 1"
        )

    def get_game(self, game_id):
        return self._query_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def list_games(self):
        return self._query("SELECT * FROM games ORDER BY game_id")

    def get_moves(self, game_id):
        rows = self._conn.execute(
            "SELECT move_number, notation, timestamp FROM moves WHERE game_id = ? "
            "ORDER BY move_number",
            (game_id,),
        ).fetchall()
        return [(row["move_number"], row["notation"], row["timestamp"]) for row in rows]

    def get_all_moves(self):
        result = {}
        rows = self._conn.execute(
            "SELECT game_id, notation FROM moves ORDER BY game_id, move_number"
        ).fetchall()
        for row in rows:
            result.setdefault(row["game_id"], []).append(row["notation"])
        return result

    def get_operation_logs(self, game_id):
        return self._query(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    # ----- players -----------------------------------------------------
    def add_player(self, player_id, name, created_at):
        try:
            self._conn.execute(
                "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
                (player_id, name, float(created_at)),
            )
        except sqlite3.IntegrityError:
            return False
        return True

    def remove_player(self, player_id):
        cur = self._conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cur.rowcount > 0

    def list_players(self):
        return self._query("SELECT * FROM players ORDER BY created_at, name")

    def get_player(self, player_id):
        return self._query_one("SELECT * FROM players WHERE player_id = ?", (player_id,))

    def count_players(self):
        row = self._query_one("SELECT COUNT(*) AS total FROM players")
        return int(row["total"]) if row else 0

    def player_name(self, player_id):
        row = self._query_one("SELECT name FROM players WHERE player_id = ?", (player_id,))
        return row["name"] if row else str(player_id)

    # ----- system state ------------------------------------------------
    def set_state(self, key, value):
        with self.transaction() as cur:
            cur.execute(
                "INSERT OR REPLACE INTO system_state (key, value) VALUES (?, ?)",
                (key, None if value is None else str(value)),
            )

    def get_state(self, key, default=None):
        row = self._query_one("SELECT value FROM system_state WHERE key = ?", (key,))
        if row is None or row["value"] is None:
            return default
        return row["value"]

    # ----- maintenance -------------------------------------------------
    def clear_all_data(self):
        with self.transaction() as cur:
            for table in ("moves", "operation_logs", "games", "players", "system_state"):
                cur.execute("DELETE FROM %s" % table)
