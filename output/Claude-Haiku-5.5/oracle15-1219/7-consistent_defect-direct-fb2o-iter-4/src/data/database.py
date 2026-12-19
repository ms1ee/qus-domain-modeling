"""SQLite persistence layer for players, battles and battle logs."""
import contextlib
import os
import sqlite3
import time

VALID_GAME_TYPES = ("gomoku", "xiangqi")

_SCHEMA = [
    """CREATE TABLE IF NOT EXISTS players (
        player_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        created_at INTEGER NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS games (
        battle_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
        player1_id INTEGER NOT NULL,
        player2_id INTEGER NOT NULL,
        start_time INTEGER NOT NULL,
        end_time INTEGER,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id INTEGER,
        key_moves TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'ongoing' CHECK (status IN ('ongoing', 'finished')),
        created_at INTEGER NOT NULL,
        updated_at INTEGER NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS move_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        battle_id INTEGER NOT NULL,
        move_index INTEGER NOT NULL,
        move_text TEXT NOT NULL,
        logged_at INTEGER NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS operation_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        battle_id INTEGER NOT NULL,
        op_time INTEGER NOT NULL,
        content TEXT NOT NULL
    )""",
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
    "CREATE INDEX IF NOT EXISTS idx_move_logs_battle ON move_logs(battle_id)",
]


def _normalize_moves(moves):
    if moves is None:
        return []
    if isinstance(moves, str):
        return [m.strip() for m in moves.split(",") if m.strip()]
    return [str(m).strip() for m in moves if str(m).strip()]


def _moves_to_text(moves):
    return ",".join(moves)


def _row_to_dict(row):
    return dict(row) if row is not None else None


class DatabaseManager:
    """Manages the SQLite database with automatic table creation."""

    def __init__(self, db_path=":memory:"):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        with self.conn:
            for statement in _SCHEMA:
                self.conn.execute(statement)

    @contextlib.contextmanager
    def transaction(self):
        """Run several statements atomically."""
        try:
            yield self.conn
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

    def _execute(self, sql, params=()):
        with self.transaction() as conn:
            return conn.execute(sql, params)

    def _query(self, sql, params=()):
        return self.conn.execute(sql, params).fetchall()

    def close(self):
        self.conn.close()

    # ---------- players ----------
    def create_player(self, name):
        cur = self._execute(
            "INSERT INTO players (name, created_at) VALUES (?, ?)",
            (name, int(time.time())),
        )
        return cur.lastrowid

    def get_player(self, player_id):
        rows = self._query("SELECT * FROM players WHERE player_id = ?", (player_id,))
        return _row_to_dict(rows[0]) if rows else None

    def list_players(self):
        return [dict(r) for r in self._query("SELECT * FROM players ORDER BY player_id")]

    def delete_player(self, player_id):
        cur = self._execute("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cur.rowcount > 0

    def get_player_name(self, player_id):
        player = self.get_player(player_id)
        return player["name"] if player else "Unknown"

    # ---------- games ----------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in VALID_GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        now = int(time.time())
        cur = self._execute(
            """INSERT INTO games (game_type, player1_id, player2_id, start_time, end_time,
                total_moves, winner_id, key_moves, status, created_at, updated_at)
               VALUES (?, ?, ?, ?, NULL, 0, NULL, '', 'ongoing', ?, ?)""",
            (game_type, player1_id, player2_id, int(start_time), now, now),
        )
        return cur.lastrowid

    def _write_move_logs(self, conn, game_id, moves):
        now = int(time.time())
        conn.execute("DELETE FROM move_logs WHERE battle_id = ?", (game_id,))
        conn.executemany(
            "INSERT INTO move_logs (battle_id, move_index, move_text, logged_at) VALUES (?, ?, ?, ?)",
            [(game_id, i, m, now) for i, m in enumerate(moves, 1)],
        )

    def save_progress(self, game_id, move_sequence):
        """Cache the in-progress move list (called every few moves)."""
        moves = _normalize_moves(move_sequence)
        with self.transaction() as conn:
            conn.execute(
                "UPDATE games SET total_moves = ?, key_moves = ?, updated_at = ? WHERE battle_id = ?",
                (len(moves), _moves_to_text(moves), int(time.time()), game_id),
            )
            self._write_move_logs(conn, game_id, moves)

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        moves = _normalize_moves(move_sequence)
        if total_moves is None:
            total_moves = len(moves)
        now = int(time.time())
        with self.transaction() as conn:
            conn.execute(
                """UPDATE games SET end_time = ?, total_moves = ?, winner_id = ?,
                   key_moves = ?, status = 'finished', updated_at = ?
                   WHERE battle_id = ?""",
                (
                    int(end_time) if end_time is not None else now,
                    int(total_moves),
                    winner_id,
                    _moves_to_text(moves),
                    now,
                    game_id,
                ),
            )
            self._write_move_logs(conn, game_id, moves)

    def get_game(self, game_id):
        rows = self._query("SELECT * FROM games WHERE battle_id = ?", (game_id,))
        return _row_to_dict(rows[0]) if rows else None

    def list_games(self, game_type=None):
        if game_type:
            rows = self._query(
                "SELECT * FROM games WHERE game_type = ? ORDER BY battle_id", (game_type,)
            )
        else:
            rows = self._query("SELECT * FROM games ORDER BY battle_id")
        return [dict(r) for r in rows]

    def list_unfinished_games(self):
        return [dict(r) for r in self._query(
            "SELECT * FROM games WHERE status = 'ongoing' ORDER BY battle_id")]

    def get_finished_games(self, game_type=None):
        if game_type:
            rows = self._query(
                "SELECT * FROM games WHERE status = 'finished' AND game_type = ? ORDER BY battle_id",
                (game_type,),
            )
        else:
            rows = self._query("SELECT * FROM games WHERE status = 'finished' ORDER BY battle_id")
        return [dict(r) for r in rows]

    def get_move_logs(self, game_id):
        rows = self._query(
            "SELECT move_text FROM move_logs WHERE battle_id = ? ORDER BY move_index", (game_id,)
        )
        return [r["move_text"] for r in rows]

    # ---------- operation logs ----------
    def add_operation_log(self, game_id, content):
        self._execute(
            "INSERT INTO operation_logs (battle_id, op_time, content) VALUES (?, ?, ?)",
            (game_id, int(time.time()), content),
        )

    def get_operation_logs(self, game_id):
        rows = self._query(
            "SELECT op_time, content FROM operation_logs WHERE battle_id = ? ORDER BY log_id",
            (game_id,),
        )
        return [dict(r) for r in rows]

    # ---------- maintenance ----------
    def clear_all_data(self):
        with self.transaction() as conn:
            for table in ("move_logs", "operation_logs", "games", "players"):
                conn.execute(f"DELETE FROM {table}")
