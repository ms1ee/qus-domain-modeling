"""SQLite data access layer for players and battle records."""
import sqlite3
import time

VALID_GAME_TYPES = ("gomoku", "xiangqi")
MOVE_SEPARATOR = ";"

SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS players (
        player_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        created_at INTEGER NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS games (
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
        last_saved_moves INTEGER NOT NULL DEFAULT 0,
        created_at INTEGER NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
)


def join_moves(moves):
    """Convert a list of move strings into the stored text form."""
    if moves is None:
        return ""
    if isinstance(moves, str):
        return moves
    return MOVE_SEPARATOR.join(moves)


def split_moves(text):
    """Convert stored move text back into a list of move strings."""
    if not text:
        return []
    return [m for m in text.split(MOVE_SEPARATOR) if m]


class DatabaseManager:
    """Owns the SQLite connection and exposes persistence operations."""

    def __init__(self, db_path):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self):
        with self.conn:
            for stmt in SCHEMA_STATEMENTS:
                self.conn.execute(stmt)

    def _execute(self, sql, params=()):
        # "with conn" commits on success and rolls back on error.
        with self.conn:
            return self.conn.execute(sql, params)

    def _query(self, sql, params=()):
        with self.conn:
            rows = self.conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def close(self):
        self.conn.close()

    # ----- players -----
    def create_player(self, name):
        """Insert a player. Returns the new player_id, or None on conflict."""
        try:
            cur = self._execute(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name, int(time.time())),
            )
        except sqlite3.IntegrityError:
            return None
        return cur.lastrowid

    def list_players(self):
        return self._query(
            "SELECT player_id, name, created_at FROM players ORDER BY player_id"
        )

    def get_player(self, player_id):
        rows = self._query(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (player_id,),
        )
        return rows[0] if rows else None

    def count_players(self):
        return self._query("SELECT COUNT(*) AS n FROM players")[0]["n"]

    def delete_player(self, player_id):
        cur = self._execute("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cur.rowcount > 0

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Create an ongoing battle record and return its game_id."""
        if game_type not in VALID_GAME_TYPES:
            raise ValueError(f"unknown game type: {game_type}")
        cur = self._execute(
            """INSERT INTO games (game_type, player1_id, player2_id, start_time,
                   end_time, total_moves, winner_id, move_sequence, status,
                   last_saved_moves, created_at)
               VALUES (?, ?, ?, ?, NULL, 0, NULL, '', 'ongoing', 0, ?)""",
            (game_type, player1_id, player2_id, int(start_time), int(time.time())),
        )
        return cur.lastrowid

    def save_progress(self, game_id, move_sequence, total_moves=None):
        """Cache the current move list of an ongoing battle."""
        moves = join_moves(move_sequence)
        count = len(split_moves(moves)) if total_moves is None else int(total_moves)
        self._execute(
            """UPDATE games SET move_sequence = ?, total_moves = ?, last_saved_moves = ?
               WHERE game_id = ? AND status = 'ongoing'""",
            (moves, count, count, game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        """Mark a battle as finished. winner_id None means a draw."""
        self._execute(
            """UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?,
                   move_sequence = ?, last_saved_moves = ?, status = 'finished'
               WHERE game_id = ?""",
            (
                winner_id,
                int(end_time),
                int(total_moves),
                join_moves(move_sequence),
                int(total_moves),
                game_id,
            ),
        )

    def get_game(self, game_id):
        rows = self._query("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def query_games(self, player_id=None, game_type=None, since=None, status=None):
        """Return game records filtered by optional criteria, ordered by game_id."""
        sql = "SELECT * FROM games WHERE 1 = 1"
        params = []
        if player_id is not None:
            sql += " AND (player1_id = ? OR player2_id = ?)"
            params.extend([player_id, player_id])
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        if since is not None:
            sql += " AND start_time >= ?"
            params.append(int(since))
        if status is not None:
            sql += " AND status = ?"
            params.append(status)
        sql += " ORDER BY game_id"
        return self._query(sql, params)

    def get_unfinished_games(self):
        return self.query_games(status="ongoing")

    def clear_all(self):
        """Delete all players and battle records."""
        with self.conn:
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
