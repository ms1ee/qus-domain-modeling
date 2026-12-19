"""SQLite persistence layer for players, battle records and move logs."""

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
        battle_id INTEGER PRIMARY KEY AUTOINCREMENT,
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
        last_saved INTEGER
    )""",
    """CREATE TABLE IF NOT EXISTS moves (
        battle_id INTEGER NOT NULL,
        move_index INTEGER NOT NULL,
        move_text TEXT NOT NULL,
        PRIMARY KEY (battle_id, move_index)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
    "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
)

_GAME_QUERY = """
SELECT g.*,
       p1.name AS player1_name,
       p2.name AS player2_name,
       w.name AS winner_name
FROM games g
LEFT JOIN players p1 ON p1.player_id = g.player1_id
LEFT JOIN players p2 ON p2.player_id = g.player2_id
LEFT JOIN players w ON w.player_id = g.winner_id
"""


class DatabaseManager:
    """Owns the SQLite connection, creates tables and manages transactions."""

    def __init__(self, db_path=":memory:"):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    @contextmanager
    def transaction(self):
        """Commit on success, roll back on any exception."""
        try:
            yield self.conn
            self.conn.commit()
        except BaseException:
            self.conn.rollback()
            raise

    def _create_tables(self):
        with self.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)

    # ------------------------------------------------------------------ players
    def add_player(self, name):
        """Insert a player. Returns the new player_id, or None if the name exists."""
        try:
            with self.transaction() as conn:
                cur = conn.execute(
                    "INSERT INTO players (name, created_at) VALUES (?, ?)",
                    (name, int(time.time())),
                )
                return cur.lastrowid
        except sqlite3.IntegrityError:
            return None

    def get_player(self, player_id):
        return self.conn.execute(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (player_id,),
        ).fetchone()

    def find_player_by_name(self, name):
        return self.conn.execute(
            "SELECT player_id, name, created_at FROM players WHERE name = ?",
            (name,),
        ).fetchone()

    def list_players(self):
        return self.conn.execute(
            "SELECT player_id, name, created_at FROM players ORDER BY player_id"
        ).fetchall()

    def delete_player(self, player_id):
        with self.transaction() as conn:
            cur = conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cur.rowcount > 0

    # ------------------------------------------------------------------- games
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Create an ongoing battle record. Returns the battle (game) id."""
        if game_type not in GAME_TYPES:
            raise ValueError(f"Unknown game type: {game_type}")
        with self.transaction() as conn:
            cur = conn.execute(
                """INSERT INTO games (game_type, player1_id, player2_id, start_time,
                                      total_moves, move_sequence, status, last_saved)
                   VALUES (?, ?, ?, ?, 0, '', 'ongoing', ?)""",
                (game_type, player1_id, player2_id, int(start_time), int(time.time())),
            )
            return cur.lastrowid

    def save_moves(self, game_id, move_texts):
        """Replace the stored move log of a battle and refresh its summary fields."""
        texts = list(move_texts)
        with self.transaction() as conn:
            conn.execute("DELETE FROM moves WHERE battle_id = ?", (game_id,))
            conn.executemany(
                "INSERT INTO moves (battle_id, move_index, move_text) VALUES (?, ?, ?)",
                [(game_id, index, text) for index, text in enumerate(texts)],
            )
            conn.execute(
                """UPDATE games SET total_moves = ?, move_sequence = ?, last_saved = ?
                   WHERE battle_id = ?""",
                (len(texts), " ".join(texts), int(time.time()), game_id),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        """Mark a battle as finished. winner_id None means a draw."""
        if not isinstance(move_sequence, str):
            move_sequence = " ".join(move_sequence)
        result = "win" if winner_id is not None else "draw"
        with self.transaction() as conn:
            conn.execute(
                """UPDATE games
                   SET status = 'finished', winner_id = ?, end_time = ?, total_moves = ?,
                       move_sequence = ?, result = ?, last_saved = ?
                   WHERE battle_id = ?""",
                (winner_id, int(end_time), int(total_moves), move_sequence, result,
                 int(time.time()), game_id),
            )

    def get_moves(self, game_id):
        rows = self.conn.execute(
            "SELECT move_text FROM moves WHERE battle_id = ? ORDER BY move_index",
            (game_id,),
        ).fetchall()
        return [row["move_text"] for row in rows]

    def get_game(self, game_id):
        return self.conn.execute(_GAME_QUERY + " WHERE g.battle_id = ?", (game_id,)).fetchone()

    def list_games(self):
        return self.conn.execute(
            _GAME_QUERY + " ORDER BY g.start_time DESC, g.battle_id DESC"
        ).fetchall()

    def get_unfinished_games(self):
        return self.conn.execute(
            _GAME_QUERY + " WHERE g.status = 'ongoing' ORDER BY g.battle_id ASC"
        ).fetchall()

    def fetch_games(self, status=None, game_type=None):
        clauses, params = [], []
        if status:
            clauses.append("g.status = ?")
            params.append(status)
        if game_type:
            clauses.append("g.game_type = ?")
            params.append(game_type)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        return self.conn.execute(
            _GAME_QUERY + where + " ORDER BY g.start_time ASC, g.battle_id ASC",
            params,
        ).fetchall()

    def clear_all(self):
        with self.transaction() as conn:
            conn.execute("DELETE FROM moves")
            conn.execute("DELETE FROM games")
            conn.execute("DELETE FROM players")
