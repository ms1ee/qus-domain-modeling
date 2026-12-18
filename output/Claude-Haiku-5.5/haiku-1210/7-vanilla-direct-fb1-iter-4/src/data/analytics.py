"""Data analysis center: activity ranking, win rates, opening mining, exports."""
import csv
import os
import re
import time
from collections import Counter, deque

SECONDS_PER_DAY = 86400
OPENING_MOVES = 10
GOMOKU_TOKEN = re.compile(r"([A-O])(\d{1,2})")
XIANGQI_TOKEN = re.compile(r"([a-i])(\d)([a-i])(\d)")
HEAT_RAMP = " .:-=+*#%@"


def prefixspan(sequences, min_support, max_length):
    """Mine frequent sequential patterns with the PrefixSpan algorithm.

    sequences: list of item sequences.
    Returns a list of (pattern tuple, support count).
    """
    results = []

    def mine(prefix, projected):
        if len(prefix) >= max_length:
            return
        buckets = {}
        for seq_index, pos in projected:
            seq = sequences[seq_index]
            seen = set()
            for j in range(pos, len(seq)):
                item = seq[j]
                if item in seen:
                    continue
                seen.add(item)
                buckets.setdefault(item, []).append((seq_index, j + 1))
        for item, proj in buckets.items():
            if len(proj) < min_support:
                continue
            pattern = prefix + (item,)
            results.append((pattern, len(proj)))
            mine(pattern, proj)

    mine((), [(i, 0) for i in range(len(sequences))])
    return results


