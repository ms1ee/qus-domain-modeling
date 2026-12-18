"""SQLite persistence layer for players, battles and operation logs."""

import os
import sqlite3
import time

VALID_GAME_TYPES = ("gomoku", "xiangqi")
KEY_MOVE_COUNT = 10
STATUS_IN_PROGRESS = "in_progress"
STATUS_FINISHED = "finished"


class DatabaseManager:
    """Manages the SQLite database; tables are created automatically."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        statements = [
            """CREATE TABLE IF NOT EXISTS players (
                   player_id TEXT PRIMARY KEY,
                   name TEXT NOT NULL,
                   created_at REAL NOT NULL)""",
            """CREATE TABLE IF NOT EXISTS battles (
                   battle_id INTEGER PRIMARY KEY AUTOINCREMENT,
                   game_type TEXT NOT NULL,
                   player1_id TEXT NOT NULL,
                   player2_id TEXT NOT NULL,
                   start_time REAL NOT NULL,
                   end_time REAL,
                   winner_id TEXT,
                   total_moves INTEGER NOT NULL DEFAULT 0,
                   move_sequence TEXT NOT NULL DEFAULT '',
                   key_move_sequence TEXT NOT NULL DEFAULT '',
                   result TEXT,
                   status TEXT NOT NULL DEFAULT 'in_progress')""",
            """CREATE TABLE IF NOT EXISTS operation_logs (
                   log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                   battle_id INTEGER NOT NULL,
                   operation_type TEXT NOT NULL,
                   timestamp REAL NOT NULL,
                   description TEXT NOT NULL DEFAULT '')""",
            "CREATE INDEX IF NOT EXISTS idx_battles_start ON battles(start_time)",
            "CREATE INDEX IF NOT EXISTS idx_logs_battle ON operation_logs(battle_id)",
        ]
        with self._conn:
            for statement in statements:
                self._conn.execute(statement)

    def close(self):
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    # ---------------------------------------------------------- helpers
    def _write(self, sql, params=()):
        """Executes a write statement inside a transaction (commit or rollback)."""
        with self._conn:
            return self._conn.execute(sql, params)

    def _read(self, sql, params=()):
        return [dict(row) for row in self._conn.execute(sql, params).fetchall()]

    # ---------------------------------------------------------- players
    def add_player(self, player_id, name, created_at=None):
        try:
            self._write(
                "INSERT INTO players(player_id, name, created_at) VALUES (?, ?, ?)",
                (player_id, name, created_at if created_at is not None else time.time()),
            )
        except sqlite3.IntegrityError:
            return False
        return True

    def list_players(self):
        return self._read("SELECT player_id, name, created_at FROM players ORDER BY player_id")

    def get_player(self, player_id):
        rows = self._read(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?", (player_id,)
        )
        return rows[0] if rows else None

    def delete_player(self, player_id):
        cur = self._write("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cur.rowcount > 0

    def count_players(self):
        return self._read("SELECT COUNT(*) AS n FROM players")[0]["n"]

    # ----------------------------------------------------------- battles
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in VALID_GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        cur = self._write(
            "INSERT INTO battles(game_type, player1_id, player2_id, start_time, status) "
            "VALUES (?, ?, ?, ?, ?)",
            (game_type, player1_id, player2_id, start_time, STATUS_IN_PROGRESS),
        )
        return cur.lastrowid

    def update_game_progress(self, game_id, total_moves, move_sequence):
        self._write(
            "UPDATE battles SET total_moves = ?, move_sequence = ? "
            "WHERE battle_id = ? AND status = ?",
            (total_moves, move_sequence or "", game_id, STATUS_IN_PROGRESS),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence,
                    result=None):
        move_sequence = move_sequence or ""
        key_moves = " ".join(move_sequence.split()[:KEY_MOVE_COUNT])
        if result is None:
            result = "draw" if winner_id is None else "win"
        self._write(
            "UPDATE battles SET winner_id = ?, end_time = ?, total_moves = ?, "
            "move_sequence = ?, key_move_sequence = ?, result = ?, status = ? "
            "WHERE battle_id = ?",
            (winner_id, end_time, total_moves, move_sequence, key_moves, result,
             STATUS_FINISHED, game_id),
        )

    def add_operation_log(self, battle_id, operation_type, description, timestamp=None):
        self._write(
            "INSERT INTO operation_logs(battle_id, operation_type, timestamp, description) "
            "VALUES (?, ?, ?, ?)",
            (battle_id, operation_type,
             timestamp if timestamp is not None else time.time(), description or ""),
        )

    def get_operation_logs(self, battle_id):
        return self._read(
            "SELECT log_id, battle_id, operation_type, timestamp, description "
            "FROM operation_logs WHERE battle_id = ? ORDER BY log_id",
            (battle_id,),
        )

    def get_battle(self, battle_id):
        rows = self._read("SELECT * FROM battles WHERE battle_id = ?", (battle_id,))
        return rows[0] if rows else None

    def get_battles(self, status=None, game_type=None):
        clauses, params = [], []
        if status is not None:
            clauses.append("status = ?")
            params.append(status)
        if game_type is not None:
            clauses.append("game_type = ?")
            params.append(game_type)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        return self._read(f"SELECT * FROM battles{where} ORDER BY battle_id", tuple(params))

    def get_unfinished_battles(self):
        return self.get_battles(status=STATUS_IN_PROGRESS)

    def clear_all(self):
        with self._conn:
            self._conn.execute("DELETE FROM operation_logs")
            self._conn.execute("DELETE FROM battles")
            self._conn.execute("DELETE FROM players")
