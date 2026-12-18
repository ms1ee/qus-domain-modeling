"""Data analysis center: activity ranking, win rates, opening patterns and exports."""

import bisect
import csv
import re
import time
from collections import Counter, defaultdict

SECONDS_PER_DAY = 86400
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
GOMOKU_SIZE = 15
HEAT_SYMBOLS = " .:-=+*#%@"
GOMOKU_POSITION = re.compile(r"([A-O])(\d{1,2})")


def prefixspan(sequences, min_support, max_len):
    """Mine frequent sequential patterns with the PrefixSpan projection method.

    Returns a list of (pattern_tuple, support_count).
    """
    results = []

    def mine(prefix, projected):
        if len(prefix) >= max_len:
            return
        first_pos = {}
        for seq_idx, start in projected:
            seq = sequences[seq_idx]
            seen = set()
            for j in range(start, len(seq)):
                item = seq[j]
                if item in seen:
                    continue
                seen.add(item)
                first_pos.setdefault(item, {})[seq_idx] = j
        for item in sorted(first_pos):
            occurrences = first_pos[item]
            if len(occurrences) < min_support:
                continue
            new_prefix = prefix + (item,)
            results.append((new_prefix, len(occurrences)))
            mine(new_prefix, [(si, j + 1) for si, j in occurrences.items()])

    mine((), [(i, 0) for i in range(len(sequences))])
    return results


def parse_gomoku_coordinate(text):
    """Convert a move such as 'H8' to (row, col), or None if invalid."""
    match = GOMOKU_POSITION.fullmatch(text.strip().upper())
    if not match:
        return None
    col = COLUMN_LETTERS.index(match.group(1))
    row = int(match.group(2)) - 1
    if not (0 <= row < GOMOKU_SIZE):
        return None
    return row, col


def render_heatmap(counts, rows, cols):
    """Render an ASCII heatmap from a Counter keyed by (row, col)."""
    max_count = max(counts.values()) if counts else 0
    lines = ["   " + "".join(f"{COLUMN_LETTERS[c]:>2}" for c in range(cols))]
    for r in range(rows):
        cells = []
        for c in range(cols):
            n = counts.get((r, c), 0)
            if n == 0 or max_count == 0:
                symbol = " "
            else:
                idx = 1 + int((n / max_count) * (len(HEAT_SYMBOLS) - 2))
                symbol = HEAT_SYMBOLS[min(idx, len(HEAT_SYMBOLS) - 1)]
            cells.append(f"{symbol:>2}")
        lines.append(f"{r + 1:>2} " + "".join(cells))
    lines.append("图例: 空格=未出现, 字符越深(. → @)表示开局中出现频率越高")
    return "\n".join(lines)


