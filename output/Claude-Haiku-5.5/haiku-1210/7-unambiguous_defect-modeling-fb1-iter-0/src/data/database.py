"""SQLite persistence for players, battles and operation logs."""
import os
import sqlite3

GAME_TYPES = ("gomoku", "xiangqi")
KEY_MOVE_COUNT = 10


def _normalize_player_id(value):
    """Accept either a player ID string or a Player-like object exposing player_id."""
    if value is None:
        return None
    if hasattr(value, "player_id"):
        return str(value.player_id)
    return str(value)


class DatabaseManager:
    """Owns the SQLite connection. Every write runs inside a transaction."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        statements = [
            """CREATE TABLE IF NOT EXISTS players (
                player_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                created_at REAL NOT NULL)""",
            """CREATE TABLE IF NOT EXISTS battles (
                battle_id INTEGER PRIMARY KEY AUTOINCREMENT,
                board_id TEXT NOT NULL,
                game_type TEXT NOT NULL,
                player1_id TEXT NOT NULL,
                player2_id TEXT NOT NULL,
                start_time REAL NOT NULL,
                end_time REAL,
                total_moves INTEGER NOT NULL DEFAULT 0,
                winner_id TEXT,
                result TEXT,
                key_move_sequence TEXT,
                move_sequence TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'in_progress')""",
            """CREATE TABLE IF NOT EXISTS operation_logs (
                log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                battle_id INTEGER NOT NULL,
                operation_type TEXT NOT NULL,
                timestamp REAL NOT NULL,
                detail TEXT)""",
        ]
        with self.conn:
            for statement in statements:
                self.conn.execute(statement)

    def close(self):
        self.conn.close()

    def _query(self, sql, params=()):
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    def _query_one(self, sql, params=()):
        row = self.conn.execute(sql, params).fetchone()
        return dict(row) if row is not None else None

    # ----- battles -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"未知的游戏类型: {game_type}")
        with self.conn:
            cursor = self.conn.execute(
                """INSERT INTO battles (board_id, game_type, player1_id, player2_id, start_time, status)
                   VALUES (?, ?, ?, ?, ?, 'in_progress')""",
                (f"{game_type}_board", game_type, _normalize_player_id(player1_id),
                 _normalize_player_id(player2_id), float(start_time)),
            )
            return cursor.lastrowid

    def update_battle_progress(self, game_id, total_moves, move_sequence):
        with self.conn:
            self.conn.execute(
                "UPDATE battles SET total_moves = ?, move_sequence = ? WHERE battle_id = ?",
                (int(total_moves), move_sequence, game_id),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        moves = [m for m in move_sequence.split(",") if m] if move_sequence else []
        key_sequence = ",".join(moves[:KEY_MOVE_COUNT])
        winner = _normalize_player_id(winner_id)
        result = "win" if winner else "abandoned"
        with self.conn:
            self.conn.execute(
                """UPDATE battles SET end_time = ?, total_moves = ?, move_sequence = ?,
                   key_move_sequence = ?, winner_id = ?, result = ?, status = 'finished'
                   WHERE battle_id = ?""",
                (float(end_time), int(total_moves), move_sequence, key_sequence,
                 winner, result, game_id),
            )

    def get_battle(self, battle_id):
        return self._query_one("SELECT * FROM battles WHERE battle_id = ?", (battle_id,))

    def list_battles(self, game_type=None, status=None, since=None):
        sql = "SELECT * FROM battles WHERE 1=1"
        params = []
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        if status:
            sql += " AND status = ?"
            params.append(status)
        if since is not None:
            sql += " AND start_time >= ?"
            params.append(float(since))
        sql += " ORDER BY battle_id"
        return self._query(sql, params)

    # ----- operation logs -----
    def add_operation_log(self, battle_id, operation_type, detail, timestamp):
        with self.conn:
            self.conn.execute(
                "INSERT INTO operation_logs (battle_id, operation_type, timestamp, detail) VALUES (?, ?, ?, ?)",
                (battle_id, operation_type, float(timestamp), detail),
            )

    def list_operation_logs(self, battle_id):
        return self._query(
            "SELECT * FROM operation_logs WHERE battle_id = ? ORDER BY log_id", (battle_id,)
        )

    # ----- players -----
    def add_player(self, player_id, name, created_at):
        with self.conn:
            self.conn.execute(
                "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
                (_normalize_player_id(player_id), name, float(created_at)),
            )

    def get_player(self, player_id):
        return self._query_one("SELECT * FROM players WHERE player_id = ?",
                               (_normalize_player_id(player_id),))

    def list_players(self):
        return self._query("SELECT * FROM players ORDER BY player_id")

    def count_players(self):
        row = self._query_one("SELECT COUNT(*) AS cnt FROM players")
        return int(row["cnt"]) if row else 0

    def name_exists(self, name):
        return self._query_one("SELECT 1 AS found FROM players WHERE name = ?", (name,)) is not None

    def delete_player(self, player_id):
        with self.conn:
            cursor = self.conn.execute("DELETE FROM players WHERE player_id = ?",
                                       (_normalize_player_id(player_id),))
            return cursor.rowcount > 0

    # ----- maintenance -----
    def clear_all(self):
        with self.conn:
            self.conn.execute("DELETE FROM operation_logs")
            self.conn.execute("DELETE FROM battles")
            self.conn.execute("DELETE FROM players")
