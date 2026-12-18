"""SQLite persistence layer for battle records, operation logs and players."""

import os
import sqlite3
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")
STATUS_IN_PROGRESS = "in_progress"
STATUS_FINISHED = "finished"
KEY_SEQUENCE_HEAD = 8
KEY_SEQUENCE_TAIL = 4
KEY_SEQUENCE_THRESHOLD = 12


def build_key_sequence(tokens):
    """Summarise a move list: keep the opening and the ending moves."""
    if len(tokens) <= KEY_SEQUENCE_THRESHOLD:
        return " ".join(tokens)
    return " ".join(tokens[:KEY_SEQUENCE_HEAD] + ["..."] + tokens[-KEY_SEQUENCE_TAIL:])


class DatabaseManager:
    """Wraps a SQLite connection, creates tables automatically and manages transactions."""

    def __init__(self, db_path=":memory:"):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    @contextmanager
    def _transaction(self):
        try:
            yield self.conn
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

    def _create_tables(self):
        with self._transaction() as conn:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS players (
                    player_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    created_at INTEGER NOT NULL,
                    level INTEGER NOT NULL DEFAULT 1)"""
            )
            conn.execute(
                """CREATE TABLE IF NOT EXISTS games (
                    game_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    game_type TEXT NOT NULL,
                    player1_id TEXT NOT NULL,
                    player2_id TEXT NOT NULL,
                    start_time INTEGER NOT NULL,
                    end_time INTEGER,
                    total_moves INTEGER NOT NULL DEFAULT 0,
                    winner_id TEXT,
                    victory_result TEXT,
                    key_move_sequence TEXT NOT NULL DEFAULT '',
                    move_sequence TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'in_progress',
                    last_flushed_at INTEGER)"""
            )
            conn.execute(
                """CREATE TABLE IF NOT EXISTS operation_logs (
                    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    game_id INTEGER NOT NULL,
                    operation TEXT NOT NULL,
                    timestamp INTEGER NOT NULL,
                    detail TEXT NOT NULL DEFAULT '')"""
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_logs_game ON operation_logs(game_id)")

    def _write(self, sql, params=()):
        with self._transaction() as conn:
            cursor = conn.execute(sql, params)
            return cursor.rowcount, cursor.lastrowid

    def close(self):
        self.conn.close()

    # ------------------------------------------------------------------ games
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Insert a new in-progress battle and return its game_id."""
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        _, game_id = self._write(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, status) "
            "VALUES (?, ?, ?, ?, ?)",
            (game_type, str(player1_id), str(player2_id), int(start_time), STATUS_IN_PROGRESS),
        )
        return game_id

    def update_game_progress(self, game_id, total_moves, move_sequence, flushed_at=None):
        """Cache flush: persist the current move list of an unfinished battle."""
        self._write(
            "UPDATE games SET total_moves=?, move_sequence=?, last_flushed_at=? WHERE game_id=?",
            (int(total_moves), move_sequence or "", flushed_at, int(game_id)),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        """Mark a battle as finished. winner_id None means a draw."""
        tokens = move_sequence.split() if move_sequence else []
        victory = "win" if winner_id else "draw"
        self._write(
            "UPDATE games SET winner_id=?, end_time=?, total_moves=?, move_sequence=?, "
            "key_move_sequence=?, victory_result=?, status=?, last_flushed_at=? WHERE game_id=?",
            (
                winner_id,
                int(end_time),
                int(total_moves),
                " ".join(tokens),
                build_key_sequence(tokens),
                victory,
                STATUS_FINISHED,
                int(end_time),
                int(game_id),
            ),
        )

    def set_victory_result(self, game_id, result):
        """Override the victory result text (e.g. 'win', 'draw', 'forfeit')."""
        self._write("UPDATE games SET victory_result=? WHERE game_id=?", (result, int(game_id)))

    def get_game(self, game_id):
        row = self.conn.execute("SELECT * FROM games WHERE game_id=?", (int(game_id),)).fetchone()
        return dict(row) if row else None

    def list_games(self, game_type=None, status=None):
        sql = "SELECT * FROM games WHERE 1=1"
        params = []
        if game_type:
            sql += " AND game_type=?"
            params.append(game_type)
        if status:
            sql += " AND status=?"
            params.append(status)
        sql += " ORDER BY start_time DESC, game_id DESC"
        return [dict(r) for r in self.conn.execute(sql, params).fetchall()]

    def get_unfinished_games(self):
        return self.list_games(status=STATUS_IN_PROGRESS)

    def get_finished_games(self, game_type=None):
        return self.list_games(game_type=game_type, status=STATUS_FINISHED)

    # ------------------------------------------------------------- logs
    def add_operation_log(self, game_id, operation, detail="", timestamp=None):
        import time as _time

        ts = int(timestamp if timestamp is not None else _time.time())
        self._write(
            "INSERT INTO operation_logs (game_id, operation, timestamp, detail) VALUES (?, ?, ?, ?)",
            (int(game_id), operation, ts, detail or ""),
        )

    def get_operation_logs(self, game_id):
        rows = self.conn.execute(
            "SELECT * FROM operation_logs WHERE game_id=? ORDER BY log_id", (int(game_id),)
        ).fetchall()
        return [dict(r) for r in rows]

    # ----------------------------------------------------------- players
    def add_player(self, player_id, name, created_at, level=1):
        self._write(
            "INSERT INTO players (player_id, name, created_at, level) VALUES (?, ?, ?, ?)",
            (str(player_id), name, int(created_at), int(level)),
        )

    def list_players(self):
        rows = self.conn.execute("SELECT * FROM players ORDER BY created_at, player_id").fetchall()
        return [dict(r) for r in rows]

    def get_player(self, player_id):
        row = self.conn.execute(
            "SELECT * FROM players WHERE player_id=?", (str(player_id),)
        ).fetchone()
        return dict(row) if row else None

    def remove_player(self, player_id):
        rowcount, _ = self._write("DELETE FROM players WHERE player_id=?", (str(player_id),))
        return rowcount > 0

    def count_players(self):
        return self.conn.execute("SELECT COUNT(*) FROM players").fetchone()[0]

    def player_name_exists(self, name):
        row = self.conn.execute("SELECT 1 FROM players WHERE name=?", (name,)).fetchone()
        return row is not None

    # ------------------------------------------------------------- reset
    def clear_all(self):
        """Remove every record, reverting the database to its empty default state."""
        with self._transaction() as conn:
            conn.execute("DELETE FROM operation_logs")
            conn.execute("DELETE FROM games")
            conn.execute("DELETE FROM players")
