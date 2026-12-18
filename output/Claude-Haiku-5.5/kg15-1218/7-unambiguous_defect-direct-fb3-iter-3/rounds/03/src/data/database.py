"""SQLite storage layer for players and battle records."""

import os
import sqlite3
import time

GAME_TYPES = ("gomoku", "xiangqi")

SCHEMA_STATEMENTS = (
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
        result TEXT,
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'ongoing',
        created_at INTEGER NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
    "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
)

GAME_SELECT = """
SELECT g.*,
       p1.name AS player1_name,
       p2.name AS player2_name,
       w.name AS winner_name
FROM games g
LEFT JOIN players p1 ON p1.player_id = g.player1_id
LEFT JOIN players p2 ON p2.player_id = g.player2_id
LEFT JOIN players w ON w.player_id = g.winner_id
"""


def _pid(value):
    """Accepts a raw player id or a Player-like object."""
    if value is None:
        return None
    return int(getattr(value, "player_id", value))


class DatabaseManager:
    """Owns the SQLite connection and exposes narrow data operations."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self):
        with self.conn:
            for statement in SCHEMA_STATEMENTS:
                self.conn.execute(statement)

    def close(self):
        self.conn.close()

    # ----- transaction helpers -------------------------------------------
    def _write(self, sql, params=()):
        with self.conn:  # commits on success, rolls back on error
            cursor = self.conn.execute(sql, params)
        return cursor

    def _read(self, sql, params=()):
        return self.conn.execute(sql, params).fetchall()

    # ----- players --------------------------------------------------------
    def add_player(self, name, created_at):
        try:
            cursor = self._write(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name, int(created_at)),
            )
        except sqlite3.IntegrityError:
            return None
        return cursor.lastrowid

    def get_players(self):
        return self._read(
            "SELECT player_id, name, created_at FROM players ORDER BY player_id"
        )

    def get_player_row(self, player_id):
        rows = self._read(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (_pid(player_id),),
        )
        return rows[0] if rows else None

    def count_players(self):
        return self._read("SELECT COUNT(*) AS n FROM players")[0]["n"]

    def remove_player(self, player_id):
        cursor = self._write("DELETE FROM players WHERE player_id = ?", (_pid(player_id),))
        return cursor.rowcount > 0

    # ----- games ----------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        game_type = str(game_type).strip().lower()
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        cursor = self._write(
            """
            INSERT INTO games (game_type, player1_id, player2_id, start_time,
                               end_time, total_moves, winner_id, result,
                               move_sequence, status, created_at)
            VALUES (?, ?, ?, ?, NULL, 0, NULL, NULL, '', 'ongoing', ?)
            """,
            (game_type, _pid(player1_id), _pid(player2_id), int(start_time), int(time.time())),
        )
        return cursor.lastrowid

    def update_game_progress(self, game_id, total_moves, move_sequence):
        self._write(
            "UPDATE games SET total_moves = ?, move_sequence = ? WHERE game_id = ?",
            (int(total_moves), move_sequence or "", int(game_id)),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        winner = _pid(winner_id)
        result = "draw" if winner is None else "win"
        self._write(
            """
            UPDATE games
            SET winner_id = ?, end_time = ?, total_moves = ?, move_sequence = ?,
                result = ?, status = 'finished'
            WHERE game_id = ?
            """,
            (winner, int(end_time), int(total_moves), move_sequence or "", result, int(game_id)),
        )

    def set_game_status(self, game_id, status):
        self._write("UPDATE games SET status = ? WHERE game_id = ?", (status, int(game_id)))

    def get_game(self, game_id):
        rows = self._read(GAME_SELECT + " WHERE g.game_id = ?", (int(game_id),))
        return rows[0] if rows else None

    def get_all_games(self, status=None):
        sql = GAME_SELECT
        params = ()
        if status is not None:
            sql += " WHERE g.status = ?"
            params = (status,)
        sql += " ORDER BY g.start_time DESC, g.game_id DESC"
        return self._read(sql, params)

    def get_ongoing_games(self):
        rows = self.get_all_games("ongoing")
        return sorted(rows, key=lambda r: (r["start_time"], r["game_id"]))

    def clear_all_data(self):
        with self.conn:
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
            self.conn.execute(
                "DELETE FROM sqlite_sequence WHERE name IN ('games', 'players')"
            )
