"""Data analysis center: activity ranking, win rates, opening heatmap and CSV export."""
import csv
import os
import re
import time
from collections import defaultdict, deque

DAY_SECONDS = 86400
HEAT_LEVELS = ":-=+*#%@"
OPENING_MOVES = 10
MIN_SUPPORT = 2
PATTERN_LIMIT = 10
OPPONENT_LEVELS = ("Novice", "Intermediate", "Expert")
GAME_TYPES = ("gomoku", "xiangqi")
_GOMOKU_TOKEN = re.compile(r"([A-Oa-o])(\d{1,2})")
_XIANGQI_TOKEN = re.compile(r"([a-iA-I])(\d)-([a-iA-I])(\d)")


def _norm_id(value):
    """Normalizes a player identifier so that '1' and 1 refer to the same player."""
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        text = value.strip()
        try:
            return int(text)
        except ValueError:
            return text
    return value


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager):
        self.db_manager = db_manager
        self.clock = time.time

    # ---------------------------------------------------------- helpers
    def _names(self):
        return {p["player_id"]: p["name"] for p in self.db_manager.list_players()}

    def _finished(self, game_type=None):
        return self.db_manager.list_games(status="finished", game_type=game_type, ascending=True)

    @staticmethod
    def _slide(window, counts, cutoff):
        """Drop battles that started before the cutoff from the sliding window."""
        while window and window[0][0] < cutoff:
            _, p1, p2 = window.popleft()
            counts[p1] -= 1
            counts[p2] -= 1

    @staticmethod
    def _win_stats(games):
        stats = defaultdict(lambda: [0, 0])  # player_id -> [wins, games]
        for g in games:
            for pid in (g["player1_id"], g["player2_id"]):
                stats[pid][1] += 1
                if g["winner_id"] == pid:
                    stats[pid][0] += 1
        return stats

    # ------------------------------------------------------ activity
    def get_activity_ranking(self, days):
        """Battle count per player within a sliding window of `days` days, most active first.

        Every registered player is listed (idle players have count 0); participants that
        only appear in battle records are included as well.
        """
        if days <= 0:
            return []
        now = self.clock()
        span = days * DAY_SECONDS
        window = deque()
        counts = defaultdict(int)
        battles = [g for g in self.db_manager.list_games(ascending=True) if g["start_time"] <= now]
        for g in battles:
            ts = g["start_time"]
            window.append((ts, g["player1_id"], g["player2_id"]))
            counts[g["player1_id"]] += 1
            counts[g["player2_id"]] += 1
            self._slide(window, counts, ts - span)
        self._slide(window, counts, now - span)

        names = self._names()
        all_ids = set(names.keys()) | set(counts.keys())
        ranking = []
        for pid in all_ids:
            name = names.get(pid, f"Player#{pid}")
            ranking.append((name, max(0, counts.get(pid, 0))))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ------------------------------------------------------- win rates
    def get_win_rate(self, player_id, game_type=None):
        pid = _norm_id(player_id)
        games = [g for g in self._finished(game_type)
                 if pid in (g["player1_id"], g["player2_id"])]
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == pid)
        return wins / len(games)

    def get_period_win_rates(self, game_type=None, period="monthly"):
        """Returns rows of (period_label, player_name, win_rate, games)."""
        formats = {"weekly": "%G-W%V", "monthly": "%Y-%m"}
        if period not in formats:
            raise ValueError("period must be 'weekly' or 'monthly'")
        names = self._names()
        buckets = defaultdict(lambda: [0, 0])
        for g in self._finished(game_type):
            ts = g["end_time"] or g["start_time"]
            label = time.strftime(formats[period], time.localtime(ts))
            for pid in (g["player1_id"], g["player2_id"]):
                key = (label, pid)
                buckets[key][1] += 1
                if g["winner_id"] == pid:
                    buckets[key][0] += 1
        rows = []
        for (label, pid), (wins, total) in buckets.items():
            rows.append((label, names.get(pid, f"Player#{pid}"), wins / total if total else 0.0, total))
        rows.sort(key=lambda r: (r[0], r[1]))
        return rows

    @staticmethod
    def _level_of(stat):
        wins, total = stat
        if total < 3:
            return "Novice"
        rate = wins / total
        if rate < 0.4:
            return "Novice"
        if rate < 0.6:
            return "Intermediate"
        return "Expert"

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Win rate of the player against opponents grouped by opponent level."""
        pid = _norm_id(player_id)
        overall = self._win_stats(self._finished(None))
        result = {level: [0, 0] for level in OPPONENT_LEVELS}
        for g in self._finished(game_type):
            if pid not in (g["player1_id"], g["player2_id"]):
                continue
            opponent = g["player2_id"] if g["player1_id"] == pid else g["player1_id"]
            level = self._level_of(overall[opponent])
            result[level][1] += 1
            if g["winner_id"] == pid:
                result[level][0] += 1
        return {level: (wins / total if total else 0.0) for level, (wins, total) in result.items()}

    # ------------------------------------------------------ heatmap
    @staticmethod
    def _destination(game_type, token):
        """Returns (row, col) of the square the move ends on, or None."""
        if game_type == "gomoku":
            match = _GOMOKU_TOKEN.fullmatch(token)
            if not match:
                return None
            col = ord(match.group(1).upper()) - ord("A")
            row = int(match.group(2)) - 1
            if 0 <= row < 15 and 0 <= col < 15:
                return row, col
            return None
        match = _XIANGQI_TOKEN.fullmatch(token)
        if not match:
            return None
        col = ord(match.group(3).lower()) - ord("a")
        row = int(match.group(4))
        if 0 <= row < 10 and 0 <= col < 9:
            return row, col
        return None

    def build_opening_heatmap(self, game_type, opening_moves=OPENING_MOVES, min_support=MIN_SUPPORT):
        """Returns (ascii_heatmap, patterns) where patterns is a list of (sequence, support).

        Frequent contiguous move subsequences (length 2 and 3) are mined from the openings,
        in the spirit of SPMF sequential pattern mining, and the destination squares of the
        opening moves are accumulated into a heatmap.
        """
        if game_type not in GAME_TYPES:
            raise ValueError("game_type must be 'gomoku' or 'xiangqi'")
        rows, cols = (15, 15) if game_type == "gomoku" else (10, 9)
        grid = [[0] * cols for _ in range(rows)]
        support = defaultdict(int)
        for g in self._finished(game_type):
            tokens = g["move_sequence"].split()[:opening_moves]
            for token in tokens:
                pos = self._destination(game_type, token)
                if pos is not None:
                    grid[pos[0]][pos[1]] += 1
            seen = set()
            for n in (2, 3):
                for i in range(len(tokens) - n + 1):
                    seen.add(" ".join(tokens[i:i + n]))
            for pattern in seen:
                support[pattern] += 1
        patterns = [(seq, sup) for seq, sup in support.items() if sup >= min_support]
        patterns.sort(key=lambda item: (-item[1], item[0]))
        patterns = patterns[:PATTERN_LIMIT]
        return self._render_heatmap(game_type, grid), patterns

    @staticmethod
    def _render_heatmap(game_type, grid):
        rows, cols = len(grid), len(grid[0])
        if game_type == "gomoku":
            col_labels = [chr(ord("A") + c) for c in range(cols)]
            row_labels = [str(r + 1) for r in range(rows)]
        else:
            col_labels = [chr(ord("a") + c) for c in range(cols)]
            row_labels = [str(r) for r in range(rows)]
        peak = max(max(row) for row in grid)
        width = max(len(label) for label in row_labels)
        lines = [" " * (width + 1) + " ".join(col_labels)]
        for r in range(rows):
            cells = []
            for c in range(cols):
                value = grid[r][c]
                if value == 0 or peak == 0:
                    cells.append(".")
                else:
                    idx = min(len(HEAT_LEVELS) - 1, (value - 1) * len(HEAT_LEVELS) // peak)
                    cells.append(HEAT_LEVELS[idx])
            lines.append(f"{row_labels[r]:>{width}} " + " ".join(cells))
        lines.append("Legend: '.' = 0 moves, ':' = least frequent ... '@' = most frequent")
        return "\n".join(lines)

    # ------------------------------------------------------ export
    def export_analysis_csv(self, file_path, days=7, game_type=None):
        """Writes activity and win-rate results to CSV with a field description header.

        Returns the absolute path of the written file.
        """
        file_path = os.path.abspath(file_path)
        os.makedirs(os.path.dirname(file_path), exist_ok=True)
        types = [game_type] if game_type else list(GAME_TYPES)
        names = self._names()
        with open(file_path, "w", newline="", encoding="utf-8-sig") as handle:
            handle.write("# Board game battle data analysis export\n")
            handle.write("# Field description:\n")
            handle.write("#   section : analysis module (activity / winrate_weekly / winrate_monthly / winrate)\n")
            handle.write("#   key     : player name (or period label and player name, or player|game type)\n")
            handle.write("#   value   : metric value (battle count, or win rate between 0 and 1)\n")
            handle.write("#   description : meaning of the value\n")
            writer = csv.writer(handle)
            writer.writerow(["section", "key", "value", "description"])
            for name, count in self.get_activity_ranking(days):
                writer.writerow(["activity", name, count, f"battles in the last {days} days"])
            for pid, name in sorted(names.items(), key=lambda item: item[1]):
                for gtype in types:
                    rate = self.get_win_rate(pid, gtype)
                    writer.writerow(["winrate", f"{name}|{gtype}", f"{rate:.4f}",
                                     "overall win rate for the game type"])
            for period in ("weekly", "monthly"):
                for label, name, rate, total in self.get_period_win_rates(game_type, period):
                    writer.writerow([f"winrate_{period}", f"{label}|{name}", f"{rate:.4f}",
                                     f"win rate in the period over {total} games"])
        return file_path
