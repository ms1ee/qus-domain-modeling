"""SQLite persistence layer for battle records, players and operation logs."""
import sqlite3
import time

SCHEMA_VERSION = 2
VALID_GAME_TYPES = ("gomoku", "xiangqi")
KEY_MOVE_COUNT = 6


class DatabaseManager:
    """Manages the SQLite database, creating tables automatically and wrapping writes in transactions."""

    def __init__(self, db_path="board_games.db"):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        statements = [
            """CREATE TABLE IF NOT EXISTS players (
                player_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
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
                victory_result TEXT,
                winner_id TEXT,
                key_move_sequence TEXT NOT NULL DEFAULT '',
                move_sequence TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'ongoing',
                board_style TEXT NOT NULL DEFAULT 'standard'
            )""",
            """CREATE TABLE IF NOT EXISTS operation_logs (
                log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                battle_id INTEGER,
                operation_type TEXT NOT NULL,
                timestamp REAL NOT NULL,
                details TEXT NOT NULL DEFAULT ''
            )""",
        ]
        with self.conn:
            for statement in statements:
                self.conn.execute(statement)
            self.conn.execute("PRAGMA user_version = %d" % SCHEMA_VERSION)

    def close(self):
        self.conn.close()

    def get_schema_version(self):
        row = self.conn.execute("PRAGMA user_version").fetchone()
        return row[0]

    def _query(self, sql, params=()):
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    def _write(self, sql, params=()):
        with self.conn:
            cursor = self.conn.execute(sql, params)
            return cursor.lastrowid

    # ----- battles -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time, board_style="standard"):
        if game_type not in VALID_GAME_TYPES:
            raise ValueError("unsupported game type: %s" % game_type)
        return self._write(
            "INSERT INTO battles (game_type, player1_id, player2_id, start_time, total_moves, "
            "move_sequence, status, board_style) VALUES (?, ?, ?, ?, 0, '', 'ongoing', ?)",
            (game_type, player1_id, player2_id, start_time, board_style),
        )

    def save_progress(self, game_id, total_moves, move_sequence):
        self._write(
            "UPDATE battles SET total_moves = ?, move_sequence = ? WHERE battle_id = ?",
            (total_moves, move_sequence, game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence, victory_result=None):
        if victory_result is None:
            victory_result = "draw" if winner_id is None else "win"
        key_moves = " ".join(move_sequence.split()[:KEY_MOVE_COUNT])
        self._write(
            "UPDATE battles SET end_time = ?, total_moves = ?, move_sequence = ?, winner_id = ?, "
            "victory_result = ?, key_move_sequence = ?, status = 'finished' WHERE battle_id = ?",
            (end_time, total_moves, move_sequence, winner_id, victory_result, key_moves, game_id),
        )

    def get_game(self, game_id):
        rows = self._query("SELECT * FROM battles WHERE battle_id = ?", (game_id,))
        return rows[0] if rows else None

    def list_games(self, status=None):
        if status is None:
            return self._query("SELECT * FROM battles ORDER BY battle_id")
        return self._query("SELECT * FROM battles WHERE status = ? ORDER BY battle_id", (status,))

    def get_ongoing_games(self):
        return self.list_games(status="ongoing")

    def get_finished_games(self, game_type=None):
        games = self.list_games(status="finished")
        if game_type is None:
            return games
        return [game for game in games if game["game_type"] == game_type]

    # ----- operation logs -----
    def add_log(self, operation_type, details="", battle_id=None):
        self._write(
            "INSERT INTO operation_logs (battle_id, operation_type, timestamp, details) VALUES (?, ?, ?, ?)",
            (battle_id, operation_type, time.time(), details),
        )

    def list_logs(self, battle_id=None):
        if battle_id is None:
            return self._query("SELECT * FROM operation_logs ORDER BY log_id")
        return self._query(
            "SELECT * FROM operation_logs WHERE battle_id = ? ORDER BY log_id", (battle_id,)
        )

    # ----- players -----
    def add_player(self, player_id, name, created_at):
        self._write(
            "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
            (player_id, name, created_at),
        )

    def get_player(self, player_id):
        rows = self._query("SELECT * FROM players WHERE player_id = ?", (player_id,))
        return rows[0] if rows else None

    def get_player_by_name(self, name):
        rows = self._query("SELECT * FROM players WHERE name = ? ORDER BY created_at LIMIT 1", (name,))
        return rows[0] if rows else None

    def list_players(self):
        return self._query("SELECT * FROM players ORDER BY created_at, name")

    def delete_player(self, player_id):
        with self.conn:
            cursor = self.conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cursor.rowcount > 0

    # ----- maintenance -----
    def clear_all(self):
        with self.conn:
            self.conn.execute("DELETE FROM operation_logs")
            self.conn.execute("DELETE FROM battles")
            self.conn.execute("DELETE FROM players")
