"""SQLite persistence layer with automatic table creation and transactions."""
import os
import sqlite3

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS players (
        player_id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        level INTEGER NOT NULL DEFAULT 1,
        created_at REAL NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS battles (
        battle_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL,
        player1_id TEXT NOT NULL,
        player2_id TEXT NOT NULL,
        start_time REAL NOT NULL,
        end_time REAL,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id TEXT,
        result TEXT,
        key_move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'in_progress',
        current_turn TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS moves (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        battle_id INTEGER NOT NULL REFERENCES battles(battle_id) ON DELETE CASCADE,
        move_number INTEGER NOT NULL,
        coordinate TEXT NOT NULL,
        timestamp REAL NOT NULL,
        is_undone INTEGER NOT NULL DEFAULT 0
    )""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        battle_id INTEGER NOT NULL REFERENCES battles(battle_id) ON DELETE CASCADE,
        operation_type TEXT NOT NULL,
        timestamp REAL NOT NULL,
        details TEXT NOT NULL DEFAULT ''
    )""",
    "CREATE INDEX IF NOT EXISTS idx_moves_battle ON moves(battle_id, move_number)",
    "CREATE INDEX IF NOT EXISTS idx_battles_status ON battles(status)",
]


class DatabaseManager:
    """Thin wrapper around sqlite3 used by all modules."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.create_tables()

    # ------------------------------------------------------------------ helpers
    def create_tables(self):
        with self.conn:
            for statement in SCHEMA:
                self.conn.execute(statement)

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def _query_one(self, sql, params=()):
        return self.conn.execute(sql, params).fetchone()

    def _query_all(self, sql, params=()):
        return self.conn.execute(sql, params).fetchall()

    def _write(self, sql, params=()):
        with self.conn:  # transaction: commit on success, rollback on error
            cursor = self.conn.execute(sql, params)
        return cursor

    # ------------------------------------------------------------------ players
    def create_player(self, player_id, name, level, created_at):
        self._write(
            "INSERT INTO players(player_id, name, level, created_at) VALUES (?, ?, ?, ?)",
            (player_id, name, level, created_at),
        )

    def delete_player(self, player_id):
        cursor = self._write("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cursor.rowcount > 0

    def get_player(self, player_id):
        return self._query_one("SELECT * FROM players WHERE player_id = ?", (player_id,))

    def list_players(self):
        return self._query_all("SELECT * FROM players ORDER BY created_at, player_id")

    def count_players(self):
        row = self._query_one("SELECT COUNT(*) AS n FROM players")
        return int(row["n"])

    def player_name_exists(self, name):
        row = self._query_one(
            "SELECT 1 FROM players WHERE name = ? COLLATE NOCASE", (name,)
        )
        return row is not None

    def player_id_exists(self, player_id):
        return self.get_player(player_id) is not None

    # ------------------------------------------------------------------ battles
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        cursor = self._write(
            """INSERT INTO battles(game_type, player1_id, player2_id, start_time,
                                   status, current_turn)
               VALUES (?, ?, ?, ?, 'in_progress', ?)""",
            (game_type, player1_id, player2_id, start_time, player1_id),
        )
        return cursor.lastrowid

    def update_current_turn(self, game_id, player_id):
        self._write(
            "UPDATE battles SET current_turn = ? WHERE battle_id = ?",
            (player_id, game_id),
        )

    def save_moves(self, game_id, moves):
        """moves: iterable of (move_number, coordinate, timestamp)."""
        rows = [(game_id, number, coord, ts) for number, coord, ts in moves]
        if not rows:
            return
        with self.conn:
            self.conn.executemany(
                """INSERT INTO moves(battle_id, move_number, coordinate, timestamp, is_undone)
                   VALUES (?, ?, ?, ?, 0)""",
                rows,
            )

    def mark_move_undone(self, game_id, move_number):
        self._write(
            "UPDATE moves SET is_undone = 1 WHERE battle_id = ? AND move_number = ?",
            (game_id, move_number),
        )

    def get_moves(self, game_id):
        return self._query_all(
            """SELECT * FROM moves WHERE battle_id = ? AND is_undone = 0
               ORDER BY move_number""",
            (game_id,),
        )

    def add_operation_log(self, game_id, operation_type, timestamp, details):
        self._write(
            """INSERT INTO operation_logs(battle_id, operation_type, timestamp, details)
               VALUES (?, ?, ?, ?)""",
            (game_id, operation_type, timestamp, details),
        )

    def get_operation_logs(self, game_id):
        return self._query_all(
            "SELECT * FROM operation_logs WHERE battle_id = ? ORDER BY id", (game_id,)
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence, result=None):
        if result is None:
            result = "win" if winner_id else "draw"
        self._write(
            """UPDATE battles
               SET winner_id = ?, end_time = ?, total_moves = ?, key_move_sequence = ?,
                   result = ?, status = 'finished', current_turn = NULL
               WHERE battle_id = ?""",
            (winner_id, end_time, total_moves, move_sequence, result, game_id),
        )

    def get_game(self, game_id):
        return self._query_one("SELECT * FROM battles WHERE battle_id = ?", (game_id,))

    def get_unfinished_game(self):
        return self._query_one(
            "SELECT * FROM battles WHERE status = 'in_progress' ORDER BY battle_id DESC LIMIT 1"
        )

    def list_battles(self):
        return self._query_all("SELECT * FROM battles ORDER BY battle_id DESC")

    def fetch_battles_started_before(self, timestamp):
        return self._query_all(
            "SELECT player1_id, player2_id, start_time FROM battles WHERE start_time <= ?",
            (timestamp,),
        )

    def fetch_finished_battles(self, player_id=None, game_type=None):
        sql = "SELECT * FROM battles WHERE status = 'finished'"
        params = []
        if player_id is not None:
            sql += " AND (player1_id = ? OR player2_id = ?)"
            params.extend([player_id, player_id])
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        sql += " ORDER BY start_time"
        return self._query_all(sql, tuple(params))

    def fetch_finished_move_sequences(self, game_type):
        return self._query_all(
            """SELECT key_move_sequence FROM battles
               WHERE status = 'finished' AND game_type = ?""",
            (game_type,),
        )

    def clear_all_data(self):
        with self.conn:
            self.conn.execute("DELETE FROM operation_logs")
            self.conn.execute("DELETE FROM moves")
            self.conn.execute("DELETE FROM battles")
            self.conn.execute("DELETE FROM players")
