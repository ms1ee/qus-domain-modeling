"""SQLite data access layer for players, battle records and operation logs."""

import sqlite3
import threading
import time
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")
CACHE_FLUSH_INTERVAL = 5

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
        game_type TEXT NOT NULL,
        player1_id INTEGER NOT NULL,
        player2_id INTEGER NOT NULL,
        start_time INTEGER NOT NULL,
        end_time INTEGER,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id INTEGER,
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'ongoing',
        last_updated INTEGER
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        op_type TEXT NOT NULL,
        detail TEXT NOT NULL DEFAULT '',
        created_at INTEGER NOT NULL
    )
    """,
)


def _split_moves(sequence):
    return sequence.split() if sequence else []


class DatabaseManager:
    """Owns the SQLite connection, schema, move cache and transactions."""

    def __init__(self, db_path):
        self.db_path = db_path
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._move_cache = {}   # game_id -> list of move tokens
        self._pending = {}      # game_id -> number of unflushed moves
        self._closed = False
        self._create_tables()

    # ------------------------------------------------------------------ #
    # Infrastructure
    # ------------------------------------------------------------------ #
    @contextmanager
    def _transaction(self):
        with self._lock:
            try:
                yield self._conn
                self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise

    def _query(self, sql, params=()):
        with self._lock:
            cur = self._conn.execute(sql, params)
            return [dict(row) for row in cur.fetchall()]

    def _create_tables(self):
        with self._transaction() as conn:
            for stmt in _SCHEMA:
                conn.execute(stmt)

    def close(self):
        if self._closed:
            return
        with self._lock:
            self.flush_all()
            self._conn.close()
            self._closed = True

    # ------------------------------------------------------------------ #
    # Players
    # ------------------------------------------------------------------ #
    def insert_player(self, name, created_at=None):
        ts = int(time.time()) if created_at is None else created_at
        try:
            with self._transaction() as conn:
                cur = conn.execute(
                    "INSERT INTO players (name, created_at) VALUES (?, ?)", (name, ts))
                return cur.lastrowid
        except sqlite3.IntegrityError:
            return None

    def delete_player(self, player_id):
        with self._transaction() as conn:
            cur = conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cur.rowcount > 0

    def get_player(self, player_id):
        rows = self._query("SELECT * FROM players WHERE player_id = ?", (player_id,))
        return rows[0] if rows else None

    def list_players(self):
        return self._query("SELECT * FROM players ORDER BY player_id")

    def count_players(self):
        rows = self._query("SELECT COUNT(*) AS n FROM players")
        return rows[0]["n"] if rows else 0

    # ------------------------------------------------------------------ #
    # Games
    # ------------------------------------------------------------------ #
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        with self._transaction() as conn:
            cur = conn.execute(
                """INSERT INTO games (game_type, player1_id, player2_id, start_time,
                       status, last_updated)
                   VALUES (?, ?, ?, ?, 'ongoing', ?)""",
                (game_type, player1_id, player2_id, start_time, int(time.time())),
            )
            game_id = cur.lastrowid
        with self._lock:
            self._move_cache[game_id] = []
            self._pending[game_id] = 0
        return game_id

    def _ensure_cache(self, game_id):
        if game_id not in self._move_cache:
            row = self.get_game(game_id)
            if row is None:
                raise KeyError(f"game {game_id} not found")
            self._move_cache[game_id] = _split_moves(row["move_sequence"])
            self._pending[game_id] = 0
        return self._move_cache[game_id]

    def _flush(self, game_id):
        if game_id not in self._move_cache:
            return
        moves = self._move_cache[game_id]
        with self._transaction() as conn:
            conn.execute(
                """UPDATE games SET move_sequence = ?, total_moves = ?, last_updated = ?
                   WHERE game_id = ?""",
                (" ".join(moves), len(moves), int(time.time()), game_id),
            )
        self._pending[game_id] = 0

    def record_move(self, game_id, token):
        """Cache a move; the cache is written to disk every CACHE_FLUSH_INTERVAL moves."""
        with self._lock:
            moves = self._ensure_cache(game_id)
            moves.append(token)
            self._pending[game_id] = self._pending.get(game_id, 0) + 1
            if self._pending[game_id] >= CACHE_FLUSH_INTERVAL:
                self._flush(game_id)

    def remove_last_move(self, game_id):
        """Remove the last cached move (undo) and persist immediately."""
        with self._lock:
            moves = self._ensure_cache(game_id)
            if not moves:
                return None
            token = moves.pop()
            self._flush(game_id)
            return token

    def get_moves(self, game_id):
        with self._lock:
            if game_id in self._move_cache:
                return list(self._move_cache[game_id])
            row = self.get_game(game_id)
            return _split_moves(row["move_sequence"]) if row else []

    def flush_game(self, game_id):
        with self._lock:
            if self._pending.get(game_id, 0) > 0:
                self._flush(game_id)

    def flush_all(self):
        with self._lock:
            for game_id in list(self._move_cache):
                if self._pending.get(game_id, 0) > 0:
                    self._flush(game_id)

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        if isinstance(move_sequence, (list, tuple)):
            sequence = " ".join(move_sequence)
        else:
            sequence = move_sequence or ""
        with self._lock:
            with self._transaction() as conn:
                conn.execute(
                    """UPDATE games SET status = 'finished', winner_id = ?, end_time = ?,
                           total_moves = ?, move_sequence = ?, last_updated = ?
                       WHERE game_id = ?""",
                    (winner_id, end_time, total_moves, sequence, int(time.time()), game_id),
                )
            self._move_cache.pop(game_id, None)
            self._pending.pop(game_id, None)

    def add_operation_log(self, game_id, op_type, detail=""):
        with self._transaction() as conn:
            conn.execute(
                """INSERT INTO operation_logs (game_id, op_type, detail, created_at)
                   VALUES (?, ?, ?, ?)""",
                (game_id, op_type, detail, int(time.time())),
            )

    def get_game(self, game_id):
        rows = self._query("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def query_games(self, game_type=None, status=None, since=None):
        sql = "SELECT * FROM games WHERE 1=1"
        params = []
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        if status:
            sql += " AND status = ?"
            params.append(status)
        if since is not None:
            sql += " AND start_time >= ?"
            params.append(since)
        sql += " ORDER BY start_time, game_id"
        return self._query(sql, params)

    def get_unfinished_games(self):
        return self.query_games(status="ongoing")

    def clear_all(self):
        with self._lock:
            with self._transaction() as conn:
                conn.execute("DELETE FROM operation_logs")
                conn.execute("DELETE FROM games")
                conn.execute("DELETE FROM players")
            self._move_cache.clear()
            self._pending.clear()
