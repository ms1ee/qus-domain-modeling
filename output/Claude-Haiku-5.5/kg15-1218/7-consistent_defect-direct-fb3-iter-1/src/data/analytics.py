"""Data analysis center: activity ranking, win rates, move pattern mining and CSV export.

Sequence pattern mining is implemented as a support-counting contiguous-subsequence miner
(a simplified SPMF-style frequent sequence search) over the move sequences of each game.
"""
import csv
import datetime
import re
import time
from collections import Counter, defaultdict

from data.database import _coerce_id

SECONDS_PER_DAY = 86400
BOARD_DIMS = {"gomoku": (15, 15), "xiangqi": (10, 9)}
HEAT_LEVELS = ":-=+*#%@"
OPPONENT_LEVELS = ("novice", "intermediate", "expert")


def _destination_coord(game_type, text):
    """Return (row, col) of the destination square of a stored move text, or None."""
    if game_type == "gomoku":
        m = re.fullmatch(r"\s*([A-Oa-o])\s*(\d{1,2})\s*", text or "")
        if not m:
            return None
        return int(m.group(2)) - 1, ord(m.group(1).upper()) - 65
    m = re.fullmatch(r"\s*([a-iA-I])(\d)\s*-\s*([a-iA-I])(\d)\s*", text or "")
    if not m:
        return None
    return int(m.group(4)), ord(m.group(3).lower()) - 97


def _opponent_level(experience):
    if experience < 5:
        return "novice"
    if experience < 20:
        return "intermediate"
    return "expert"


def _normalize_game_type(game_type):
    if game_type is None:
        return None
    text = str(getattr(game_type, "value", game_type)).strip().lower()
    if text in ("", "all", "any"):
        return None
    return text


