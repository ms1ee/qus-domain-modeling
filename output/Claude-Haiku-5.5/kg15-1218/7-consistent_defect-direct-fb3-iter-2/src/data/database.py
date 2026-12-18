"""SQLite data layer: schema creation, transaction management and CRUD helpers."""

import os
import sqlite3
import time
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")
STATUS_ONGOING = "ongoing"
STATUS_FINISHED = "finished"
MAX_PLAYER_PROFILES = 10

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
        start_time REAL NOT NULL,
        end_time REAL,
        winner_id INTEGER,
        total_moves INTEGER NOT NULL DEFAULT 0,
        move_sequence TEXT NOT NULL DEFAULT '',
        key_moves TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'ongoing',
        created_at REAL NOT NULL,
        updated_at REAL NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS game_moves (
        game_id INTEGER NOT NULL REFERENCES games(game_id) ON DELETE CASCADE,
        move_index INTEGER NOT NULL,
        token TEXT NOT NULL,
        PRIMARY KEY (game_id, move_index)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
    "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
)


def tokens_from_sequence(move_sequence):
    """Convert a stored move sequence (';' separated string or list) to a token list."""
    if move_sequence is None:
        return []
    if isinstance(move_sequence, str):
        parts = move_sequence.split(";")
    else:
        parts = [str(item) for item in move_sequence]
    return [part.strip() for part in parts if part.strip()]


def build_key_moves(tokens):
    """Key moves: the opening five and the closing five moves of a game."""
    if len(tokens) <= 10:
        return ";".join(tokens)
    return ";".join(tokens[:5] + ["..."] + tokens[-5:])


