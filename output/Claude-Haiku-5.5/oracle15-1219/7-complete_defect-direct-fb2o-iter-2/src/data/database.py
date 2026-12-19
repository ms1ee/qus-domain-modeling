"""SQLite persistence layer with automatic table creation and transactions."""
import sqlite3
import time
from contextlib import contextmanager

from data.models import GameRecord

VALID_GAME_TYPES = ("gomoku", "xiangqi")

_SCHEMA = [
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
        total_moves INTEGER NOT NULL DEFAULT 0,
        winner_id INTEGER,
        move_sequence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'in_progress',
        result TEXT NOT NULL DEFAULT '',
        updated_at INTEGER NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS operation_log (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        timestamp INTEGER NOT NULL,
        action TEXT NOT NULL,
        detail TEXT NOT NULL DEFAULT ''
    )""",
    "CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)",
    "CREATE INDEX IF NOT EXISTS idx_games_status ON games(status)",
]


def _join_moves(move_sequence):
    if move_sequence is None:
        return ""
    if isinstance(move_sequence, (list, tuple)):
        return " ".join(str(m) for m in move_sequence)
    return str(move_sequence)


class DatabaseManager:
    """Owns the SQLite connection and exposes data operations."""

    def __init__(self, db_path):
        self.db_path = db_path
        self._conn = sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        with self.transaction() as cur:
            for stmt in _SCHEMA:
                cur.execute(stmt)

    @contextmanager
    def transaction(self):
        """Run a block inside a transaction: commit on success, rollback on error."""
        cur = self._conn.cursor()
        try:
            yield cur
            self._conn.commit()
        except Exception:
            self._conn.rollback()
            raise
        finally:
            cur.close()

    def close(self):
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    # ----- players -----
    def create_player(self, name):
        """Insert a player. Returns the new player_id, or None if the name exists."""
        try:
            with self.transaction() as cur:
                cur.execute(
                    "INSERT INTO players(name, created_at) VALUES (?, ?)",
                    (name, int(time.time())),
                )
                return cur.lastrowid
        except sqlite3.IntegrityError:
            return None

    def list_players(self):
        """Return list of (player_id, name)."""
        rows = self._conn.execute(
            "SELECT player_id, name FROM players ORDER BY player_id"
        ).fetchall()
        return [(row["player_id"], row["name"]) for row in rows]

    def get_player(self, player_id):
        row = self._conn.execute(
            "SELECT player_id, name FROM players WHERE player_id = ?", (player_id,)
        ).fetchone()
        return (row["player_id"], row["name"]) if row else None

    def get_player_name(self, player_id):
        row = self.get_player(player_id)
        return row[1] if row else f"玩家#{player_id}"

    def delete_player(self, player_id):
        with self.transaction() as cur:
            cur.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cur.rowcount > 0

    # ----- games -----
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        """Create an in-progress game record. Returns game_id."""
        if game_type not in VALID_GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        with self.transaction() as cur:
            cur.execute(
                """INSERT INTO games(game_type, player1_id, player2_id, start_time,
                       end_time, total_moves, winner_id, move_sequence, status,
                       result, updated_at)
                   VALUES (?, ?, ?, ?, NULL, 0, NULL, '', 'in_progress', '', ?)""",
                (game_type, player1_id, player2_id, int(start_time), int(start_time)),
            )
            return cur.lastrowid

    def update_game_progress(self, game_id, total_moves, move_sequence):
        """Cache the current move list (called every few moves and on exit)."""
        with self.transaction() as cur:
            cur.execute(
                """UPDATE games SET total_moves = ?, move_sequence = ?, updated_at = ?
                   WHERE game_id = ?""",
                (int(total_moves), _join_moves(move_sequence), int(time.time()), game_id),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        """Mark a game as finished. winner_id None means a draw."""
        result = "draw" if winner_id is None else "win"
        with self.transaction() as cur:
            cur.execute(
                """UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?,
                       move_sequence = ?, status = 'finished', result = ?, updated_at = ?
                   WHERE game_id = ?""",
                (winner_id, int(end_time), int(total_moves), _join_moves(move_sequence),
                 result, int(end_time), game_id),
            )

    def _to_record(self, row):
        return GameRecord(
            game_id=row["game_id"],
            game_type=row["game_type"],
            player1_id=row["player1_id"],
            player2_id=row["player2_id"],
            start_time=row["start_time"],
            end_time=row["end_time"],
            total_moves=row["total_moves"],
            winner_id=row["winner_id"],
            move_sequence=row["move_sequence"],
            status=row["status"],
            result=row["result"],
            updated_at=row["updated_at"],
        )

    def get_game(self, game_id):
        row = self._conn.execute(
            "SELECT * FROM games WHERE game_id = ?", (game_id,)
        ).fetchone()
        return self._to_record(row) if row else None

    def query_games(self, status=None, game_type=None, player_id=None, since=None):
        clauses, params = [], []
        if status is not None:
            clauses.append("status = ?")
            params.append(status)
        if game_type is not None:
            clauses.append("game_type = ?")
            params.append(game_type)
        if player_id is not None:
            clauses.append("(player1_id = ? OR player2_id = ?)")
            params.extend([player_id, player_id])
        if since is not None:
            clauses.append("start_time >= ?")
            params.append(int(since))
        sql = "SELECT * FROM games"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY start_time, game_id"
        rows = self._conn.execute(sql, params).fetchall()
        return [self._to_record(row) for row in rows]

    def get_all_games(self):
        return self.query_games()

    def get_unfinished_games(self):
        return self.query_games(status="in_progress")

    # ----- operation log -----
    def add_operation_log(self, game_id, action, detail=""):
        with self.transaction() as cur:
            cur.execute(
                "INSERT INTO operation_log(game_id, timestamp, action, detail) VALUES (?, ?, ?, ?)",
                (game_id, int(time.time()), action, str(detail)),
            )

    def get_operation_logs(self, game_id):
        """Return list of (timestamp, action, detail)."""
        rows = self._conn.execute(
            "SELECT timestamp, action, detail FROM operation_log WHERE game_id = ? ORDER BY log_id",
            (game_id,),
        ).fetchall()
        return [(r["timestamp"], r["action"], r["detail"]) for r in rows]

    # ----- maintenance -----
    def clear_all_data(self):
        with self.transaction() as cur:
            cur.execute("DELETE FROM operation_log")
            cur.execute("DELETE FROM games")
            cur.execute("DELETE FROM players")
