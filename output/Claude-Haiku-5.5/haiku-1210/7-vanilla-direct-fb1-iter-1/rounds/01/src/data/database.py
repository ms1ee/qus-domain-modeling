"""SQLite persistence layer for players and battle records."""
import os
import sqlite3
import time
from contextlib import contextmanager

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_DB_PATH = os.path.join(ROOT_DIR, "data_store", "battles.db")

VALID_GAME_TYPES = ("gomoku", "xiangqi")
STATUS_IN_PROGRESS = "in_progress"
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
        player1_id INTEGER NOT NULL,
        player2_id INTEGER NOT NULL,
        start_time INTEGER NOT NULL,
        end_time INTEGER,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id INTEGER,
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'in_progress',
        duration_seconds INTEGER,
        created_at INTEGER NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS game_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        seq INTEGER NOT NULL,
        action TEXT NOT NULL,
        payload TEXT NOT NULL DEFAULT '',
        UNIQUE (game_id, seq)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games (start_time)",
    "CREATE INDEX IF NOT EXISTS idx_games_status ON games (status)",
    "CREATE INDEX IF NOT EXISTS idx_logs_game ON game_logs (game_id, seq)",
)


class DatabaseManager:
    """Owns the SQLite connection, schema creation and transactional writes."""

    def __init__(self, db_path=DEFAULT_DB_PATH):
        self.db_path = db_path
        if db_path != ":memory:":
            folder = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(folder, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self):
        with self.transaction() as cur:
            for statement in SCHEMA_STATEMENTS:
                cur.execute(statement)

    @contextmanager
    def transaction(self):
        """Commit on success, roll back on any exception."""
        cursor = self.conn.cursor()
        try:
            yield cursor
            self.conn.commit()
        except BaseException:
            self.conn.rollback()
            raise

    def close(self):
        try:
            self.conn.close()
        except sqlite3.ProgrammingError:
            pass

    # ----- players -------------------------------------------------------
    def insert_player(self, name, created_at=None):
        """Insert a player; returns the new id, or None if the name exists."""
        created_at = int(time.time()) if created_at is None else created_at
        try:
            with self.transaction() as cur:
                cur.execute(
                    "INSERT INTO players (name, created_at) VALUES (?, ?)",
                    (name, created_at),
                )
                return cur.lastrowid
        except sqlite3.IntegrityError:
            return None

    def delete_player(self, player_id):
        with self.transaction() as cur:
            cur.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cur.rowcount > 0

    def count_players(self):
        row = self.conn.execute("SELECT COUNT(*) AS c FROM players").fetchone()
        return row["c"]

    def list_players(self):
        rows = self.conn.execute(
            "SELECT player_id, name, created_at FROM players ORDER BY player_id"
        ).fetchall()
        return [dict(r) for r in rows]

    def get_player(self, player_id):
        row = self.conn.execute(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (player_id,),
        ).fetchone()
        return dict(row) if row else None

    # ----- games ---------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in VALID_GAME_TYPES:
            raise ValueError("unsupported game type: %s" % game_type)
        with self.transaction() as cur:
            cur.execute(
                """INSERT INTO games (game_type, player1_id, player2_id, start_time,
                       total_moves, move_sequence, status, created_at)
                   VALUES (?, ?, ?, ?, 0, '', ?, ?)""",
                (game_type, player1_id, player2_id, int(start_time),
                 STATUS_IN_PROGRESS, int(time.time())),
            )
            return cur.lastrowid

    def save_progress(self, game_id, total_moves, move_sequence):
        with self.transaction() as cur:
            cur.execute(
                "UPDATE games SET total_moves = ?, move_sequence = ? WHERE game_id = ?",
                (total_moves, move_sequence, game_id),
            )

    def append_game_logs(self, game_id, entries):
        """entries: iterable of (action, payload). Written atomically."""
        with self.transaction() as cur:
            row = cur.execute(
                "SELECT COALESCE(MAX(seq), 0) AS m FROM game_logs WHERE game_id = ?",
                (game_id,),
            ).fetchone()
            seq = row["m"]
            for action, payload in entries:
                seq += 1
                cur.execute(
                    "INSERT INTO game_logs (game_id, seq, action, payload) VALUES (?, ?, ?, ?)",
                    (game_id, seq, action, payload),
                )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        with self.transaction() as cur:
            cur.execute(
                """UPDATE games SET end_time = ?, total_moves = ?, winner_id = ?,
                       move_sequence = ?, status = ?,
                       duration_seconds = ? - start_time
                   WHERE game_id = ?""",
                (int(end_time), total_moves, winner_id, move_sequence,
                 STATUS_FINISHED, int(end_time), game_id),
            )

    _GAME_SELECT = """
        SELECT g.*, p1.name AS player1_name, p2.name AS player2_name,
               w.name AS winner_name
        FROM games g
        LEFT JOIN players p1 ON g.player1_id = p1.player_id
        LEFT JOIN players p2 ON g.player2_id = p2.player_id
        LEFT JOIN players w ON g.winner_id = w.player_id
    """

    def get_game(self, game_id):
        row = self.conn.execute(
            self._GAME_SELECT + " WHERE g.game_id = ?", (game_id,)
        ).fetchone()
        return dict(row) if row else None

    def list_games(self, game_type=None, status=None):
        rows = self.conn.execute(
            self._GAME_SELECT
            + """ WHERE (? IS NULL OR g.game_type = ?)
                    AND (? IS NULL OR g.status = ?)
                  ORDER BY g.start_time, g.game_id""",
            (game_type, game_type, status, status),
        ).fetchall()
        return [dict(r) for r in rows]

    def get_in_progress_games(self):
        return self.list_games(status=STATUS_IN_PROGRESS)

    def get_game_logs(self, game_id):
        rows = self.conn.execute(
            "SELECT action, payload FROM game_logs WHERE game_id = ? ORDER BY seq",
            (game_id,),
        ).fetchall()
        return [(r["action"], r["payload"]) for r in rows]

    def clear_all(self):
        with self.transaction() as cur:
            cur.execute("DELETE FROM game_logs")
            cur.execute("DELETE FROM games")
            cur.execute("DELETE FROM players")
