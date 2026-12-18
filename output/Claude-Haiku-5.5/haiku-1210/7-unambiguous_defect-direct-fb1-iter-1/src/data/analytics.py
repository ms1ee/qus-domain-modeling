"""Data analysis center: activity ranking, win rates, opening analysis and CSV export."""

import bisect
import csv
import os
import re
import time
from collections import Counter, defaultdict

from game.gomoku import BOARD_SIZE, COLUMN_LETTERS

DAY_SECONDS = 86400
HEATMAP_LEVELS = " .:-=+*#%@"
OPPONENT_LEVELS = (("新手", 0, 4), ("进阶", 5, 14), ("高手", 15, None))
POSITION_RE = re.compile(r"^([A-O])(\d{1,2})$")
EXPORT_FIELDS = (
    ("player_name", "玩家名称"),
    ("battles_last_7_days", "最近7天对局次数（活跃度频次）"),
    ("total_finished_games", "已完成对局总数"),
    ("wins", "胜场数"),
    ("win_rate", "胜率（0~1）"),
)


def _rate(total, wins):
    return wins / total if total else 0.0


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def _player_names(self):
        return {p["player_id"]: p["name"] for p in self.db_manager.list_players()}

    def _finished_games(self, game_type=None):
        games = self.db_manager.list_games("finished")
        if game_type:
            games = [g for g in games if g["game_type"] == game_type]
        return games

    @staticmethod
    def _involves(game, player_id):
        return player_id in (game["player1_id"], game["player2_id"])

    @staticmethod
    def _win_stats(games, player_id):
        total = len(games)
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return total, wins

    @staticmethod
    def _count_in_window(sorted_times, window_start, window_end):
        """Count timestamps inside [window_start, window_end] over a sorted list (sliding window)."""
        left = bisect.bisect_left(sorted_times, window_start)
        right = bisect.bisect_right(sorted_times, window_end)
        return right - left

    @staticmethod
    def _level_of(finished_count):
        for name, low, high in OPPONENT_LEVELS:
            if finished_count >= low and (high is None or finished_count <= high):
                return name
        return OPPONENT_LEVELS[-1][0]

    # ------------------------------------------------------------------ #
    # Player activity
    # ------------------------------------------------------------------ #
    def get_activity_ranking(self, days=7):
        """Return [(player name, battle count)] for battles inside the trailing window.

        The window ends at the most recent battle start time recorded in the database
        (or the current time when no battles exist), so it works for both live data
        and historical data sets.
        """
        games = self.db_manager.list_games()
        if games:
            window_end = max(g["start_time"] for g in games)
        else:
            window_end = time.time()
        window_start = window_end - days * DAY_SECONDS
        timeline = defaultdict(list)
        for g in games:
            timeline[g["player1_id"]].append(g["start_time"])
            if g["player2_id"] != g["player1_id"]:
                timeline[g["player2_id"]].append(g["start_time"])
        names = self._player_names()
        ranking = []
        for pid, times in timeline.items():
            times.sort()
            count = self._count_in_window(times, window_start, window_end)
            if count > 0:
                ranking.append((names.get(pid, f"未知玩家{pid}"), count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ------------------------------------------------------------------ #
    # Win rates
    # ------------------------------------------------------------------ #
    def get_win_rate(self, player_id, game_type=None):
        games = [g for g in self._finished_games(game_type) if self._involves(g, player_id)]
        total, wins = self._win_stats(games, player_id)
        return _rate(total, wins)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Return [(period label, games, wins, win rate)] grouped by ISO week or month."""
        fmt = {"weekly": "%G-W%V", "monthly": "%Y-%m"}.get(period)
        if fmt is None:
            raise ValueError("period must be 'weekly' or 'monthly'")
        games = [g for g in self._finished_games(game_type) if self._involves(g, player_id)]
        buckets = defaultdict(list)
        for g in games:
            ts = g["end_time"] or g["start_time"]
            buckets[time.strftime(fmt, time.localtime(ts))].append(g)
        result = []
        for label in sorted(buckets):
            total, wins = self._win_stats(buckets[label], player_id)
            result.append((label, total, wins, _rate(total, wins)))
        return result

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return [(level, games, wins, win rate)] bucketed by opponent experience."""
        finished = self._finished_games(game_type)
        experience = Counter()
        for g in self._finished_games():
            experience[g["player1_id"]] += 1
            experience[g["player2_id"]] += 1
        buckets = {name: [] for name, _, _ in OPPONENT_LEVELS}
        for g in finished:
            if not self._involves(g, player_id):
                continue
            opponent = g["player2_id"] if g["player1_id"] == player_id else g["player1_id"]
            buckets[self._level_of(experience[opponent])].append(g)
        result = []
        for name, _, _ in OPPONENT_LEVELS:
            total, wins = self._win_stats(buckets[name], player_id)
            result.append((name, total, wins, _rate(total, wins)))
        return result

    # ------------------------------------------------------------------ #
    # Opening analysis
    # ------------------------------------------------------------------ #
    def count_opening_positions(self, opening_moves=10):
        """Count how often each board point is used within the first N moves of Gomoku games."""
        counts = [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        for g in self._finished_games("gomoku"):
            for token in (g["move_sequence"] or "").split()[:opening_moves]:
                m = POSITION_RE.match(token.upper())
                if not m:
                    continue
                row = int(m.group(2)) - 1
                col = COLUMN_LETTERS.index(m.group(1))
                if 0 <= row < BOARD_SIZE:
                    counts[row][col] += 1
        return counts

    def build_opening_heatmap(self, opening_moves=10):
        """Return an ASCII heatmap of opening point frequencies for Gomoku."""
        counts = self.count_opening_positions(opening_moves)
        maximum = max(max(row) for row in counts)
        lines = [f"开局热力图（五子棋前 {opening_moves} 手落点频率，图例 ' ' 低 -> '@' 高）",
                 "   " + " ".join(COLUMN_LETTERS)]
        top = len(HEATMAP_LEVELS) - 1
        for r, row in enumerate(counts):
            cells = []
            for c in row:
                if c == 0 or maximum == 0:
                    cells.append(HEATMAP_LEVELS[0])
                    continue
                idx = round(c / maximum * top)
                cells.append(HEATMAP_LEVELS[max(1, min(idx, top))])
            lines.append(f"{r + 1:>2} " + " ".join(cells))
        return "\n".join(lines)

    def mine_frequent_sequences(self, game_type="gomoku", opening_moves=6, min_support=2,
                                max_length=3, top_n=10):
        """Mine frequent (not necessarily contiguous) move patterns using PrefixSpan-style growth."""
        if min_support < 1 or max_length < 1:
            raise ValueError("min_support and max_length must be positive")
        sequences = []
        for g in self._finished_games(game_type):
            tokens = (g["move_sequence"] or "").split()[:opening_moves]
            if tokens:
                sequences.append(tokens)
        patterns = self._prefixspan(sequences, min_support, max_length)
        ranked = sorted(patterns.items(), key=lambda kv: (-kv[1], -len(kv[0]), kv[0]))
        return [(" -> ".join(p), support) for p, support in ranked[:top_n]]

    @staticmethod
    def _prefixspan(sequences, min_support, max_length):
        results = {}

        def grow(prefix, projections):
            if len(prefix) >= max_length:
                return
            candidates = defaultdict(list)
            for seq_idx, start in projections:
                seq = sequences[seq_idx]
                first_pos = {}
                for pos in range(start, len(seq)):
                    first_pos.setdefault(seq[pos], pos)
                for item, pos in first_pos.items():
                    candidates[item].append((seq_idx, pos + 1))
            for item, projs in candidates.items():
                support = len({s for s, _ in projs})
                if support >= min_support:
                    pattern = prefix + (item,)
                    results[pattern] = support
                    grow(pattern, projs)

        grow((), [(i, 0) for i in range(len(sequences))])
        return results

    # ------------------------------------------------------------------ #
    # Export
    # ------------------------------------------------------------------ #
    def export_to_csv(self, file_path, days=7):
        """Export per-player analysis to CSV with a field description header. Returns row count."""
        activity = dict(self.get_activity_ranking(days))
        finished = self._finished_games()
        rows = []
        for p in self.db_manager.list_players():
            games = [g for g in finished if self._involves(g, p["player_id"])]
            total, wins = self._win_stats(games, p["player_id"])
            rows.append([p["name"], activity.get(p["name"], 0), total, wins,
                         round(_rate(total, wins), 4)])
        rows.sort(key=lambda r: (-r[1], r[0]))
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        with open(file_path, "w", newline="", encoding="utf-8-sig") as fh:
            fh.write("# 棋类对战数据分析导出 / Board game analysis export\n")
            for name, desc in EXPORT_FIELDS:
                fh.write(f"# {name}: {desc}\n")
            writer = csv.writer(fh)
            writer.writerow([name for name, _ in EXPORT_FIELDS])
            writer.writerows(rows)
        return len(rows)
