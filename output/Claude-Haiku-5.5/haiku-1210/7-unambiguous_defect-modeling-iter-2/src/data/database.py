"""SQLite persistence layer: players, battle records, operation logs and system state."""

import os
import sqlite3
import time

GAME_TYPES = ("gomoku", "xiangqi")

SCHEMA = """
CREATE TABLE IF NOT EXISTS players (
    player_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS battles (
    battle_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_type TEXT NOT NULL,
    player1_id TEXT NOT NULL,
    player2_id TEXT NOT NULL,
    start_time REAL NOT NULL,
    end_time REAL,
    total_moves INTEGER NOT NULL DEFAULT 0,
    winner_id TEXT,
    result TEXT,
    status TEXT NOT NULL DEFAULT 'unfinished',
    key_move_sequence TEXT NOT NULL DEFAULT '',
    board_style TEXT NOT NULL DEFAULT 'standard'
);
CREATE TABLE IF NOT EXISTS operation_logs (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    battle_id INTEGER,
    operation_type TEXT NOT NULL,
    timestamp REAL NOT NULL,
    detail TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS system_state (
    state_id INTEGER PRIMARY KEY CHECK (state_id = 1),
    last_exit_time REAL,
    has_unfinished_battle INTEGER NOT NULL DEFAULT 0,
    battle_id INTEGER
);
INSERT OR IGNORE INTO system_state (state_id, has_unfinished_battle) VALUES (1, 0);
"""


class DatabaseManager:
    """Thin wrapper around sqlite3 with automatic table creation and transactions."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        self.conn.executescript(SCHEMA)

    def close(self):
        self.conn.close()

    # ----- generic helpers -----
    def execute(self, sql, params=()):
        """Execute a write statement inside a transaction and return the cursor."""
        with self.conn:
            return self.conn.execute(sql, params)

    def query(self, sql, params=()):
        """Run a read query and return a list of dict rows."""
        cur = self.conn.execute(sql, params)
        return [dict(row) for row in cur.fetchall()]

    # ----- battles -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time, board_style="standard"):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        cur = self.execute(
            "INSERT INTO battles (game_type, player1_id, player2_id, start_time, total_moves, "
            "status, key_move_sequence, board_style) VALUES (?, ?, ?, ?, 0, 'unfinished', '', ?)",
            (game_type, player1_id, player2_id, float(start_time), board_style),
        )
        return cur.lastrowid

    def update_battle_progress(self, battle_id, total_moves, move_sequence):
        self.execute(
            "UPDATE battles SET total_moves = ?, key_move_sequence = ? WHERE battle_id = ?",
            (total_moves, move_sequence, battle_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence, result=None):
        if result is None:
            result = "win" if winner_id else "draw"
        with self.conn:
            self.conn.execute(
                "UPDATE battles SET winner_id = ?, end_time = ?, total_moves = ?, "
                "key_move_sequence = ?, result = ?, status = 'finished' WHERE battle_id = ?",
                (winner_id, float(end_time), total_moves, move_sequence, result, game_id),
            )
            self.conn.execute(
                "UPDATE system_state SET has_unfinished_battle = 0, battle_id = NULL "
                "WHERE state_id = 1 AND battle_id = ?",
                (game_id,),
            )

    def get_battle(self, battle_id):
        rows = self.query("SELECT * FROM battles WHERE battle_id = ?", (battle_id,))
        return rows[0] if rows else None

    def list_battles(self):
        return self.query("SELECT * FROM battles ORDER BY battle_id")

    def list_unfinished_battles(self):
        return self.query("SELECT * FROM battles WHERE status = 'unfinished' ORDER BY battle_id")

    # ----- operation logs -----
    def add_operation_log(self, battle_id, operation_type, timestamp, detail=""):
        self.execute(
            "INSERT INTO operation_logs (battle_id, operation_type, timestamp, detail) VALUES (?, ?, ?, ?)",
            (battle_id, operation_type, float(timestamp), detail),
        )

    def get_operation_logs(self, battle_id):
        return self.query(
            "SELECT * FROM operation_logs WHERE battle_id = ? ORDER BY log_id", (battle_id,)
        )

    # ----- system state -----
    def set_system_state(self, has_unfinished, battle_id=None):
        self.execute(
            "UPDATE system_state SET has_unfinished_battle = ?, battle_id = ?, last_exit_time = ? "
            "WHERE state_id = 1",
            (1 if has_unfinished else 0, battle_id, time.time()),
        )

    def get_system_state(self):
        rows = self.query("SELECT * FROM system_state WHERE state_id = 1")
        if not rows:
            return {"lastExitTime": None, "hasUnfinishedBattle": False, "battleId": None}
        row = rows[0]
        return {
            "lastExitTime": row["last_exit_time"],
            "hasUnfinishedBattle": bool(row["has_unfinished_battle"]),
            "battleId": row["battle_id"],
        }

    # ----- players -----
    def create_player(self, player_id, name, created_at):
        self.execute(
            "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
            (player_id, name, float(created_at)),
        )

    def list_players(self):
        return self.query("SELECT * FROM players ORDER BY player_id")

    def get_player(self, player_id):
        rows = self.query("SELECT * FROM players WHERE player_id = ?", (player_id,))
        return rows[0] if rows else None

    def delete_player(self, player_id):
        cur = self.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cur.rowcount > 0

    def count_players(self):
        return self.query("SELECT COUNT(*) AS cnt FROM players")[0]["cnt"]

    # ----- maintenance -----
    def clear_all_data(self):
        with self.conn:
            self.conn.execute("DELETE FROM battles")
            self.conn.execute("DELETE FROM operation_logs")
            self.conn.execute("DELETE FROM players")
            self.conn.execute(
                "UPDATE system_state SET has_unfinished_battle = 0, battle_id = NULL, last_exit_time = NULL "
                "WHERE state_id = 1"
            )
