"""SQLite persistence layer for players, battle records and move caches."""
import contextlib
import os
import sqlite3
import time


class DatabaseManager:
    """Owns the SQLite connection, creates tables and manages transactions."""

    def __init__(self, db_path=":memory:"):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path, isolation_level=None, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        with self.transaction() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS players (
                    player_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    created_at REAL NOT NULL
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS games (
                    game_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    game_type TEXT NOT NULL,
                    player1_id INTEGER NOT NULL,
                    player2_id INTEGER NOT NULL,
                    start_time REAL NOT NULL,
                    end_time REAL,
                    total_moves INTEGER NOT NULL DEFAULT 0,
                    winner_id INTEGER,
                    result TEXT,
                    move_sequence TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'ongoing',
                    created_at REAL NOT NULL
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS game_moves (
                    game_id INTEGER NOT NULL,
                    move_index INTEGER NOT NULL,
                    notation TEXT NOT NULL,
                    PRIMARY KEY (game_id, move_index)
                )
                """
            )
            cur.execute("CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_games_type ON games(game_type)")

    @contextlib.contextmanager
    def transaction(self):
        """Run a block inside a transaction; commit on success, roll back on error."""
        cur = self.conn.cursor()
        cur.execute("BEGIN IMMEDIATE")
        try:
            yield cur
            self.conn.execute("COMMIT")
        except BaseException:
            self.conn.execute("ROLLBACK")
            raise
        finally:
            cur.close()

    def close(self):
        self.conn.close()

    def query(self, sql, params=()):
        cur = self.conn.execute(sql, params)
        rows = [dict(row) for row in cur.fetchall()]
        cur.close()
        return rows

    # ----- players -----
    def create_player(self, name):
        try:
            with self.transaction() as cur:
                cur.execute(
                    "INSERT INTO players (name, created_at) VALUES (?, ?)",
                    (name, time.time()),
                )
                new_id = cur.lastrowid
        except sqlite3.IntegrityError:
            return None
        return new_id

    def delete_player(self, player_id):
        with self.transaction() as cur:
            cur.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cur.rowcount > 0

    def get_player(self, player_id):
        rows = self.query("SELECT * FROM players WHERE player_id = ?", (player_id,))
        return rows[0] if rows else None

    def list_players(self):
        return self.query("SELECT * FROM players ORDER BY player_id")

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        with self.transaction() as cur:
            cur.execute(
                """
                INSERT INTO games (game_type, player1_id, player2_id, start_time,
                                   end_time, total_moves, winner_id, result,
                                   move_sequence, status, created_at)
                VALUES (?, ?, ?, ?, NULL, 0, NULL, NULL, '', 'ongoing', ?)
                """,
                (game_type, player1_id, player2_id, start_time, time.time()),
            )
            return cur.lastrowid

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        result = "win" if winner_id is not None else "draw"
        with self.transaction() as cur:
            cur.execute(
                """
                UPDATE games
                SET end_time = ?, total_moves = ?, winner_id = ?, result = ?,
                    move_sequence = ?, status = 'finished'
                WHERE game_id = ?
                """,
                (end_time, total_moves, winner_id, result, move_sequence, game_id),
            )

    def save_move_cache(self, game_id, notations):
        """Replace the cached move list of a game (flushed every 5 moves)."""
        with self.transaction() as cur:
            cur.execute("DELETE FROM game_moves WHERE game_id = ?", (game_id,))
            cur.executemany(
                "INSERT INTO game_moves (game_id, move_index, notation) VALUES (?, ?, ?)",
                [(game_id, index, notation) for index, notation in enumerate(notations)],
            )

    def load_moves(self, game_id):
        rows = self.query(
            "SELECT notation FROM game_moves WHERE game_id = ? ORDER BY move_index",
            (game_id,),
        )
        return [row["notation"] for row in rows]

    def get_game(self, game_id):
        rows = self.query("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def list_games(self):
        return self.query("SELECT * FROM games ORDER BY game_id")

    def get_ongoing_games(self):
        return self.query("SELECT * FROM games WHERE status = 'ongoing' ORDER BY game_id")

    def get_finished_games(self, game_type=None):
        if game_type:
            return self.query(
                "SELECT * FROM games WHERE status = 'finished' AND game_type = ? ORDER BY start_time",
                (game_type,),
            )
        return self.query("SELECT * FROM games WHERE status = 'finished' ORDER BY start_time")

    def clear_all(self):
        with self.transaction() as cur:
            cur.execute("DELETE FROM game_moves")
            cur.execute("DELETE FROM games")
            cur.execute("DELETE FROM players")
            cur.execute("DELETE FROM sqlite_sequence")
