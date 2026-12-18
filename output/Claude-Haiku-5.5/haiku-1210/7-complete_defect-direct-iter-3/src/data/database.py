"""SQLite persistence layer for players and battle records."""

import os
import sqlite3
import time

GAME_TYPES = ("gomoku", "xiangqi")

SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS players (
        player_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        created_at INTEGER NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS games (
        game_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
        player1_id INTEGER NOT NULL,
        player2_id INTEGER NOT NULL,
        start_time INTEGER NOT NULL,
        end_time INTEGER,
        winner_id INTEGER,
        total_moves INTEGER NOT NULL DEFAULT 0,
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'ongoing'
            CHECK (status IN ('ongoing', 'finished', 'aborted')),
        created_at INTEGER NOT NULL,
        updated_at INTEGER NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS battle_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        total_moves INTEGER NOT NULL,
        move_sequence TEXT NOT NULL,
        logged_at INTEGER NOT NULL
    )""",
    "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
)


def _normalize_moves(move_sequence):
    if move_sequence is None:
        return ""
    if isinstance(move_sequence, (list, tuple)):
        return " ".join(str(move) for move in move_sequence)
    return str(move_sequence)


class DatabaseManager:
    """Owns the SQLite connection, schema creation and transactions."""

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        with self.conn:
            for statement in SCHEMA_STATEMENTS:
                self.conn.execute(statement)

    def _execute(self, sql, params=()):
        with self.conn:
            cursor = self.conn.execute(sql, params)
        return cursor

    def _query(self, sql, params=()):
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    def close(self):
        self.conn.close()

    # ----- players -----
    def create_player(self, name):
        """Insert a player; return the new player_id, or None if the name exists."""
        try:
            cursor = self._execute(
                "INSERT INTO players(name, created_at) VALUES (?, ?)",
                (name, int(time.time())),
            )
        except sqlite3.IntegrityError:
            return None
        return cursor.lastrowid

    def get_players(self):
        return self._query(
            "SELECT player_id, name, created_at FROM players ORDER BY player_id"
        )

    def get_player(self, player_id):
        rows = self._query(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (player_id,),
        )
        return rows[0] if rows else None

    def delete_player(self, player_id):
        cursor = self._execute("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cursor.rowcount > 0

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unknown game type: {game_type}")
        now = int(time.time())
        cursor = self._execute(
            """INSERT INTO games(game_type, player1_id, player2_id, start_time,
                   end_time, winner_id, total_moves, move_sequence, status,
                   created_at, updated_at)
               VALUES (?, ?, ?, ?, NULL, NULL, 0, '', 'ongoing', ?, ?)""",
            (game_type, player1_id, player2_id, int(start_time), now, now),
        )
        return cursor.lastrowid

    def save_progress(self, game_id, total_moves, move_sequence):
        """Cache the in-progress battle (called every few moves)."""
        seq = _normalize_moves(move_sequence)
        now = int(time.time())
        with self.conn:
            self.conn.execute(
                """UPDATE games SET total_moves = ?, move_sequence = ?, updated_at = ?
                   WHERE game_id = ? AND status = 'ongoing'""",
                (total_moves, seq, now, game_id),
            )
            self.conn.execute(
                """INSERT INTO battle_logs(game_id, total_moves, move_sequence, logged_at)
                   VALUES (?, ?, ?, ?)""",
                (game_id, total_moves, seq, now),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        seq = _normalize_moves(move_sequence)
        now = int(time.time())
        with self.conn:
            self.conn.execute(
                """UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?,
                       move_sequence = ?, status = 'finished', updated_at = ?
                   WHERE game_id = ?""",
                (winner_id, int(end_time), total_moves, seq, now, game_id),
            )
            self.conn.execute(
                """INSERT INTO battle_logs(game_id, total_moves, move_sequence, logged_at)
                   VALUES (?, ?, ?, ?)""",
                (game_id, total_moves, seq, now),
            )

    def abandon_game(self, game_id, end_time):
        with self.conn:
            self.conn.execute(
                """UPDATE games SET end_time = ?, status = 'aborted', updated_at = ?
                   WHERE game_id = ?""",
                (int(end_time), int(time.time()), game_id),
            )

    def get_game(self, game_id):
        rows = self._query("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def query_games(self, statuses=("finished",), game_type=None, since=None, player_id=None):
        clauses = []
        params = []
        if statuses:
            clauses.append("status IN (%s)" % ",".join("?" for _ in statuses))
            params.extend(statuses)
        if game_type:
            clauses.append("game_type = ?")
            params.append(game_type)
        if since is not None:
            clauses.append("start_time >= ?")
            params.append(int(since))
        if player_id is not None:
            clauses.append("(player1_id = ? OR player2_id = ?)")
            params.extend([player_id, player_id])
        sql = "SELECT * FROM games"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY start_time, game_id"
        return self._query(sql, tuple(params))

    def clear_all(self):
        with self.conn:
            self.conn.execute("DELETE FROM battle_logs")
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
