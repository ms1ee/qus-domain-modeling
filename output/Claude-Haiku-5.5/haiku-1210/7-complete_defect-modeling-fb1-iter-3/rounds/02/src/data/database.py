"""SQLite persistence layer for players, battle records and operation logs."""

import sqlite3

GAME_TYPES = ("gomoku", "xiangqi")
KEY_MOVE_COUNT = 10
STATUS_IN_PROGRESS = "in_progress"
STATUS_FINISHED = "finished"
STATUS_ABANDONED = "abandoned"

SCHEMA = """
CREATE TABLE IF NOT EXISTS players (
    player_id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS battles (
    battle_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_type TEXT NOT NULL,
    player1_id TEXT NOT NULL,
    player2_id TEXT NOT NULL,
    start_time INTEGER NOT NULL,
    end_time INTEGER,
    total_moves INTEGER NOT NULL DEFAULT 0,
    victory_result TEXT,
    winner_id TEXT,
    key_move_sequence TEXT NOT NULL DEFAULT '',
    move_sequence TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'in_progress',
    forfeited INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS operation_logs (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    battle_id INTEGER NOT NULL,
    operation_type TEXT NOT NULL,
    timestamp INTEGER NOT NULL,
    description TEXT NOT NULL DEFAULT ''
);
"""


class DatabaseManager:
    """Owns the SQLite connection and exposes the persistence operations."""

    def __init__(self, db_path):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.tables_created = False
        self._create_tables()

    # ------------------------------------------------------------------ setup
    def _create_tables(self):
        self.conn.executescript(SCHEMA)
        self.conn.commit()
        self.tables_created = True

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def _write(self, sql, params=()):
        """Run a write statement inside a transaction (commit or roll back)."""
        with self.conn:
            return self.conn.execute(sql, params)

    def _fetch_all(self, sql, params=()):
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    def _fetch_one(self, sql, params=()):
        row = self.conn.execute(sql, params).fetchone()
        return dict(row) if row else None

    # ---------------------------------------------------------------- players
    def create_player(self, player_id, name, created_at):
        self._write(
            "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
            (player_id, name, created_at),
        )

    def get_player(self, player_id):
        return self._fetch_one("SELECT * FROM players WHERE player_id = ?", (player_id,))

    def get_player_by_name(self, name):
        return self._fetch_one("SELECT * FROM players WHERE name = ?", (name,))

    def list_players(self):
        return self._fetch_all("SELECT * FROM players ORDER BY created_at, name")

    def get_player_names(self):
        return {row["player_id"]: row["name"] for row in self.list_players()}

    def delete_player(self, player_id):
        cursor = self._write("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cursor.rowcount > 0

    # ---------------------------------------------------------------- battles
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        cursor = self._write(
            "INSERT INTO battles (game_type, player1_id, player2_id, start_time, status) "
            "VALUES (?, ?, ?, ?, ?)",
            (game_type, player1_id, player2_id, int(start_time), STATUS_IN_PROGRESS),
        )
        return cursor.lastrowid

    def save_progress(self, game_id, move_sequence, total_moves):
        self._write(
            "UPDATE battles SET move_sequence = ?, total_moves = ? WHERE battle_id = ?",
            (move_sequence, int(total_moves), game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        key_moves = " ".join(move_sequence.split()[:KEY_MOVE_COUNT])
        victory_result = "win" if winner_id else "draw"
        self._write(
            "UPDATE battles SET end_time = ?, total_moves = ?, winner_id = ?, "
            "move_sequence = ?, key_move_sequence = ?, status = ?, victory_result = ? "
            "WHERE battle_id = ?",
            (
                int(end_time),
                int(total_moves),
                winner_id,
                move_sequence,
                key_moves,
                STATUS_FINISHED,
                victory_result,
                game_id,
            ),
        )

    def update_result_detail(self, game_id, victory_result, forfeited):
        self._write(
            "UPDATE battles SET victory_result = ?, forfeited = ? WHERE battle_id = ?",
            (victory_result, 1 if forfeited else 0, game_id),
        )

    def mark_abandoned(self, game_id, end_time=None):
        self._write(
            "UPDATE battles SET status = ?, end_time = ? WHERE battle_id = ?",
            (STATUS_ABANDONED, int(end_time) if end_time else None, game_id),
        )

    def get_battle(self, game_id):
        return self._fetch_one("SELECT * FROM battles WHERE battle_id = ?", (game_id,))

    def list_battles(self):
        return self._fetch_all("SELECT * FROM battles ORDER BY battle_id")

    def list_unfinished_games(self):
        return self._fetch_all(
            "SELECT * FROM battles WHERE status = ? ORDER BY start_time, battle_id",
            (STATUS_IN_PROGRESS,),
        )

    def fetch_battles_for_analysis(self):
        return self._fetch_all(
            "SELECT battle_id, game_type, player1_id, player2_id, start_time, end_time, "
            "winner_id, status, forfeited, victory_result, move_sequence FROM battles "
            "ORDER BY start_time, battle_id"
        )

    # ------------------------------------------------------------------ logs
    def log_operation(self, battle_id, operation_type, description, timestamp):
        self._write(
            "INSERT INTO operation_logs (battle_id, operation_type, timestamp, description) "
            "VALUES (?, ?, ?, ?)",
            (battle_id, operation_type, int(timestamp), description),
        )

    def list_operation_logs(self, battle_id):
        return self._fetch_all(
            "SELECT * FROM operation_logs WHERE battle_id = ? ORDER BY log_id",
            (battle_id,),
        )

    # ------------------------------------------------------------- maintenance
    def clear_all(self):
        with self.conn:
            self.conn.execute("DELETE FROM operation_logs")
            self.conn.execute("DELETE FROM battles")
            self.conn.execute("DELETE FROM players")
