"""SQLite persistence layer for players and battle records."""
import sqlite3
import time

GAME_TYPES = ("gomoku", "xiangqi")
STATUS_ONGOING = "ongoing"
STATUS_FINISHED = "finished"

SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS players (
        player_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        created_at INTEGER NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS games (
        game_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
        player1_id INTEGER NOT NULL REFERENCES players(player_id),
        player2_id INTEGER NOT NULL REFERENCES players(player_id),
        start_time INTEGER NOT NULL,
        end_time INTEGER,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id INTEGER REFERENCES players(player_id),
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'ongoing' CHECK (status IN ('ongoing', 'finished')),
        result_reason TEXT,
        updated_at INTEGER NOT NULL
    )""",
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
    "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
)

GAME_SELECT_SQL = """
SELECT g.game_id, g.game_type, g.player1_id, g.player2_id, g.start_time, g.end_time,
       g.total_moves, g.winner_id, g.move_sequence, g.status, g.result_reason, g.updated_at,
       p1.name AS player1_name, p2.name AS player2_name, w.name AS winner_name
FROM games g
JOIN players p1 ON p1.player_id = g.player1_id
JOIN players p2 ON p2.player_id = g.player2_id
LEFT JOIN players w ON w.player_id = g.winner_id
"""


class DatabaseManager:
    """Owns the SQLite connection and exposes the persistence operations."""

    def __init__(self, db_path="board_games.db"):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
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

    # ------------------------------------------------------------------ helpers
    def write(self, sql, params=()):
        """Execute a write statement inside a transaction. Returns (lastrowid, rowcount)."""
        with self.conn:
            cursor = self.conn.execute(sql, params)
            return cursor.lastrowid, cursor.rowcount

    def query(self, sql, params=()):
        """Execute a read statement and return a list of dict rows."""
        with self.conn:
            rows = self.conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    # ------------------------------------------------------------------ players
    def create_player(self, name):
        try:
            lastrowid, _ = self.write(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name, int(time.time())),
            )
            return lastrowid
        except sqlite3.IntegrityError:
            return None

    def get_player(self, player_id):
        rows = self.query("SELECT * FROM players WHERE player_id = ?", (player_id,))
        return rows[0] if rows else None

    def list_players(self):
        return self.query("SELECT * FROM players ORDER BY player_id")

    def count_games_for_player(self, player_id):
        rows = self.query(
            "SELECT COUNT(*) AS cnt FROM games WHERE player1_id = ? OR player2_id = ?",
            (player_id, player_id),
        )
        return rows[0]["cnt"] if rows else 0

    def delete_player(self, player_id):
        if self.count_games_for_player(player_id) > 0:
            return False
        _, rowcount = self.write("DELETE FROM players WHERE player_id = ?", (player_id,))
        return rowcount > 0

    # ------------------------------------------------------------------ games
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        game_id, _ = self.write(
            """INSERT INTO games (game_type, player1_id, player2_id, start_time, end_time,
               total_moves, winner_id, move_sequence, status, result_reason, updated_at)
               VALUES (?, ?, ?, ?, NULL, 0, NULL, '', ?, NULL, ?)""",
            (game_type, player1_id, player2_id, start_time, STATUS_ONGOING, int(start_time)),
        )
        return game_id

    def update_move_cache(self, game_id, total_moves, move_sequence):
        """Cache the in-progress move list (called every 5 moves and on exit)."""
        if isinstance(move_sequence, (list, tuple)):
            move_sequence = " ".join(move_sequence)
        self.write(
            """UPDATE games SET total_moves = ?, move_sequence = ?, updated_at = ?
               WHERE game_id = ? AND status = 'ongoing'""",
            (total_moves, move_sequence, int(time.time()), game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence, result_reason=None):
        if isinstance(move_sequence, (list, tuple)):
            move_sequence = " ".join(move_sequence)
        self.write(
            """UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, move_sequence = ?,
               status = 'finished', result_reason = ?, updated_at = ?
               WHERE game_id = ?""",
            (winner_id, int(end_time), total_moves, move_sequence, result_reason,
             int(time.time()), game_id),
        )

    def get_game(self, game_id):
        rows = self.query(GAME_SELECT_SQL + " WHERE g.game_id = ?", (game_id,))
        return rows[0] if rows else None

    def get_unfinished_games(self):
        return self.query(
            GAME_SELECT_SQL + " WHERE g.status = 'ongoing' ORDER BY g.start_time, g.game_id"
        )

    def list_games(self, game_type=None, status=None):
        sql = GAME_SELECT_SQL + " WHERE 1 = 1"
        params = []
        if game_type:
            sql += " AND g.game_type = ?"
            params.append(game_type)
        if status:
            sql += " AND g.status = ?"
            params.append(status)
        sql += " ORDER BY g.start_time, g.game_id"
        return self.query(sql, params)

    # ------------------------------------------------------------------ maintenance
    def clear_all_data(self):
        with self.conn:
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
            try:
                self.conn.execute("DELETE FROM sqlite_sequence")
            except sqlite3.OperationalError:
                pass
