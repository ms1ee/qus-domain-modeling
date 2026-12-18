"""Data analytics: activity ranking, win rates, sequence mining, heatmap and CSV export."""

import collections
import csv
import datetime
import math
import os
import re
import time
from collections import deque

from data.database import GAME_TYPES, normalize_game_type

SECONDS_PER_DAY = 24 * 60 * 60
HEAT_SCALE = " .:-=+*#%@"
GOMOKU_LETTERS = "ABCDEFGHIJKLMNO"
XIANGQI_LETTERS = "abcdefghi"
GOMOKU_POSITION = re.compile(r"^([A-Oa-o])(\d{1,2})$")
XIANGQI_MOVE = re.compile(r"^([a-iA-I])(\d)-([a-iA-I])(\d)$")
LEVEL_THRESHOLDS = (("high", 5), ("medium", 2), ("low", 0))
GAME_TYPE_ORDER = ("gomoku", "xiangqi")


def is_subsequence(pattern, sequence):
    iterator = iter(sequence)
    return all(any(item == x for x in iterator) for item in pattern)


def board_dimensions(game_type):
    if game_type == "gomoku":
        return 15, 15
    if game_type == "xiangqi":
        return 10, 9
    raise ValueError(f"unknown game type: {game_type}")


def move_target(game_type, move):
    """Return the (row, col) a move text lands on, or None if it cannot be parsed."""
    if game_type == "gomoku":
        m = GOMOKU_POSITION.match(move.strip())
        if not m:
            return None
        col = ord(m.group(1).upper()) - ord("A")
        row = int(m.group(2)) - 1
        if 0 <= row < 15 and 0 <= col < 15:
            return row, col
        return None
    if game_type == "xiangqi":
        m = XIANGQI_MOVE.match(move.strip())
        if not m:
            return None
        col = ord(m.group(3).lower()) - ord("a")
        row = 9 - int(m.group(4))
        if 0 <= row < 10 and 0 <= col < 9:
            return row, col
        return None
    return None


def period_label(timestamp, period):
    dt = datetime.datetime.fromtimestamp(timestamp)
    if period == "weekly":
        year, week, _ = dt.isocalendar()
        return f"{year}-W{week:02d}"
    if period == "monthly":
        return f"{dt.year}-{dt.month:02d}"
    raise ValueError(f"unknown period: {period}")


def opponent_level(opponent_wins):
    for name, threshold in LEVEL_THRESHOLDS:
        if opponent_wins >= threshold:
            return name
    return "low"


class SlidingWindowCounter:
    """Counts events whose timestamps lie inside a fixed-length sliding window."""

    def __init__(self, window_seconds):
        self.window = window_seconds
        self.events = deque()
        self.counts = collections.Counter()

    def add(self, timestamp, key):
        self.events.append((timestamp, key))
        self.counts[key] += 1
        self._expire(timestamp)

    def advance(self, now):
        self._expire(now)

    def _expire(self, now):
        cutoff = now - self.window
        while self.events and self.events[0][0] < cutoff:
            _, key = self.events.popleft()
            self.counts[key] -= 1
            if self.counts[key] <= 0:
                del self.counts[key]


