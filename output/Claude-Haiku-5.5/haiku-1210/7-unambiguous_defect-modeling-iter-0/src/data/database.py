"""SQLite persistence layer for players, battles, logs and snapshots."""

import sqlite3

GAME_TYPES = ("gomoku", "xiangqi")


class DatabaseManager:
    """Manages the SQLite database with automatic table creation and transactions."""

    def __init__(self, db_path):
        self.db_path = db_path
        self._conn = sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row
        self._create_tables()

    # ------------------------------------------------------------------
    # low level helpers
    # ------------------------------------------------------------------
    def _create_tables(self):
        statements = [
            """CREATE TABLE IF NOT EXISTS players (
                player_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                level INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL)""",
            """CREATE TABLE IF NOT EXISTS battles (
                battle_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_type TEXT NOT NULL,
                player1_id TEXT NOT NULL,
                player2_id TEXT NOT NULL,
                start_time INTEGER NOT NULL,
                end_time INTEGER,
                total_moves INTEGER NOT NULL DEFAULT 0,
                winner_id TEXT,
                result TEXT,
                move_sequence TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'in_progress')""",
            """CREATE TABLE IF NOT EXISTS battle_logs (
                log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                battle_id INTEGER NOT NULL,
                timestamp INTEGER NOT NULL,
                level TEXT NOT NULL,
                message TEXT NOT NULL)""",
            """CREATE TABLE IF NOT EXISTS battle_snapshots (
                snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
                battle_id INTEGER NOT NULL,
                move_count INTEGER NOT NULL,
                board_state TEXT NOT NULL,
                saved_at INTEGER NOT NULL)""",
        ]
        with self._conn:
            for sql in statements:
                self._conn.execute(sql)

    def _write(self, sql, params=()):
        with self._conn:
            cursor = self._conn.execute(sql, params)
        return cursor

    def _read(self, sql, params=()):
        cursor = self._conn.execute(sql, params)
        return [dict(row) for row in cursor.fetchall()]

    def close(self):
        self._conn.close()

    # ------------------------------------------------------------------
    # players
    # ------------------------------------------------------------------
    def insert_player(self, player_id, name, level, created_at):
        self._write(
            "INSERT INTO players (player_id, name, level, created_at) VALUES (?, ?, ?, ?)",
            (player_id, name, level, created_at),
        )

    def delete_player(self, player_id):
        cursor = self._write("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cursor.rowcount > 0

    def get_player(self, player_id):
        rows = self._read("SELECT * FROM players WHERE player_id = ?", (player_id,))
        return rows[0] if rows else None

    def list_players(self):
        return self._read("SELECT * FROM players ORDER BY player_id")

    def count_players(self):
        rows = self._read("SELECT COUNT(*) AS c FROM players")
        return rows[0]["c"]

    # ------------------------------------------------------------------
    # battles
    # ------------------------------------------------------------------
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError("unsupported game type: %s" % game_type)
        cursor = self._write(
            "INSERT INTO battles (game_type, player1_id, player2_id, start_time, status) "
            "VALUES (?, ?, ?, ?, 'in_progress')",
            (game_type, player1_id, player2_id, int(start_time)),
        )
        return cursor.lastrowid

    def update_game_progress(self, game_id, total_moves, move_sequence):
        self._write(
            "UPDATE battles SET total_moves = ?, move_sequence = ? WHERE battle_id = ?",
            (total_moves, move_sequence, game_id),
        )

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        result = winner_id if winner_id else "draw"
        self._write(
            "UPDATE battles SET end_time = ?, total_moves = ?, move_sequence = ?, "
            "winner_id = ?, result = ?, status = 'finished' WHERE battle_id = ?",
            (int(end_time), total_moves, move_sequence, winner_id, result, game_id),
        )

    def get_game(self, game_id):
        rows = self._read("SELECT * FROM battles WHERE battle_id = ?", (game_id,))
        return rows[0] if rows else None

    def query_battles(self, game_type=None, status=None, since=None):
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
            params.append(int(since))
        sql = "SELECT * FROM battles"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY battle_id"
        return self._read(sql, tuple(params))

    def get_unfinished_games(self):
        return self.query_battles(status="in_progress")

    def list_battles(self):
        return self.query_battles()

    # ------------------------------------------------------------------
    # logs and snapshots
    # ------------------------------------------------------------------
    def add_log(self, game_id, level, message, timestamp):
        self._write(
            "INSERT INTO battle_logs (battle_id, timestamp, level, message) VALUES (?, ?, ?, ?)",
            (game_id, int(timestamp), level, message),
        )

    def get_logs(self, game_id):
        return self._read(
            "SELECT * FROM battle_logs WHERE battle_id = ? ORDER BY log_id", (game_id,)
        )

    def add_snapshot(self, game_id, move_count, board_state, saved_at):
        self._write(
            "INSERT INTO battle_snapshots (battle_id, move_count, board_state, saved_at) "
            "VALUES (?, ?, ?, ?)",
            (game_id, move_count, board_state, int(saved_at)),
        )

    # ------------------------------------------------------------------
    # maintenance
    # ------------------------------------------------------------------
    def clear_all(self):
        with self._conn:
            for table in ("battle_snapshots", "battle_logs", "battles", "players"):
                self._conn.execute("DELETE FROM %s" % table)
