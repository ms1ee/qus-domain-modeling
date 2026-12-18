"""SQLite data access layer for players, battle records and operation logs."""

import sqlite3
import time

GAME_TYPES = ("gomoku", "xiangqi")
STATUS_ONGOING = "ongoing"
STATUS_FINISHED = "finished"


class DatabaseManager:
    """Owns the SQLite connection, creates tables automatically and manages transactions."""

    def __init__(self, db_path="board_game.db"):
        self.db_path = db_path
        self._conn = sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row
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
                   status TEXT NOT NULL DEFAULT 'ongoing',
                   result_reason TEXT,
                   last_cached_at INTEGER)""",
            """CREATE TABLE IF NOT EXISTS operation_logs (
                   log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                   game_id INTEGER NOT NULL,
                   timestamp INTEGER NOT NULL,
                   operation TEXT NOT NULL,
                   detail TEXT NOT NULL DEFAULT '')""",
            "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
            "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
        ]
        with self._conn:
            for statement in statements:
                self._conn.execute(statement)

    def _write(self, sql, params=()):
        """Run a write statement in its own transaction. Returns (lastrowid, rowcount)."""
        with self._conn:
            cursor = self._conn.execute(sql, params)
            return cursor.lastrowid, cursor.rowcount

    def _read(self, sql, params=()):
        with self._conn:
            rows = self._conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def close(self):
        self._conn.close()

    # ----- players -----
    def create_player(self, name):
        """Insert a player. Returns the new player_id, or None if the name already exists."""
        try:
            last_id, _ = self._write(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name, int(time.time())),
            )
        except sqlite3.IntegrityError:
            return None
        return last_id

    def get_player(self, player_id):
        rows = self._read("SELECT * FROM players WHERE player_id = ?", (player_id,))
        return rows[0] if rows else None

    def list_players(self):
        return self._read("SELECT * FROM players ORDER BY player_id")

    def delete_player(self, player_id):
        _, rowcount = self._write("DELETE FROM players WHERE player_id = ?", (player_id,))
        return rowcount > 0

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Create an ongoing battle record and return its game_id."""
        if game_type not in GAME_TYPES:
            raise ValueError("unsupported game type: %r" % (game_type,))
        last_id, _ = self._write(
            """INSERT INTO games (game_type, player1_id, player2_id, start_time,
                                 total_moves, move_sequence, status, last_cached_at)
               VALUES (?, ?, ?, ?, 0, '', ?, ?)""",
            (game_type, player1_id, player2_id, int(start_time), STATUS_ONGOING, int(start_time)),
        )
        return last_id

    def save_progress(self, game_id, total_moves, move_sequence, timestamp=None):
        """Cache the current progress of an ongoing battle."""
        timestamp = int(time.time()) if timestamp is None else int(timestamp)
        _, rowcount = self._write(
            """UPDATE games SET total_moves = ?, move_sequence = ?, last_cached_at = ?
               WHERE game_id = ? AND status = ?""",
            (total_moves, move_sequence, timestamp, game_id, STATUS_ONGOING),
        )
        return rowcount > 0

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence,
                    result_reason="finished"):
        """Mark a battle as finished and store its final result."""
        _, rowcount = self._write(
            """UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?,
                                move_sequence = ?, status = ?, result_reason = ?,
                                last_cached_at = ?
               WHERE game_id = ?""",
            (winner_id, int(end_time), total_moves, move_sequence, STATUS_FINISHED,
             result_reason, int(end_time), game_id),
        )
        return rowcount > 0

    def get_game(self, game_id):
        rows = self._read("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def list_games(self, status=None, game_type=None):
        clauses = []
        params = []
        if status is not None:
            clauses.append("status = ?")
            params.append(status)
        if game_type is not None:
            clauses.append("game_type = ?")
            params.append(game_type)
        sql = "SELECT * FROM games"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY game_id"
        return self._read(sql, tuple(params))

    def get_unfinished_games(self):
        return self.list_games(status=STATUS_ONGOING)

    def list_finished_games(self, game_type=None):
        return self.list_games(status=STATUS_FINISHED, game_type=game_type)

    # ----- operation logs -----
    def add_log(self, game_id, operation, detail="", timestamp=None):
        timestamp = int(time.time()) if timestamp is None else int(timestamp)
        self._write(
            "INSERT INTO operation_logs (game_id, timestamp, operation, detail) VALUES (?, ?, ?, ?)",
            (game_id, timestamp, operation, detail),
        )

    def get_logs(self, game_id):
        return self._read(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    # ----- maintenance -----
    def clear_all(self):
        """Delete all players, battle records and logs."""
        with self._conn:
            self._conn.execute("DELETE FROM operation_logs")
            self._conn.execute("DELETE FROM games")
            self._conn.execute("DELETE FROM players")
