"""SQLite persistence layer for players, battles, move caches and logs."""

import os
import sqlite3
import threading
import time
from typing import Any, Dict, List, Optional, Sequence, Union

from data.models import GameRecord

VALID_GAME_TYPES = ("gomoku", "xiangqi")

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS players (
    player_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS games (
    game_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_type TEXT NOT NULL CHECK (game_type IN ('gomoku', 'xiangqi')),
    player1_id INTEGER NOT NULL,
    player2_id INTEGER NOT NULL,
    start_time INTEGER NOT NULL,
    end_time INTEGER,
    total_moves INTEGER NOT NULL DEFAULT 0,
    winner_id INTEGER,
    result_type TEXT,
    move_sequence TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'ongoing',
    created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS game_moves (
    game_id INTEGER NOT NULL,
    move_index INTEGER NOT NULL,
    move_text TEXT NOT NULL,
    PRIMARY KEY (game_id, move_index)
);
CREATE TABLE IF NOT EXISTS operation_logs (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id INTEGER,
    created_at INTEGER NOT NULL,
    operation TEXT NOT NULL
);
"""


class DatabaseManager:
    """Owns the SQLite connection and exposes persistence operations."""

    def __init__(self, db_path: str = ":memory:") -> None:
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self._lock = threading.RLock()
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(SCHEMA_SQL)
        self.conn.commit()

    # ------------------------------------------------------------------
    # low level helpers
    # ------------------------------------------------------------------
    def close(self) -> None:
        with self._lock:
            self.conn.close()

    def _execute(self, sql: str, params: Sequence[Any] = ()) -> sqlite3.Cursor:
        """Execute a write statement inside a transaction."""
        with self._lock, self.conn:
            return self.conn.execute(sql, params)

    def query(self, sql: str, params: Sequence[Any] = ()) -> List[Dict[str, Any]]:
        """Run a read query and return rows as dictionaries."""
        with self._lock:
            rows = self.conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    # ------------------------------------------------------------------
    # players
    # ------------------------------------------------------------------
    def insert_player(self, name: str, created_at: int) -> Optional[int]:
        try:
            cursor = self._execute(
                "INSERT INTO players (name, created_at) VALUES (?, ?)",
                (name, created_at),
            )
        except sqlite3.IntegrityError:
            return None
        return cursor.lastrowid

    def delete_player(self, player_id: int) -> bool:
        cursor = self._execute("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cursor.rowcount > 0

    def get_player(self, player_id: int) -> Optional[Dict[str, Any]]:
        rows = self.query("SELECT * FROM players WHERE player_id = ?", (player_id,))
        return rows[0] if rows else None

    def get_players(self) -> List[Dict[str, Any]]:
        return self.query("SELECT * FROM players ORDER BY player_id")

    # ------------------------------------------------------------------
    # games
    # ------------------------------------------------------------------
    def create_game_record(
        self,
        game_type: str,
        player1_id: int,
        player2_id: int,
        start_time: int,
    ) -> int:
        """Create an ongoing battle record and return its game_id."""
        if game_type not in VALID_GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        cursor = self._execute(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, "
            "total_moves, move_sequence, status, created_at) "
            "VALUES (?, ?, ?, ?, 0, '', 'ongoing', ?)",
            (game_type, player1_id, player2_id, int(start_time), int(time.time())),
        )
        return cursor.lastrowid

    def finish_game(
        self,
        game_id: int,
        winner_id: Optional[int],
        end_time: int,
        total_moves: int,
        move_sequence: Union[str, Sequence[str]],
    ) -> None:
        """Mark a battle as finished and store its final statistics."""
        if isinstance(move_sequence, str):
            sequence_text = move_sequence
        else:
            sequence_text = " ".join(str(move) for move in move_sequence)
        result_type = "draw" if winner_id is None else "win"
        with self._lock, self.conn:
            self.conn.execute(
                "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, "
                "move_sequence = ?, result_type = ?, status = 'finished' "
                "WHERE game_id = ?",
                (winner_id, int(end_time), int(total_moves), sequence_text,
                 result_type, game_id),
            )

    def cache_moves(self, game_id: int, moves: Sequence[str]) -> None:
        """Persist the current move list of an ongoing battle (real-time log)."""
        with self._lock, self.conn:
            self.conn.execute("DELETE FROM game_moves WHERE game_id = ?", (game_id,))
            self.conn.executemany(
                "INSERT INTO game_moves (game_id, move_index, move_text) VALUES (?, ?, ?)",
                [(game_id, index, move) for index, move in enumerate(moves)],
            )
            self.conn.execute(
                "UPDATE games SET total_moves = ?, move_sequence = ? WHERE game_id = ?",
                (len(moves), " ".join(moves), game_id),
            )

    def get_cached_moves(self, game_id: int) -> List[str]:
        rows = self.query(
            "SELECT move_text FROM game_moves WHERE game_id = ? ORDER BY move_index",
            (game_id,),
        )
        return [row["move_text"] for row in rows]

    def get_game_record(self, game_id: int) -> Optional[GameRecord]:
        rows = self.query("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return GameRecord.from_row(rows[0]) if rows else None

    def get_games(
        self,
        status: Optional[str] = None,
        game_type: Optional[str] = None,
    ) -> List[GameRecord]:
        sql = "SELECT * FROM games WHERE 1 = 1"
        params: List[Any] = []
        if status is not None:
            sql += " AND status = ?"
            params.append(status)
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        sql += " ORDER BY game_id"
        return [GameRecord.from_row(row) for row in self.query(sql, tuple(params))]

    def get_game_history(self) -> List[Dict[str, Any]]:
        """Return all battles with player names resolved."""
        return self.query(
            "SELECT g.*, p1.name AS player1_name, p2.name AS player2_name, "
            "w.name AS winner_name "
            "FROM games g "
            "LEFT JOIN players p1 ON p1.player_id = g.player1_id "
            "LEFT JOIN players p2 ON p2.player_id = g.player2_id "
            "LEFT JOIN players w ON w.player_id = g.winner_id "
            "ORDER BY g.game_id DESC"
        )

    # ------------------------------------------------------------------
    # logs
    # ------------------------------------------------------------------
    def log_operation(self, game_id: Optional[int], operation: str) -> None:
        self._execute(
            "INSERT INTO operation_logs (game_id, created_at, operation) VALUES (?, ?, ?)",
            (game_id, int(time.time()), operation),
        )

    def get_operation_logs(self, game_id: int) -> List[str]:
        rows = self.query(
            "SELECT operation FROM operation_logs WHERE game_id = ? ORDER BY log_id",
            (game_id,),
        )
        return [row["operation"] for row in rows]

    # ------------------------------------------------------------------
    # maintenance
    # ------------------------------------------------------------------
    def clear_all(self) -> None:
        """Delete every record, reverting the database to an empty state."""
        with self._lock, self.conn:
            for table in ("operation_logs", "game_moves", "games", "players"):
                self.conn.execute(f"DELETE FROM {table}")
            self.conn.execute("DELETE FROM sqlite_sequence")
