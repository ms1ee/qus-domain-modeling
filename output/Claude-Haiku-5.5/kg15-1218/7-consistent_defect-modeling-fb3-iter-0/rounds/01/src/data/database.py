"""SQLite persistence layer for players, battles, moves and operation logs."""

import os
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")
KEY_HEAD_MOVES = 6
KEY_TAIL_MOVES = 3

SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS players (
        player_id TEXT PRIMARY KEY,
        name TEXT NOT NULL UNIQUE,
        level INTEGER NOT NULL DEFAULT 1,
        created_at REAL NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS games (
        game_id TEXT PRIMARY KEY,
        game_type TEXT NOT NULL,
        player1_id TEXT NOT NULL,
        player2_id TEXT NOT NULL,
        start_time REAL NOT NULL,
        end_time REAL,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id TEXT,
        result TEXT,
        key_move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'ongoing',
        created_at REAL NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS moves (
        game_id TEXT NOT NULL,
        move_number INTEGER NOT NULL,
        player_id TEXT NOT NULL,
        coordinate TEXT NOT NULL,
        PRIMARY KEY (game_id, move_number)
    )""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id TEXT,
        operation_type TEXT NOT NULL,
        timestamp REAL NOT NULL,
        detail TEXT NOT NULL DEFAULT ''
    )""",
    "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
)


class DatabaseManager:
    """Thin transactional wrapper around an SQLite database."""

    def __init__(self, db_path):
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(self.db_path))
            os.makedirs(directory, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._create_tables()

    # ------------------------------------------------------------------ infra
    def close(self):
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None

    @contextmanager
    def _transaction(self):
        with self._lock:
            cursor = self._conn.cursor()
            try:
                yield cursor
                self._conn.commit()
            except BaseException:
                self._conn.rollback()
                raise

    def _create_tables(self):
        with self._transaction() as cursor:
            for statement in SCHEMA_STATEMENTS:
                cursor.execute(statement)

    def _fetch_all(self, sql, params=()):
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
            return [dict(row) for row in rows]

    def _fetch_one(self, sql, params=()):
        rows = self._fetch_all(sql, params)
        return rows[0] if rows else None

    @staticmethod
    def make_key_sequence(tokens):
        tokens = list(tokens)
        if len(tokens) <= KEY_HEAD_MOVES + KEY_TAIL_MOVES:
            return " ".join(tokens)
        head = " ".join(tokens[:KEY_HEAD_MOVES])
        tail = " ".join(tokens[-KEY_TAIL_MOVES:])
        return f"{head} ... {tail}"

    # ---------------------------------------------------------------- players
    def insert_player(self, player_id, name, level=1, created_at=None):
        timestamp = time.time() if created_at is None else float(created_at)
        with self._transaction() as cursor:
            cursor.execute(
                "INSERT INTO players (player_id, name, level, created_at) VALUES (?, ?, ?, ?)",
                (str(player_id), str(name), int(level), timestamp),
            )

    def get_player(self, player_id):
        return self._fetch_one("SELECT * FROM players WHERE player_id = ?", (str(player_id),))

    def find_player_by_name(self, name):
        return self._fetch_one("SELECT * FROM players WHERE name = ?", (str(name),))

    def list_players(self):
        return self._fetch_all("SELECT * FROM players ORDER BY created_at, player_id")

    def count_players(self):
        row = self._fetch_one("SELECT COUNT(*) AS n FROM players")
        return int(row["n"]) if row else 0

    def delete_player(self, player_id):
        with self._transaction() as cursor:
            cursor.execute("DELETE FROM players WHERE player_id = ?", (str(player_id),))
            deleted = cursor.rowcount > 0
        return deleted

    # ------------------------------------------------------------------ games
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        game_id = "G" + uuid.uuid4().hex[:12]
        with self._transaction() as cursor:
            cursor.execute(
                """INSERT INTO games (game_id, game_type, player1_id, player2_id, start_time,
                       end_time, total_moves, winner_id, result, key_move_sequence, status, created_at)
                   VALUES (?, ?, ?, ?, ?, NULL, 0, NULL, NULL, '', 'ongoing', ?)""",
                (game_id, game_type, str(player1_id), str(player2_id), float(start_time), time.time()),
            )
        return game_id

    def save_moves(self, game_id, entries):
        """Replace the stored move list of a game. entries: list of (player_id, coordinate)."""
        entries = list(entries)
        tokens = [coordinate for _, coordinate in entries]
        with self._transaction() as cursor:
            cursor.execute("DELETE FROM moves WHERE game_id = ?", (game_id,))
            cursor.executemany(
                "INSERT INTO moves (game_id, move_number, player_id, coordinate) VALUES (?, ?, ?, ?)",
                [(game_id, index + 1, pid, coord) for index, (pid, coord) in enumerate(entries)],
            )
            cursor.execute(
                "UPDATE games SET total_moves = ?, key_move_sequence = ? WHERE game_id = ?",
                (len(entries), self.make_key_sequence(tokens), game_id),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        if isinstance(move_sequence, str):
            tokens = move_sequence.split()
        else:
            tokens = list(move_sequence)
        result = "win" if winner_id else "draw"
        with self._transaction() as cursor:
            cursor.execute(
                """UPDATE games SET winner_id = ?, result = ?, end_time = ?, total_moves = ?,
                       key_move_sequence = ?, status = 'finished'
                   WHERE game_id = ?""",
                (winner_id, result, float(end_time), int(total_moves),
                 self.make_key_sequence(tokens), game_id),
            )

    def get_game(self, game_id):
        return self._fetch_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def list_games(self):
        return self._fetch_all("SELECT * FROM games ORDER BY start_time DESC, game_id")

    def get_unfinished_games(self):
        return self._fetch_all(
            "SELECT * FROM games WHERE status = 'ongoing' ORDER BY start_time, game_id"
        )

    def get_finished_games(self, game_type=None):
        if game_type:
            return self._fetch_all(
                "SELECT * FROM games WHERE status = 'finished' AND game_type = ? ORDER BY start_time",
                (game_type,),
            )
        return self._fetch_all("SELECT * FROM games WHERE status = 'finished' ORDER BY start_time")

    def get_game_start_times(self):
        return self._fetch_all("SELECT start_time, player1_id, player2_id FROM games")

    def get_moves(self, game_id):
        return self._fetch_all(
            "SELECT move_number, player_id, coordinate FROM moves WHERE game_id = ? ORDER BY move_number",
            (game_id,),
        )

    def get_move_sequences(self, game_type=None, finished_only=False):
        """Return list of (game_id, game_type, [coordinates in order])."""
        sql = (
            "SELECT g.game_id AS game_id, g.game_type AS game_type, m.move_number AS move_number, "
            "m.coordinate AS coordinate FROM moves m JOIN games g ON g.game_id = m.game_id WHERE 1 = 1"
        )
        params = []
        if game_type:
            sql += " AND g.game_type = ?"
            params.append(game_type)
        if finished_only:
            sql += " AND g.status = 'finished'"
        sql += " ORDER BY g.game_id, m.move_number"
        rows = self._fetch_all(sql, tuple(params))
        sequences = {}
        for row in rows:
            entry = sequences.setdefault(row["game_id"], (row["game_type"], []))
            entry[1].append(row["coordinate"])
        return [(gid, gtype, tokens) for gid, (gtype, tokens) in sequences.items()]

    # ------------------------------------------------------------------- logs
    def log_operation(self, game_id, operation_type, detail=""):
        with self._transaction() as cursor:
            cursor.execute(
                "INSERT INTO operation_logs (game_id, operation_type, timestamp, detail) VALUES (?, ?, ?, ?)",
                (game_id, operation_type, time.time(), str(detail)),
            )

    def get_operation_logs(self, game_id):
        return self._fetch_all(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    # ------------------------------------------------------------------ admin
    def clear_all_data(self):
        with self._transaction() as cursor:
            cursor.execute("DELETE FROM moves")
            cursor.execute("DELETE FROM operation_logs")
            cursor.execute("DELETE FROM games")
            cursor.execute("DELETE FROM players")
