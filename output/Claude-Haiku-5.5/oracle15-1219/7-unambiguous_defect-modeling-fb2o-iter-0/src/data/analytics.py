"""Analytics center: activity ranking, win rates, sequence mining, heatmap and export."""

import csv
import os
import re
import time
from collections import Counter, defaultdict, deque
from dataclasses import dataclass, field
from datetime import datetime

SECONDS_PER_DAY = 86400
GAME_TYPES = ("gomoku", "xiangqi")
EXPORT_DATASETS = ("ranking", "win_rate", "sequences")
HEAT_LEVELS = ":-=+*#%@"
BOARD_SIZE = 15
GOMOKU_TOKEN_RE = re.compile(r"^([A-O])(\d{1,2})$")


def opponent_level(total_battles):
    """Classify an opponent by how many battles they have played."""
    if total_battles < 5:
        return "初级"
    if total_battles < 20:
        return "中级"
    return "高级"


@dataclass
class OpeningHeatmap:
    rows: int
    columns: int
    ascii_output: str
    counts: list = field(default_factory=list)


class AnalyticsCenter:
    """Computes statistics over the battle records stored in the database."""

    def __init__(self, db_manager, window_days=7):
        self.db = db_manager
        self.window_days = window_days

    def _games(self, game_type=None, player_id=None, finished_only=True):
        sql = "SELECT * FROM games WHERE 1 = 1"
        params = []
        if finished_only:
            sql += " AND status = 'finished'"
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        if player_id is not None:
            sql += " AND (player1_id = ? OR player2_id = ?)"
            params.extend([player_id, player_id])
        sql += " ORDER BY start_time, game_id"
        return self.db.fetch_all(sql, params)

    # ----- activity ranking (sliding window) ------------------------------

    def get_activity_ranking(self, days=None):
        """Return [(player name, battle count)] for battles inside the sliding window."""
        window_seconds = (self.window_days if days is None else days) * SECONDS_PER_DAY
        names = {p["player_id"]: p["name"] for p in self.db.list_players()}
        games = self.db.fetch_all(
            "SELECT start_time, player1_id, player2_id FROM games ORDER BY start_time, game_id"
        )
        windows = defaultdict(deque)
        for game in games:
            event_time = game["start_time"]
            for pid in (game["player1_id"], game["player2_id"]):
                window = windows[pid]
                window.append(event_time)
                # slide the window: drop timestamps older than the event horizon
                while window and window[0] < event_time - window_seconds:
                    window.popleft()
        now = time.time()
        ranking = []
        for pid, window in windows.items():
            while window and window[0] < now - window_seconds:
                window.popleft()
            if window and pid in names:
                ranking.append((names[pid], len(window)))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates ------------------------------------------------------

    def _win_stats(self, player_id, game_type=None):
        games = self._games(game_type=game_type, player_id=player_id)
        total = len(games)
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins, total

    def get_win_rate(self, player_id, game_type=None):
        wins, total = self._win_stats(player_id, game_type)
        return wins / total if total else 0.0

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Return [(period label, win rate, total games)] for weekly or monthly buckets."""
        if period == "weekly":
            fmt = "%Y-W%W"
        elif period == "monthly":
            fmt = "%Y-%m"
        else:
            raise ValueError("period must be 'weekly' or 'monthly'")
        buckets = defaultdict(lambda: [0, 0])
        for game in self._games(game_type=game_type, player_id=player_id):
            label = datetime.fromtimestamp(game["start_time"]).strftime(fmt)
            buckets[label][1] += 1
            if game["winner_id"] == player_id:
                buckets[label][0] += 1
        result = []
        for label, (wins, total) in sorted(buckets.items()):
            result.append((label, wins / total if total else 0.0, total))
        return result

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return {level: (win rate, total games)} grouped by opponent experience."""
        totals = Counter()
        for game in self._games():
            totals[game["player1_id"]] += 1
            totals[game["player2_id"]] += 1
        buckets = defaultdict(lambda: [0, 0])
        for game in self._games(game_type=game_type, player_id=player_id):
            if game["player1_id"] == player_id:
                opponent = game["player2_id"]
            else:
                opponent = game["player1_id"]
            level = opponent_level(totals[opponent])
            buckets[level][1] += 1
            if game["winner_id"] == player_id:
                buckets[level][0] += 1
        return {
            level: (wins / total if total else 0.0, total)
            for level, (wins, total) in buckets.items()
        }

    # ----- sequence pattern mining (contiguous frequent subsequences) -----

    def get_top_sequences(self, game_type=None, min_support=2, max_len=4,
                          opening_moves=10, top_n=20):
        """Mine frequent contiguous move subsequences from the opening phase.

        Returns [(sequence string, support)] where support is the number of
        battles containing the subsequence.
        """
        support = Counter()
        for game in self._games(game_type=game_type):
            tokens = (game["move_sequence"] or "").split()[:opening_moves]
            seen = set()
            for length in range(2, max_len + 1):
                for start in range(len(tokens) - length + 1):
                    seen.add(" -> ".join(tokens[start:start + length]))
            support.update(seen)
        patterns = [(seq, cnt) for seq, cnt in support.items() if cnt >= min_support]
        patterns.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return patterns[:top_n]

    # ----- opening heatmap ------------------------------------------------

    def build_opening_heatmap(self, game_type="gomoku", opening_moves=6):
        size = BOARD_SIZE
        counts = [[0] * size for _ in range(size)]
        for game in self._games(game_type=game_type):
            tokens = (game["move_sequence"] or "").split()[:opening_moves]
            for token in tokens:
                match = GOMOKU_TOKEN_RE.match(token.upper())
                if not match:
                    continue
                col = ord(match.group(1)) - ord("A")
                row = int(match.group(2)) - 1
                if 0 <= row < size and 0 <= col < size:
                    counts[row][col] += 1
        max_count = max(max(line) for line in counts)
        lines = ["    " + " ".join(chr(ord("A") + c) for c in range(size))]
        for r in range(size):
            cells = []
            for c in range(size):
                value = counts[r][c]
                if value == 0:
                    cells.append(".")
                else:
                    ratio = value / max_count
                    index = min(len(HEAT_LEVELS) - 1, int(ratio * len(HEAT_LEVELS)))
                    cells.append(HEAT_LEVELS[index])
            lines.append("%3d " % (r + 1) + " ".join(cells))
        lines.append("图例: . 无落子; 字符由低到高 " + HEAT_LEVELS + " 表示开局落子频率")
        return OpeningHeatmap(rows=size, columns=size,
                              ascii_output="\n".join(lines), counts=counts)

    # ----- export ---------------------------------------------------------

    def export_csv(self, file_path, dataset="ranking"):
        if dataset == "ranking":
            description = "7日对战频率排名（滑动窗口统计）"
            fields = "rank: 排名; player_name: 玩家名称; battle_count: 窗口内对战场次"
            header = ["rank", "player_name", "battle_count"]
            rows = [(i + 1, name, count)
                    for i, (name, count) in enumerate(self.get_activity_ranking())]
        elif dataset == "win_rate":
            description = "玩家胜率统计（按棋种）"
            fields = ("player_name: 玩家名称; game_type: 棋种; total_games: 已完成对局数; "
                      "wins: 胜场; win_rate: 胜率(0-1)")
            header = ["player_name", "game_type", "total_games", "wins", "win_rate"]
            rows = []
            for player in self.db.list_players():
                for game_type in GAME_TYPES:
                    wins, total = self._win_stats(player["player_id"], game_type)
                    rate = wins / total if total else 0.0
                    rows.append((player["name"], game_type, total, wins, round(rate, 4)))
        elif dataset == "sequences":
            description = "高频开局移动序列（连续子序列挖掘）"
            fields = "sequence: 移动序列; support: 包含该序列的对局数"
            header = ["sequence", "support"]
            rows = self.get_top_sequences()
        else:
            raise ValueError("unknown dataset: %s" % dataset)

        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        generated_at = time.time()
        with open(file_path, "w", newline="", encoding="utf-8-sig") as handle:
            handle.write("# 数据集: %s\n" % dataset)
            handle.write("# 说明: %s\n" % description)
            handle.write("# 字段说明: %s\n" % fields)
            handle.write("# 生成时间: %s\n" % datetime.fromtimestamp(generated_at).strftime("%Y-%m-%d %H:%M:%S"))
            writer = csv.writer(handle)
            writer.writerow(header)
            writer.writerows(rows)
        return {"format": "CSV", "file_path": file_path, "generated_at": generated_at}
