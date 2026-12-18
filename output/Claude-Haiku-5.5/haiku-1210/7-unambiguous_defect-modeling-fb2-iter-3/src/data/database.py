"""SQLite persistence: players, battles, battle logs and archived battle records."""

import datetime
import os
import sqlite3
import time


def _to_timestamp(value):
    """Normalise datetime-like values to Unix timestamps (int)."""
    if value is None:
        return None
    if isinstance(value, datetime.datetime):
        return int(value.timestamp())
    if isinstance(value, float):
        return int(value)
    return value


def _to_player_id(value):
    """Accept a player id string or a Player-like object."""
    if value is None:
        return None
    return getattr(value, "player_id", value)


def _to_move_string(value):
    """Accept a space separated string or a list/tuple of move tokens."""
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return " ".join(str(token) for token in value)
    return str(value)


class DatabaseManager:
    GAME_TYPES = ("gomoku", "xiangqi")
    METADATA_FIELD_COUNT = 12
    KEY_HEAD_MOVES = 6
    KEY_TAIL_MOVES = 3

    def __init__(self, db_path):
        self.db_path = db_path
        if db_path != ":memory:":
            directory = os.path.dirname(os.path.abspath(db_path))
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        statements = [
            """CREATE TABLE IF NOT EXISTS players (
                player_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                created_at INTEGER NOT NULL
            )""",
            """CREATE TABLE IF NOT EXISTS games (
                game_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_type TEXT NOT NULL,
                player1_id TEXT NOT NULL,
                player2_id TEXT NOT NULL,
                start_time INTEGER NOT NULL,
                end_time INTEGER,
                winner_id TEXT,
                total_moves INTEGER NOT NULL DEFAULT 0,
                move_sequence TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'in_progress',
                result TEXT
            )""",
            """CREATE TABLE IF NOT EXISTS battle_records (
                record_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_id INTEGER NOT NULL UNIQUE,
                key_move_sequence TEXT NOT NULL,
                metadata_count INTEGER NOT NULL,
                saved_at INTEGER NOT NULL
            )""",
            """CREATE TABLE IF NOT EXISTS battle_logs (
                log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_id INTEGER NOT NULL,
                entry TEXT NOT NULL,
                timestamp INTEGER NOT NULL
            )""",
        ]
        with self.conn:
            for statement in statements:
                self.conn.execute(statement)

    def close(self):
        self.conn.close()

    # ------------------------------------------------------------- players
    def create_player(self, player_id, name, created_at):
        try:
            with self.conn:
                self.conn.execute(
                    "INSERT INTO players (player_id, name, created_at) VALUES (?, ?, ?)",
                    (player_id, name, _to_timestamp(created_at)),
                )
            return True
        except sqlite3.IntegrityError:
            return False

    def get_player_row(self, player_id):
        row = self.conn.execute(
            "SELECT * FROM players WHERE player_id = ?", (_to_player_id(player_id),)
        ).fetchone()
        return dict(row) if row else None

    def list_player_rows(self):
        rows = self.conn.execute(
            "SELECT * FROM players ORDER BY player_id ASC"
        ).fetchall()
        return [dict(row) for row in rows]

    def count_players(self):
        return self.conn.execute("SELECT COUNT(*) FROM players").fetchone()[0]

    def delete_player(self, player_id):
        with self.conn:
            cursor = self.conn.execute(
                "DELETE FROM players WHERE player_id = ?", (_to_player_id(player_id),)
            )
        return cursor.rowcount > 0

    # --------------------------------------------------------------- games
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in self.GAME_TYPES:
            raise ValueError(f"不支持的游戏类型: {game_type}")
        with self.conn:
            cursor = self.conn.execute(
                """INSERT INTO games
                   (game_type, player1_id, player2_id, start_time, status)
                   VALUES (?, ?, ?, ?, 'in_progress')""",
                (
                    game_type,
                    _to_player_id(player1_id),
                    _to_player_id(player2_id),
                    _to_timestamp(start_time),
                ),
            )
        return cursor.lastrowid

    def update_move_sequence(self, game_id, total_moves, move_sequence):
        """Cache the move sequence of an unfinished battle (used every 5 moves)."""
        with self.conn:
            self.conn.execute(
                "UPDATE games SET total_moves = ?, move_sequence = ? WHERE game_id = ?",
                (total_moves, _to_move_string(move_sequence), game_id),
            )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        winner_id = _to_player_id(winner_id)
        move_text = _to_move_string(move_sequence)
        tokens = move_text.split()
        if total_moves is None:
            total_moves = len(tokens)
        result = "draw" if winner_id is None else "win"
        key_sequence = self._key_moves(tokens)
        with self.conn:
            self.conn.execute(
                """UPDATE games
                   SET end_time = ?, winner_id = ?, total_moves = ?,
                       move_sequence = ?, status = 'finished', result = ?
                   WHERE game_id = ?""",
                (_to_timestamp(end_time), winner_id, total_moves,
                 move_text, result, game_id),
            )
            self.conn.execute(
                """INSERT OR REPLACE INTO battle_records
                   (game_id, key_move_sequence, metadata_count, saved_at)
                   VALUES (?, ?, ?, ?)""",
                (game_id, key_sequence, self.METADATA_FIELD_COUNT, int(time.time())),
            )

    def _key_moves(self, tokens):
        head, tail = self.KEY_HEAD_MOVES, self.KEY_TAIL_MOVES
        if len(tokens) <= head + tail:
            return " ".join(tokens)
        return " ".join(tokens[:head]) + " ... " + " ".join(tokens[-tail:])

    def get_game(self, game_id):
        row = self.conn.execute(
            "SELECT * FROM games WHERE game_id = ?", (game_id,)
        ).fetchone()
        return dict(row) if row else None

    def get_unfinished_game(self):
        row = self.conn.execute(
            "SELECT * FROM games WHERE status = 'in_progress' "
            "ORDER BY game_id DESC LIMIT 1"
        ).fetchone()
        return dict(row) if row else None

    def list_games(self, game_type=None, status=None, ascending=True):
        clauses, params = [], []
        if game_type is not None:
            clauses.append("game_type = ?")
            params.append(game_type)
        if status is not None:
            clauses.append("status = ?")
            params.append(status)
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        order = "ASC" if ascending else "DESC"
        sql = (
            f"SELECT * FROM games {where} "
            f"ORDER BY start_time {order}, game_id {order}"
        )
        rows = self.conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def get_battle_record(self, game_id):
        row = self.conn.execute(
            "SELECT * FROM battle_records WHERE game_id = ?", (game_id,)
        ).fetchone()
        return dict(row) if row else None

    # ---------------------------------------------------------------- logs
    def add_log(self, game_id, entry, timestamp):
        with self.conn:
            self.conn.execute(
                "INSERT INTO battle_logs (game_id, entry, timestamp) VALUES (?, ?, ?)",
                (game_id, entry, _to_timestamp(timestamp)),
            )

    def get_logs(self, game_id):
        rows = self.conn.execute(
            "SELECT * FROM battle_logs WHERE game_id = ? ORDER BY log_id ASC",
            (game_id,),
        ).fetchall()
        return [dict(row) for row in rows]

    # ------------------------------------------------------------ maintenance
    def clear_all_data(self):
        with self.conn:
            for table in ("battle_logs", "battle_records", "games", "players"):
                self.conn.execute(f"DELETE FROM {table}")
