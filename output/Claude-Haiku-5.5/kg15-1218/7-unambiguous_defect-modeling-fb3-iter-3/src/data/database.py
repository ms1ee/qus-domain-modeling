"""SQLite persistence layer: players, battle records, recovery cache, logs and system state."""

import os
import sqlite3
import threading
import time
from contextlib import contextmanager
from datetime import datetime

VALID_GAME_TYPES = ("gomoku", "xiangqi")
DEFAULT_FLUSH_INTERVAL = 5

SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS players (
        player_id TEXT PRIMARY KEY,
        name TEXT NOT NULL UNIQUE,
        created_at REAL NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS battles (
        battle_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL,
        player1_id TEXT NOT NULL,
        player2_id TEXT NOT NULL,
        start_time REAL NOT NULL,
        end_time REAL,
        total_moves INTEGER NOT NULL DEFAULT 0,
        victory_result TEXT,
        key_move_sequence TEXT NOT NULL DEFAULT '',
        winner_id TEXT,
        status TEXT NOT NULL DEFAULT 'ongoing',
        created_at REAL NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS battle_moves (
        battle_id INTEGER NOT NULL,
        move_number INTEGER NOT NULL,
        notation TEXT NOT NULL,
        PRIMARY KEY (battle_id, move_number))""",
    """CREATE TABLE IF NOT EXISTS recovery_cache (
        battle_id INTEGER PRIMARY KEY,
        last_flushed_move_number INTEGER NOT NULL DEFAULT 0,
        flush_interval INTEGER NOT NULL DEFAULT 5)""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        battle_id INTEGER,
        action TEXT NOT NULL,
        timestamp REAL NOT NULL,
        details TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS system_state (
        key TEXT PRIMARY KEY,
        value TEXT)""",
)

CLEARABLE_TABLES = (
    "battle_moves",
    "recovery_cache",
    "operation_logs",
    "battles",
    "players",
    "system_state",
)

BATTLE_SELECT = """
    SELECT b.*,
           p1.name AS player1_name,
           p2.name AS player2_name,
           w.name AS winner_name
    FROM battles b
    LEFT JOIN players p1 ON p1.player_id = b.player1_id
    LEFT JOIN players p2 ON p2.player_id = b.player2_id
    LEFT JOIN players w ON w.player_id = b.winner_id
"""


def _to_timestamp(value):
    """Accept Unix timestamps, datetime objects or numeric strings."""
    if value is None:
        return time.time()
    if isinstance(value, datetime):
        return value.timestamp()
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return datetime.fromisoformat(value).timestamp()
    return float(value)


def _normalize_sequence(move_sequence):
    if move_sequence is None:
        return ""
    if isinstance(move_sequence, (list, tuple)):
        return ";".join(str(m) for m in move_sequence)
    return str(move_sequence)


class DatabaseManager:
    """Thin transactional wrapper around a SQLite database."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._create_tables()

    # ------------------------------------------------------------ core
    def _create_tables(self):
        with self._transaction() as cur:
            for statement in SCHEMA_STATEMENTS:
                cur.execute(statement)

    @contextmanager
    def _transaction(self):
        """Run a block inside a transaction: commit on success, rollback on error."""
        with self._lock:
            cursor = self._conn.cursor()
            try:
                yield cursor
                self._conn.commit()
            except BaseException:
                self._conn.rollback()
                raise
            finally:
                cursor.close()

    def _fetch_all(self, sql, params=()):
        with self._lock:
            cursor = self._conn.execute(sql, params)
            rows = [dict(row) for row in cursor.fetchall()]
            cursor.close()
        return rows

    def _fetch_one(self, sql, params=()):
        rows = self._fetch_all(sql, params)
        return rows[0] if rows else None

    def close(self):
        with self._lock:
            self._conn.close()

    # --------------------------------------------------------------- players
    def create_player(self, player_id, name, created_at):
        with self._transaction() as cur:
            cur.execute(
                "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
                (player_id, name, created_at),
            )

    def get_player(self, player_id):
        return self._fetch_one("SELECT * FROM players WHERE player_id = ?", (player_id,))

    def list_players(self):
        return self._fetch_all("SELECT * FROM players ORDER BY created_at, player_id")

    def count_players(self):
        return self._fetch_one("SELECT COUNT(*) AS n FROM players")["n"]

    def player_name_exists(self, name):
        return self._fetch_one("SELECT 1 AS x FROM players WHERE name = ?", (name,)) is not None

    def delete_player(self, player_id):
        with self._transaction() as cur:
            cur.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            deleted = cur.rowcount > 0
        return deleted

    def _resolve_player_id(self, identifier):
        """Return the player_id for an id or a name; unknown values are returned unchanged."""
        if identifier is None:
            return None
        if self.get_player(identifier) is not None:
            return identifier
        row = self._fetch_one("SELECT player_id FROM players WHERE name = ?", (str(identifier),))
        return row["player_id"] if row else identifier

    # --------------------------------------------------------------- battles
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Insert a new ongoing battle and return its integer game id."""
        game_type = str(game_type).strip().lower()
        if game_type not in VALID_GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        player1_id = self._resolve_player_id(player1_id)
        player2_id = self._resolve_player_id(player2_id)
        start_time = _to_timestamp(start_time)
        now = time.time()
        with self._transaction() as cur:
            cur.execute(
                """INSERT INTO battles (game_type, player1_id, player2_id, start_time,
                   status, created_at) VALUES (?, ?, ?, ?, 'ongoing', ?)""",
                (game_type, player1_id, player2_id, start_time, now),
            )
            game_id = cur.lastrowid
            cur.execute(
                """INSERT INTO recovery_cache (battle_id, last_flushed_move_number, flush_interval)
                   VALUES (?, 0, ?)""",
                (game_id, DEFAULT_FLUSH_INTERVAL),
            )
        return game_id

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence, victory_result=None):
        """Mark a battle finished and store its result and key move sequence."""
        winner_id = None if winner_id in (None, "") else self._resolve_player_id(winner_id)
        if victory_result is None:
            victory_result = "draw" if winner_id is None else "win"
        end_time = time.time() if end_time is None else _to_timestamp(end_time)
        total_moves = int(total_moves or 0)
        move_sequence = _normalize_sequence(move_sequence)
        with self._transaction() as cur:
            cur.execute(
                """UPDATE battles SET end_time = ?, total_moves = ?, key_move_sequence = ?,
                   winner_id = ?, victory_result = ?, status = 'finished'
                   WHERE battle_id = ?""",
                (end_time, total_moves, move_sequence, winner_id, victory_result, game_id),
            )
            cur.execute("DELETE FROM battle_moves WHERE battle_id = ?", (game_id,))

    def update_status(self, game_id, status):
        with self._transaction() as cur:
            cur.execute("UPDATE battles SET status = ? WHERE battle_id = ?", (status, game_id))

    def get_battle(self, game_id):
        return self._fetch_one(BATTLE_SELECT + " WHERE b.battle_id = ?", (game_id,))

    def list_battles(self):
        return self._fetch_all(BATTLE_SELECT + " ORDER BY b.battle_id")

    def list_finished_battles(self):
        return self._fetch_all(BATTLE_SELECT + " WHERE b.status = 'finished' ORDER BY b.battle_id")

    def list_unfinished_battles(self):
        return self._fetch_all(BATTLE_SELECT + " WHERE b.status = 'ongoing' ORDER BY b.start_time DESC")

    # ------------------------------------------------------- recovery cache
    def save_move_batch(self, game_id, batch):
        """Persist a batch of (move_number, notation) pairs."""
        if not batch:
            return
        last_number = max(number for number, _ in batch)
        with self._transaction() as cur:
            cur.executemany(
                "INSERT OR REPLACE INTO battle_moves (battle_id, move_number, notation) VALUES (?, ?, ?)",
                [(game_id, number, notation) for number, notation in batch],
            )
            cur.execute(
                "UPDATE recovery_cache SET last_flushed_move_number = ? WHERE battle_id = ?",
                (last_number, game_id),
            )

    def truncate_moves(self, game_id, keep_count):
        """Delete cached moves beyond keep_count (used after undo)."""
        with self._transaction() as cur:
            cur.execute(
                "DELETE FROM battle_moves WHERE battle_id = ? AND move_number > ?",
                (game_id, keep_count),
            )
            cur.execute(
                """UPDATE recovery_cache SET last_flushed_move_number =
                   MIN(last_flushed_move_number, ?) WHERE battle_id = ?""",
                (keep_count, game_id),
            )

    def get_cached_moves(self, game_id):
        rows = self._fetch_all(
            "SELECT notation FROM battle_moves WHERE battle_id = ? ORDER BY move_number",
            (game_id,),
        )
        return [row["notation"] for row in rows]

    def get_last_flushed(self, game_id):
        row = self._fetch_one(
            "SELECT last_flushed_move_number FROM recovery_cache WHERE battle_id = ?",
            (game_id,),
        )
        return row["last_flushed_move_number"] if row else 0

    # ----------------------------------------------------------------- logs
    def add_operation_log(self, battle_id, action, details=""):
        with self._transaction() as cur:
            cur.execute(
                "INSERT INTO operation_logs (battle_id, action, timestamp, details) VALUES (?, ?, ?, ?)",
                (battle_id, action, time.time(), details),
            )

    def get_operation_logs(self, battle_id):
        return self._fetch_all(
            "SELECT * FROM operation_logs WHERE battle_id = ? ORDER BY log_id",
            (battle_id,),
        )

    # ---------------------------------------------------------- system state
    def set_state(self, key, value):
        with self._transaction() as cur:
            cur.execute(
                "INSERT OR REPLACE INTO system_state (key, value) VALUES (?, ?)",
                (key, None if value is None else str(value)),
            )

    def get_state(self, key, default=None):
        row = self._fetch_one("SELECT value FROM system_state WHERE key = ?", (key,))
        if row is None or row["value"] is None:
            return default
        return row["value"]

    # ---------------------------------------------------------------- admin
    def clear_all_data(self):
        """Delete every row from every table."""
        with self._transaction() as cur:
            for table in CLEARABLE_TABLES:
                cur.execute(f"DELETE FROM {table}")
