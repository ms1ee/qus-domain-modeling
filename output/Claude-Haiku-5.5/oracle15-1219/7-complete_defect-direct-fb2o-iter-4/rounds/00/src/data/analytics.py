"""Data analysis center: activity ranking, win rates, opening analysis and CSV export."""

import bisect
import csv
import math
import os
import re
import time
from collections import defaultdict

SECONDS_PER_DAY = 86400
ACTIVITY_WINDOW_DAYS = 7
OPENING_MOVE_LIMIT = 10
BOARD_SIZES = {"gomoku": (15, 15), "xiangqi": (10, 9)}
GOMOKU_COLUMNS = "ABCDEFGHIJKLMNO"
XIANGQI_COLUMNS = "abcdefghi"
HEAT_ZERO = "."
HEAT_SCALE = ":-=+*#%@"
GAME_TYPE_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}

_GOMOKU_RE = re.compile(r"^([A-Oa-o])(\d{1,2})$")
_XIANGQI_RE = re.compile(r"^([a-iA-I])(\d)([a-iA-I])(\d)$")


def parse_square(game_type, move_text):
    """Return the (row, col) square a move text is associated with, or None.

    Gomoku: the placed stone. Xiangqi: the destination square.
    """
    text = (move_text or "").strip()
    if game_type == "gomoku":
        match = _GOMOKU_RE.match(text)
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        return (row, col)
    if game_type == "xiangqi":
        match = _XIANGQI_RE.match(text)
        if not match:
            return None
        col = ord(match.group(3).lower()) - ord("a")
        row = int(match.group(4))
        return (row, col)
    return None