class AnalyticsCenter:
    """Computes statistics over the stored battle records."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ----- helpers -----
    def _player_names(self):
        return {p["player_id"]: p["name"] for p in self.db.get_players()}

    @staticmethod
    def _name_of(player_id, names):
        return names.get(player_id, f"已删除玩家#{player_id}")

    @staticmethod
    def _count_in_window(sorted_times, window_start, window_end):
        left = bisect.bisect_left(sorted_times, window_start)
        right = bisect.bisect_right(sorted_times, window_end)
        return right - left

    def _finished_games_for(self, player_id, game_type=None):
        games = self.db.get_games_for_analysis(game_type=game_type, status="finished")
        return [g for g in games if player_id in (g["player1_id"], g["player2_id"])]

    @staticmethod
    def classify_level(rate):
        if rate >= 0.6:
            return "强"
        if rate >= 0.4:
            return "中"
        return "弱"

    # ----- activity -----
    def get_activity_ranking(self, days=7):
        """Battle count per player in the sliding window of the last `days` days.

        Returns a list of (player name, battle count) sorted by count descending.
        """
        now = time.time()
        window_start = now - days * SECONDS_PER_DAY
        names = self._player_names()
        timelines = defaultdict(list)
        for game in self.db.get_games_for_analysis():
            for pid in {game["player1_id"], game["player2_id"]}:
                timelines[pid].append(game["start_time"])
        ranking = []
        for pid, times in timelines.items():
            times.sort()
            count = self._count_in_window(times, window_start, now)
            if count > 0:
                ranking.append((self._name_of(pid, names), count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----
    def get_win_rate(self, player_id, game_type=None):
        games = self._finished_games_for(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        if period == "weekly":
            fmt = "%G-W%V"
        elif period == "monthly":
            fmt = "%Y-%m"
        else:
            raise ValueError("period must be 'weekly' or 'monthly'")
        buckets = defaultdict(lambda: [0, 0])
        for g in self._finished_games_for(player_id, game_type):
            key = time.strftime(fmt, time.localtime(g["start_time"]))
            buckets[key][1] += 1
            if g["winner_id"] == player_id:
                buckets[key][0] += 1
        return {k: wins / total for k, (wins, total) in sorted(buckets.items())}

    def _overall_rates(self):
        stats = defaultdict(lambda: [0, 0])
        for g in self.db.get_games_for_analysis(status="finished"):
            for pid in {g["player1_id"], g["player2_id"]}:
                stats[pid][1] += 1
                if g["winner_id"] == pid:
                    stats[pid][0] += 1
        return {pid: wins / total for pid, (wins, total) in stats.items() if total}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Win rate against opponents grouped by their overall strength (强/中/弱)."""
        rates = self._overall_rates()
        buckets = {"强": [0, 0], "中": [0, 0], "弱": [0, 0]}
        for g in self._finished_games_for(player_id, game_type):
            opponent = g["player2_id"] if g["player1_id"] == player_id else g["player1_id"]
            level = self.classify_level(rates.get(opponent, 0.0))
            buckets[level][1] += 1
            if g["winner_id"] == player_id:
                buckets[level][0] += 1
        return {lvl: (wins / total if total else 0.0) for lvl, (wins, total) in buckets.items()}

    # ----- behaviour analysis -----
    def get_opening_heatmap(self, game_type="gomoku", max_opening_moves=10,
                            min_support=2, max_pattern_len=3, top_n=10):
        """Mine frequent opening sequences and build an ASCII opening heatmap."""
        games = self.db.get_games_for_analysis(game_type=game_type, status="finished")
        sequences = []
        for g in games:
            moves = [m for m in g["move_sequence"].split() if m][:max_opening_moves]
            if moves:
                sequences.append(moves)
        patterns = prefixspan(sequences, min_support, max_pattern_len)
        patterns.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        counts = Counter()
        if game_type == "gomoku":
            for seq in sequences:
                for move in seq:
                    pos = parse_gomoku_coordinate(move)
                    if pos is not None:
                        counts[pos] += 1
            heatmap = render_heatmap(counts, GOMOKU_SIZE, GOMOKU_SIZE)
        else:
            heatmap = ""
        return {
            "game_count": len(sequences),
            "patterns": patterns[:top_n],
            "heatmap": heatmap,
        }

    # ----- export -----
    def export_analysis_csv(self, file_path, days=7):
        """Export activity, win rate and opening pattern results to CSV."""
        rows = []
        for name, count in self.get_activity_ranking(days):
            rows.append(["activity_ranking", name, count, f"最近{days}天对局次数(滑动窗口)"])
        names = self._player_names()
        for pid in sorted(names):
            rate = self.get_win_rate(pid)
            rows.append(["win_rate", names[pid], f"{rate:.4f}", "总胜率(已结束对局)"])
        opening = self.get_opening_heatmap("gomoku")
        for pattern, support in opening["patterns"]:
            rows.append(["opening_pattern", " ".join(pattern), support, "高频开局序列支持度(对局数)"])

        with open(file_path, "w", newline="", encoding="utf-8-sig") as f:
            f.write("# 字段说明\n")
            f.write("# section: 分析类别 (activity_ranking / win_rate / opening_pattern)\n")
            f.write("# key: 玩家名称或开局走法序列\n")
            f.write("# value: 对局次数 / 胜率(0-1) / 支持度\n")
            f.write("# description: 指标含义说明\n")
            writer = csv.writer(f)
            writer.writerow(["section", "key", "value", "description"])
            writer.writerows(rows)
        return file_path
