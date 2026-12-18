"""SQLite persistence layer for players, battles, cached moves and operation logs."""
import os
import sqlite3
import time
from contextlib import contextmanager

GAME_TYPES = ("gomoku", "xiangqi")


def _serialize_moves(moves):
    if moves is None:
        return ""
    if isinstance(moves, str):
        return moves
    return ";".join(str(move) for move in moves)


class DatabaseManager:
    """Manages SQLite access with automatic table creation and transactions."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            parent = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(parent, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.create_tables()

    @contextmanager
    def transaction(self):
        """Run a block inside a transaction: commit on success, rollback on error."""
        if self.conn is None:
            raise RuntimeError("database connection is closed")
        try:
            yield self.conn
        except Exception:
            self.conn.rollback()
            raise
        else:
            self.conn.commit()

    def create_tables(self):
        statements = (
            """
            CREATE TABLE IF NOT EXISTS players (
                player_id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                created_at INTEGER NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS games (
                game_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
                player1_id INTEGER NOT NULL,
                player2_id INTEGER NOT NULL,
                start_time INTEGER NOT NULL,
                end_time INTEGER,
                total_moves INTEGER NOT NULL DEFAULT 0,
                winner_id INTEGER,
                move_sequence TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'ongoing' CHECK (status IN ('ongoing', 'finished')),
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS game_moves (
                game_id INTEGER NOT NULL,
                move_index INTEGER NOT NULL,
                move_text TEXT NOT NULL,
                PRIMARY KEY (game_id, move_index)
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS operation_log (
                log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_id INTEGER,
                op_type TEXT NOT NULL,
                detail TEXT,
                timestamp INTEGER NOT NULL
            )
            """,
        )
        with self.transaction() as conn:
            for statement in statements:
                conn.execute(statement)

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    # ----- players -----
    def create_player(self, name):
        """Insert a player. Returns the new player_id or None if the name is taken."""
        try:
            with self.transaction() as conn:
                cur = conn.execute(
                    "INSERT INTO players (name, created_at) VALUES (?, ?)",
                    (name, int(time.time())),
                )
                return cur.lastrowid
        except sqlite3.IntegrityError:
            return None

    def get_player(self, player_id):
        row = self.conn.execute(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (player_id,),
        ).fetchone()
        return dict(row) if row else None

    def list_players(self):
        rows = self.conn.execute(
            "SELECT player_id, name, created_at FROM players ORDER BY player_id"
        ).fetchall()
        return [dict(r) for r in rows]

    def count_players(self):
        row = self.conn.execute("SELECT COUNT(*) AS cnt FROM players").fetchone()
        return int(row["cnt"])

    def delete_player(self, player_id):
        with self.transaction() as conn:
            cur = conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cur.rowcount > 0

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Create an ongoing battle record and return its game_id."""
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        now = int(time.time())
        with self.transaction() as conn:
            cur = conn.execute(
                """
                INSERT INTO games (game_type, player1_id, player2_id, start_time, end_time,
                                   total_moves, winner_id, move_sequence, status,
                                   created_at, updated_at)
                VALUES (?, ?, ?, ?, NULL, 0, NULL, '', 'ongoing', ?, ?)
                """,
                (game_type, player1_id, player2_id, int(start_time), now, now),
            )
            return cur.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        """Mark a battle as finished. winner_id may be None for a draw."""
        now = int(time.time())
        with self.transaction() as conn:
            conn.execute(
                """
                UPDATE games
                SET winner_id = ?, end_time = ?, total_moves = ?, move_sequence = ?,
                    status = 'finished', updated_at = ?
                WHERE game_id = ?
                """,
                (winner_id, int(end_time), int(total_moves),
                 _serialize_moves(move_sequence), now, game_id),
            )

    def save_moves(self, game_id, moves):
        """Replace cached moves of an ongoing game (used for recovery)."""
        moves = list(moves)
        now = int(time.time())
        with self.transaction() as conn:
            conn.execute("DELETE FROM game_moves WHERE game_id = ?", (game_id,))
            conn.executemany(
                "INSERT INTO game_moves (game_id, move_index, move_text) VALUES (?, ?, ?)",
                [(game_id, idx, text) for idx, text in enumerate(moves)],
            )
            conn.execute(
                """
                UPDATE games SET total_moves = ?, move_sequence = ?, updated_at = ?
                WHERE game_id = ? AND status = 'ongoing'
                """,
                (len(moves), ";".join(moves), now, game_id),
            )

    def load_moves(self, game_id):
        rows = self.conn.execute(
            "SELECT move_text FROM game_moves WHERE game_id = ? ORDER BY move_index",
            (game_id,),
        ).fetchall()
        if rows:
            return [r["move_text"] for r in rows]
        record = self.get_game(game_id)
        if record and record["move_sequence"]:
            return [m for m in record["move_sequence"].split(";") if m]
        return []

    def log_operation(self, game_id, op_type, detail=""):
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO operation_log (game_id, op_type, detail, timestamp) VALUES (?, ?, ?, ?)",
                (game_id, op_type, detail, int(time.time())),
            )

    def get_game(self, game_id):
        row = self.conn.execute("SELECT * FROM games WHERE game_id = ?", (game_id,)).fetchone()
        return dict(row) if row else None

    def list_games(self, status=None, game_type=None):
        clauses = []
        params = []
        if status is not None:
            clauses.append("status = ?")
            params.append(status)
        if game_type is not None:
            clauses.append("game_type = ?")
            params.append(game_type)
        sql = "SELECT * FROM games"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY start_time, game_id"
        return [dict(r) for r in self.conn.execute(sql, params).fetchall()]

    def get_unfinished_games(self):
        return self.list_games(status="ongoing")

    def get_finished_games(self):
        return self.list_games(status="finished")

    def clear_all_data(self):
        """Delete every record in all tables."""
        with self.transaction() as conn:
            conn.execute("DELETE FROM game_moves")
            conn.execute("DELETE FROM operation_log")
            conn.execute("DELETE FROM games")
            conn.execute("DELETE FROM players")
            conn.execute("DELETE FROM sqlite_sequence")
