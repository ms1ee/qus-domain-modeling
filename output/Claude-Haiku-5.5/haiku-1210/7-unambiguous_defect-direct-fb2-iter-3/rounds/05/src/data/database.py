"""SQLite persistence layer: players, games, move caches and operation logs."""
import os
import sqlite3
import time

from utils.config import DEFAULT_DB_PATH

GAME_TYPES = ("gomoku", "xiangqi")
STATUS_IN_PROGRESS = "in_progress"
STATUS_FINISHED = "finished"


def _id(value):
    """Accept raw IDs or Player-like objects."""
    return getattr(value, "player_id", value)


def _normalize_moves(move_sequence):
    """Store move sequences as a space-separated string.
    Accepts strings, lists/tuples of move texts, or None."""
    if move_sequence is None:
        return ""
    if isinstance(move_sequence, str):
        return " ".join(move_sequence.split())
    return " ".join(str(m) for m in move_sequence)


class DatabaseManager:
    """Manages the SQLite database with automatic table creation and transactions."""

    def __init__(self, db_path=None):
        if db_path is None:
            db_path = DEFAULT_DB_PATH
        self.db_path = db_path
        if db_path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.create_tables()

    def create_tables(self):
        statements = [
            """CREATE TABLE IF NOT EXISTS players (
                player_id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                created_at INTEGER NOT NULL)""",
            """CREATE TABLE IF NOT EXISTS games (
                game_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
                player1_id INTEGER NOT NULL,
                player2_id INTEGER NOT NULL,
                start_time INTEGER NOT NULL,
                end_time INTEGER,
                duration INTEGER,
                total_moves INTEGER NOT NULL DEFAULT 0,
                winner_id INTEGER,
                result_type TEXT,
                status TEXT NOT NULL DEFAULT 'in_progress',
                move_sequence TEXT NOT NULL DEFAULT '')""",
            """CREATE TABLE IF NOT EXISTS battle_logs (
                game_id INTEGER NOT NULL,
                seq INTEGER NOT NULL,
                move_text TEXT NOT NULL,
                PRIMARY KEY (game_id, seq))""",
            """CREATE TABLE IF NOT EXISTS operation_logs (
                log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_id INTEGER,
                timestamp INTEGER NOT NULL,
                player_id INTEGER,
                operation TEXT NOT NULL,
                detail TEXT NOT NULL DEFAULT '')""",
            "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
        ]
        with self.conn:
            for sql in statements:
                self.conn.execute(sql)

    # ------------------------------------------------------------------ players
    def add_player(self, name, created_at=None):
        try:
            with self.conn:
                cur = self.conn.execute(
                    "INSERT INTO players (name, created_at) VALUES (?, ?)",
                    (name, int(created_at if created_at is not None else time.time())),
                )
            return cur.lastrowid
        except sqlite3.IntegrityError:
            return None

    def get_player(self, player_id):
        row = self.conn.execute(
            "SELECT * FROM players WHERE player_id = ?", (_id(player_id),)
        ).fetchone()
        return dict(row) if row else None

    def list_players(self):
        rows = self.conn.execute("SELECT * FROM players ORDER BY player_id").fetchall()
        return [dict(r) for r in rows]

    def player_has_games(self, player_id):
        pid = _id(player_id)
        row = self.conn.execute(
            "SELECT COUNT(*) AS c FROM games WHERE player1_id = ? OR player2_id = ?",
            (pid, pid),
        ).fetchone()
        return row["c"] > 0

    def delete_player(self, player_id):
        pid = _id(player_id)
        if self.player_has_games(pid):
            return False
        with self.conn:
            cur = self.conn.execute("DELETE FROM players WHERE player_id = ?", (pid,))
        return cur.rowcount > 0

    # -------------------------------------------------------------------- games
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        with self.conn:
            cur = self.conn.execute(
                """INSERT INTO games (game_type, player1_id, player2_id, start_time, status)
                   VALUES (?, ?, ?, ?, ?)""",
                (game_type, _id(player1_id), _id(player2_id), int(start_time),
                 STATUS_IN_PROGRESS),
            )
        return cur.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence,
                    result_type=None):
        winner_id = _id(winner_id) if winner_id is not None else None
        end_time = int(end_time)
        if isinstance(total_moves, (list, tuple)):
            total_moves = len(total_moves)
        total_moves = int(total_moves)
        moves_text = _normalize_moves(move_sequence)
        if result_type is None:
            result_type = "draw" if winner_id is None else "win"
        game = self.get_game(game_id)
        duration = end_time - game["start_time"] if game else None
        with self.conn:
            self.conn.execute(
                """UPDATE games SET winner_id = ?, end_time = ?, duration = ?,
                   total_moves = ?, move_sequence = ?, result_type = ?, status = ?
                   WHERE game_id = ?""",
                (winner_id, end_time, duration, total_moves, moves_text,
                 result_type, STATUS_FINISHED, game_id),
            )

    def get_game(self, game_id):
        row = self.conn.execute("SELECT * FROM games WHERE game_id = ?", (game_id,)).fetchone()
        return dict(row) if row else None

    def list_games(self, status=None, game_type=None):
        sql = "SELECT * FROM games"
        clauses, params = [], []
        if status:
            clauses.append("status = ?")
            params.append(status)
        if game_type:
            clauses.append("game_type = ?")
            params.append(game_type)
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY start_time, game_id"
        return [dict(r) for r in self.conn.execute(sql, params).fetchall()]

    def get_unfinished_games(self):
        return self.list_games(status=STATUS_IN_PROGRESS)

    # -------------------------------------------------------------- move cache
    def save_move_log(self, game_id, moves):
        """Replace the cached move list of a game (single transaction)."""
        with self.conn:
            self.conn.execute("DELETE FROM battle_logs WHERE game_id = ?", (game_id,))
            self.conn.executemany(
                "INSERT INTO battle_logs (game_id, seq, move_text) VALUES (?, ?, ?)",
                [(game_id, i, str(m)) for i, m in enumerate(moves)],
            )

    def get_move_log(self, game_id):
        rows = self.conn.execute(
            "SELECT move_text FROM battle_logs WHERE game_id = ? ORDER BY seq", (game_id,)
        ).fetchall()
        return [r["move_text"] for r in rows]

    # ---------------------------------------------------------- operation logs
    def add_operation_log(self, game_id, timestamp, player_id, operation, detail=""):
        with self.conn:
            cur = self.conn.execute(
                """INSERT INTO operation_logs (game_id, timestamp, player_id, operation, detail)
                   VALUES (?, ?, ?, ?, ?)""",
                (game_id, int(timestamp), _id(player_id) if player_id is not None else None,
                 operation, str(detail)),
            )
        return cur.lastrowid

    def get_operation_logs(self, game_id=None):
        if game_id is None:
            rows = self.conn.execute("SELECT * FROM operation_logs ORDER BY log_id").fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
            ).fetchall()
        return [dict(r) for r in rows]

    # ------------------------------------------------------------------ admin
    def clear_all_data(self):
        with self.conn:
            for table in ("battle_logs", "operation_logs", "games", "players"):
                self.conn.execute(f"DELETE FROM {table}")
            try:
                self.conn.execute("DELETE FROM sqlite_sequence")
            except sqlite3.OperationalError:
                pass

    def close(self):
        self.conn.close()
