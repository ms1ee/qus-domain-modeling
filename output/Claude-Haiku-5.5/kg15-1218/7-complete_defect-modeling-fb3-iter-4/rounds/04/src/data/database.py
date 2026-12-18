"""SQLite persistence layer for players, battle records and operation logs."""
import sqlite3
import time
from datetime import datetime

GAME_TYPES = ("gomoku", "xiangqi")
STATUS_IN_PROGRESS = "in_progress"
STATUS_FINISHED = "finished"

_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS players (
        player_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        created_at INTEGER NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS games (
        game_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL,
        player1_id INTEGER NOT NULL,
        player2_id INTEGER NOT NULL,
        start_time INTEGER NOT NULL,
        end_time INTEGER,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id INTEGER,
        victory_result TEXT,
        key_move_sequence TEXT NOT NULL DEFAULT '',
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'in_progress'
    )""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        operation_type TEXT NOT NULL,
        timestamp INTEGER NOT NULL,
        details TEXT NOT NULL DEFAULT ''
    )""",
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
    "CREATE INDEX IF NOT EXISTS idx_logs_game ON operation_logs(game_id)",
)

_GAME_SELECT = """
SELECT g.game_id, g.game_type, g.player1_id, g.player2_id, g.start_time, g.end_time,
       g.total_moves, g.winner_id, g.victory_result, g.key_move_sequence,
       g.move_sequence, g.status,
       p1.name AS player1_name, p2.name AS player2_name, w.name AS winner_name
FROM games g
LEFT JOIN players p1 ON p1.player_id = g.player1_id
LEFT JOIN players p2 ON p2.player_id = g.player2_id
LEFT JOIN players w ON w.player_id = g.winner_id
"""


def _as_id(value):
    """Accept either a raw identifier or an object exposing player_id."""
    if value is None:
        return None
    return getattr(value, "player_id", value)


def _to_timestamp(value):
    """Normalise a time value (int/float/numeric string/datetime/None) to a Unix timestamp."""
    if value is None:
        return int(time.time())
    if isinstance(value, datetime):
        return int(value.timestamp())
    if isinstance(value, str):
        text = value.strip()
        try:
            return int(float(text))
        except ValueError:
            return int(datetime.fromisoformat(text).timestamp())
    return int(value)


def _move_text(move_sequence):
    """Accept a space separated string or an iterable of move tokens."""
    if move_sequence is None:
        return ""
    if isinstance(move_sequence, str):
        return " ".join(move_sequence.split())
    return " ".join(str(token) for token in move_sequence)


def key_move_sequence(tokens):
    """Summarise a move list: the first three and last three moves for long games."""
    if len(tokens) <= 6:
        return " ".join(tokens)
    return " ".join(tokens[:3] + ["..."] + tokens[-3:])


class DatabaseManager:
    """Owns the SQLite connection and exposes the battle data operations."""

    def __init__(self, db_path):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        with self.conn:
            for statement in _SCHEMA:
                self.conn.execute(statement)

    def close(self):
        self.conn.close()

    # ----- low-level helpers -------------------------------------------------
    def _execute(self, sql, params=()):
        """Run a write statement inside a transaction. Returns (lastrowid, rowcount)."""
        with self.conn:
            cursor = self.conn.execute(sql, params)
            return cursor.lastrowid, cursor.rowcount

    def _fetchall(self, sql, params=()):
        return self.conn.execute(sql, params).fetchall()

    def _fetchone(self, sql, params=()):
        return self.conn.execute(sql, params).fetchone()

    # ----- players -----------------------------------------------------------
    def create_player(self, name):
        """Insert a player. Returns the new player_id, or None if the name already exists."""
        try:
            row_id, _ = self._execute(
                "INSERT INTO players(name, created_at) VALUES (?, ?)",
                (name, int(time.time())),
            )
        except sqlite3.IntegrityError:
            return None
        return row_id

    def get_player(self, player_id):
        return self._fetchone(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (_as_id(player_id),),
        )

    def get_player_by_name(self, name):
        return self._fetchone(
            "SELECT player_id, name, created_at FROM players WHERE name = ?",
            (name,),
        )

    def list_players(self):
        return self._fetchall(
            "SELECT player_id, name, created_at FROM players ORDER BY player_id"
        )

    def delete_player(self, player_id):
        """Delete a player who has no battle records. Returns True on success."""
        player_id = _as_id(player_id)
        refs = self._fetchone(
            "SELECT COUNT(*) AS n FROM games WHERE player1_id = ? OR player2_id = ?",
            (player_id, player_id),
        )["n"]
        if refs:
            return False
        _, rowcount = self._execute("DELETE FROM players WHERE player_id = ?", (player_id,))
        return rowcount > 0

    # ----- games -------------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Create an in-progress battle record and return its game_id."""
        game_type = str(game_type).strip().lower() if game_type is not None else ""
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        player1_id = _as_id(player1_id)
        player2_id = _as_id(player2_id)
        if player1_id is None or player2_id is None:
            raise ValueError("both players are required")
        if player1_id == player2_id:
            raise ValueError("a battle needs two different players")
        game_id, _ = self._execute(
            """INSERT INTO games(game_type, player1_id, player2_id, start_time, status)
               VALUES (?, ?, ?, ?, ?)""",
            (game_type, int(player1_id), int(player2_id),
             _to_timestamp(start_time), STATUS_IN_PROGRESS),
        )
        return game_id

    def update_game_moves(self, game_id, move_sequence, total_moves):
        """Persist the current move sequence (real-time cache flush)."""
        self._execute(
            "UPDATE games SET move_sequence = ?, total_moves = ? WHERE game_id = ?",
            (_move_text(move_sequence), int(total_moves), game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence,
                    victory_result="win"):
        """Mark a battle as finished and store its result."""
        moves = _move_text(move_sequence)
        tokens = moves.split()
        self._execute(
            """UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?,
                   move_sequence = ?, victory_result = ?, key_move_sequence = ?,
                   status = ?
               WHERE game_id = ?""",
            (
                _as_id(winner_id),
                _to_timestamp(end_time),
                int(total_moves) if total_moves is not None else len(tokens),
                moves,
                victory_result,
                key_move_sequence(tokens),
                STATUS_FINISHED,
                game_id,
            ),
        )

    def get_game(self, game_id):
        return self._fetchone(_GAME_SELECT + " WHERE g.game_id = ?", (game_id,))

    def list_games(self, game_type=None, status=None):
        """Return battle rows (with player names), optionally filtered."""
        clauses, params = [], []
        if game_type:
            clauses.append("g.game_type = ?")
            params.append(str(game_type).strip().lower())
        if status:
            clauses.append("g.status = ?")
            params.append(status)
        sql = _GAME_SELECT
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY g.game_id"
        return self._fetchall(sql, tuple(params))

    def get_unfinished_games(self):
        return self.list_games(status=STATUS_IN_PROGRESS)

    # ----- operation logs ----------------------------------------------------
    def add_operation_log(self, game_id, operation_type, details=""):
        self._execute(
            """INSERT INTO operation_logs(game_id, operation_type, timestamp, details)
               VALUES (?, ?, ?, ?)""",
            (game_id, operation_type, int(time.time()), details),
        )

    def get_operation_logs(self, game_id):
        return self._fetchall(
            """SELECT log_id, game_id, operation_type, timestamp, details
               FROM operation_logs WHERE game_id = ? ORDER BY log_id""",
            (game_id,),
        )

    # ----- maintenance -------------------------------------------------------
    def clear_all_data(self):
        """Remove every player, battle and log record."""
        with self.conn:
            self.conn.execute("DELETE FROM operation_logs")
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
