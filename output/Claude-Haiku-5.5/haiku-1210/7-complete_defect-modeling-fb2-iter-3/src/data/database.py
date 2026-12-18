"""SQLite data access layer with automatic table creation and transactions."""

import contextlib
import datetime
import os
import sqlite3
import threading

GAME_TYPES = ("gomoku", "xiangqi")
GAME_TYPE_ALIASES = {
    "gomoku": "gomoku",
    "五子棋": "gomoku",
    "xiangqi": "xiangqi",
    "chinese chess": "xiangqi",
    "中国象棋": "xiangqi",
    "象棋": "xiangqi",
}

_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS players (
        player_id TEXT PRIMARY KEY,
        name TEXT NOT NULL UNIQUE,
        created_at INTEGER NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS battles (
        battle_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
        player1_id TEXT NOT NULL,
        player2_id TEXT NOT NULL,
        start_time INTEGER NOT NULL,
        end_time INTEGER,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id TEXT,
        victory_result TEXT,
        key_move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'ongoing',
        current_player_turn TEXT)""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        battle_id INTEGER NOT NULL,
        operation_type TEXT NOT NULL,
        timestamp INTEGER NOT NULL,
        details TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS battle_snapshots (
        snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
        battle_id INTEGER NOT NULL,
        move_count INTEGER NOT NULL,
        state_data TEXT NOT NULL,
        saved_at INTEGER NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS idx_battles_start ON battles(start_time)",
    "CREATE INDEX IF NOT EXISTS idx_snapshots_battle ON battle_snapshots(battle_id)",
)

_DATA_TABLES = ("battle_snapshots", "operation_logs", "battles", "players")


def _id_text(value):
    """Convert a player reference (id, Player-like object) to its stored text id."""
    if value is None:
        return None
    if hasattr(value, "player_id"):
        value = value.player_id
    return str(value)


def _timestamp(value):
    """Convert a Unix timestamp, datetime or numeric string to an integer timestamp."""
    if isinstance(value, datetime.datetime):
        return int(value.timestamp())
    if value is None:
        return None
    return int(float(value))


class DatabaseManager:
    """Wraps a SQLite connection; every write runs inside a transaction."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self.transaction() as cursor:
            for statement in _SCHEMA:
                cursor.execute(statement)

    @contextlib.contextmanager
    def transaction(self):
        with self._lock:
            if self._conn is None:
                raise RuntimeError("数据库连接已关闭")
            cursor = self._conn.cursor()
            try:
                yield cursor
                self._conn.commit()
            except BaseException:
                self._conn.rollback()
                raise
            finally:
                cursor.close()

    def close(self):
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None

    def _fetchall(self, sql, params=()):
        with self.transaction() as cursor:
            cursor.execute(sql, params)
            return [dict(row) for row in cursor.fetchall()]

    def _fetchone(self, sql, params=()):
        with self.transaction() as cursor:
            cursor.execute(sql, params)
            row = cursor.fetchone()
            return dict(row) if row is not None else None

    # ----- players -------------------------------------------------------
    def add_player(self, player_id, name, created_at):
        try:
            with self.transaction() as cursor:
                cursor.execute(
                    "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
                    (_id_text(player_id), name, _timestamp(created_at)),
                )
        except sqlite3.IntegrityError:
            return False
        return True

    def delete_player(self, player_id):
        with self.transaction() as cursor:
            cursor.execute("DELETE FROM players WHERE player_id = ?", (_id_text(player_id),))
            return cursor.rowcount > 0

    def list_players(self):
        return self._fetchall("SELECT * FROM players ORDER BY created_at, name")

    def get_player(self, player_id):
        return self._fetchone("SELECT * FROM players WHERE player_id = ?", (_id_text(player_id),))

    def get_player_name_map(self):
        return {row["player_id"]: row["name"] for row in self.list_players()}

    # ----- battles -------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        game_type = GAME_TYPE_ALIASES.get(str(game_type).strip(),
                                          GAME_TYPE_ALIASES.get(str(game_type).strip().lower()))
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        with self.transaction() as cursor:
            cursor.execute(
                """INSERT INTO battles (game_type, player1_id, player2_id, start_time,
                       end_time, total_moves, status, key_move_sequence)
                   VALUES (?, ?, ?, ?, NULL, 0, 'ongoing', '')""",
                (game_type, _id_text(player1_id), _id_text(player2_id), _timestamp(start_time)),
            )
            return cursor.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        winner = _id_text(winner_id)
        victory = "draw" if winner is None else "win"
        with self.transaction() as cursor:
            cursor.execute(
                """UPDATE battles SET winner_id = ?, end_time = ?, total_moves = ?,
                       key_move_sequence = ?, victory_result = ?, status = 'finished',
                       current_player_turn = NULL
                   WHERE battle_id = ?""",
                (winner, _timestamp(end_time), int(total_moves),
                 move_sequence or "", victory, game_id),
            )

    def set_victory_result(self, game_id, text):
        with self.transaction() as cursor:
            cursor.execute(
                "UPDATE battles SET victory_result = ? WHERE battle_id = ?", (text, game_id)
            )

    def update_progress(self, game_id, total_moves, current_player_turn):
        with self.transaction() as cursor:
            cursor.execute(
                "UPDATE battles SET total_moves = ?, current_player_turn = ? WHERE battle_id = ?",
                (total_moves, _id_text(current_player_turn), game_id),
            )

    def set_status(self, game_id, status):
        with self.transaction() as cursor:
            cursor.execute("UPDATE battles SET status = ? WHERE battle_id = ?", (status, game_id))

    def get_battle(self, game_id):
        return self._fetchone("SELECT * FROM battles WHERE battle_id = ?", (game_id,))

    def list_battles(self, game_type=None):
        if game_type:
            return self._fetchall(
                "SELECT * FROM battles WHERE game_type = ? ORDER BY start_time, battle_id",
                (game_type,),
            )
        return self._fetchall("SELECT * FROM battles ORDER BY start_time, battle_id")

    def list_unfinished_battles(self):
        return self._fetchall(
            "SELECT * FROM battles WHERE status = 'ongoing' ORDER BY start_time DESC, battle_id DESC"
        )

    def list_finished_battles(self, game_type=None):
        if game_type:
            return self._fetchall(
                "SELECT * FROM battles WHERE status = 'finished' AND game_type = ? "
                "ORDER BY start_time, battle_id",
                (game_type,),
            )
        return self._fetchall(
            "SELECT * FROM battles WHERE status = 'finished' ORDER BY start_time, battle_id"
        )

    # ----- snapshots and logs --------------------------------------------
    def save_snapshot(self, battle_id, move_count, state_data, saved_at):
        with self.transaction() as cursor:
            cursor.execute(
                """INSERT INTO battle_snapshots (battle_id, move_count, state_data, saved_at)
                   VALUES (?, ?, ?, ?)""",
                (battle_id, move_count, state_data, _timestamp(saved_at)),
            )

    def latest_snapshot(self, battle_id):
        return self._fetchone(
            "SELECT * FROM battle_snapshots WHERE battle_id = ? ORDER BY snapshot_id DESC LIMIT 1",
            (battle_id,),
        )

    def add_operation_log(self, battle_id, operation_type, timestamp, details=""):
        with self.transaction() as cursor:
            cursor.execute(
                """INSERT INTO operation_logs (battle_id, operation_type, timestamp, details)
                   VALUES (?, ?, ?, ?)""",
                (battle_id, operation_type, _timestamp(timestamp), details),
            )

    def list_operation_logs(self, battle_id):
        return self._fetchall(
            "SELECT * FROM operation_logs WHERE battle_id = ? ORDER BY log_id", (battle_id,)
        )

    # ----- maintenance ---------------------------------------------------
    def clear_all(self):
        with self.transaction() as cursor:
            for table in _DATA_TABLES:
                cursor.execute(f"DELETE FROM {table}")
            cursor.execute("DELETE FROM sqlite_sequence")
