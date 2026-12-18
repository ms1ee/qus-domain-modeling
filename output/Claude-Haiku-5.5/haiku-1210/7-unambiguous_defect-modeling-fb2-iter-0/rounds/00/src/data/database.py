"""SQLite persistence layer: players, battles, move cache and operation logs."""

import sqlite3
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")
KEY_MOVE_COUNT = 10


class DatabaseManager:
    """Owns the SQLite connection, creates tables automatically and manages transactions."""

    def __init__(self, db_path):
        self.db_path = db_path
        self._conn = sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row
        self._transaction_active = False
        self._create_tables()

    @property
    def transaction_active(self):
        return self._transaction_active

    def _require_conn(self):
        if self._conn is None:
            raise RuntimeError("database connection has been closed")
        return self._conn

    def close(self):
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    @contextmanager
    def transaction(self):
        """Commit on success, roll back on any exception."""
        conn = self._require_conn()
        self._transaction_active = True
        try:
            yield conn
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            self._transaction_active = False

    def _create_tables(self):
        statements = [
            """CREATE TABLE IF NOT EXISTS players (
                player_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                created_at REAL NOT NULL)""",
            """CREATE TABLE IF NOT EXISTS games (
                game_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_type TEXT NOT NULL,
                player1_id TEXT NOT NULL,
                player2_id TEXT NOT NULL,
                start_time REAL NOT NULL,
                end_time REAL,
                winner_id TEXT,
                victory_result TEXT,
                total_moves INTEGER NOT NULL DEFAULT 0,
                move_sequence TEXT NOT NULL DEFAULT '',
                key_move_sequence TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'ongoing')""",
            """CREATE TABLE IF NOT EXISTS moves (
                game_id INTEGER NOT NULL,
                move_index INTEGER NOT NULL,
                player_id TEXT NOT NULL,
                coordinate TEXT NOT NULL,
                PRIMARY KEY (game_id, move_index))""",
            """CREATE TABLE IF NOT EXISTS operation_logs (
                log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_id INTEGER,
                operation_type TEXT NOT NULL,
                timestamp REAL NOT NULL,
                detail TEXT NOT NULL DEFAULT '')""",
        ]
        with self.transaction() as conn:
            for statement in statements:
                conn.execute(statement)

    def _fetch_all(self, sql, params=()):
        cursor = self._require_conn().execute(sql, params)
        return [dict(row) for row in cursor.fetchall()]

    def _fetch_one(self, sql, params=()):
        cursor = self._require_conn().execute(sql, params)
        row = cursor.fetchone()
        return dict(row) if row is not None else None

    @staticmethod
    def _sync_total_moves(conn, game_id):
        conn.execute(
            "UPDATE games SET total_moves = (SELECT COUNT(*) FROM moves WHERE game_id = ?) WHERE game_id = ?",
            (game_id, game_id),
        )

    # ------------------------------------------------------------------
    # Battles
    # ------------------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        with self.transaction() as conn:
            cursor = conn.execute(
                "INSERT INTO games (game_type, player1_id, player2_id, start_time, status) "
                "VALUES (?, ?, ?, ?, 'ongoing')",
                (game_type, player1_id, player2_id, start_time),
            )
            return cursor.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        moves = move_sequence.split() if move_sequence else []
        key_moves = moves[:KEY_MOVE_COUNT]
        if len(moves) > KEY_MOVE_COUNT:
            key_moves.append(moves[-1])
        victory_result = f"{winner_id} wins" if winner_id else "draw"
        with self.transaction() as conn:
            conn.execute(
                """UPDATE games SET status = 'finished', winner_id = ?, end_time = ?, total_moves = ?,
                   move_sequence = ?, key_move_sequence = ?, victory_result = ?
                   WHERE game_id = ?""",
                (winner_id, end_time, total_moves, " ".join(moves), " ".join(key_moves),
                 victory_result, game_id),
            )

    def save_moves(self, game_id, moves):
        """moves: iterable of (move_index, player_id, coordinate)."""
        rows = [(game_id, idx, pid, coord) for idx, pid, coord in moves]
        with self.transaction() as conn:
            conn.executemany(
                "INSERT OR REPLACE INTO moves (game_id, move_index, player_id, coordinate) VALUES (?, ?, ?, ?)",
                rows,
            )
            self._sync_total_moves(conn, game_id)

    def delete_move(self, game_id, move_index):
        """Delete the move with move_index and every later move of the game."""
        with self.transaction() as conn:
            conn.execute("DELETE FROM moves WHERE game_id = ? AND move_index >= ?", (game_id, move_index))
            self._sync_total_moves(conn, game_id)

    def load_moves(self, game_id):
        return self._fetch_all(
            "SELECT move_index, player_id, coordinate FROM moves WHERE game_id = ? ORDER BY move_index",
            (game_id,),
        )

    def fetch_games(self, game_type=None, status=None, since=None):
        clauses, params = [], []
        if game_type is not None:
            clauses.append("game_type = ?")
            params.append(game_type)
        if status is not None:
            clauses.append("status = ?")
            params.append(status)
        if since is not None:
            clauses.append("start_time >= ?")
            params.append(since)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        return self._fetch_all(f"SELECT * FROM games{where} ORDER BY start_time, game_id", tuple(params))

    def list_unfinished_games(self):
        return self.fetch_games(status="ongoing")

    def get_game(self, game_id):
        return self._fetch_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def add_operation_log(self, game_id, operation_type, detail="", timestamp=None):
        if timestamp is None:
            timestamp = time_now()
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO operation_logs (game_id, operation_type, timestamp, detail) VALUES (?, ?, ?, ?)",
                (game_id, operation_type, timestamp, detail),
            )

    def fetch_operation_logs(self, game_id):
        return self._fetch_all(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    # ------------------------------------------------------------------
    # Players
    # ------------------------------------------------------------------
    def create_player(self, player_id, name, created_at):
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
                (player_id, name, created_at),
            )

    def delete_player(self, player_id):
        with self.transaction() as conn:
            cursor = conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cursor.rowcount > 0

    def list_players(self):
        return self._fetch_all("SELECT * FROM players ORDER BY created_at, player_id")

    def get_player(self, player_id):
        return self._fetch_one("SELECT * FROM players WHERE player_id = ?", (player_id,))

    def count_players(self):
        row = self._fetch_one("SELECT COUNT(*) AS total FROM players")
        return int(row["total"]) if row else 0

    # ------------------------------------------------------------------
    # Maintenance
    # ------------------------------------------------------------------
    def clear_all_data(self):
        with self.transaction() as conn:
            for table in ("moves", "operation_logs", "games", "players"):
                conn.execute(f"DELETE FROM {table}")


def time_now():
    import time

    return time.time()
