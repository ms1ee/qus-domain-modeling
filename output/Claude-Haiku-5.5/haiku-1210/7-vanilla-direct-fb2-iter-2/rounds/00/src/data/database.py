"""SQLite persistence layer."""
import os
import sqlite3
import time

VALID_GAME_TYPES = ("gomoku", "xiangqi")

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS players (
        player_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        created_at REAL NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS games (
        game_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
        player1_id INTEGER NOT NULL,
        player2_id INTEGER NOT NULL,
        start_time REAL NOT NULL,
        end_time REAL,
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id INTEGER,
        result TEXT NOT NULL DEFAULT 'unfinished',
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'unfinished',
        updated_at REAL NOT NULL
    )""",
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
    "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
]


class DatabaseManager:
    """Manages the SQLite connection, schema creation and CRUD operations."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            folder = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(folder, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        with self.conn:
            for statement in SCHEMA:
                self.conn.execute(statement)

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def _execute(self, sql, params=()):
        # Transaction management: commit on success, roll back on error.
        with self.conn:
            return self.conn.execute(sql, params)

    def _query(self, sql, params=()):
        cur = self.conn.execute(sql, params)
        return [dict(row) for row in cur.fetchall()]

    def _query_one(self, sql, params=()):
        cur = self.conn.execute(sql, params)
        row = cur.fetchone()
        return dict(row) if row is not None else None

    # ----- players -----
    def insert_player(self, name, created_at=None):
        created_at = time.time() if created_at is None else created_at
        try:
            cur = self._execute(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name, float(created_at)),
            )
        except sqlite3.IntegrityError:
            return None
        return cur.lastrowid

    def delete_player(self, player_id):
        cur = self._execute("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cur.rowcount > 0

    def list_players(self):
        return self._query("SELECT player_id, name, created_at FROM players ORDER BY player_id")

    def get_player(self, player_id):
        return self._query_one(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (player_id,),
        )

    def count_players(self):
        row = self._query_one("SELECT COUNT(*) AS cnt FROM players")
        return int(row["cnt"]) if row else 0

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in VALID_GAME_TYPES:
            raise ValueError("unsupported game type: %s" % game_type)
        cur = self._execute(
            """INSERT INTO games (game_type, player1_id, player2_id, start_time, end_time,
                   total_moves, winner_id, result, move_sequence, status, updated_at)
               VALUES (?, ?, ?, ?, NULL, 0, NULL, 'unfinished', '', 'unfinished', ?)""",
            (game_type, player1_id, player2_id, float(start_time), float(start_time)),
        )
        return cur.lastrowid

    def save_progress(self, game_id, total_moves, move_sequence):
        self._execute(
            """UPDATE games SET total_moves = ?, move_sequence = ?, updated_at = ?
               WHERE game_id = ? AND status = 'unfinished'""",
            (int(total_moves), move_sequence, time.time(), game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence, result=None):
        if result is None:
            result = "draw" if winner_id is None else "win"
        self._execute(
            """UPDATE games SET status = 'finished', end_time = ?, total_moves = ?,
                   move_sequence = ?, winner_id = ?, result = ?, updated_at = ?
               WHERE game_id = ?""",
            (
                float(end_time),
                int(total_moves),
                move_sequence,
                winner_id,
                result,
                time.time(),
                game_id,
            ),
        )

    def get_game(self, game_id):
        return self._query_one("SELECT * FROM games WHERE game_id = ?", (game_id,))

    def get_unfinished_games(self):
        return self._query("SELECT * FROM games WHERE status = 'unfinished' ORDER BY game_id")

    def get_games(self, game_type=None, player_id=None, finished_only=False, since=None, until=None):
        clauses = []
        params = []
        if game_type:
            clauses.append("game_type = ?")
            params.append(game_type)
        if player_id is not None:
            clauses.append("(player1_id = ? OR player2_id = ?)")
            params.extend([player_id, player_id])
        if finished_only:
            clauses.append("status = 'finished'")
        if since is not None:
            clauses.append("start_time >= ?")
            params.append(float(since))
        if until is not None:
            clauses.append("start_time <= ?")
            params.append(float(until))
        sql = "SELECT * FROM games"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY start_time, game_id"
        return self._query(sql, params)

    def clear_all(self):
        with self.conn:
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