class AnalyticsCenter:
    def __init__(self, db_manager):
        self.db = db_manager

    # ----- helpers -----
    def _names(self):
        return {p["player_id"]: p["name"] for p in self.db.list_players()}

    @staticmethod
    def _name_of(names, player_id):
        return names.get(player_id, "玩家#%s" % player_id)

    def _player_games(self, player_id, game_type=None, finished_only=True):
        result = []
        for game in self.db.list_games():
            if player_id not in (game["player1_id"], game["player2_id"]):
                continue
            if finished_only and game["status"] != "finished":
                continue
            if game_type is not None and game["game_type"] != game_type:
                continue
            result.append(game)
        return result

    @staticmethod
    def _tokens(game):
        return (game["move_sequence"] or "").split()

    # ----- activity -----
    def get_activity_ranking(self, days, now=None):
        """Battle counts per player within the last `days` days.

        Uses a sliding window: games are scanned in chronological order, and
        games falling out of the [now - days, now] window are evicted from the
        front of a deque while the per-player counters are maintained.
        """
        if days <= 0:
            return []
        now = time.time() if now is None else now
        window_start = now - days * SECONDS_PER_DAY
        games = sorted((g for g in self.db.list_games() if g["start_time"] <= now),
                       key=lambda g: g["start_time"])
        window = deque()
        counts = Counter()
        for game in games:
            window.append(game)
            counts[game["player1_id"]] += 1
            counts[game["player2_id"]] += 1
            while window and window[0]["start_time"] < window_start:
                old = window.popleft()
                counts[old["player1_id"]] -= 1
                counts[old["player2_id"]] -= 1
        names = self._names()
        ranking = [(self._name_of(names, pid), count)
                   for pid, count in counts.items() if count > 0]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----
    def get_win_rate(self, player_id, game_type=None):
        games = self._player_games(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="week"):
        """Win rate grouped by ISO week ("week") or calendar month ("month")."""
        fmt = "%G-W%V" if period == "week" else "%Y-%m"
        buckets = {}
        for game in self._player_games(player_id):
            label = time.strftime(fmt, time.localtime(game["start_time"]))
            total, wins = buckets.get(label, (0, 0))
            buckets[label] = (total + 1,
                              wins + (1 if game["winner_id"] == player_id else 0))
        return {label: wins / total for label, (total, wins) in sorted(buckets.items())}

    @staticmethod
    def _level_of(wins):
        if wins >= 10:
            return "高手(10胜及以上)"
        if wins >= 3:
            return "进阶(3-9胜)"
        return "新手(0-2胜)"

    def get_win_rate_by_opponent_level(self, player_id):
        """Win rate against opponents grouped by their total number of wins."""
        all_finished = [g for g in self.db.list_games() if g["status"] == "finished"]
        opponent_wins = Counter(g["winner_id"] for g in all_finished
                                if g["winner_id"] is not None)
        buckets = {}
        for game in self._player_games(player_id):
            opponent = (game["player2_id"] if game["player1_id"] == player_id
                        else game["player1_id"])
            level = self._level_of(opponent_wins.get(opponent, 0))
            total, wins = buckets.get(level, (0, 0))
            buckets[level] = (total + 1,
                              wins + (1 if game["winner_id"] == player_id else 0))
        return {level: wins / total for level, (total, wins) in buckets.items()}

    # ----- openings -----
    def _games_of_type(self, game_type):
        return [g for g in self.db.list_games()
                if g["game_type"] == game_type and self._tokens(g)]

    def get_frequent_openings(self, game_type, min_support=2, top_n=20):
        sequences = [tuple(self._tokens(g)[:OPENING_MOVES])
                     for g in self._games_of_type(game_type)]
        if not sequences:
            return []
        patterns = prefixspan(sequences, min_support, max_length=5)
        patterns.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return patterns[:top_n]

    @staticmethod
    def _token_to_cell(game_type, token):
        if game_type == "gomoku":
            match = GOMOKU_TOKEN.fullmatch(token)
            if not match:
                return None
            col = ord(match.group(1)) - ord("A")
            row = int(match.group(2)) - 1
            return (row, col) if 0 <= row < 15 and 0 <= col < 15 else None
        match = XIANGQI_TOKEN.fullmatch(token)
        if not match:
            return None
        col = ord(match.group(3)) - ord("a")
        row = int(match.group(4))
        return (row, col) if 0 <= row < 10 and 0 <= col < 9 else None

    def get_opening_heatmap(self, game_type):
        """Return an ASCII heatmap of placement frequency in the opening phase."""
        if game_type == "gomoku":
            rows, cols = 15, 15
            row_labels = [str(r + 1) for r in range(rows)]
            col_letters = "ABCDEFGHIJKLMNO"
            title = "五子棋"
        else:
            rows, cols = 10, 9
            row_labels = [str(r) for r in range(rows)]
            col_letters = "abcdefghi"
            title = "中国象棋"
        counts = [[0] * cols for _ in range(rows)]
        for game in self._games_of_type(game_type):
            for token in self._tokens(game)[:OPENING_MOVES]:
                cell = self._token_to_cell(game_type, token)
                if cell:
                    counts[cell[0]][cell[1]] += 1
        peak = max(max(row) for row in counts)
        lines = ["%s开局热力图（前%d手落子位置）" % (title, OPENING_MOVES)]
        if peak == 0:
            lines.append("暂无开局数据")
            return "\n".join(lines)
        lines.append("图例: 空格=未出现, '.'最少 ... '@'最频繁")
        lines.append("    " + " ".join(col_letters))
        for r in range(rows):
            chars = []
            for c in range(cols):
                count = counts[r][c]
                if count == 0:
                    chars.append(" ")
                else:
                    level = 1 + round(count / peak * (len(HEAT_RAMP) - 2))
                    chars.append(HEAT_RAMP[min(level, len(HEAT_RAMP) - 1)])
            lines.append("%3s " % row_labels[r] + " ".join(chars))
        return "\n".join(lines)

    # ----- export -----
    def export_csv(self, filepath, days=7):
        """Export all analysis results to a CSV file with a field description header."""
        rows = []
        for name, count in self.get_activity_ranking(days):
            rows.append(["activity_ranking", name, count,
                         "最近%d天内参与的对战场次" % days])
        players = self.db.list_players()
        for player in players:
            rate = self.get_win_rate(player["player_id"])
            rows.append(["win_rate", player["name"], "%.4f" % rate,
                         "总胜率(胜场/已完成场次)"])
            for game_type in ("gomoku", "xiangqi"):
                rate = self.get_win_rate(player["player_id"], game_type)
                rows.append(["win_rate", "%s|%s" % (player["name"], game_type),
                             "%.4f" % rate, "分棋类胜率"])
        for game_type in ("gomoku", "xiangqi"):
            for pattern, support in self.get_frequent_openings(game_type):
                rows.append(["opening_pattern", "%s|%s" % (game_type, " ".join(pattern)),
                             support, "前%d手中的频繁走法序列(PrefixSpan支持度)"
                             % OPENING_MOVES])
        folder = os.path.dirname(os.path.abspath(filepath))
        os.makedirs(folder, exist_ok=True)
        with open(filepath, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)
            writer.writerow(["# 字段说明"])
            writer.writerow(["# metric: 分析类别 (activity_ranking / win_rate / opening_pattern)"])
            writer.writerow(["# key: 玩家名、玩家|棋类 或 棋类|走法序列"])
            writer.writerow(["# value: 场次数、胜率(0-1)或支持度计数"])
            writer.writerow(["# description: 指标含义说明"])
            writer.writerow(["metric", "key", "value", "description"])
            writer.writerows(rows)
        return filepath
