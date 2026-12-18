"""SQLite persistence layer: players, battle records, move logs and operation logs."""
import contextlib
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
        game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
        player1_id INTEGER NOT NULL,
        player2_id INTEGER NOT NULL,
        start_time INTEGER NOT NULL,
        end_time INTEGER,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id INTEGER,
        result TEXT,
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'in_progress',
        created_at INTEGER NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS game_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL REFERENCES games(game_id),
        move_index INTEGER NOT NULL,
        move_text TEXT NOT NULL,
        logged_at INTEGER NOT NULL,
        UNIQUE (game_id, move_index)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS operation_logs (
        op_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL REFERENCES games(game_id),
        op_time INTEGER NOT NULL,
        operation TEXT NOT NULL
    )
    """,
)

GAME_VIEW_SQL = """
SELECT g.*, p1.name AS player1_name, p2.name AS player2_name, w.name AS winner_name
FROM games g
LEFT JOIN players p1 ON p1.player_id = g.player1_id
LEFT JOIN players p2 ON p2.player_id = g.player2_id
LEFT JOIN players w ON w.player_id = g.winner_id
"""


def _normalize_id(value):
    """Accept an integer id, numeric string or Player-like object."""
    if value is None:
        return None
    if hasattr(value, "player_id"):
        value = value.player_id
    try:
        return int(value)
    except (TypeError, ValueError):
        return value


def _normalize_sequence(move_sequence):
    """Convert a move sequence (string, list of strings or list of tuples) into the stored text form."""
    if move_sequence is None:
        return ""
    if isinstance(move_sequence, str):
        return move_sequence
    items = []
    for move in move_sequence:
        if isinstance(move, (list, tuple)):
            items.append(",".join(str(part) for part in move))
        else:
            items.append(str(move))
    return ";".join(items)


class DatabaseManager:
    """Wraps a SQLite connection with automatic table creation and transactions."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    @contextlib.contextmanager
    def transaction(self):
        """Commit on success, roll back on any exception."""
        try:
            yield self.conn
        except Exception:
            self.conn.rollback()
            raise
        else:
            self.conn.commit()

    def _create_tables(self):
        with self.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)

    def close(self):
        self.conn.close()

    def query(self, sql, params=()):
        """Run a read query and return a list of dictionaries."""
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    # ------------------------------------------------------------------
    # Players
    # ------------------------------------------------------------------
    def create_player(self, name):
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
        rows = self.query(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?", (player_id,)
        )
        return rows[0] if rows else None

    def list_players(self):
        return self.query("SELECT player_id, name, created_at FROM players ORDER BY player_id")

    def delete_player(self, player_id):
        with self.transaction() as conn:
            count = conn.execute(
                "SELECT COUNT(*) FROM games WHERE player1_id = ? OR player2_id = ?",
                (player_id, player_id),
            ).fetchone()[0]
            if count:
                return False
            cur = conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cur.rowcount > 0

    # ------------------------------------------------------------------
    # Games
    # ------------------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        with self.transaction() as conn:
            cur = conn.execute(
                """
                INSERT INTO games (game_type, player1_id, player2_id, start_time,
                                   total_moves, move_sequence, status, created_at)
                VALUES (?, ?, ?, ?, 0, '', 'in_progress', ?)
                """,
                (game_type, _normalize_id(player1_id), _normalize_id(player2_id),
                 start_time, int(time.time())),
            )
            return cur.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence, result=None):
        winner_id = _normalize_id(winner_id)
        sequence_text = _normalize_sequence(move_sequence)
        if total_moves is None:
            total_moves = len([s for s in sequence_text.split(";") if s])
        if result is None:
            result = "win" if winner_id is not None else "draw"
        with self.transaction() as conn:
            conn.execute(
                """
                UPDATE games
                SET winner_id = ?, end_time = ?, total_moves = ?, move_sequence = ?,
                    result = ?, status = 'finished'
                WHERE game_id = ?
                """,
                (winner_id, end_time, int(total_moves), sequence_text, result, game_id),
            )

    def get_game(self, game_id):
        rows = self.query(GAME_VIEW_SQL + " WHERE g.game_id = ?", (game_id,))
        return rows[0] if rows else None

    def list_games(self):
        return self.query(GAME_VIEW_SQL + " ORDER BY g.game_id")

    def find_unfinished_games(self):
        return self.query(GAME_VIEW_SQL + " WHERE g.status = 'in_progress' ORDER BY g.game_id")

    # ------------------------------------------------------------------
    # Logs
    # ------------------------------------------------------------------
    def append_logs(self, game_id, start_index, move_texts):
        now = int(time.time())
        with self.transaction() as conn:
            conn.executemany(
                "INSERT OR REPLACE INTO game_logs (game_id, move_index, move_text, logged_at) "
                "VALUES (?, ?, ?, ?)",
                [(game_id, start_index + i, text, now) for i, text in enumerate(move_texts)],
            )
            conn.execute(
                "UPDATE games SET total_moves = ? WHERE game_id = ?",
                (start_index + len(move_texts), game_id),
            )

    def delete_logs_from(self, game_id, index):
        with self.transaction() as conn:
            conn.execute(
                "DELETE FROM game_logs WHERE game_id = ? AND move_index >= ?", (game_id, index)
            )
            conn.execute("UPDATE games SET total_moves = ? WHERE game_id = ?", (index, game_id))

    def get_logs(self, game_id):
        rows = self.query(
            "SELECT move_text FROM game_logs WHERE game_id = ? ORDER BY move_index", (game_id,)
        )
        return [row["move_text"] for row in rows]

    def append_operation(self, game_id, operation):
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO operation_logs (game_id, op_time, operation) VALUES (?, ?, ?)",
                (game_id, int(time.time()), operation),
            )

    # ------------------------------------------------------------------
    # Maintenance
    # ------------------------------------------------------------------
    def clear_all(self):
        with self.transaction() as conn:
            for table in ("operation_logs", "game_logs", "games", "players"):
                conn.execute(f"DELETE FROM {table}")
