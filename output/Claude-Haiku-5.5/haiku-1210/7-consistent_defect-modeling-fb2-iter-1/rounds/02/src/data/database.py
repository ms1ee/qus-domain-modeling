"""SQLite persistence layer for players, battles, moves, operation logs and system state."""
import os
import sqlite3
import uuid
from contextlib import contextmanager

KEY_MOVE_COUNT = 12

SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS players (
        player_id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        created_at REAL NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS games (
        game_id INTEGER PRIMARY KEY AUTOINCREMENT,
        battle_id TEXT NOT NULL UNIQUE,
        game_type TEXT NOT NULL,
        player1_id TEXT NOT NULL,
        player2_id TEXT NOT NULL,
        start_time REAL NOT NULL,
        end_time REAL,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id TEXT,
        result TEXT,
        key_move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'ongoing')""",
    """CREATE TABLE IF NOT EXISTS moves (
        move_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        seq INTEGER NOT NULL,
        move_text TEXT NOT NULL,
        timestamp REAL NOT NULL,
        is_undone INTEGER NOT NULL DEFAULT 0,
        UNIQUE(game_id, seq))""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER,
        operation_type TEXT NOT NULL,
        timestamp REAL NOT NULL,
        detail TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS system_state (
        key TEXT PRIMARY KEY,
        value TEXT)""",
)


class DatabaseManager:
    """Owns the SQLite connection and exposes CRUD helpers for the whole system."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        with self.transaction() as cur:
            for statement in SCHEMA_STATEMENTS:
                cur.execute(statement)

    @contextmanager
    def transaction(self):
        """Run a block inside a transaction; commit on success, roll back on error."""
        cur = self.conn.cursor()
        try:
            yield cur
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise
        finally:
            cur.close()

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def _query(self, sql, params=()):
        return self.conn.execute(sql, params).fetchall()

    def _query_one(self, sql, params=()):
        return self.conn.execute(sql, params).fetchone()

    # ----- players -----
    def insert_player(self, player_id, name, created_at):
        with self.transaction() as cur:
            cur.execute(
                "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
                (player_id, name, created_at),
            )

    def get_player(self, player_id):
        return self._query_one("SELECT * FROM players WHERE player_id = ?", (player_id,))

    def list_players(self):
        return self._query("SELECT * FROM players ORDER BY created_at, rowid")

    def count_players(self):
        return self._query_one("SELECT COUNT(*) AS n FROM players")["n"]

    def delete_player(self, player_id):
        with self.transaction() as cur:
            cur.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cur.rowcount > 0

    # ----- games (battles) -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        battle_id = uuid.uuid4().hex[:12].upper()
        with self.transaction() as cur:
            cur.execute(
                """INSERT INTO games (battle_id, game_type, player1_id, player2_id, start_time, status)
                   VALUES (?, ?, ?, ?, ?, 'ongoing')""",
                (battle_id, game_type, player1_id, player2_id, start_time),
            )
            return cur.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        if isinstance(move_sequence, (list, tuple)):
            tokens = [str(item) for item in move_sequence]
        else:
            tokens = str(move_sequence or "").split()
        key_sequence = " ".join(tokens[:KEY_MOVE_COUNT])
        result = "win" if winner_id else "draw"
        with self.transaction() as cur:
            cur.execute(
                """UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, result = ?,
                   key_move_sequence = ?, status = 'finished' WHERE game_id = ?""",
                (winner_id, end_time, total_moves, result, key_sequence, game_id),
            )

    def get_game(self, game_id):
        return self._query_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def list_games(self, status=None, game_type=None):
        sql = "SELECT * FROM games WHERE 1=1"
        params = []
        if status:
            sql += " AND status = ?"
            params.append(status)
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        sql += " ORDER BY start_time DESC, game_id DESC"
        return self._query(sql, params)

    # ----- moves -----
    def append_moves(self, game_id, entries):
        """entries: iterable of (seq, move_text, timestamp)."""
        entries = list(entries)
        if not entries:
            return
        with self.transaction() as cur:
            cur.executemany(
                """INSERT OR REPLACE INTO moves (game_id, seq, move_text, timestamp, is_undone)
                   VALUES (?, ?, ?, ?, 0)""",
                [(game_id, seq, text, ts) for seq, text, ts in entries],
            )

    def mark_move_undone(self, game_id, seq):
        with self.transaction() as cur:
            cur.execute(
                "UPDATE moves SET is_undone = 1 WHERE game_id = ? AND seq = ?",
                (game_id, seq),
            )

    def get_moves(self, game_id, include_undone=False):
        sql = "SELECT * FROM moves WHERE game_id = ?"
        if not include_undone:
            sql += " AND is_undone = 0"
        sql += " ORDER BY seq"
        return self._query(sql, (game_id,))

    def get_finished_move_lists(self, game_type=None):
        """Return {game_id: [move_text, ...]} for finished games (active moves only)."""
        sql = """SELECT m.game_id AS game_id, m.move_text AS move_text
                 FROM moves m JOIN games g ON g.game_id = m.game_id
                 WHERE g.status = 'finished' AND m.is_undone = 0"""
        params = []
        if game_type:
            sql += " AND g.game_type = ?"
            params.append(game_type)
        sql += " ORDER BY m.game_id, m.seq"
        result = {}
        for row in self._query(sql, params):
            result.setdefault(row["game_id"], []).append(row["move_text"])
        return result

    # ----- operation logs -----
    def add_operation_log(self, game_id, operation_type, timestamp, detail=""):
        with self.transaction() as cur:
            cur.execute(
                """INSERT INTO operation_logs (game_id, operation_type, timestamp, detail)
                   VALUES (?, ?, ?, ?)""",
                (game_id, operation_type, timestamp, detail),
            )

    def list_operation_logs(self, game_id):
        return self._query(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    # ----- system state -----
    def set_state(self, key, value):
        with self.transaction() as cur:
            cur.execute(
                "INSERT OR REPLACE INTO system_state (key, value) VALUES (?, ?)",
                (key, str(value)),
            )

    def get_state(self, key, default=None):
        row = self._query_one("SELECT value FROM system_state WHERE key = ?", (key,))
        return row["value"] if row is not None else default

    # ----- maintenance -----
    def clear_all(self):
        with self.transaction() as cur:
            for table in ("players", "games", "moves", "operation_logs", "system_state"):
                cur.execute(f"DELETE FROM {table}")
