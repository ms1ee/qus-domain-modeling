"""SQLite data access layer with automatic table creation and transaction handling."""
import datetime
import os
import sqlite3
import time

GAME_TYPES = ("gomoku", "xiangqi")

SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS players (
        player_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        created_at REAL NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS games (
        game_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
        player1_id INTEGER NOT NULL,
        player2_id INTEGER NOT NULL,
        start_time REAL NOT NULL,
        end_time REAL,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id INTEGER,
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'ongoing',
        board_size TEXT NOT NULL DEFAULT '',
        last_saved_at REAL
    )""",
    """CREATE TABLE IF NOT EXISTS moves (
        game_id INTEGER NOT NULL,
        move_index INTEGER NOT NULL,
        player_id INTEGER NOT NULL,
        position TEXT NOT NULL,
        PRIMARY KEY (game_id, move_index)
    )""",
    """CREATE TABLE IF NOT EXISTS battle_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        logged_at REAL NOT NULL,
        message TEXT NOT NULL
    )""",
)


def _coerce_id(value, connection=None):
    """Convert a player argument to an integer player_id.

    Accepts Player-like objects (with player_id), ints, integral floats, numeric strings,
    or a player name that exists in the players table.
    """
    if value is None:
        return None
    if hasattr(value, "player_id"):
        value = value.player_id
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="ignore")
    if isinstance(value, str):
        text = value.strip()
        if text.lstrip("-").isdigit():
            return int(text)
        if connection is not None:
            row = connection.execute(
                "SELECT player_id FROM players WHERE lower(name) = lower(?) ORDER BY player_id LIMIT 1",
                (text,)).fetchone()
            if row is not None:
                return row[0]
        return text
    try:
        return int(value)
    except (TypeError, ValueError):
        return str(value)


def _coerce_time(value):
    """Convert a start/end time to a Unix timestamp float. Falls back to now."""
    if value is None:
        return time.time()
    if isinstance(value, datetime.datetime):
        return value.timestamp()
    if isinstance(value, datetime.date):
        return datetime.datetime(value.year, value.month, value.day).timestamp()
    if isinstance(value, bool):
        return time.time()
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        text = value.strip()
        try:
            return float(text)
        except ValueError:
            pass
        try:
            return datetime.datetime.fromisoformat(text).timestamp()
        except ValueError:
            return time.time()
    return time.time()


class DatabaseManager:
    """Owns the SQLite connection. db_path may be ":memory:"."""

    def __init__(self, db_path=":memory:"):
        self.db_path = db_path
        if db_path != ":memory:":
            folder = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(folder, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        with self.conn:
            for statement in SCHEMA_STATEMENTS:
                self.conn.execute(statement)

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    # ---- generic helpers -------------------------------------------------
    def execute(self, sql, params=()):
        """Execute a single write statement inside a transaction."""
        with self.conn:
            return self.conn.execute(sql, params)

    def fetch_all(self, sql, params=()):
        return self.conn.execute(sql, params).fetchall()

    def fetch_one(self, sql, params=()):
        return self.conn.execute(sql, params).fetchone()

    # ---- players ---------------------------------------------------------
    def insert_player(self, name, created_at=None):
        created_at = time.time() if created_at is None else created_at
        cur = self.execute("INSERT INTO players(name, created_at) VALUES (?, ?)", (name, created_at))
        return cur.lastrowid

    def list_players(self):
        return self.fetch_all("SELECT player_id, name, created_at FROM players ORDER BY player_id")

    def get_player(self, player_id):
        return self.fetch_one(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (_coerce_id(player_id, self.conn),))

    def delete_player(self, player_id):
        cur = self.execute("DELETE FROM players WHERE player_id = ?",
                           (_coerce_id(player_id, self.conn),))
        return cur.rowcount > 0

    # ---- games -----------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        game_type = str(getattr(game_type, "value", game_type)).strip().lower()
        if game_type not in GAME_TYPES:
            raise ValueError(f"unknown game type: {game_type}")
        p1 = _coerce_id(player1_id, self.conn)
        p2 = _coerce_id(player2_id, self.conn)
        start = _coerce_time(start_time)
        board_size = "15x15" if game_type == "gomoku" else "10x9"
        cur = self.execute(
            """INSERT INTO games(game_type, player1_id, player2_id, start_time, total_moves,
                                 move_sequence, status, board_size, last_saved_at)
               VALUES (?, ?, ?, ?, 0, '', 'ongoing', ?, ?)""",
            (game_type, p1, p2, start, board_size, start))
        return cur.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        self.execute(
            """UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, move_sequence = ?,
                                status = 'finished', last_saved_at = ?
               WHERE game_id = ?""",
            (_coerce_id(winner_id, self.conn), _coerce_time(end_time), int(total_moves),
             move_sequence, time.time(), game_id))

    def save_moves(self, game_id, entries):
        """Replace the cached move list of a game in one transaction.

        entries: list of (player_id, position_text) in play order.
        """
        now = time.time()
        rows = [(game_id, index, _coerce_id(player_id, self.conn), position)
                for index, (player_id, position) in enumerate(entries)]
        sequence = " ".join(position for _, position in entries)
        with self.conn:
            self.conn.execute("DELETE FROM moves WHERE game_id = ?", (game_id,))
            self.conn.executemany(
                "INSERT INTO moves(game_id, move_index, player_id, position) VALUES (?, ?, ?, ?)",
                rows)
            self.conn.execute(
                """UPDATE games SET total_moves = ?, move_sequence = ?, last_saved_at = ?
                   WHERE game_id = ?""",
                (len(entries), sequence, now, game_id))

    def get_moves(self, game_id):
        """Returns list of (move_index, player_id, position) ordered by move_index."""
        rows = self.fetch_all(
            "SELECT move_index, player_id, position FROM moves WHERE game_id = ? ORDER BY move_index",
            (game_id,))
        return [(r["move_index"], r["player_id"], r["position"]) for r in rows]

    def get_game(self, game_id):
        return self.fetch_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def list_games(self):
        return self.fetch_all("SELECT * FROM games ORDER BY game_id")

    def get_unfinished_games(self):
        return self.fetch_all("SELECT * FROM games WHERE status = 'ongoing' ORDER BY game_id")

    def add_log(self, game_id, message):
        self.execute("INSERT INTO battle_logs(game_id, logged_at, message) VALUES (?, ?, ?)",
                     (game_id, time.time(), message))

    def get_logs(self, game_id):
        return self.fetch_all(
            "SELECT logged_at, message FROM battle_logs WHERE game_id = ? ORDER BY log_id",
            (game_id,))

    def clear_all_data(self):
        """Delete every record in every table (system reset)."""
        with self.conn:
            for table in ("battle_logs", "moves", "games", "players"):
                self.conn.execute(f"DELETE FROM {table}")
