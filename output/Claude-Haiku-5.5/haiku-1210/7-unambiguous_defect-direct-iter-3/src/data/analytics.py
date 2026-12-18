"""Analytics center: activity ranking, win rates, opening pattern mining and heatmap."""

import collections
import csv
import re
import time

DAY_SECONDS = 86400
ACTIVITY_WINDOW_DAYS = 7
HEATMAP_RAMP = " .:-=+*#%@"
LEVEL_HIGH = "高水平"
LEVEL_MEDIUM = "中等水平"
LEVEL_LOW = "低水平"

_GOMOKU_TOKEN = re.compile(r"^([A-Oa-o])(\d{1,2})$")


def _prefixspan(projections, prefix, min_support, max_len, results):
    """Recursive PrefixSpan sequential pattern mining.

    projections: list of (sequence tuple, start index) pairs.
    """
    if len(prefix) >= max_len:
        return
    counts = collections.Counter()
    for seq, pos in projections:
        counts.update(set(seq[pos:]))
    for item in sorted(counts):
        support = counts[item]
        if support < min_support:
            continue
        new_prefix = prefix + (item,)
        results.append((new_prefix, support))
        new_projections = []
        for seq, pos in projections:
            idx = None
            for i in range(pos, len(seq)):
                if seq[i] == item:
                    idx = i
                    break
            if idx is not None:
                new_projections.append((seq, idx + 1))
        _prefixspan(new_projections, new_prefix, min_support, max_len, results)