class AnalyticsCenter:
    def __init__(self, db_manager):
        self.db = db_manager

    def _names(self):
        return {p["player_id"]: p["name"] for p in self.db.list_players()}

    def _participated(self, player_id, game_type=None, since=None, until=None):
        games = self.db.list_games(status="finished", game_type=game_type,
                                   since=since, until=until)
        return [g for g in games if player_id in (g["player1_id"], g["player2_id"])]

    # ----- activity -----
    def get_activity_ranking(self, days=7, now=None):
        """Battle count per player inside the last `days` days (sliding window)."""
        now = time.time() if now is None else now
        window = days * SECONDS_PER_DAY
        games = self.db.list_games(since=now - window)
        games.sort(key=lambda g: g["start_time"])
        counter = SlidingWindowCounter(window)
        for g in games:
            counter.add(g["start_time"], g["player1_id"])
            counter.add(g["start_time"], g["player2_id"])
        counter.advance(now)
        names = self._names()
        ranking = [(names.get(pid, f"未知玩家#{pid}"), cnt)
                   for pid, cnt in counter.counts.items() if cnt > 0]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----
    def get_win_rate(self, player_id, game_type=None):
        games = self._participated(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Returns list of (period_label, win_rate, games) sorted by period."""
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        games = sorted(self._participated(player_id, game_type), key=lambda g: g["start_time"])
        buckets = {}
        for g in games:
            label = period_label(g["start_time"], period)
            wins, total = buckets.get(label, (0, 0))
            buckets[label] = (wins + (1 if g["winner_id"] == player_id else 0), total + 1)
        return [(label, wins / total, total) for label, (wins, total) in sorted(buckets.items())]

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Returns {level: (win_rate, games)} where level is based on opponent's wins."""
        finished = self.db.list_games(status="finished", game_type=game_type)
        wins_count = collections.Counter(
            g["winner_id"] for g in finished if g["winner_id"] is not None)
        stats = {level: [0, 0] for level, _ in LEVEL_THRESHOLDS}
        for g in self._participated(player_id, game_type):
            opponent = g["player2_id"] if g["player1_id"] == player_id else g["player1_id"]
            level = opponent_level(wins_count[opponent])
            stats[level][1] += 1
            if g["winner_id"] == player_id:
                stats[level][0] += 1
        return {level: ((wins / total) if total else 0.0, total)
                for level, (wins, total) in stats.items()}

    # ----- sequence mining -----
    def mine_frequent_sequences(self, sequences, min_support=0.3, max_length=3):
        """GSP-style frequent subsequence mining (SPMF-like).
        Returns list of (pattern tuple, support count) sorted by support."""
        total = len(sequences)
        if total == 0:
            return []
        min_count = max(1, math.ceil(min_support * total))
        item_counts = collections.Counter()
        for seq in sequences:
            item_counts.update(set(seq))
        frequent_items = sorted(i for i, c in item_counts.items() if c >= min_count)
        result = [((item,), item_counts[item]) for item in frequent_items]
        previous = {(item,) for item in frequent_items}
        for _ in range(2, max_length + 1):
            candidates = set()
            for pattern in previous:
                for item in frequent_items:
                    candidates.add(pattern + (item,))
            current = {}
            for cand in candidates:
                if cand[:-1] not in previous or cand[1:] not in previous:
                    continue
                support = sum(1 for seq in sequences if is_subsequence(cand, seq))
                if support >= min_count:
                    current[cand] = support
            if not current:
                break
            result.extend(current.items())
            previous = set(current)
        result.sort(key=lambda item: (-item[1], len(item[0]), item[0]))
        return result

    def get_opening_analysis(self, game_type, opening_length=6, min_support=0.3):
        game_type = normalize_game_type(game_type)
        games = self.db.list_games(game_type=game_type)
        sequences = []
        for g in games:
            moves = [m for m in (g["move_sequence"] or "").split(",") if m][:opening_length]
            if moves:
                sequences.append(moves)
        patterns = self.mine_frequent_sequences(sequences, min_support, max_length=3)
        heatmap = self.build_opening_heatmap(game_type, sequences)
        return {"games": len(sequences), "patterns": patterns, "heatmap": heatmap}

    def build_opening_heatmap(self, game_type, sequences):
        rows, cols = board_dimensions(game_type)
        grid = [[0] * cols for _ in range(rows)]
        for seq in sequences:
            for move in seq:
                pos = move_target(game_type, move)
                if pos is not None:
                    grid[pos[0]][pos[1]] += 1
        return grid

    def render_heatmap(self, game_type, grid):
        rows = len(grid)
        cols = len(grid[0]) if rows else 0
        peak = max((max(r) for r in grid), default=0) or 1
        if game_type == "gomoku":
            letters = GOMOKU_LETTERS

            def label_of(r):
                return r + 1
        else:
            letters = XIANGQI_LETTERS

            def label_of(r):
                return 9 - r
        lines = ["   " + " ".join(letters[:cols])]
        for r in range(rows):
            cells = []
            for value in grid[r]:
                if value <= 0:
                    cells.append(HEAT_SCALE[0])
                else:
                    idx = 1 + int(value / peak * (len(HEAT_SCALE) - 2))
                    cells.append(HEAT_SCALE[min(idx, len(HEAT_SCALE) - 1)])
            lines.append(f"{label_of(r):>2} " + " ".join(cells))
        lines.append("图例: ' '=0次, '.'→'@' 次数递增(@为最高频)")
        return "\n".join(lines)

    # ----- export -----
    def export_csv(self, file_path, days=7):
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        with open(file_path, "w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.writer(fh)
            writer.writerow([f"# 字段说明: section=数据板块; rank=排名; player_name=玩家名称; "
                             f"battle_count=近{days}天对局次数"])
            writer.writerow(["section", "rank", "player_name", "battle_count"])
            for idx, (name, count) in enumerate(self.get_activity_ranking(days), 1):
                writer.writerow(["activity", idx, name, count])
            writer.writerow([])
            writer.writerow(["# 字段说明: section=数据板块; player_id=玩家编号; player_name=玩家名称; "
                             "games_played=已完成对局数; wins=胜场数; win_rate=胜率(0-1)"])
            writer.writerow(["section", "player_id", "player_name", "games_played", "wins", "win_rate"])
            for p in self.db.list_players():
                games = self._participated(p["player_id"])
                wins = sum(1 for g in games if g["winner_id"] == p["player_id"])
                rate = (wins / len(games)) if games else 0.0
                writer.writerow(["win_rate", p["player_id"], p["name"], len(games),
                                 wins, f"{rate:.4f}"])
            writer.writerow([])
            writer.writerow(["# 字段说明: section=数据板块; game_type=游戏类型; pattern=高频走法序列(->连接); "
                             "support=支持该序列的对局数"])
            writer.writerow(["section", "game_type", "pattern", "support"])
            for game_type in GAME_TYPE_ORDER:
                analysis = self.get_opening_analysis(game_type)
                for pattern, support in analysis["patterns"]:
                    if len(pattern) >= 2:
                        writer.writerow(["opening", game_type, "->".join(pattern), support])
            writer.writerow([])
            writer.writerow(["# 字段说明: section=heatmap; game_type=游戏类型; row_label=行标签; "
                             "后续各列为对应位置在开局中出现次数(列顺序同棋盘列)"])
            for game_type in GAME_TYPE_ORDER:
                analysis = self.get_opening_analysis(game_type)
                writer.writerow(["section", "game_type", "row_label"])
                for r, row_values in enumerate(analysis["heatmap"]):
                    label = r + 1 if game_type == "gomoku" else 9 - r
                    writer.writerow(["heatmap", game_type, label] + row_values)
                writer.writerow([])
        return file_path
