"""SQLite persistence layer for players, battles, operation logs, snapshots and config."""

import contextlib
import json
import sqlite3
import time

GAME_TYPES = ("gomoku", "xiangqi")
KEY_MOVE_COUNT = 10

_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS players (
        player_id TEXT PRIMARY KEY,
        name TEXT NOT NULL UNIQUE,
        created_at REAL NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS games (
        game_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL,
        player1_id TEXT NOT NULL,
        player2_id TEXT NOT NULL,
        start_time REAL NOT NULL,
        end_time REAL,
        winner_id TEXT,
        total_moves INTEGER NOT NULL DEFAULT 0,
        move_sequence TEXT NOT NULL DEFAULT '',
        key_move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'in_progress'
    )""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        operation_type TEXT NOT NULL,
        timestamp REAL NOT NULL,
        detail TEXT NOT NULL DEFAULT ''
    )""",
    """CREATE TABLE IF NOT EXISTS battle_snapshots (
        game_id INTEGER PRIMARY KEY,
        state TEXT NOT NULL,
        saved_at REAL NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS system_config (
        config_key TEXT PRIMARY KEY,
        config_value TEXT NOT NULL
    )""",
)

_DATA_TABLES = ("operation_logs", "battle_snapshots", "games", "players", "system_config")


def _normalize_moves(move_sequence):
    if move_sequence is None:
        return []
    if isinstance(move_sequence, str):
        return move_sequence.split()
    return [str(move) for move in move_sequence]


def _decode_state(text):
    try:
        value = json.loads(text)
    except (TypeError, ValueError):
        return None
    return value if isinstance(value, dict) else None


class DatabaseManager:
    """Thin wrapper over sqlite3 with automatic schema creation and transactions."""

    def __init__(self, db_path):
        self.db_path = db_path
        self._conn = sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row
        self._create_tables()

    def close(self):
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    # ------------------------------------------------------------ internals
    def _create_tables(self):
        with self.transaction() as conn:
            for statement in _SCHEMA:
                conn.execute(statement)

    @contextlib.contextmanager
    def transaction(self):
        if self._conn is None:
            raise RuntimeError("数据库连接已关闭")
        try:
            yield self._conn
            self._conn.commit()
        except Exception:
            self._conn.rollback()
            raise

    def _query(self, sql, params=()):
        with self.transaction() as conn:
            return [dict(row) for row in conn.execute(sql, params).fetchall()]

    def _query_one(self, sql, params=()):
        rows = self._query(sql, params)
        return rows[0] if rows else None

    def _write(self, sql, params=()):
        with self.transaction() as conn:
            return conn.execute(sql, params).lastrowid

    def _write_count(self, sql, params=()):
        with self.transaction() as conn:
            return conn.execute(sql, params).rowcount

    # -------------------------------------------------------------- players
    def add_player(self, player_id, name, created_at):
        self._write(
            "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
            (player_id, name, created_at),
        )

    def get_player(self, player_id):
        return self._query_one("SELECT * FROM players WHERE player_id = ?", (player_id,))

    def get_player_by_name(self, name):
        return self._query_one("SELECT * FROM players WHERE name = ?", (name,))

    def list_players(self):
        return self._query("SELECT * FROM players ORDER BY created_at, name")

    def delete_player(self, player_id):
        return self._write_count("DELETE FROM players WHERE player_id = ?", (player_id,)) > 0

    # ---------------------------------------------------------------- games
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        return self._write(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, status) "
            "VALUES (?, ?, ?, ?, 'in_progress')",
            (game_type, player1_id, player2_id, start_time),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        moves = _normalize_moves(move_sequence)
        self._write(
            "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, move_sequence = ?, "
            "key_move_sequence = ?, status = 'finished' WHERE game_id = ?",
            (winner_id, end_time, int(total_moves), " ".join(moves),
             " ".join(moves[:KEY_MOVE_COUNT]), game_id),
        )

    def get_game(self, game_id):
        return self._query_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def list_games(self, status=None, game_type=None):
        clauses = []
        params = []
        if status:
            clauses.append("status = ?")
            params.append(status)
        if game_type:
            clauses.append("game_type = ?")
            params.append(game_type)
        sql = "SELECT * FROM games"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY start_time, game_id"
        return self._query(sql, tuple(params))

    def set_game_status(self, game_id, status):
        self._write("UPDATE games SET status = ? WHERE game_id = ?", (status, game_id))

    # ------------------------------------------------------ operation logs
    def add_operation_log(self, game_id, operation_type, detail="", timestamp=None):
        ts = time.time() if timestamp is None else timestamp
        self._write(
            "INSERT INTO operation_logs (game_id, operation_type, timestamp, detail) VALUES (?, ?, ?, ?)",
            (game_id, operation_type, ts, detail),
        )

    def list_operation_logs(self, game_id):
        return self._query(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    # ------------------------------------------------- snapshots / recovery
    def save_snapshot(self, game_id, state):
        payload = json.dumps(state, ensure_ascii=False)
        self._write(
            "INSERT OR REPLACE INTO battle_snapshots (game_id, state, saved_at) VALUES (?, ?, ?)",
            (game_id, payload, time.time()),
        )

    def load_snapshot(self, game_id):
        row = self._query_one("SELECT state FROM battle_snapshots WHERE game_id = ?", (game_id,))
        if row is None:
            return None
        return _decode_state(row["state"])

    def delete_snapshot(self, game_id):
        self._write("DELETE FROM battle_snapshots WHERE game_id = ?", (game_id,))

    def list_unfinished_games(self):
        rows = self._query(
            "SELECT g.*, s.state AS state FROM games g "
            "JOIN battle_snapshots s ON g.game_id = s.game_id "
            "WHERE g.status = 'in_progress' ORDER BY g.start_time, g.game_id"
        )
        for row in rows:
            row["snapshot"] = _decode_state(row.pop("state")) or {}
        return rows

    # --------------------------------------------------------------- config
    def get_config_value(self, key, default=None):
        row = self._query_one("SELECT config_value FROM system_config WHERE config_key = ?", (key,))
        return row["config_value"] if row else default

    def set_config_value(self, key, value):
        self._write(
            "INSERT OR REPLACE INTO system_config (config_key, config_value) VALUES (?, ?)",
            (key, str(value)),
        )

    def clear_all(self):
        with self.transaction() as conn:
            for table in _DATA_TABLES:
                conn.execute(f"DELETE FROM {table}")
