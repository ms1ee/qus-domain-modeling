"""SQLite persistence layer with automatic schema creation and transactions."""
import os
import sqlite3
import time

SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS players (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        created_at INTEGER NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS games (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
        player1_id INTEGER NOT NULL REFERENCES players(id) ON DELETE CASCADE,
        player2_id INTEGER NOT NULL REFERENCES players(id) ON DELETE CASCADE,
        start_time INTEGER NOT NULL,
        end_time INTEGER,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id INTEGER REFERENCES players(id) ON DELETE SET NULL,
        status TEXT NOT NULL DEFAULT 'ongoing'
            CHECK (status IN ('ongoing', 'finished', 'abandoned')),
        move_sequence TEXT NOT NULL DEFAULT '',
        last_saved_moves INTEGER NOT NULL DEFAULT 0,
        last_saved_time INTEGER
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS game_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL REFERENCES games(id) ON DELETE CASCADE,
        move_index INTEGER NOT NULL,
        player_id INTEGER,
        action TEXT NOT NULL,
        detail TEXT NOT NULL DEFAULT '',
        timestamp INTEGER NOT NULL
    )
    """,
)

_GAME_SELECT = """
    SELECT g.*, p1.name AS player1_name, p2.name AS player2_name,
           w.name AS winner_name
    FROM games g
    JOIN players p1 ON p1.id = g.player1_id
    JOIN players p2 ON p2.id = g.player2_id
    LEFT JOIN players w ON w.id = g.winner_id
"""


class DatabaseManager:
    """Owns the SQLite connection and exposes the persistence operations."""

    def __init__(self, db_path=":memory:"):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self._init_schema()

    def _init_schema(self):
        with self.conn:
            for statement in SCHEMA_STATEMENTS:
                self.conn.execute(statement)

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def _execute(self, sql, params=()):
        """Execute a write statement inside a transaction (commit or rollback)."""
        with self.conn:
            return self.conn.execute(sql, params)

    def _query(self, sql, params=()):
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    # ----- players -----
    def create_player(self, name):
        try:
            cur = self._execute(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name, int(time.time())),
            )
        except sqlite3.IntegrityError:
            return None
        return cur.lastrowid

    def get_player(self, player_id):
        rows = self._query(
            "SELECT id, name, created_at FROM players WHERE id = ?", (player_id,)
        )
        return rows[0] if rows else None

    def list_players(self):
        return self._query("SELECT id, name, created_at FROM players ORDER BY id")

    def get_player_names(self):
        return {row["id"]: row["name"] for row in self.list_players()}

    def delete_player(self, player_id):
        """Delete a player; their games and logs are removed by cascade."""
        cur = self._execute("DELETE FROM players WHERE id = ?", (player_id,))
        return cur.rowcount > 0

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in ("gomoku", "xiangqi"):
            raise ValueError("unknown game type: %r" % (game_type,))
        cur = self._execute(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, "
            "status, move_sequence, total_moves) "
            "VALUES (?, ?, ?, ?, 'ongoing', '', 0)",
            (game_type, player1_id, player2_id, int(start_time)),
        )
        return cur.lastrowid

    def save_progress(self, game_id, total_moves, move_sequence):
        """Checkpoint the current battle state (used for crash recovery)."""
        now = int(time.time())
        self._execute(
            "UPDATE games SET total_moves = ?, move_sequence = ?, "
            "last_saved_moves = ?, last_saved_time = ? WHERE id = ?",
            (total_moves, move_sequence, total_moves, now, game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        self._execute(
            "UPDATE games SET status = 'finished', winner_id = ?, end_time = ?, "
            "total_moves = ?, move_sequence = ?, last_saved_moves = ?, "
            "last_saved_time = ? WHERE id = ?",
            (
                winner_id,
                int(end_time),
                total_moves,
                move_sequence,
                total_moves,
                int(end_time),
                game_id,
            ),
        )

    def abandon_game(self, game_id, end_time, total_moves, move_sequence):
        self._execute(
            "UPDATE games SET status = 'abandoned', end_time = ?, total_moves = ?, "
            "move_sequence = ? WHERE id = ?",
            (int(end_time), total_moves, move_sequence, game_id),
        )

    def append_log(self, game_id, move_index, player_id, action, detail, timestamp):
        self._execute(
            "INSERT INTO game_logs (game_id, move_index, player_id, action, detail, "
            "timestamp) VALUES (?, ?, ?, ?, ?, ?)",
            (game_id, move_index, player_id, action, detail, int(timestamp)),
        )

    def get_game(self, game_id):
        rows = self._query(_GAME_SELECT + " WHERE g.id = ?", (game_id,))
        return rows[0] if rows else None

    def get_games(self, status=None, game_type=None):
        sql = _GAME_SELECT
        conditions = []
        params = []
        if status:
            conditions.append("g.status = ?")
            params.append(status)
        if game_type:
            conditions.append("g.game_type = ?")
            params.append(game_type)
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY g.id"
        return self._query(sql, params)

    def get_ongoing_games(self):
        return self.get_games(status="ongoing")

    def get_game_logs(self, game_id):
        return self._query(
            "SELECT * FROM game_logs WHERE game_id = ? ORDER BY id", (game_id,)
        )

    def clear_all_data(self):
        with self.conn:
            self.conn.execute("DELETE FROM game_logs")
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
            self.conn.execute("DELETE FROM sqlite_sequence")
