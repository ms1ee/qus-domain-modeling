"""SQLite persistence layer for players, battles, operation logs and snapshots."""

import sqlite3

GAME_TYPES = ("gomoku", "xiangqi")


class DatabaseManager:
    """Manages the SQLite database, creating tables automatically on start-up."""

    def __init__(self, db_path=":memory:"):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    # ------------------------------------------------------------------ setup
    def _create_tables(self):
        statements = [
            """
            CREATE TABLE IF NOT EXISTS players (
                player_id TEXT PRIMARY KEY,
                name TEXT NOT NULL UNIQUE,
                created_at REAL NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS games (
                game_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
                player1_id TEXT NOT NULL,
                player2_id TEXT NOT NULL,
                start_time REAL NOT NULL,
                end_time REAL,
                winner_id TEXT,
                total_moves INTEGER NOT NULL DEFAULT 0,
                move_sequence TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'ongoing'
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS operation_logs (
                log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_id INTEGER NOT NULL,
                operation_type TEXT NOT NULL,
                timestamp REAL NOT NULL,
                description TEXT
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS battle_snapshots (
                snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_id INTEGER NOT NULL,
                snapshot_move_number INTEGER NOT NULL,
                saved_at REAL NOT NULL,
                board_state TEXT NOT NULL
            )
            """,
        ]
        with self.conn:
            for statement in statements:
                self.conn.execute(statement)

    def close(self):
        self.conn.close()

    # ---------------------------------------------------------------- helpers
    def _query(self, sql, params=()):
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    # ---------------------------------------------------------------- players
    def add_player(self, player_id, name, created_at):
        try:
            with self.conn:
                self.conn.execute(
                    "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
                    (player_id, name, created_at),
                )
            return True
        except sqlite3.IntegrityError:
            return False

    def delete_player(self, player_id):
        with self.conn:
            cur = self.conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cur.rowcount > 0

    def list_players(self):
        return self._query(
            "SELECT player_id, name, created_at FROM players ORDER BY created_at, name"
        )

    def get_player(self, player_id):
        rows = self._query(
            "SELECT player_id, name, created_at FROM players WHERE player_id = ?",
            (player_id,),
        )
        return rows[0] if rows else None

    def find_player_by_name(self, name):
        rows = self._query(
            "SELECT player_id, name, created_at FROM players WHERE name = ?", (name,)
        )
        return rows[0] if rows else None

    # ------------------------------------------------------------------ games
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Create a new ongoing battle record and return its game_id."""
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        with self.conn:
            cur = self.conn.execute(
                """
                INSERT INTO games (game_type, player1_id, player2_id, start_time, status)
                VALUES (?, ?, ?, ?, 'ongoing')
                """,
                (game_type, player1_id, player2_id, start_time),
            )
        return cur.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        """Mark a battle as finished. winner_id None means a draw."""
        with self.conn:
            self.conn.execute(
                """
                UPDATE games
                SET winner_id = ?, end_time = ?, total_moves = ?, move_sequence = ?,
                    status = 'finished'
                WHERE game_id = ?
                """,
                (winner_id, end_time, total_moves, move_sequence, game_id),
            )

    def update_game_progress(self, game_id, total_moves, move_sequence):
        """Cache the current progress of an unfinished battle."""
        with self.conn:
            self.conn.execute(
                """
                UPDATE games SET total_moves = ?, move_sequence = ?
                WHERE game_id = ? AND status = 'ongoing'
                """,
                (total_moves, move_sequence, game_id),
            )

    def get_game(self, game_id):
        rows = self._query("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def get_unfinished_games(self):
        return self._query(
            "SELECT * FROM games WHERE status = 'ongoing' ORDER BY start_time, game_id"
        )

    def list_games(self, game_type=None, status=None, since=None):
        clauses = []
        params = []
        if game_type:
            clauses.append("game_type = ?")
            params.append(game_type)
        if status:
            clauses.append("status = ?")
            params.append(status)
        if since is not None:
            clauses.append("start_time >= ?")
            params.append(since)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        return self._query(
            f"SELECT * FROM games{where} ORDER BY start_time, game_id", tuple(params)
        )

    # -------------------------------------------------------- snapshots & logs
    def save_snapshot(self, game_id, move_number, saved_at, board_state):
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO battle_snapshots
                    (game_id, snapshot_move_number, saved_at, board_state)
                VALUES (?, ?, ?, ?)
                """,
                (game_id, move_number, saved_at, board_state),
            )

    def get_latest_snapshot(self, game_id):
        rows = self._query(
            """
            SELECT * FROM battle_snapshots WHERE game_id = ?
            ORDER BY snapshot_id DESC LIMIT 1
            """,
            (game_id,),
        )
        return rows[0] if rows else None

    def add_operation_log(self, game_id, operation_type, timestamp, description):
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO operation_logs (game_id, operation_type, timestamp, description)
                VALUES (?, ?, ?, ?)
                """,
                (game_id, operation_type, timestamp, description),
            )

    def get_operation_logs(self, game_id):
        return self._query(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id",
            (game_id,),
        )

    # ------------------------------------------------------------------ admin
    def clear_all_data(self):
        with self.conn:
            for table in ("operation_logs", "battle_snapshots", "games", "players"):
                self.conn.execute(f"DELETE FROM {table}")