class AnalyticsCenter:
    """Computes statistics from persisted battle data."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ----- helpers -----
    @staticmethod
    def _now():
        return int(time.time())

    @staticmethod
    def _count_in_window(sorted_times, window_start, window_end):
        """Sliding-window count of timestamps within [window_start, window_end]."""
        left = bisect.bisect_left(sorted_times, window_start)
        right = bisect.bisect_right(sorted_times, window_end)
        return right - left

    def _player_names(self):
        return {p["player_id"]: p["name"] for p in self.db.get_players()}

    def _finished_games_of(self, player_id, game_type=None):
        return [
            g for g in self.db.get_finished_games(game_type)
            if player_id in (g["player1_id"], g["player2_id"])
        ]

    # ----- player activity -----
    def get_activity_ranking(self, days):
        """Rank players by number of battles started in the last `days` days.

        Uses a sliding time window over each player's sorted battle timestamps
        (Frequency metric of RFM). Returns list of (player name, battle count).
        """
        if days <= 0:
            raise ValueError("days must be a positive integer")
        now = self._now()
        window_start = now - days * SECONDS_PER_DAY
        timeline = defaultdict(list)
        for game in self.db.get_all_games():
            for pid in (game["player1_id"], game["player2_id"]):
                timeline[pid].append(game["start_time"])
        names = self._player_names()
        ranking = []
        for pid, times in timeline.items():
            times.sort()
            count = self._count_in_window(times, window_start, now)
            if count > 0:
                ranking.append((names.get(pid, f"玩家{pid}"), count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    def get_recent_activity_ranking(self):
        return self.get_activity_ranking(ACTIVITY_WINDOW_DAYS)

    # ----- win rates -----
    def get_win_rate(self, player_id, game_type=None):
        games = self._finished_games_of(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Return sorted list of (period label, wins, total, rate)."""
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        pattern = "%Y-W%W" if period == "weekly" else "%Y-%m"
        buckets = defaultdict(lambda: [0, 0])
        for game in self._finished_games_of(player_id, game_type):
            ts = game["end_time"] or game["start_time"]
            label = time.strftime(pattern, time.localtime(ts))
            buckets[label][1] += 1
            if game["winner_id"] == player_id:
                buckets[label][0] += 1
        result = []
        for label in sorted(buckets):
            wins, total = buckets[label]
            result.append((label, wins, total, wins / total if total else 0.0))
        return result

    def _opponent_level(self, opponent_id):
        games = self._finished_games_of(opponent_id)
        if not games:
            return "未定级"
        rate = self.get_win_rate(opponent_id)
        if rate >= 0.6:
            return "高级"
        if rate >= 0.4:
            return "中级"
        return "初级"

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return dict level -> (wins, total, rate); opponent level from overall win rate."""
        stats = defaultdict(lambda: [0, 0])
        for game in self._finished_games_of(player_id, game_type):
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            level = self._opponent_level(opponent)
            stats[level][1] += 1
            if game["winner_id"] == player_id:
                stats[level][0] += 1
        result = {}
        for level, (wins, total) in stats.items():
            result[level] = (wins, total, wins / total if total else 0.0)
        return result

    # ----- opening / sequence analysis -----
    def _opening_sequences(self, game_type, opening_length=OPENING_MOVE_LIMIT):
        sequences = []
        for game in self.db.get_finished_games(game_type):
            moves = self.db.get_moves(game["game_id"])[:opening_length]
            texts = [m["move_text"] for m in moves]
            if texts:
                sequences.append(texts)
        return sequences

    @staticmethod
    def _prefixspan(sequences, min_support, max_length):
        """PrefixSpan-style sequential pattern mining. Returns list of (pattern, support)."""
        results = []

        def mine(prefix, projections):
            candidates = defaultdict(list)
            for seq_index, pos in projections:
                seq = sequences[seq_index]
                first_seen = {}
                for j in range(pos, len(seq)):
                    first_seen.setdefault(seq[j], j + 1)
                for item, next_pos in first_seen.items():
                    candidates[item].append((seq_index, next_pos))
            for item in sorted(candidates):
                projected = candidates[item]
                support = len({seq_index for seq_index, _ in projected})
                if support < min_support:
                    continue
                pattern = prefix + (item,)
                results.append((pattern, support))
                if len(pattern) < max_length:
                    mine(pattern, projected)

        mine((), [(i, 0) for i in range(len(sequences))])
        return results

    def get_frequent_sequences(self, game_type, min_support=2, max_length=3,
                               min_length=2, opening_length=OPENING_MOVE_LIMIT):
        """High-frequency opening move sequences: list of (tuple(moves), support)."""
        sequences = self._opening_sequences(game_type, opening_length)
        if not sequences:
            return []
        patterns = self._prefixspan(sequences, max(1, min_support), max_length)
        patterns = [p for p in patterns if len(p[0]) >= min_length]
        patterns.sort(key=lambda p: (-p[1], -len(p[0]), p[0]))
        return patterns

    def get_opening_heatmap(self, game_type, opening_moves=OPENING_MOVE_LIMIT):
        """Matrix of counts of opening moves per board square."""
        rows, cols = BOARD_SIZES[game_type]
        matrix = [[0] * cols for _ in range(rows)]
        for game in self.db.get_finished_games(game_type):
            for move in self.db.get_moves(game["game_id"])[:opening_moves]:
                square = parse_square(game_type, move["move_text"])
                if square and 0 <= square[0] < rows and 0 <= square[1] < cols:
                    matrix[square[0]][square[1]] += 1
        return matrix

    @staticmethod
    def render_heatmap(matrix, game_type=None):
        """Render an ASCII heatmap of the matrix."""
        if not matrix or not matrix[0]:
            return "暂无开局数据。"
        rows, cols = len(matrix), len(matrix[0])
        is_gomoku = (game_type == "gomoku") or (game_type is None and cols == 15)
        letters = GOMOKU_COLUMNS if is_gomoku else XIANGQI_COLUMNS
        max_value = max(max(row) for row in matrix)
        lines = [
            "开局热力图 (' .' 表示无记录, ':' 为低频, '@' 为最高频)",
            "   " + " ".join(letters[:cols]),
        ]
        for r in range(rows):
            cells = []
            for c in range(cols):
                value = matrix[r][c]
                if value == 0 or max_value == 0:
                    cells.append(HEAT_ZERO)
                else:
                    idx = min(len(HEAT_SCALE) - 1, math.ceil(value * len(HEAT_SCALE) / max_value) - 1)
                    cells.append(HEAT_SCALE[max(0, idx)])
            label = r + 1 if is_gomoku else r
            lines.append(f"{label:>2} " + " ".join(cells))
        return "\n".join(lines)

    # ----- export -----
    def export_csv(self, file_path, game_type=None):
        """Export analysis results to CSV with a field-description header."""
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        game_types = [game_type] if game_type else ["gomoku", "xiangqi"]
        names = self._player_names()
        with open(file_path, "w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.writer(fh)
            writer.writerow(["# 字段说明 (Field Description)"])
            writer.writerow(["# section: 分析模块 (activity_ranking / win_rate / frequent_sequence / opening_heatmap)"])
            writer.writerow(["# rank: 排名序号, 无排名时为空"])
            writer.writerow(["# subject: 分析对象 (玩家名 / 走法序列 / 棋盘坐标)"])
            writer.writerow(["# metric: 指标名称"])
            writer.writerow(["# value: 指标数值"])
            writer.writerow(["# detail: 补充说明 (统计范围/窗口/长度等)"])
            writer.writerow(["section", "rank", "subject", "metric", "value", "detail"])

            for rank, (name, count) in enumerate(self.get_activity_ranking(ACTIVITY_WINDOW_DAYS), 1):
                writer.writerow(["activity_ranking", rank, name, "battle_count_7d", count,
                                 f"sliding window {ACTIVITY_WINDOW_DAYS} days"])

            for pid, name in sorted(names.items()):
                for gt in [None] + game_types:
                    label = GAME_TYPE_LABELS.get(gt, "全部") if gt else "全部"
                    games = self._finished_games_of(pid, gt)
                    if not games:
                        continue
                    writer.writerow(["win_rate", "", name, "win_rate",
                                     f"{self.get_win_rate(pid, gt):.4f}",
                                     f"{label}, finished games={len(games)}"])

            for gt in game_types:
                for rank, (pattern, support) in enumerate(
                        self.get_frequent_sequences(gt), 1):
                    writer.writerow(["frequent_sequence", rank, " -> ".join(pattern),
                                     "support", support,
                                     f"{GAME_TYPE_LABELS[gt]}, length={len(pattern)}"])

            for gt in game_types:
                matrix = self.get_opening_heatmap(gt)
                rows, cols = BOARD_SIZES[gt]
                letters = GOMOKU_COLUMNS if gt == "gomoku" else XIANGQI_COLUMNS
                for r in range(rows):
                    for c in range(cols):
                        if matrix[r][c]:
                            label = f"{letters[c]}{r + 1 if gt == 'gomoku' else r}"
                            writer.writerow(["opening_heatmap", "", label, "opening_frequency",
                                             matrix[r][c], GAME_TYPE_LABELS[gt]])
        return file_path