class AnalyticsCenter:
    """Read-only statistics computed from the battle records database."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def _player_names(self):
        return {p["player_id"]: p["name"] for p in self.db.list_players()}

    def _finished_games_for(self, player_id, game_type=None, since=None):
        rows = self.db.query_games(game_type=game_type, status="finished", since=since)
        return [g for g in rows if player_id in (g["player1_id"], g["player2_id"])]

    @staticmethod
    def _sliding_window_count(sorted_times, window_start, window_end):
        """Count timestamps inside [window_start, window_end] with a two-pointer sliding window."""
        n = len(sorted_times)
        left = 0
        while left < n and sorted_times[left] < window_start:
            left += 1
        right = left
        while right < n and sorted_times[right] <= window_end:
            right += 1
        return right - left

    @staticmethod
    def _level_label(rate):
        if rate >= 0.6:
            return LEVEL_HIGH
        if rate >= 0.4:
            return LEVEL_MEDIUM
        return LEVEL_LOW

    # ------------------------------------------------------------------ #
    # Activity
    # ------------------------------------------------------------------ #
    def get_activity_ranking(self, days=ACTIVITY_WINDOW_DAYS, now=None):
        """Return [(player name, battle count)] for the trailing window, sorted descending."""
        now = time.time() if now is None else now
        window_start = now - days * DAY_SECONDS
        games = self.db.query_games(since=window_start)
        times = collections.defaultdict(list)
        for g in games:
            for pid in (g["player1_id"], g["player2_id"]):
                times[pid].append(g["start_time"])
        names = self._player_names()
        ranking = []
        for pid, stamps in times.items():
            stamps.sort()
            count = self._sliding_window_count(stamps, window_start, now)
            if count > 0:
                ranking.append((names.get(pid, f"玩家#{pid}"), count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ------------------------------------------------------------------ #
    # Win rates
    # ------------------------------------------------------------------ #
    def get_win_rate(self, player_id, game_type=None):
        games = self._finished_games_for(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="week", game_type=None):
        """Return {period label: win rate} for 'week' or 'month' buckets."""
        formats = {"week": "%Y-W%W", "month": "%Y-%m"}
        if period not in formats:
            raise ValueError("period must be 'week' or 'month'")
        buckets = collections.defaultdict(lambda: [0, 0])
        for g in self._finished_games_for(player_id, game_type):
            key = time.strftime(formats[period], time.localtime(g["start_time"]))
            buckets[key][1] += 1
            if g["winner_id"] == player_id:
                buckets[key][0] += 1
        return {k: wins / total for k, (wins, total) in sorted(buckets.items())}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return {opponent level label: win rate}; opponent level is based on their win rate."""
        strength_cache = {}
        buckets = collections.defaultdict(lambda: [0, 0])
        for g in self._finished_games_for(player_id, game_type):
            opponent = g["player2_id"] if g["player1_id"] == player_id else g["player1_id"]
            if opponent not in strength_cache:
                strength_cache[opponent] = self.get_win_rate(opponent, game_type)
            label = self._level_label(strength_cache[opponent])
            buckets[label][1] += 1
            if g["winner_id"] == player_id:
                buckets[label][0] += 1
        order = [LEVEL_HIGH, LEVEL_MEDIUM, LEVEL_LOW]
        return {label: buckets[label][0] / buckets[label][1]
                for label in order if label in buckets}

    # ------------------------------------------------------------------ #
    # Behaviour analysis
    # ------------------------------------------------------------------ #
    def get_opening_patterns(self, game_type="gomoku", prefix_len=10,
                             min_support=2, max_len=4):
        """Mine frequent sequential move patterns from opening phases (PrefixSpan)."""
        games = self.db.query_games(game_type=game_type, status="finished")
        projections = []
        for g in games:
            tokens = (g["move_sequence"] or "").split()[:prefix_len]
            if tokens:
                projections.append((tuple(tokens), 0))
        results = []
        _prefixspan(projections, (), min_support, max_len, results)
        results.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return results

    def get_opening_heatmap(self, game_type="gomoku", first_n=10, size=15):
        """Count how often each cell is played within the first N moves of finished games."""
        grid = [[0] * size for _ in range(size)]
        if game_type != "gomoku":
            return grid
        games = self.db.query_games(game_type=game_type, status="finished")
        for g in games:
            for token in (g["move_sequence"] or "").split()[:first_n]:
                match = _GOMOKU_TOKEN.match(token)
                if not match:
                    continue
                col = ord(match.group(1).upper()) - ord("A")
                row = int(match.group(2)) - 1
                if 0 <= row < size and 0 <= col < size:
                    grid[row][col] += 1
        return grid

    @staticmethod
    def render_heatmap(grid):
        """Render a count grid as an ASCII heatmap."""
        size = len(grid)
        max_value = max((max(row) for row in grid), default=0)
        levels = len(HEATMAP_RAMP) - 1
        header = "   " + "".join(chr(ord("A") + c) + " " for c in range(size))
        lines = ["Opening Heatmap (first moves frequency)", header]
        for r, row in enumerate(grid):
            cells = []
            for value in row:
                if value == 0:
                    idx = 0
                else:
                    idx = 1 + min(levels - 1, (value * levels) // (max_value + 1))
                cells.append(HEATMAP_RAMP[idx] + " ")
            lines.append(f"{r + 1:>2} " + "".join(cells))
        lines.append(f"Legend: '{HEATMAP_RAMP[0]}' = 0 ... '{HEATMAP_RAMP[-1]}' = max ({max_value})")
        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    # Export
    # ------------------------------------------------------------------ #
    def export_csv(self, path, days=ACTIVITY_WINDOW_DAYS, now=None):
        ranking = self.get_activity_ranking(days, now)
        players = self.db.list_players()
        with open(path, "w", newline="", encoding="utf-8-sig") as fh:
            fh.write(f"# 模块: 活跃度排行 | 说明: 近{days}天对局次数(滑动窗口统计)\n")
            fh.write("# 字段: rank=名次, player_name=玩家名称, battle_count=对局次数\n")
            writer = csv.writer(fh)
            writer.writerow(["rank", "player_name", "battle_count"])
            for idx, (name, count) in enumerate(ranking, 1):
                writer.writerow([idx, name, count])
            fh.write("\n")
            fh.write("# 模块: 胜率统计 | 说明: 各玩家在不同游戏类型下的胜率\n")
            fh.write("# 字段: player_id=玩家ID, player_name=玩家名称, game_type=游戏类型(all/gomoku/xiangqi), "
                     "total_games=已结束对局数, wins=胜场数, win_rate=胜率(0-1)\n")
            writer.writerow(["player_id", "player_name", "game_type", "total_games",
                             "wins", "win_rate"])
            for p in players:
                for game_type in (None, "gomoku", "xiangqi"):
                    games = self._finished_games_for(p["player_id"], game_type)
                    wins = sum(1 for g in games if g["winner_id"] == p["player_id"])
                    rate = wins / len(games) if games else 0.0
                    writer.writerow([p["player_id"], p["name"], game_type or "all",
                                     len(games), wins, f"{rate:.4f}"])
        return path
