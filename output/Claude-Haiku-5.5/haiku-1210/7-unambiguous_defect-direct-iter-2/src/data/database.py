"""SQLite persistence layer with automatic table creation and transactions."""
from __future__ import annotations

import os
import sqlite3
import time
from contextlib import contextmanager
from typing import Dict, Iterator, List, Optional

GAME_TYPES = ("gomoku", "xiangqi")


class DatabaseManager:
    """Owns the SQLite connection and exposes the persistence operations."""

    def __init__(self, db_path: str = ":memory:") -> None:
        self.db_path = db_path
        if db_path != ":memory:":
            folder = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(folder, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    # ----------------------------------------------------------- transactions
    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        try:
            yield self.conn
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

    def close(self) -> None:
        self.conn.close()

    def _create_tables(self) -> None:
        with self.transaction() as conn:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS players (
                    player_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    created_at INTEGER NOT NULL)"""
            )
            conn.execute(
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
                    move_sequence TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'ongoing',
                    created_at INTEGER NOT NULL)"""
            )
            conn.execute(
                """CREATE TABLE IF NOT EXISTS move_log (
                    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    game_id INTEGER NOT NULL,
                    move_index INTEGER NOT NULL,
                    move_text TEXT NOT NULL,
                    UNIQUE (game_id, move_index))"""
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_games_start ON games(start_time)")

    # ---------------------------------------------------------------- players
    def add_player(self, name: str, created_at: Optional[int] = None) -> Optional[int]:
        try:
            with self.transaction() as conn:
                cur = conn.execute(
                    "INSERT INTO players (name, created_at) VALUES (?, ?)",
                    (name, int(created_at or time.time())),
                )
                return cur.lastrowid
        except sqlite3.IntegrityError:
            return None

    def list_players(self) -> List[sqlite3.Row]:
        cur = self.conn.execute("SELECT player_id, name FROM players ORDER BY player_id")
        return cur.fetchall()

    def count_players(self) -> int:
        cur = self.conn.execute("SELECT COUNT(*) AS n FROM players")
        return int(cur.fetchone()["n"])

    def get_player_row(self, player_id: int) -> Optional[sqlite3.Row]:
        cur = self.conn.execute(
            "SELECT player_id, name FROM players WHERE player_id = ?", (player_id,)
        )
        return cur.fetchone()

    def get_player_names(self) -> Dict[int, str]:
        return {row["player_id"]: row["name"] for row in self.list_players()}

    def delete_player(self, player_id: int) -> bool:
        with self.transaction() as conn:
            cur = conn.execute("DELETE FROM players WHERE player_id = ?", (player_id,))
            return cur.rowcount > 0

    # ------------------------------------------------------------------ games
    def create_game_record(self, game_type: str, player1_id: int, player2_id: int,
                           start_time: int) -> int:
        if game_type not in GAME_TYPES:
            raise ValueError(f"unknown game type: {game_type}")
        with self.transaction() as conn:
            cur = conn.execute(
                """INSERT INTO games (game_type, player1_id, player2_id, start_time,
                       total_moves, move_sequence, status, created_at)
                   VALUES (?, ?, ?, ?, 0, '', 'ongoing', ?)""",
                (game_type, player1_id, player2_id, int(start_time), int(time.time())),
            )
            return cur.lastrowid

    def append_move_logs(self, game_id: int, start_index: int, moves: List[str]) -> None:
        with self.transaction() as conn:
            conn.executemany(
                """INSERT OR REPLACE INTO move_log (game_id, move_index, move_text)
                   VALUES (?, ?, ?)""",
                [(game_id, start_index + i, move) for i, move in enumerate(moves)],
            )

    def replace_move_logs(self, game_id: int, moves: List[str]) -> None:
        with self.transaction() as conn:
            conn.execute("DELETE FROM move_log WHERE game_id = ?", (game_id,))
            conn.executemany(
                """INSERT INTO move_log (game_id, move_index, move_text)
                   VALUES (?, ?, ?)""",
                [(game_id, i, move) for i, move in enumerate(moves)],
            )

    def get_move_logs(self, game_id: int) -> List[str]:
        cur = self.conn.execute(
            "SELECT move_text FROM move_log WHERE game_id = ? ORDER BY move_index",
            (game_id,),
        )
        return [row["move_text"] for row in cur.fetchall()]

    def finish_game(self, game_id: int, winner_id: Optional[int], end_time: int,
                    total_moves: int, move_sequence: str) -> None:
        self._close_game(game_id, "finished", winner_id, end_time, total_moves, move_sequence)

    def interrupt_game(self, game_id: int, end_time: int, total_moves: int,
                       move_sequence: str) -> None:
        self._close_game(game_id, "interrupted", None, end_time, total_moves, move_sequence)

    def _close_game(self, game_id: int, status: str, winner_id: Optional[int],
                    end_time: int, total_moves: int, move_sequence: str) -> None:
        with self.transaction() as conn:
            row = conn.execute(
                "SELECT start_time FROM games WHERE game_id = ?", (game_id,)
            ).fetchone()
            if row is None:
                raise KeyError(f"game {game_id} does not exist")
            duration = max(0, int(end_time) - int(row["start_time"]))
            conn.execute(
                """UPDATE games SET end_time = ?, duration = ?, total_moves = ?,
                       winner_id = ?, move_sequence = ?, status = ?
                   WHERE game_id = ?""",
                (int(end_time), duration, int(total_moves), winner_id,
                 move_sequence, status, game_id),
            )

    def list_ongoing_games(self) -> List[sqlite3.Row]:
        cur = self.conn.execute("SELECT * FROM games WHERE status = 'ongoing' ORDER BY game_id")
        return cur.fetchall()

    def get_game(self, game_id: int) -> Optional[sqlite3.Row]:
        cur = self.conn.execute("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return cur.fetchone()

    def list_games(self) -> List[sqlite3.Row]:
        cur = self.conn.execute("SELECT * FROM games ORDER BY game_id")
        return cur.fetchall()

    def get_finished_games(self, game_type: Optional[str] = None) -> List[sqlite3.Row]:
        if game_type is None:
            cur = self.conn.execute(
                "SELECT * FROM games WHERE status = 'finished' ORDER BY start_time, game_id"
            )
        else:
            cur = self.conn.execute(
                """SELECT * FROM games WHERE status = 'finished' AND game_type = ?
                   ORDER BY start_time, game_id""",
                (game_type,),
            )
        return cur.fetchall()

    # ------------------------------------------------------------------ admin
    def clear_all_data(self) -> None:
        with self.transaction() as conn:
            conn.execute("DELETE FROM move_log")
            conn.execute("DELETE FROM games")
            conn.execute("DELETE FROM players")
            conn.execute("DELETE FROM sqlite_sequence")
