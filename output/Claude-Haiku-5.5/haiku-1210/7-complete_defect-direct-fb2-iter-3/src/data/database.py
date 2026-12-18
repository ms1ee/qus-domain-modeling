"""SQLite persistence layer with automatic table creation and transactions."""
import os
import sqlite3
import time
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")
STATUS_IN_PROGRESS = "in_progress"
STATUS_FINISHED = "finished"


class DatabaseManager:
    """Manages all database access for players, games and operation logs."""

    def __init__(self, db_path=":memory:"):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    @contextmanager
    def transaction(self):
        """Commit on success, roll back and re-raise on failure."""
        try:
            yield self.conn
        except Exception:
            self.conn.rollback()
            raise
        else:
            self.conn.commit()

    def _create_tables(self):
        with self.transaction() as conn:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS players (
                    player_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    created_at INTEGER NOT NULL
                )"""
            )
            conn.execute(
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
                    status TEXT NOT NULL DEFAULT 'in_progress',
                    result TEXT,
                    last_saved_time INTEGER
                )"""
            )
            conn.execute(
                """CREATE TABLE IF NOT EXISTS operation_logs (
                    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    game_id INTEGER NOT NULL,
                    action TEXT NOT NULL,
                    detail TEXT,
                    timestamp INTEGER NOT NULL
                )"""
            )

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    # ----- identifier normalization -----
    def _resolve_player_id(self, player):
        """Accept an int id, numeric string, player name, or Player-like object."""
        if player is None:
            return None
        if hasattr(player, "player_id"):
            return int(player.player_id)
        if isinstance(player, bool):
            raise ValueError(f"invalid player reference: {player!r}")
        if isinstance(player, int):
            return player
        if isinstance(player, str):
            text = player.strip()
            if text.isdigit():
                return int(text)
            row = self.get_player_by_name(text)
            if row is None:
                raise ValueError(f"unknown player: {player!r}")
            return row["player_id"]
        raise ValueError(f"invalid player reference: {player!r}")

    # ----- players -----
    def create_player(self, name):
        """Create a new player profile. Each call yields a distinct player ID."""
        if not isinstance(name, str) or not name.strip():
            return None
        with self.transaction() as conn:
            cur = conn.execute(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name.strip(), int(time.time())),
            )
            return cur.lastrowid

    def get_player(self, player_id):
        row = self.conn.execute(
            "SELECT * FROM players WHERE player_id = ?", (player_id,)
        ).fetchone()
        return dict(row) if row else None

    def get_player_by_name(self, name):
        row = self.conn.execute(
            "SELECT * FROM players WHERE name = ? ORDER BY player_id LIMIT 1", (name,)
        ).fetchone()
        return dict(row) if row else None

    def list_players(self):
        rows = self.conn.execute("SELECT * FROM players ORDER BY player_id").fetchall()
        return [dict(r) for r in rows]

    def delete_player(self, player_id):
        with self.transaction() as conn:
            cur = conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cur.rowcount > 0

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        p1 = self._resolve_player_id(player1_id)
        p2 = self._resolve_player_id(player2_id)
        with self.transaction() as conn:
            cur = conn.execute(
                """INSERT INTO games
                   (game_type, player1_id, player2_id, start_time, total_moves,
                    move_sequence, status, last_saved_time)
                   VALUES (?, ?, ?, ?, 0, '', ?, ?)""",
                (game_type, p1, p2, int(start_time),
                 STATUS_IN_PROGRESS, int(start_time)),
            )
            return cur.lastrowid

    def update_game_progress(self, game_id, total_moves, move_sequence, timestamp=None):
        ts = int(time.time()) if timestamp is None else int(timestamp)
        with self.transaction() as conn:
            conn.execute(
                """UPDATE games SET total_moves = ?, move_sequence = ?, last_saved_time = ?
                   WHERE game_id = ? AND status = ?""",
                (int(total_moves), move_sequence, ts, game_id, STATUS_IN_PROGRESS),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        winner = None if winner_id is None else self._resolve_player_id(winner_id)
        result = "draw" if winner is None else "win"
        with self.transaction() as conn:
            conn.execute(
                """UPDATE games SET end_time = ?, total_moves = ?, winner_id = ?,
                       move_sequence = ?, status = ?, result = ?, last_saved_time = ?
                   WHERE game_id = ?""",
                (int(end_time), int(total_moves), winner, move_sequence,
                 STATUS_FINISHED, result, int(end_time), game_id),
            )

    def get_game(self, game_id):
        row = self.conn.execute(
            "SELECT * FROM games WHERE game_id = ?", (game_id,)
        ).fetchone()
        return dict(row) if row else None

    def get_unfinished_games(self):
        rows = self.conn.execute(
            "SELECT * FROM games WHERE status = ? ORDER BY start_time, game_id",
            (STATUS_IN_PROGRESS,),
        ).fetchall()
        return [dict(r) for r in rows]

    def list_games(self):
        rows = self.conn.execute("SELECT * FROM games ORDER BY game_id").fetchall()
        return [dict(r) for r in rows]

    def get_finished_games(self, game_type=None):
        if game_type:
            rows = self.conn.execute(
                "SELECT * FROM games WHERE status = ? AND game_type = ? ORDER BY start_time",
                (STATUS_FINISHED, game_type),
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM games WHERE status = ? ORDER BY start_time",
                (STATUS_FINISHED,),
            ).fetchall()
        return [dict(r) for r in rows]

    # ----- logs -----
    def add_operation_log(self, game_id, action, detail, timestamp=None):
        ts = int(time.time()) if timestamp is None else int(timestamp)
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO operation_logs (game_id, action, detail, timestamp) VALUES (?, ?, ?, ?)",
                (game_id, action, detail, ts),
            )

    def get_operation_logs(self, game_id):
        rows = self.conn.execute(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id",
            (game_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    # ----- maintenance -----
    def clear_all_data(self):
        with self.transaction() as conn:
            conn.execute("DELETE FROM operation_logs")
            conn.execute("DELETE FROM games")
            conn.execute("DELETE FROM players")
            conn.execute(
                "DELETE FROM sqlite_sequence WHERE name IN ('operation_logs', 'games', 'players')"
            )
