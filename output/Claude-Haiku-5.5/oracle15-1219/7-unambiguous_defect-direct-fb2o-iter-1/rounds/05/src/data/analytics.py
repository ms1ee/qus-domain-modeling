"""Data analysis center: sliding-window activity ranking, win rates,
level-wise sequential pattern mining for openings, heatmap and CSV export."""

import bisect
import csv
import time
from collections import Counter

SECONDS_PER_DAY = 86400
BOARD_SIZE = 15
HEATMAP_SHADES = ":-=+*#%@"
OPPONENT_LEVELS = ("novice", "intermediate", "expert")
LEVEL_LABELS = {
    "novice": "新手(对手胜率<40%)",
    "intermediate": "中级(对手胜率40%-60%)",
    "expert": "高手(对手胜率>=60%)",
}


def _level_of(rate):
    if rate < 0.4:
        return "novice"
    if rate < 0.6:
        return "intermediate"
    return "expert"


def _parse_gomoku_token(token):
    """Convert a move such as 'H8' to a 0-based (row, col) pair."""
    if len(token) < 2 or not token[1:].isdigit():
        return None
    col = ord(token[0].upper()) - ord("A")
    row = int(token[1:]) - 1
    if 0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE:
        return row, col
    return None


def _is_finished(game):
    return game["status"] in ("finished", "draw") or game["winner_id"] is not None


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ----- helpers -----
    def _finished_games(self, game_type=None):
        return [g for g in self.db.fetch_games(game_type=game_type) if _is_finished(g)]

    def _player_games(self, player_id, game_type=None):
        """All battles the player took part in (finished or not)."""
        return [
            g for g in self.db.fetch_games(game_type=game_type)
            if player_id in (g["player1_id"], g["player2_id"])
        ]

    @staticmethod
    def _wins(games, player_id):
        return sum(1 for g in games if g["winner_id"] == player_id)

    # ----- activity -----
    def get_activity_ranking(self, days, now=None):
        """Return [(player name, battle count)] for battles inside the last `days` days.

        Uses a sliding window [reference - days, reference] over each player's sorted
        battle timestamps (similar to the Frequency dimension of RFM). The reference is
        the current time; if no battle falls inside that window but battles exist, the
        window ends at the most recent battle recorded in the system.
        """
        if days <= 0:
            raise ValueError("days must be positive")
        now = time.time() if now is None else now
        games = self.db.fetch_games()
        all_starts = [g["start_time"] for g in games]
        if all_starts and not any(now - days * SECONDS_PER_DAY <= t <= now for t in all_starts):
            now = max(all_starts)
        window_start = now - days * SECONDS_PER_DAY

        timeline = {}
        for game in games:
            for pid in (game["player1_id"], game["player2_id"]):
                timeline.setdefault(pid, []).append(game["start_time"])
        names = {p["player_id"]: p["name"] for p in self.db.get_players()}
        ranking = []
        for pid, times in timeline.items():
            times.sort()
            left = bisect.bisect_left(times, window_start)
            right = bisect.bisect_right(times, now)
            count = right - left
            if count > 0:
                ranking.append((names.get(pid, str(pid)), count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----
    def get_win_rate(self, player_id, game_type=None):
        games = self._player_games(player_id, game_type)
        if not games:
            return 0.0
        return self._wins(games, player_id) / len(games)

    def get_total_and_wins(self, player_id, game_type=None):
        games = self._player_games(player_id, game_type)
        return len(games), self._wins(games, player_id)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Return [(period label, games, win rate)] sorted by period."""
        formats = {"weekly": "%Y-W%W", "monthly": "%Y-%m"}
        if period not in formats:
            raise ValueError("period must be 'weekly' or 'monthly'")
        buckets = {}
        for game in self._player_games(player_id, game_type):
            label = time.strftime(formats[period], time.localtime(game["start_time"]))
            bucket = buckets.setdefault(label, [0, 0])
            bucket[1] += 1
            if game["winner_id"] == player_id:
                bucket[0] += 1
        return [
            (label, total, wins / total)
            for label, (wins, total) in sorted(buckets.items())
        ]

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return {level: {"games", "wins", "win_rate"}} based on opponent overall win rates."""
        totals = Counter()
        wins = Counter()
        for game in self._finished_games():
            for pid in (game["player1_id"], game["player2_id"]):
                totals[pid] += 1
                if game["winner_id"] == pid:
                    wins[pid] += 1
        rates = {pid: wins[pid] / totals[pid] for pid in totals}

        result = {level: {"games": 0, "wins": 0, "win_rate": 0.0} for level in OPPONENT_LEVELS}
        for game in self._finished_games(game_type):
            if player_id not in (game["player1_id"], game["player2_id"]):
                continue
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            level = _level_of(rates.get(opponent, 0.0))
            result[level]["games"] += 1
            if game["winner_id"] == player_id:
                result[level]["wins"] += 1
        for level in OPPONENT_LEVELS:
            entry = result[level]
            if entry["games"]:
                entry["win_rate"] = entry["wins"] / entry["games"]
        return result

    # ----- opening analysis -----
    @staticmethod
    def _mine_patterns(sequences, min_support):
        """Level-wise contiguous sequential pattern mining (GSP / Apriori style).

        Length-2 patterns are counted first; length-3 candidates are only generated
        when both of their length-2 sub-patterns are frequent.
        Returns a list of (pattern tuple, support) sorted by support descending.
        """
        support2 = Counter()
        for tokens in sequences:
            support2.update({tuple(tokens[i:i + 2]) for i in range(len(tokens) - 1)})
        freq2 = {seq: cnt for seq, cnt in support2.items() if cnt >= min_support}

        support3 = Counter()
        for tokens in sequences:
            candidates = set()
            for i in range(len(tokens) - 2):
                seq = tuple(tokens[i:i + 3])
                if seq[:2] in freq2 and seq[1:] in freq2:
                    candidates.add(seq)
            support3.update(candidates)
        freq3 = {seq: cnt for seq, cnt in support3.items() if cnt >= min_support}

        patterns = list(freq2.items()) + list(freq3.items())
        patterns.sort(key=lambda item: (-item[1], len(item[0]), item[0]))
        return patterns

    @staticmethod
    def render_heatmap(grid):
        """Render a 2D count grid as an ASCII heatmap."""
        size = len(grid)
        peak = max((max(row) for row in grid), default=0)
        header = "   " + " ".join(chr(ord("A") + c) for c in range(size))
        lines = [header]
        for r in range(size):
            cells = []
            for c in range(size):
                value = grid[r][c]
                if value == 0 or peak == 0:
                    cells.append(".")
                else:
                    index = min(len(HEATMAP_SHADES) - 1, int(value / peak * len(HEATMAP_SHADES)))
                    cells.append(HEATMAP_SHADES[index])
            lines.append(f"{r + 1:>2} " + " ".join(cells))
        lines.append("图例: '.' 无开局落子; 字符强度 ':' 低频 -> '@' 高频")
        return "\n".join(lines)

    def get_opening_heatmap(self, game_type="gomoku", opening_length=10, min_support=2):
        """Build the opening heatmap and mine frequent opening move sequences."""
        grid = [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        sequences = []
        for game in self._finished_games(game_type=game_type):
            tokens = [t for t in game["move_sequence"].split(";") if t][:opening_length]
            if not tokens:
                continue
            sequences.append(tokens)
            if game_type == "gomoku":
                for token in tokens:
                    position = _parse_gomoku_token(token)
                    if position is not None:
                        grid[position[0]][position[1]] += 1
        patterns = self._mine_patterns(sequences, min_support)[:10]
        return {
            "grid": grid,
            "patterns": patterns,
            "ascii": self.render_heatmap(grid),
        }

    # ----- export -----
    def export_csv(self, path, days=7, game_type=None, now=None):
        """Export analysis results to CSV with a field description header."""
        rows = [
            ["# 字段说明 (Field Description)"],
            ["field", "description"],
            ["section", "分析模块名称: 活跃度排行 / 胜率统计 / 高频开局序列"],
            ["player_name", "玩家名称"],
            ["battle_count_window", f"最近{days}天内的对战次数(滑动窗口统计)"],
            ["total_games", "参与的对局总数"],
            ["wins", "胜场数"],
            ["win_rate", "胜率(0-1之间的小数)"],
            ["pattern", "高频开局走法序列(连续走法, 以 -> 连接)"],
            ["support", "包含该序列的对局数"],
            [],
            [f"# 活跃度排行 (Activity Ranking, last {days} days)"],
            ["player_name", "battle_count_window"],
        ]
        for name, count in self.get_activity_ranking(days, now=now):
            rows.append([name, count])

        rows.append([])
        rows.append(["# 胜率统计 (Win Rate)"])
        rows.append(["player_name", "total_games", "wins", "win_rate"])
        for player in self.db.get_players():
            total, wins = self.get_total_and_wins(player["player_id"], game_type)
            rate = wins / total if total else 0.0
            rows.append([player["name"], total, wins, f"{rate:.4f}"])

        rows.append([])
        rows.append(["# 高频开局序列 (Frequent Opening Patterns)"])
        rows.append(["pattern", "support"])
        for sequence, support in self.get_opening_heatmap("gomoku")["patterns"]:
            rows.append([" -> ".join(sequence), support])

        with open(path, "w", newline="", encoding="utf-8-sig") as handle:
            csv.writer(handle).writerows(rows)
        return path
