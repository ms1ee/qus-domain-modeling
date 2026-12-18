"""SQLite persistence layer: players, battle records and operation logs."""
import os
import sqlite3
import time


def _to_id(value):
    """Accept either a Player-like object (with player_id) or a raw integer id."""
    if value is None:
        return None
    return getattr(value, "player_id", value)


def _to_int(value):
    """Convert timestamps / counters to integers for storage (None stays None)."""
    if value is None:
        return None
    return int(value)


def _to_move_text(value):
    """Accept a move sequence as a string, list or tuple of move tokens."""
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return " ".join(str(item) for item in value)
    return str(value)


class DatabaseManager:
    """Manages the SQLite database. Tables are created automatically.

    Every write runs inside a transaction (committed on success, rolled back
    on error by the sqlite3 connection context manager).
    """

    GAME_TYPES = ("gomoku", "xiangqi")

    def __init__(self, db_path=":memory:"):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        statements = [
            """CREATE TABLE IF NOT EXISTS players (
                player_id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                created_at INTEGER NOT NULL)""",
            """CREATE TABLE IF NOT EXISTS games (
                game_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
                player1_id INTEGER NOT NULL,
                player2_id INTEGER NOT NULL,
                start_time INTEGER NOT NULL,
                end_time INTEGER,
                total_moves INTEGER NOT NULL DEFAULT 0,
                winner_id INTEGER,
                move_sequence TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'ongoing' CHECK (status IN ('ongoing', 'finished')),
                result_reason TEXT,
                last_saved_time INTEGER)""",
            """CREATE TABLE IF NOT EXISTS operation_logs (
                log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_id INTEGER NOT NULL,
                created_at INTEGER NOT NULL,
                content TEXT NOT NULL)""",
        ]
        with self.conn:
            for sql in statements:
                self.conn.execute(sql)

    def _execute(self, sql, params=()):
        with self.conn:
            return self.conn.execute(sql, params)

    def _query(self, sql, params=()):
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    def _query_one(self, sql, params=()):
        row = self.conn.execute(sql, params).fetchone()
        return dict(row) if row is not None else None

    # ----- players -----
    def add_player(self, name, created_at=None):
        """Insert a player; returns player_id, or None if the name already exists."""
        ts = int(time.time()) if created_at is None else _to_int(created_at)
        try:
            cur = self._execute(
                "INSERT INTO players (name, created_at) VALUES (?, ?)", (name, ts))
        except sqlite3.IntegrityError:
            return None
        return cur.lastrowid

    def get_player(self, player_id):
        return self._query_one("SELECT * FROM players WHERE player_id = ?",
                               (_to_id(player_id),))

    def list_players(self):
        return self._query("SELECT * FROM players ORDER BY player_id")

    def count_players(self):
        row = self._query_one("SELECT COUNT(*) AS n FROM players")
        return row["n"] if row else 0

    def delete_player(self, player_id):
        cur = self._execute("DELETE FROM players WHERE player_id = ?", (_to_id(player_id),))
        return cur.rowcount > 0

    # ----- games -----
    _GAME_QUERY = """SELECT g.*, p1.name AS player1_name, p2.name AS player2_name,
        w.name AS winner_name
        FROM games g
        LEFT JOIN players p1 ON g.player1_id = p1.player_id
        LEFT JOIN players p2 ON g.player2_id = p2.player_id
        LEFT JOIN players w ON g.winner_id = w.player_id"""

    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Create an ongoing battle record and return its game_id."""
        if game_type not in self.GAME_TYPES:
            raise ValueError(f"unknown game type: {game_type}")
        ts = _to_int(start_time)
        cur = self._execute(
            """INSERT INTO games (game_type, player1_id, player2_id, start_time,
               total_moves, move_sequence, status, last_saved_time)
               VALUES (?, ?, ?, ?, 0, '', 'ongoing', ?)""",
            (game_type, _to_id(player1_id), _to_id(player2_id), ts, ts))
        return cur.lastrowid

    def save_progress(self, game_id, total_moves, move_sequence, saved_time=None):
        """Cache the in-progress state (used for periodic saves and recovery)."""
        ts = int(time.time()) if saved_time is None else _to_int(saved_time)
        self._execute(
            """UPDATE games SET total_moves = ?, move_sequence = ?, last_saved_time = ?
               WHERE game_id = ? AND status = 'ongoing'""",
            (len(move_sequence) if isinstance(move_sequence, (list, tuple)) and False else total_moves,
             _to_move_text(move_sequence), ts, game_id))

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence,
                    result_reason=None):
        """Mark a battle as finished with its result."""
        self._execute(
            """UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?,
               move_sequence = ?, status = 'finished', result_reason = ?
               WHERE game_id = ?""",
            (_to_id(winner_id), _to_int(end_time), _to_int(total_moves),
             _to_move_text(move_sequence), result_reason, game_id))

    def get_game(self, game_id):
        return self._query_one(self._GAME_QUERY + " WHERE g.game_id = ?", (game_id,))

    def list_games(self, game_type=None, status=None):
        clauses, params = [], []
        if game_type is not None:
            clauses.append("g.game_type = ?")
            params.append(game_type)
        if status is not None:
            clauses.append("g.status = ?")
            params.append(status)
        sql = self._GAME_QUERY
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY g.start_time, g.game_id"
        return self._query(sql, tuple(params))

    def get_unfinished_games(self):
        return self.list_games(status="ongoing")

    # ----- operation logs -----
    def add_operation_log(self, game_id, content, created_at=None):
        ts = int(time.time()) if created_at is None else _to_int(created_at)
        self._execute(
            "INSERT INTO operation_logs (game_id, created_at, content) VALUES (?, ?, ?)",
            (game_id, ts, content))

    def get_operation_logs(self, game_id):
        return self._query(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,))

    # ----- maintenance -----
    def clear_all_data(self):
        """Delete every record in every table."""
        with self.conn:
            self.conn.execute("DELETE FROM operation_logs")
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
            self.conn.execute("DELETE FROM sqlite_sequence")

    def close(self):
        self.conn.close()
