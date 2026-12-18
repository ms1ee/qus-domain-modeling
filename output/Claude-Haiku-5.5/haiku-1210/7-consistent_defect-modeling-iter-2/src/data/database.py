"""SQLite persistence layer for players, battles, and operation logs."""
import contextlib
import sqlite3
import time

GAME_TYPES = ("gomoku", "xiangqi")

_GAME_SELECT = """
SELECT g.id, g.game_type, g.player1_id, g.player2_id, g.start_time, g.end_time,
       g.winner_id, g.total_moves, g.move_sequence, g.status,
       p1.name AS player1_name, p2.name AS player2_name, w.name AS winner_name
FROM games g
LEFT JOIN players p1 ON p1.id = g.player1_id
LEFT JOIN players p2 ON p2.id = g.player2_id
LEFT JOIN players w ON w.id = g.winner_id
"""


class DatabaseManager:
    """Owns the SQLite connection, schema creation, and all SQL access."""

    def __init__(self, db_path):
        self.db_path = db_path
        self._conn = sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row
        self._create_tables()

    @contextlib.contextmanager
    def _transaction(self):
        try:
            yield self._conn
        except Exception:
            self._conn.rollback()
            raise
        else:
            self._conn.commit()

    def _create_tables(self):
        with self._transaction() as conn:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS players (
                       id INTEGER PRIMARY KEY AUTOINCREMENT,
                       name TEXT NOT NULL UNIQUE,
                       created_at REAL NOT NULL,
                       level INTEGER NOT NULL DEFAULT 1)"""
            )
            conn.execute(
                """CREATE TABLE IF NOT EXISTS games (
                       id INTEGER PRIMARY KEY AUTOINCREMENT,
                       game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
                       player1_id INTEGER NOT NULL,
                       player2_id INTEGER NOT NULL,
                       start_time REAL NOT NULL,
                       end_time REAL,
                       winner_id INTEGER,
                       total_moves INTEGER NOT NULL DEFAULT 0,
                       move_sequence TEXT NOT NULL DEFAULT '',
                       status TEXT NOT NULL DEFAULT 'ongoing')"""
            )
            conn.execute(
                """CREATE TABLE IF NOT EXISTS operation_logs (
                       id INTEGER PRIMARY KEY AUTOINCREMENT,
                       game_id INTEGER,
                       action TEXT NOT NULL,
                       timestamp REAL NOT NULL,
                       details TEXT NOT NULL DEFAULT '')"""
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)")

    def _rows(self, sql, params=()):
        return [dict(r) for r in self._conn.execute(sql, params).fetchall()]

    def _row(self, sql, params=()):
        r = self._conn.execute(sql, params).fetchone()
        return dict(r) if r else None

    # ----- players -------------------------------------------------------
    def create_player(self, name):
        name = (name or "").strip()
        if not name:
            return None
        try:
            with self._transaction() as conn:
                cur = conn.execute(
                    "INSERT INTO players (name, created_at, level) VALUES (?, ?, 1)",
                    (name, time.time()),
                )
                return cur.lastrowid
        except sqlite3.IntegrityError:
            return None

    def get_player(self, player_id):
        return self._row(
            "SELECT id, name, created_at, level FROM players WHERE id = ?", (player_id,)
        )

    def list_players(self):
        return self._rows("SELECT id, name, created_at, level FROM players ORDER BY id")

    def delete_player(self, player_id):
        with self._transaction() as conn:
            cur = conn.execute("DELETE FROM players WHERE id = ?", (player_id,))
            return cur.rowcount > 0

    def update_player_level(self, player_id, level):
        with self._transaction() as conn:
            conn.execute("UPDATE players SET level = ? WHERE id = ?", (level, player_id))

    # ----- games ---------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        with self._transaction() as conn:
            cur = conn.execute(
                """INSERT INTO games (game_type, player1_id, player2_id, start_time,
                                      total_moves, move_sequence, status)
                   VALUES (?, ?, ?, ?, 0, '', 'ongoing')""",
                (game_type, player1_id, player2_id, start_time),
            )
            return cur.lastrowid

    def update_game_progress(self, game_id, move_sequence, total_moves):
        with self._transaction() as conn:
            conn.execute(
                """UPDATE games SET move_sequence = ?, total_moves = ?
                   WHERE id = ? AND status = 'ongoing'""",
                (move_sequence, total_moves, game_id),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        with self._transaction() as conn:
            conn.execute(
                """UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?,
                                    move_sequence = ?, status = 'finished'
                   WHERE id = ?""",
                (winner_id, end_time, total_moves, move_sequence, game_id),
            )

    def get_game(self, game_id):
        return self._row(_GAME_SELECT + " WHERE g.id = ?", (game_id,))

    def list_games(self):
        return self._rows(_GAME_SELECT + " ORDER BY g.start_time DESC, g.id DESC")

    def get_unfinished_games(self):
        return self._rows(
            _GAME_SELECT + " WHERE g.status = 'ongoing' ORDER BY g.start_time, g.id"
        )

    def fetch_games(self, game_type=None, player_id=None, since=None, finished_only=False):
        conditions = []
        params = []
        if game_type:
            conditions.append("g.game_type = ?")
            params.append(game_type)
        if player_id is not None:
            conditions.append("(g.player1_id = ? OR g.player2_id = ?)")
            params.extend([player_id, player_id])
        if since is not None:
            conditions.append("g.start_time >= ?")
            params.append(since)
        if finished_only:
            conditions.append("g.status = 'finished'")
        sql = _GAME_SELECT
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY g.start_time, g.id"
        return self._rows(sql, params)

    # ----- logs ----------------------------------------------------------
    def log_operation(self, game_id, action, details=""):
        with self._transaction() as conn:
            conn.execute(
                "INSERT INTO operation_logs (game_id, action, timestamp, details) "
                "VALUES (?, ?, ?, ?)",
                (game_id, action, time.time(), details),
            )

    def list_operation_logs(self, game_id=None):
        if game_id is None:
            return self._rows("SELECT * FROM operation_logs ORDER BY id")
        return self._rows(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY id", (game_id,)
        )

    # ----- maintenance ---------------------------------------------------
    def clear_all_data(self):
        with self._transaction() as conn:
            conn.execute("DELETE FROM operation_logs")
            conn.execute("DELETE FROM games")
            conn.execute("DELETE FROM players")
            conn.execute(
                "DELETE FROM sqlite_sequence WHERE name IN "
                "('operation_logs', 'games', 'players')"
            )

    def close(self):
        self._conn.close()