class DatabaseManager:
    """Owns the SQLite connection and exposes the persistence operations."""

    def __init__(self, db_path=":memory:"):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.create_tables()

    # ----- infrastructure -----
    def create_tables(self):
        with self.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)

    @contextmanager
    def transaction(self):
        """Commit on success, roll back on any exception."""
        if self.conn is None:
            raise RuntimeError("database connection is closed")
        try:
            yield self.conn
        except BaseException:
            self.conn.rollback()
            raise
        else:
            self.conn.commit()

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def _fetch(self, sql, params=()):
        cursor = self.conn.execute(sql, tuple(params))
        return [dict(row) for row in cursor.fetchall()]

    def _fetch_one(self, sql, params=()):
        rows = self._fetch(sql, params)
        return rows[0] if rows else None

    # ----- players -----
    def add_player(self, name):
        """Insert a player profile.

        Returns the new player_id, or None when the name already exists or when
        the store already holds MAX_PLAYER_PROFILES profiles.
        """
        try:
            with self.transaction() as conn:
                count = conn.execute("SELECT COUNT(*) AS n FROM players").fetchone()["n"]
                if count >= MAX_PLAYER_PROFILES:
                    return None
                cursor = conn.execute(
                    "INSERT INTO players (name, created_at) VALUES (?, ?)",
                    (name, int(time.time())),
                )
                return cursor.lastrowid
        except sqlite3.IntegrityError:
            return None

    def list_players(self):
        return self._fetch("SELECT player_id, name, created_at FROM players ORDER BY player_id")

    def get_player(self, player_id):
        return self._fetch_one(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?", (player_id,)
        )

    def find_player_by_name(self, name):
        return self._fetch_one(
            "SELECT player_id, name, created_at FROM players WHERE name = ?", (name,)
        )

    def count_players(self):
        row = self._fetch_one("SELECT COUNT(*) AS n FROM players")
        return int(row["n"]) if row else 0

    def count_player_games(self, player_id):
        row = self._fetch_one(
            "SELECT COUNT(*) AS n FROM games WHERE player1_id = ? OR player2_id = ?",
            (player_id, player_id),
        )
        return int(row["n"]) if row else 0

    def oldest_unused_player(self):
        """Return the id of the oldest player that has no game records, or None."""
        row = self._fetch_one(
            """SELECT p.player_id FROM players p
               WHERE NOT EXISTS (
                   SELECT 1 FROM games g
                   WHERE g.player1_id = p.player_id OR g.player2_id = p.player_id
               )
               ORDER BY p.player_id LIMIT 1"""
        )
        return row["player_id"] if row else None

    def delete_player(self, player_id):
        with self.transaction() as conn:
            cursor = conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cursor.rowcount > 0

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        now = time.time()
        with self.transaction() as conn:
            cursor = conn.execute(
                """INSERT INTO games (game_type, player1_id, player2_id, start_time,
                       status, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (game_type, player1_id, player2_id, float(start_time),
                 STATUS_ONGOING, now, now),
            )
            return cursor.lastrowid

    def save_moves(self, game_id, move_sequence):
        """Cache the full move list of a game (replaces previously cached moves)."""
        tokens = tokens_from_sequence(move_sequence)
        now = time.time()
        with self.transaction() as conn:
            conn.execute("DELETE FROM game_moves WHERE game_id = ?", (game_id,))
            conn.executemany(
                "INSERT INTO game_moves (game_id, move_index, token) VALUES (?, ?, ?)",
                [(game_id, index, token) for index, token in enumerate(tokens)],
            )
            conn.execute(
                """UPDATE games SET total_moves = ?, move_sequence = ?, updated_at = ?
                   WHERE game_id = ?""",
                (len(tokens), ";".join(tokens), now, game_id),
            )

    def load_moves(self, game_id):
        rows = self._fetch(
            "SELECT token FROM game_moves WHERE game_id = ? ORDER BY move_index", (game_id,)
        )
        return [row["token"] for row in rows]

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        tokens = tokens_from_sequence(move_sequence)
        now = time.time()
        with self.transaction() as conn:
            conn.execute(
                """UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?,
                       move_sequence = ?, key_moves = ?, status = ?, updated_at = ?
                   WHERE game_id = ?""",
                (winner_id, float(end_time), int(total_moves), ";".join(tokens),
                 build_key_moves(tokens), STATUS_FINISHED, now, game_id),
            )
            conn.execute("DELETE FROM game_moves WHERE game_id = ?", (game_id,))
            conn.executemany(
                "INSERT INTO game_moves (game_id, move_index, token) VALUES (?, ?, ?)",
                [(game_id, index, token) for index, token in enumerate(tokens)],
            )

    def get_game(self, game_id):
        return self._fetch_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def list_games(self, status=None, game_type=None):
        sql = """SELECT g.game_id, g.game_type, g.player1_id, g.player2_id, g.start_time,
                        g.end_time, g.winner_id, g.total_moves, g.move_sequence,
                        g.key_moves, g.status, g.created_at,
                        p1.name AS player1_name, p2.name AS player2_name,
                        w.name AS winner_name
                 FROM games g
                 LEFT JOIN players p1 ON p1.player_id = g.player1_id
                 LEFT JOIN players p2 ON p2.player_id = g.player2_id
                 LEFT JOIN players w ON w.player_id = g.winner_id"""
        conditions, params = [], []
        if status:
            conditions.append("g.status = ?")
            params.append(status)
        if game_type:
            conditions.append("g.game_type = ?")
            params.append(game_type)
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY g.start_time DESC, g.game_id DESC"
        return self._fetch(sql, params)

    def recover_unfinished(self):
        """Unfinished games with their cached move lists (used after abnormal exit)."""
        games = self.list_games(status=STATUS_ONGOING)
        for game in games:
            game["tokens"] = self.load_moves(game["game_id"])
        return games

    def clear_all(self):
        """Remove every record and reset identifiers."""
        with self.transaction() as conn:
            conn.execute("DELETE FROM game_moves")
            conn.execute("DELETE FROM games")
            conn.execute("DELETE FROM players")
            try:
                conn.execute("DELETE FROM sqlite_sequence")
            except sqlite3.OperationalError:
                pass
