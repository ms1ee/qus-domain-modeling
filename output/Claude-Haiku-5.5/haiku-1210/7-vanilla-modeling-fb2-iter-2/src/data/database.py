"""SQLite persistence for players, battles, cached moves, operation logs and system state."""

import os
import sqlite3

GAME_TYPES = ("gomoku", "xiangqi")
KEY_MOVE_COUNT = 10
STATUS_IN_PROGRESS = "in_progress"
STATUS_FINISHED = "finished"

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
    key_move_sequence TEXT,
    move_sequence TEXT,
    status TEXT NOT NULL DEFAULT 'in_progress'
);
CREATE TABLE IF NOT EXISTS battle_moves (
    battle_id INTEGER NOT NULL,
    move_number INTEGER NOT NULL,
    player_id TEXT NOT NULL,
    coordinate TEXT NOT NULL,
    timestamp REAL NOT NULL,
    PRIMARY KEY (battle_id, move_number)
);
CREATE TABLE IF NOT EXISTS operation_logs (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    battle_id INTEGER,
    operation_type TEXT NOT NULL,
    timestamp REAL NOT NULL,
    details TEXT
);
CREATE TABLE IF NOT EXISTS system_state (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    last_exit_time REAL,
    unfinished_battle_id INTEGER
);
"""

DATA_TABLES = ("battle_moves", "operation_logs", "battles", "players", "system_state")


class DatabaseManager:
    """Thin transactional wrapper around a SQLite database."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    # ----- low level helpers -------------------------------------------
    def _write(self, sql, params=()):
        with self.conn:
            return self.conn.execute(sql, params)

    def _write_many(self, sql, rows):
        with self.conn:
            self.conn.executemany(sql, rows)

    def _read(self, sql, params=()):
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    def _read_one(self, sql, params=()):
        row = self.conn.execute(sql, params).fetchone()
        return dict(row) if row is not None else None

    # ----- battles -----------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        cursor = self._write(
            "INSERT INTO battles (game_type, player1_id, player2_id, start_time, "
            "total_moves, status) VALUES (?, ?, ?, ?, 0, ?)",
            (game_type, player1_id, player2_id, start_time, STATUS_IN_PROGRESS),
        )
        return cursor.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence, result=None):
        if not isinstance(move_sequence, str):
            move_sequence = " ".join(move_sequence)
        key_sequence = " ".join(move_sequence.split()[:KEY_MOVE_COUNT])
        if result is None:
            result = "draw" if winner_id is None else "win"
        self._write(
            "UPDATE battles SET end_time=?, total_moves=?, winner_id=?, result=?, "
            "key_move_sequence=?, move_sequence=?, status=? WHERE battle_id=?",
            (end_time, total_moves, winner_id, result, key_sequence,
             move_sequence, STATUS_FINISHED, game_id),
        )

    def update_progress(self, game_id, total_moves):
        self._write("UPDATE battles SET total_moves=? WHERE battle_id=?", (total_moves, game_id))

    def get_battle(self, game_id):
        return self._read_one("SELECT * FROM battles WHERE battle_id=?", (game_id,))

    def list_battles(self):
        return self._read("SELECT * FROM battles ORDER BY battle_id")

    def get_unfinished_battles(self):
        return self._read(
            "SELECT * FROM battles WHERE status=? ORDER BY battle_id", (STATUS_IN_PROGRESS,)
        )

    def query_battles(self, since=None, game_type=None, finished_only=False):
        sql = "SELECT * FROM battles WHERE 1=1"
        params = []
        if since is not None:
            sql += " AND start_time >= ?"
            params.append(since)
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        if finished_only:
            sql += " AND status = ?"
            params.append(STATUS_FINISHED)
        sql += " ORDER BY start_time, battle_id"
        return self._read(sql, params)

    # ----- move cache --------------------------------------------------
    def replace_moves(self, game_id, rows):
        """rows: iterable of (move_number, player_id, coordinate, timestamp)."""
        with self.conn:
            self.conn.execute("DELETE FROM battle_moves WHERE battle_id=?", (game_id,))
            self.conn.executemany(
                "INSERT INTO battle_moves (battle_id, move_number, player_id, coordinate, timestamp) "
                "VALUES (?, ?, ?, ?, ?)",
                [(game_id,) + tuple(r) for r in rows],
            )

    def delete_moves_from(self, game_id, move_number):
        with self.conn:
            self.conn.execute(
                "DELETE FROM battle_moves WHERE battle_id=? AND move_number>=?",
                (game_id, move_number),
            )
            self.conn.execute(
                "UPDATE battles SET total_moves=? WHERE battle_id=?",
                (max(0, move_number - 1), game_id),
            )

    def load_moves(self, game_id):
        return self._read(
            "SELECT * FROM battle_moves WHERE battle_id=? ORDER BY move_number", (game_id,)
        )

    # ----- players -----------------------------------------------------
    def save_player(self, player_id, name, created_at):
        self._write(
            "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
            (player_id, name, created_at),
        )

    def delete_player(self, player_id):
        cursor = self._write("DELETE FROM players WHERE player_id=?", (player_id,))
        return cursor.rowcount > 0

    def get_player(self, player_id):
        return self._read_one("SELECT * FROM players WHERE player_id=?", (player_id,))

    def list_players(self):
        return self._read("SELECT * FROM players ORDER BY created_at, player_id")

    def count_players(self):
        row = self._read_one("SELECT COUNT(*) AS n FROM players")
        return int(row["n"]) if row else 0

    def player_name_exists(self, name):
        row = self._read_one(
            "SELECT player_id FROM players WHERE lower(name)=lower(?)", (name,)
        )
        return row is not None

    # ----- logs --------------------------------------------------------
    def log_operation(self, battle_id, operation_type, details, timestamp):
        self._write(
            "INSERT INTO operation_logs (battle_id, operation_type, timestamp, details) "
            "VALUES (?, ?, ?, ?)",
            (battle_id, operation_type, timestamp, details),
        )

    def get_operation_logs(self, battle_id=None):
        if battle_id is None:
            return self._read("SELECT * FROM operation_logs ORDER BY log_id")
        return self._read(
            "SELECT * FROM operation_logs WHERE battle_id=? ORDER BY log_id", (battle_id,)
        )

    # ----- system state ------------------------------------------------
    def get_system_state(self):
        row = self._read_one("SELECT * FROM system_state WHERE id=1")
        if row is None:
            return {"last_exit_time": None, "unfinished_battle_id": None}
        return {
            "last_exit_time": row["last_exit_time"],
            "unfinished_battle_id": row["unfinished_battle_id"],
        }

    def _update_state(self, field, value):
        state = self.get_system_state()
        state[field] = value
        self._write(
            "INSERT OR REPLACE INTO system_state (id, last_exit_time, unfinished_battle_id) "
            "VALUES (1, ?, ?)",
            (state["last_exit_time"], state["unfinished_battle_id"]),
        )

    def set_unfinished_battle(self, battle_id):
        self._update_state("unfinished_battle_id", battle_id)

    def record_exit(self, timestamp):
        self._update_state("last_exit_time", timestamp)

    # ----- maintenance -------------------------------------------------
    def clear_all_data(self):
        with self.conn:
            for table in DATA_TABLES:
                self.conn.execute(f"DELETE FROM {table}")
