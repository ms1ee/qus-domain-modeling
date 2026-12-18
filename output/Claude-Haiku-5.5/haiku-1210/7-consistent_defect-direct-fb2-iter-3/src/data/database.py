"""SQLite persistence layer for player profiles and battle records."""
import sqlite3
import time

VALID_GAME_TYPES = ("gomoku", "xiangqi")


class DatabaseManager:
    """Manages the SQLite database, table creation and transactions."""

    def __init__(self, db_path="board_game.db"):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        with self.conn:
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS players (
                    player_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    created_at REAL NOT NULL
                )
                """
            )
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS games (
                    game_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
                    player1_id INTEGER NOT NULL,
                    player2_id INTEGER NOT NULL,
                    start_time REAL NOT NULL,
                    end_time REAL,
                    total_moves INTEGER NOT NULL DEFAULT 0,
                    winner_id INTEGER,
                    move_sequence TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'ongoing',
                    board_style TEXT NOT NULL DEFAULT 'standard',
                    created_at REAL NOT NULL
                )
                """
            )

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    # ------------------------------------------------------------------ players
    def insert_player(self, name, created_at):
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name, created_at),
            )
        return cur.lastrowid

    def delete_player(self, player_id):
        with self.conn:
            cur = self.conn.execute(
                "DELETE FROM players WHERE player_id = ?", (player_id,)
            )
        return cur.rowcount > 0

    def get_player_row(self, player_id):
        row = self.conn.execute(
            "SELECT * FROM players WHERE player_id = ?", (player_id,)
        ).fetchone()
        return dict(row) if row else None

    def list_player_rows(self):
        rows = self.conn.execute("SELECT * FROM players ORDER BY player_id").fetchall()
        return [dict(r) for r in rows]

    def count_players(self):
        return self.conn.execute("SELECT COUNT(*) FROM players").fetchone()[0]

    def oldest_player_id(self):
        return self.conn.execute("SELECT MIN(player_id) FROM players").fetchone()[0]

    # -------------------------------------------------------------------- games
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Insert a new ongoing battle and return its game_id."""
        if game_type not in VALID_GAME_TYPES:
            raise ValueError("Unsupported game type: %r" % (game_type,))
        with self.conn:
            cur = self.conn.execute(
                """
                INSERT INTO games (game_type, player1_id, player2_id, start_time,
                                   total_moves, move_sequence, status, created_at)
                VALUES (?, ?, ?, ?, 0, '', 'ongoing', ?)
                """,
                (game_type, player1_id, player2_id, start_time, time.time()),
            )
        return cur.lastrowid

    def update_game_progress(self, game_id, total_moves, move_sequence):
        """Cache the current move sequence of an ongoing battle."""
        with self.conn:
            self.conn.execute(
                """
                UPDATE games SET total_moves = ?, move_sequence = ?
                WHERE game_id = ? AND status = 'ongoing'
                """,
                (total_moves, move_sequence, game_id),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        with self.conn:
            self.conn.execute(
                """
                UPDATE games
                SET winner_id = ?, end_time = ?, total_moves = ?,
                    move_sequence = ?, status = 'finished'
                WHERE game_id = ?
                """,
                (winner_id, end_time, total_moves, move_sequence, game_id),
            )

    def get_game(self, game_id):
        row = self.conn.execute(
            "SELECT * FROM games WHERE game_id = ?", (game_id,)
        ).fetchone()
        return dict(row) if row else None

    def list_games(self, status=None, game_type=None, since=None):
        clauses, params = [], []
        if status is not None:
            clauses.append("status = ?")
            params.append(status)
        if game_type is not None:
            clauses.append("game_type = ?")
            params.append(game_type)
        if since is not None:
            clauses.append("start_time >= ?")
            params.append(since)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        rows = self.conn.execute(
            "SELECT * FROM games%s ORDER BY start_time, game_id" % where, params
        ).fetchall()
        return [dict(r) for r in rows]

    def list_ongoing_games(self):
        return self.list_games(status="ongoing")

    def clear_all(self):
        """Delete all players and battle records."""
        with self.conn:
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