class AnalyticsCenter:
    def __init__(self, db_manager):
        self.db = db_manager

    # ---- helpers ---------------------------------------------------------
    def _pid(self, player_id):
        return _coerce_id(player_id, self.db.conn)

    def _player_names(self):
        return {row["player_id"]: row["name"] for row in self.db.list_players()}

    def _finished_games(self, player_id, game_type=None):
        pid = self._pid(player_id)
        game_type = _normalize_game_type(game_type)
        sql = "SELECT * FROM games WHERE status = 'finished' AND (player1_id = ? OR player2_id = ?)"
        params = [pid, pid]
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        sql += " ORDER BY start_time, game_id"
        return self.db.fetch_all(sql, tuple(params))

    def _group_moves(self, game_type=None):
        """Returns dict game_id -> (game_type, [position texts in play order])."""
        game_type = _normalize_game_type(game_type)
        sql = ("SELECT m.game_id, m.position, g.game_type FROM moves m "
               "JOIN games g ON g.game_id = m.game_id")
        params = ()
        if game_type is not None:
            sql += " WHERE g.game_type = ?"
            params = (game_type,)
        sql += " ORDER BY m.game_id, m.move_index"
        groups = {}
        for row in self.db.fetch_all(sql, params):
            gid = row["game_id"]
            if gid not in groups:
                groups[gid] = (row["game_type"], [])
            groups[gid][1].append(row["position"])
        return groups

    # ---- activity --------------------------------------------------------
    def get_activity_ranking(self, days=7, now=None):
        """Sliding-window battle frequency ranking over the last `days` days.

        Returns list of (player name, battle count) sorted by count descending,
        ties broken by player id.
        """
        days = int(days)
        now = time.time() if now is None else float(now)
        since = now - days * SECONDS_PER_DAY
        rows = self.db.fetch_all(
            "SELECT player_id, COUNT(*) AS cnt FROM ("
            " SELECT player1_id AS player_id, start_time FROM games"
            " UNION ALL SELECT player2_id AS player_id, start_time FROM games) AS sides"
            " WHERE start_time >= ? GROUP BY player_id",
            (since,))
        names = self._player_names()
        pairs = [(r["player_id"], r["cnt"]) for r in rows]
        pairs.sort(key=lambda item: (-item[1], item[0]))
        return [(names.get(pid, f"Player{pid}"), cnt) for pid, cnt in pairs]

    # ---- win rates -------------------------------------------------------
    def get_win_rate(self, player_id, game_type=None):
        pid = self._pid(player_id)
        games = self._finished_games(pid, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == pid)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Returns list of (period label, win rate, games) for 'weekly' or 'monthly' periods."""
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        pid = self._pid(player_id)
        buckets = defaultdict(lambda: [0, 0])  # key -> [wins, games]
        for g in self._finished_games(pid, game_type):
            day = datetime.datetime.fromtimestamp(g["start_time"])
            if period == "weekly":
                iso_year, iso_week, _ = day.isocalendar()
                key = f"{iso_year}-W{iso_week:02d}"
            else:
                key = f"{day.year}-{day.month:02d}"
            buckets[key][1] += 1
            if g["winner_id"] == pid:
                buckets[key][0] += 1
        return [(key, (wins / total) if total else 0.0, total)
                for key, (wins, total) in sorted(buckets.items())]

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Returns dict level -> (win rate, games). Opponent level is based on opponent experience."""
        pid = self._pid(player_id)
        stats = {level: [0, 0] for level in OPPONENT_LEVELS}
        experience_cache = {}
        for g in self._finished_games(pid, game_type):
            opponent = g["player2_id"] if g["player1_id"] == pid else g["player1_id"]
            if opponent not in experience_cache:
                experience_cache[opponent] = len(self._finished_games(opponent))
            level = _opponent_level(experience_cache[opponent])
            stats[level][1] += 1
            if g["winner_id"] == pid:
                stats[level][0] += 1
        return {level: ((wins / total) if total else 0.0, total)
                for level, (wins, total) in stats.items()}

    # ---- behaviour analysis ----------------------------------------------
    def get_opening_heatmap(self, game_type="gomoku", max_move_index=None):
        """Counts every destination square played across games. Returns a 2-D list of ints."""
        game_type = _normalize_game_type(game_type) or "gomoku"
        rows, cols = BOARD_DIMS[game_type]
        grid = [[0] * cols for _ in range(rows)]
        for gt, positions in self._group_moves(game_type).values():
            for index, text in enumerate(positions):
                if max_move_index is not None and index >= max_move_index:
                    break
                coord = _destination_coord(gt, text)
                if coord is not None and 0 <= coord[0] < rows and 0 <= coord[1] < cols:
                    grid[coord[0]][coord[1]] += 1
        return grid

    def mine_frequent_sequences(self, game_type="gomoku", length=2, min_support=2, max_move_index=None):
        """Finds frequent contiguous move sequences. Support = number of games containing it.

        Returns list of (tuple of move texts, support) sorted by support descending.
        """
        if length < 1:
            raise ValueError("length must be >= 1")
        support = Counter()
        for _, positions in self._group_moves(game_type).values():
            seq = positions if max_move_index is None else positions[:max_move_index]
            seen = {tuple(seq[i:i + length]) for i in range(len(seq) - length + 1)}
            support.update(seen)
        result = [(seq, count) for seq, count in support.items() if count >= min_support]
        result.sort(key=lambda item: (-item[1], item[0]))
        return result

    @staticmethod
    def _heat_char(value, peak):
        if value <= 0 or peak <= 0:
            return "."
        index = min(len(HEAT_LEVELS) - 1, int(value / peak * len(HEAT_LEVELS)))
        return HEAT_LEVELS[index]

    @staticmethod
    def render_heatmap(grid, game_type="gomoku"):
        """Render a counts grid as an ASCII heatmap string."""
        rows = len(grid)
        cols = len(grid[0]) if rows else 0
        peak = max((v for row in grid for v in row), default=0)
        if game_type == "gomoku":
            letters = [chr(65 + c) for c in range(cols)]
            label = lambda r: f"{r + 1:>3}"
        else:
            letters = [chr(97 + c) for c in range(cols)]
            label = lambda r: f"{r:>3}"
        lines = ["    " + " ".join(letters)]
        for r in range(rows):
            chars = [AnalyticsCenter._heat_char(v, peak) for v in grid[r]]
            lines.append(f"{label(r)} " + " ".join(chars))
        lines.append(f"图例: '.'=0  ':' 低频 ... '@' 高频  (峰值 peak={peak})")
        return "\n".join(lines)

    # ---- export ----------------------------------------------------------
    def export_csv(self, path, field_descriptions, headers, rows):
        """Write CSV with '#' comment lines describing each field, then the header and rows."""
        with open(path, "w", newline="", encoding="utf-8") as fh:
            fh.write("# Field description\n")
            for name, description in field_descriptions:
                fh.write(f"# {name}: {description}\n")
            writer = csv.writer(fh)
            writer.writerow(headers)
            writer.writerows(rows)
        return len(rows)

    def export_activity_csv(self, path, days=7):
        ranking = self.get_activity_ranking(days)
        rows = [(i + 1, name, count) for i, (name, count) in enumerate(ranking)]
        return self.export_csv(
            path,
            [("rank", "ranking position by battle count"),
             ("player_name", "player display name"),
             ("battle_count", f"number of battles in the last {days} days")],
            ["rank", "player_name", "battle_count"], rows)

    def export_win_rate_csv(self, path, player_id, game_type=None, period="monthly"):
        data = self.get_win_rate_by_period(player_id, period, game_type)
        rows = [(label, round(rate, 4), games) for label, rate, games in data]
        return self.export_csv(
            path,
            [("period", f"{period} period label"),
             ("win_rate", "wins divided by finished games in the period"),
             ("games", "number of finished games in the period")],
            ["period", "win_rate", "games"], rows)

    def export_heatmap_csv(self, path, game_type="gomoku"):
        grid = self.get_opening_heatmap(game_type)
        cols = len(grid[0]) if grid else 0
        if game_type == "gomoku":
            headers = ["row"] + [chr(65 + c) for c in range(cols)]
            rows = [[r + 1] + grid[r] for r in range(len(grid))]
        else:
            headers = ["row"] + [chr(97 + c) for c in range(cols)]
            rows = [[r] + grid[r] for r in range(len(grid))]
        return self.export_csv(
            path,
            [("row", "board row label"),
             ("column letter", "count of moves played to that square across all games")],
            headers, rows)

    def export_sequences_csv(self, path, game_type="gomoku", length=2, min_support=2):
        patterns = self.mine_frequent_sequences(game_type, length, min_support)
        rows = [(" ".join(seq), support) for seq, support in patterns]
        return self.export_csv(
            path,
            [("sequence", "consecutive moves in order"),
             ("support", "number of games containing the sequence")],
            ["sequence", "support"], rows)
