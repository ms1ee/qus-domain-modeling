"""SQLite persistence layer with automatic table creation and transactions."""
import os
import sqlite3
import time
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")
STATUS_ONGOING = "ongoing"
STATUS_FINISHED = "finished"


class DatabaseManager:
    """Thin wrapper around sqlite3 for players and battle records."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            folder = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(folder, exist_ok=True)
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._create_tables()

    def close(self):
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    @contextmanager
    def transaction(self):
        if self._conn is None:
            raise RuntimeError("数据库连接已关闭")
        cursor = self._conn.cursor()
        try:
            yield cursor
            self._conn.commit()
        except Exception:
            self._conn.rollback()
            raise
        finally:
            cursor.close()

    def _create_tables(self):
        with self.transaction() as cur:
            cur.execute(
                """CREATE TABLE IF NOT EXISTS players (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    created_at INTEGER NOT NULL
                )"""
            )
            cur.execute(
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
                    result_type TEXT,
                    created_at INTEGER NOT NULL
                )"""
            )
            cur.execute("CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)")

    # ----- players -----
    def create_player(self, name, created_at=None):
        """Insert a player and return its id. Raises sqlite3.IntegrityError on duplicate names."""
        if created_at is None:
            created_at = int(time.time())
        with self.transaction() as cur:
            cur.execute("INSERT INTO players (name, created_at) VALUES (?, ?)", (name, created_at))
            return cur.lastrowid

    def get_player(self, player_id):
        row = self._conn.execute("SELECT * FROM players WHERE id = ?", (player_id,)).fetchone()
        return dict(row) if row else None

    def get_player_name(self, player_id):
        row = self.get_player(player_id)
        return row["name"] if row else f"玩家{player_id}"

    def list_players(self):
        rows = self._conn.execute("SELECT * FROM players ORDER BY id").fetchall()
        return [dict(r) for r in rows]

    def delete_player(self, player_id):
        with self.transaction() as cur:
            cur.execute("DELETE FROM players WHERE id = ?", (player_id,))
            return cur.rowcount > 0

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"未知的游戏类型: {game_type}")
        if start_time is None:
            start_time = int(time.time())
        with self.transaction() as cur:
            cur.execute(
                """INSERT INTO games (game_type, player1_id, player2_id, start_time, end_time,
                       total_moves, winner_id, move_sequence, status, result_type, created_at)
                   VALUES (?, ?, ?, ?, NULL, 0, NULL, '', ?, NULL, ?)""",
                (game_type, player1_id, player2_id, int(start_time), STATUS_ONGOING, int(time.time())),
            )
            return cur.lastrowid

    def update_game_progress(self, game_id, total_moves, move_sequence):
        with self.transaction() as cur:
            cur.execute(
                "UPDATE games SET total_moves = ?, move_sequence = ? WHERE game_id = ? AND status = ?",
                (int(total_moves), move_sequence, game_id, STATUS_ONGOING),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence, result_type=None):
        if end_time is None:
            end_time = int(time.time())
        if result_type is None:
            result_type = "draw" if winner_id is None else "win"
        with self.transaction() as cur:
            cur.execute(
                """UPDATE games SET end_time = ?, total_moves = ?, winner_id = ?,
                       move_sequence = ?, status = ?, result_type = ?
                   WHERE game_id = ?""",
                (int(end_time), int(total_moves), winner_id, move_sequence,
                 STATUS_FINISHED, result_type, game_id),
            )

    def get_game(self, game_id):
        row = self._conn.execute("SELECT * FROM games WHERE game_id = ?", (game_id,)).fetchone()
        return dict(row) if row else None

    def get_unfinished_games(self):
        return self.fetch_games(status=STATUS_ONGOING)

    def fetch_games(self, game_type=None, status=None, since=None):
        sql = "SELECT * FROM games WHERE 1 = 1"
        params = []
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        if status:
            sql += " AND status = ?"
            params.append(status)
        if since is not None:
            sql += " AND start_time >= ?"
            params.append(int(since))
        sql += " ORDER BY game_id"
        rows = self._conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def clear_all_data(self):
        with self.transaction() as cur:
            cur.execute("DELETE FROM games")
            cur.execute("DELETE FROM players")
            cur.execute("DELETE FROM sqlite_sequence WHERE name IN ('games', 'players')")
