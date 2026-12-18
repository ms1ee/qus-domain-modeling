import sqlite3

GAME_TYPES = ("gomoku", "xiangqi")
KEY_MOVE_COUNT = 10


class DatabaseManager:
    """SQLite persistence layer with automatic table creation and transactions."""

    def __init__(self, db_path="battle_data.db"):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        statements = (
            """CREATE TABLE IF NOT EXISTS players (
                player_id TEXT PRIMARY KEY,
                name TEXT NOT NULL UNIQUE,
                created_at REAL NOT NULL)""",
            """CREATE TABLE IF NOT EXISTS games (
                game_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
                player1_id TEXT NOT NULL,
                player2_id TEXT NOT NULL,
                start_time REAL NOT NULL,
                end_time REAL,
                winner_id TEXT,
                total_moves INTEGER NOT NULL DEFAULT 0,
                move_sequence TEXT NOT NULL DEFAULT '',
                key_move_sequence TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'ongoing')""",
            """CREATE TABLE IF NOT EXISTS operation_logs (
                log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_id INTEGER NOT NULL,
                operation TEXT NOT NULL,
                timestamp REAL NOT NULL,
                detail TEXT NOT NULL DEFAULT '')""",
            """CREATE TABLE IF NOT EXISTS system_state (
                state_key TEXT PRIMARY KEY,
                state_value TEXT)""",
        )
        with self.conn:
            for sql in statements:
                self.conn.execute(sql)

    def _write(self, sql, params=()):
        with self.conn:
            cur = self.conn.execute(sql, params)
            return cur.lastrowid

    def _query(self, sql, params=()):
        with self.conn:
            rows = self.conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def close(self):
        self.conn.close()

    # ---- battle records ----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unknown game type: {game_type}")
        return self._write(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, "
            "total_moves, move_sequence, key_move_sequence, status) "
            "VALUES (?, ?, ?, ?, 0, '', '', 'ongoing')",
            (game_type, player1_id, player2_id, start_time),
        )

    def update_game_progress(self, game_id, total_moves, move_sequence):
        self._write(
            "UPDATE games SET total_moves = ?, move_sequence = ? WHERE game_id = ?",
            (total_moves, move_sequence, game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        key_moves = ";".join([m for m in move_sequence.split(";") if m][:KEY_MOVE_COUNT])
        self._write(
            "UPDATE games SET status = 'finished', winner_id = ?, end_time = ?, "
            "total_moves = ?, move_sequence = ?, key_move_sequence = ? WHERE game_id = ?",
            (winner_id, end_time, total_moves, move_sequence, key_moves, game_id),
        )

    def get_game(self, game_id):
        rows = self._query("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def get_all_games(self, game_type=None, status=None):
        sql = "SELECT * FROM games WHERE 1=1"
        params = []
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        if status is not None:
            sql += " AND status = ?"
            params.append(status)
        sql += " ORDER BY game_id"
        return self._query(sql, params)

    def get_unfinished_games(self):
        return self.get_all_games(status="ongoing")

    # ---- operation logs ----
    def add_operation_log(self, game_id, operation, timestamp, detail=""):
        self._write(
            "INSERT INTO operation_logs (game_id, operation, timestamp, detail) VALUES (?, ?, ?, ?)",
            (game_id, operation, timestamp, detail),
        )

    def get_operation_logs(self, game_id):
        return self._query(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        )

    # ---- players ----
    def add_player(self, player_id, name, created_at):
        self._write(
            "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
            (player_id, name, created_at),
        )

    def delete_player(self, player_id):
        with self.conn:
            cur = self.conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cur.rowcount > 0

    def list_players(self):
        return self._query("SELECT * FROM players ORDER BY created_at, player_id")

    def get_player(self, player_id):
        rows = self._query("SELECT * FROM players WHERE player_id = ?", (player_id,))
        return rows[0] if rows else None

    def get_player_by_name(self, name):
        rows = self._query("SELECT * FROM players WHERE name = ?", (name,))
        return rows[0] if rows else None

    def count_players(self):
        return self._query("SELECT COUNT(*) AS n FROM players")[0]["n"]

    # ---- system state ----
    def set_state(self, key, value):
        self._write(
            "INSERT OR REPLACE INTO system_state (state_key, state_value) VALUES (?, ?)",
            (key, value),
        )

    def get_state(self, key, default=None):
        rows = self._query("SELECT state_value FROM system_state WHERE state_key = ?", (key,))
        if not rows or rows[0]["state_value"] in (None, ""):
            return default
        return rows[0]["state_value"]

    # ---- maintenance ----
    def clear_all_data(self):
        with self.conn:
            for table in ("operation_logs", "games", "players", "system_state"):
                self.conn.execute(f"DELETE FROM {table}")
