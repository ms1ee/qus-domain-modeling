"""SQLite persistence layer: players, battle records, move cache, operation logs."""
import sqlite3
import time

GAME_TYPES = ("gomoku", "xiangqi")

SCHEMA = """
CREATE TABLE IF NOT EXISTS players (
    player_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS games (
    game_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_type TEXT NOT NULL,
    player1_id INTEGER NOT NULL,
    player2_id INTEGER NOT NULL,
    start_time INTEGER NOT NULL,
    end_time INTEGER,
    total_moves INTEGER NOT NULL DEFAULT 0,
    winner_id INTEGER,
    status TEXT NOT NULL DEFAULT 'ongoing',
    result_reason TEXT,
    move_sequence TEXT NOT NULL DEFAULT '',
    created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS game_moves (
    game_id INTEGER NOT NULL,
    move_no INTEGER NOT NULL,
    player_id INTEGER NOT NULL,
    position TEXT NOT NULL,
    PRIMARY KEY (game_id, move_no)
);
CREATE TABLE IF NOT EXISTS operation_logs (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id INTEGER NOT NULL,
    timestamp INTEGER NOT NULL,
    action TEXT NOT NULL
);
"""


class DatabaseManager:
    def __init__(self, db_path="board_game_data.db"):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def _execute(self, sql, params=()):
        with self.conn:
            return self.conn.execute(sql, params)

    def _query(self, sql, params=()):
        cur = self.conn.execute(sql, params)
        return [dict(row) for row in cur.fetchall()]

    def close(self):
        try:
            self.conn.close()
        except sqlite3.Error:
            pass

    # ------------------------------------------------------------ players
    def create_player(self, name):
        cur = self._execute("INSERT INTO players (name, created_at) VALUES (?, ?)",
                            (name, int(time.time())))
        return cur.lastrowid

    def get_players(self):
        return self._query("SELECT * FROM players ORDER BY player_id")

    def get_player(self, player_id):
        rows = self._query("SELECT * FROM players WHERE player_id = ?", (player_id,))
        return rows[0] if rows else None

    def delete_player(self, player_id):
        cur = self._execute("DELETE FROM players WHERE player_id = ?", (player_id,))
        return cur.rowcount > 0

    # -------------------------------------------------------------- games
    def create_game_record(self, game_type, player1_id, player2_id, start_time):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        cur = self._execute(
            "INSERT INTO games (game_type, player1_id, player2_id, start_time, status, created_at) "
            "VALUES (?, ?, ?, ?, 'ongoing', ?)",
            (game_type, player1_id, player2_id, int(start_time), int(time.time())))
        return cur.lastrowid

    def save_moves(self, game_id, moves):
        """Replace the stored move list of a game with moves: [(move_no, player_id, position)]."""
        with self.conn:
            self.conn.execute("DELETE FROM game_moves WHERE game_id = ?", (game_id,))
            self.conn.executemany(
                "INSERT INTO game_moves (game_id, move_no, player_id, position) VALUES (?, ?, ?, ?)",
                [(game_id, no, pid, pos) for no, pid, pos in moves])

    def get_moves(self, game_id):
        cur = self.conn.execute(
            "SELECT move_no, player_id, position FROM game_moves WHERE game_id = ? ORDER BY move_no",
            (game_id,))
        return [(row["move_no"], row["player_id"], row["position"]) for row in cur.fetchall()]

    def get_all_moves(self, game_type=None):
        sql = ("SELECT m.game_id, m.move_no, m.player_id, m.position "
               "FROM game_moves m JOIN games g ON g.game_id = m.game_id")
        params = []
        if game_type:
            sql += " WHERE g.game_type = ?"
            params.append(game_type)
        sql += " ORDER BY m.game_id, m.move_no"
        return self._query(sql, params)

    def finish_game(self, game_id, winner_id, end_time, total_moves, move_sequence):
        if isinstance(move_sequence, (list, tuple)):
            move_sequence = " ".join(str(m) for m in move_sequence)
        self._execute(
            "UPDATE games SET winner_id = ?, end_time = ?, total_moves = ?, move_sequence = ?, "
            "status = 'finished' WHERE game_id = ?",
            (winner_id, int(end_time), int(total_moves), move_sequence, game_id))

    def set_result_reason(self, game_id, reason):
        self._execute("UPDATE games SET result_reason = ? WHERE game_id = ?", (reason, game_id))

    def mark_game_status(self, game_id, status):
        self._execute("UPDATE games SET status = ? WHERE game_id = ?", (status, game_id))

    def log_operation(self, game_id, action):
        self._execute("INSERT INTO operation_logs (game_id, timestamp, action) VALUES (?, ?, ?)",
                      (game_id, int(time.time()), action))

    def get_operation_logs(self, game_id):
        return self._query(
            "SELECT * FROM operation_logs WHERE game_id = ? ORDER BY log_id", (game_id,))

    def get_game(self, game_id):
        rows = self._query("SELECT * FROM games WHERE game_id = ?", (game_id,))
        return rows[0] if rows else None

    def list_games(self, game_type=None, status=None):
        clauses = []
        params = []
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
        return self._query(sql, params)

    def get_unfinished_games(self):
        return self.list_games(status="ongoing")

    def clear_all(self):
        with self.conn:
            self.conn.execute("DELETE FROM operation_logs")
            self.conn.execute("DELETE FROM game_moves")
            self.conn.execute("DELETE FROM games")
            self.conn.execute("DELETE FROM players")
