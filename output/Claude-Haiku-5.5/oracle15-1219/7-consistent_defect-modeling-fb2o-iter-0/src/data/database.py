"""SQLite persistence layer for battle records, operation logs and player profiles."""
import os
import sqlite3
import time

GAME_TYPES = ("gomoku", "xiangqi")
RESULTS = ("win", "draw", "forfeit", "unfinished")
STATUSES = ("in_progress", "finished", "aborted")


def _norm_id(value):
    """Normalise a player reference (Player object, int or str) to its stored string ID."""
    if value is None:
        return None
    return str(getattr(value, "player_id", value))


def _pk(value):
    try:
        return int(_norm_id(value))
    except (TypeError, ValueError):
        return -1


class DatabaseManager:
    """Owns the SQLite connection, creates tables automatically and manages transactions."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self._create_tables()

    def _create_tables(self):
        with self.conn:
            self.conn.execute(
                """CREATE TABLE IF NOT EXISTS players (
                    player_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    created_at REAL NOT NULL)"""
            )
            self.conn.execute(
                """CREATE TABLE IF NOT EXISTS games (
                    game_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    game_type TEXT NOT NULL,
                    player1_id TEXT NOT NULL,
                    player2_id TEXT NOT NULL,
                    start_time REAL NOT NULL,
                    end_time REAL,
                    winner_id TEXT,
                    total_moves INTEGER NOT NULL DEFAULT 0,
                    move_sequence TEXT NOT NULL DEFAULT '',
                    result TEXT NOT NULL DEFAULT 'unfinished',
                    status TEXT NOT NULL DEFAULT 'in_progress')"""
            )
            self.conn.execute(
                """CREATE TABLE IF NOT EXISTS operation_logs (
                    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    game_id INTEGER NOT NULL,
                    operation_type TEXT NOT NULL,
                    timestamp REAL NOT NULL,
                    description TEXT NOT NULL,
                    FOREIGN KEY (game_id) REFERENCES games(game_id))"""
            )

    def _execute(self, sql, params=()):
        """Execute a single statement inside a transaction (commit or rollback)."""
        with self.conn:
            cursor = self.conn.execute(sql, params)
        return cursor

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    # ---------------- players ----------------
    def insert_player(self, name):
        cursor = self._execute(
            "INSERT INTO players (name, created_at) VALUES (?, ?)", (name, time.time())
        )
        return str(cursor.lastrowid)

    def count_players(self):
        return self.conn.execute("SELECT COUNT(*) FROM players").fetchone()[0]

    def get_players(self):
        rows = self.conn.execute(
            "SELECT player_id, name, created_at FROM players ORDER BY player_id"
        ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["player_id"] = str(item["player_id"])
            result.append(item)
        return result

    def get_player(self, player_id):
        row = self.conn.execute(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (_pk(player_id),),
        ).fetchone()
        if row is None:
            return None
        item = dict(row)
        item["player_id"] = str(item["player_id"])
        return item

    def get_player_name(self, player_id):
        pid = _norm_id(player_id)
        row = self.conn.execute(
            "SELECT name FROM players WHERE player_id = ?", (_pk(pid),)
        ).fetchone()
        return row["name"] if row else pid

    def delete_player(self, player_id):
        cursor = self._execute("DELETE FROM players WHERE player_id = ?", (_pk(player_id),))
        return cursor.rowcount > 0

    def delete_oldest_player(self):
        cursor = self._execute(
            "DELETE FROM players WHERE player_id = (SELECT MIN(player_id) FROM players)"
        )
        return cursor.rowcount > 0

    # ---------------- games ----------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unknown game type: {game_type}")
        cursor = self._execute(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, status) "
            "VALUES (?, ?, ?, ?, 'in_progress')",
            (game_type, _norm_id(player1_id), _norm_id(player2_id), float(start_time)),
        )
        return cursor.lastrowid

    def update_game_progress(self, game_id, total_moves, move_sequence):
        self._execute(
            "UPDATE games SET total_moves = ?, move_sequence = ? WHERE game_id = ?",
            (int(total_moves), move_sequence, game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence, result=None):
        if result is None:
            result = "win" if winner_id is not None else "draw"
        if result not in RESULTS:
            raise ValueError(f"unknown result: {result}")
        self._execute(
            "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, move_sequence = ?, "
            "result = ?, status = 'finished' WHERE game_id = ?",
            (
                _norm_id(winner_id),
                float(end_time),
                int(total_moves),
                move_sequence,
                result,
                game_id,
            ),
        )

    def abort_game(self, game_id, end_time):
        self._execute(
            "UPDATE games SET end_time = ?, status = 'aborted' WHERE game_id = ?",
            (float(end_time), game_id),
        )

    def get_game(self, game_id):
        row = self.conn.execute("SELECT * FROM games WHERE game_id = ?", (game_id,)).fetchone()
        return dict(row) if row else None

    def get_games(self, game_type=None, status=None):
        clauses, params = [], []
        if game_type:
            clauses.append("game_type = ?")
            params.append(game_type)
        if status:
            clauses.append("status = ?")
            params.append(status)
        sql = "SELECT * FROM games"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY game_id"
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    # ---------------- operation logs ----------------
    def log_operation(self, game_id, operation_type, timestamp, description):
        self._execute(
            "INSERT INTO operation_logs (game_id, operation_type, timestamp, description) "
            "VALUES (?, ?, ?, ?)",
            (game_id, operation_type, float(timestamp), description),
        )

    def get_operation_logs(self, game_id):
        rows = self.conn.execute(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,)
        ).fetchall()
        return [dict(row) for row in rows]

    # ---------------- maintenance ----------------
    def clear_all_data(self):
        with self.conn:
            self.conn.execute("DELETE FROM operation_logs")
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
            self.conn.execute("DELETE FROM sqlite_sequence")
