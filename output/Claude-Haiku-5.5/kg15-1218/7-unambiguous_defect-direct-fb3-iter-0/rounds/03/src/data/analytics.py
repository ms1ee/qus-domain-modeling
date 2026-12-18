"""Data analysis center: activity ranking, win rates, sequence mining, heatmap and CSV export."""
import csv
import time
from collections import Counter, deque

from game.gomoku import BOARD_SIZE, COLUMN_LETTERS, parse_position

SECONDS_PER_DAY = 86400
GAME_TYPE_NAMES = {None: "全部", "gomoku": "五子棋", "xiangqi": "中国象棋"}
LEVEL_THRESHOLDS = ((0.6, "高"), (0.4, "中"), (0.0, "低"))
HEAT_CHARS = ".:-=+*#%@"


class AnalyticsCenter:
    def __init__(self, db_manager):
        self.db = db_manager

    # ---- activity ----
    def get_activity_ranking(self, days=7, now=None):
        """Sliding-window count of battles per player in the last `days` days.

        Returns a list of (player name, battle count) for players with at least one
        battle in the window, sorted by count descending.
        """
        now = time.time() if now is None else now
        window_seconds = days * SECONDS_PER_DAY
        events = []
        for game in self.db.get_all_games():
            events.append((game["start_time"], game["player1_id"]))
            events.append((game["start_time"], game["player2_id"]))
        events.sort()

        window = deque()
        counts = Counter()
        for timestamp, player_id in events:
            if timestamp > now:
                break
            window.append((timestamp, player_id))
            counts[player_id] += 1
            while window and window[0][0] < now - window_seconds:
                _, expired = window.popleft()
                counts[expired] -= 1
                if counts[expired] <= 0:
                    del counts[expired]

        ranking = [(name, counts[pid]) for pid, name in self.db.get_players() if counts.get(pid, 0) > 0]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ---- win rates ----
    def get_win_rate(self, player_id, game_type=None):
        total = wins = 0
        for game in self.db.get_finished_games(game_type=game_type):
            if player_id not in (game["player1_id"], game["player2_id"]):
                continue
            total += 1
            if game["winner_id"] == player_id:
                wins += 1
        return wins / total if total else 0.0

    def get_win_rate_by_period(self, player_id, period="weekly"):
        """Returns list of (period label, win rate, total battles)."""
        fmt = {"weekly": "%Y-W%W", "monthly": "%Y-%m"}.get(period)
        if fmt is None:
            raise ValueError("period must be 'weekly' or 'monthly'")
        stats = {}
        for game in self.db.get_finished_games():
            if player_id not in (game["player1_id"], game["player2_id"]):
                continue
            label = time.strftime(fmt, time.localtime(game["start_time"]))
            total, wins = stats.get(label, (0, 0))
            stats[label] = (total + 1, wins + (1 if game["winner_id"] == player_id else 0))
        return [(label, wins / total, total) for label, (total, wins) in sorted(stats.items())]

    @staticmethod
    def _overall_win_rates(finished):
        totals = Counter()
        wins = Counter()
        for game in finished:
            totals[game["player1_id"]] += 1
            totals[game["player2_id"]] += 1
            if game["winner_id"] is not None:
                wins[game["winner_id"]] += 1
        return {pid: wins[pid] / totals[pid] for pid in totals}

    @staticmethod
    def _level_of(rate):
        for threshold, label in LEVEL_THRESHOLDS:
            if rate >= threshold:
                return label
        return "低"

    def get_win_rate_by_opponent_level(self, player_id):
        """Returns dict level -> (win rate, total battles) for battles against each opponent level."""
        finished = self.db.get_finished_games()
        overall = self._overall_win_rates(finished)
        stats = {}
        for game in finished:
            if player_id not in (game["player1_id"], game["player2_id"]):
                continue
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            level = self._level_of(overall.get(opponent, 0.0))
            entry = stats.setdefault(level, [0, 0])
            entry[0] += 1
            if game["winner_id"] == player_id:
                entry[1] += 1
        return {level: (wins / total, total) for level, (total, wins) in stats.items()}

    # ---- sequence mining ----
    def get_frequent_sequences(self, game_type="gomoku", min_support=2, max_length=3,
                               top_k=10, max_moves=None):
        """Mines frequent contiguous move sequences (SPMF-style support counting).

        Support is the number of distinct battles containing the pattern.
        Returns list of (pattern tuple, support) sorted by support descending.
        """
        sequences = []
        for game in self.db.get_all_games():
            if game_type and game["game_type"] != game_type:
                continue
            tokens = game["move_sequence"].split()
            if max_moves is not None:
                tokens = tokens[:max_moves]
            sequences.append(tokens)

        support = Counter()
        for length in range(2, max_length + 1):
            for tokens in sequences:
                seen = set()
                for i in range(len(tokens) - length + 1):
                    seen.add(tuple(tokens[i:i + length]))
                support.update(seen)

        frequent = [(pattern, count) for pattern, count in support.items() if count >= min_support]
        frequent.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return frequent[:top_k]

    # ---- opening heatmap ----
    def get_opening_heatmap(self, game_type="gomoku", opening_moves=10):
        """Counts how often each intersection is played within the first `opening_moves` moves."""
        grid = [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        for game in self.db.get_all_games():
            if game["game_type"] != game_type:
                continue
            for token in game["move_sequence"].split()[:opening_moves]:
                pos = parse_position(token)
                if pos is not None:
                    grid[pos[0]][pos[1]] += 1
        return grid

    @staticmethod
    def render_heatmap(grid):
        maximum = max((max(row) for row in grid), default=0)
        levels = HEAT_CHARS[1:]
        lines = ["    " + " ".join(COLUMN_LETTERS)]
        for r, row in enumerate(grid):
            cells = []
            for value in row:
                if value == 0 or maximum == 0:
                    cells.append(HEAT_CHARS[0])
                else:
                    idx = min(len(levels) - 1, int(value * len(levels) / (maximum + 1)))
                    cells.append(levels[idx])
            lines.append(f"{r + 1:>3} " + " ".join(cells))
        lines.append(f"图例: '{HEAT_CHARS[0]}' 未出现, 字符由 '{levels[0]}' 到 '{levels[-1]}' 表示次数由低到高")
        return "\n".join(lines)

    # ---- export ----
    def export_csv(self, file_path, days=7):
        ranking = self.get_activity_ranking(days)
        with open(file_path, "w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.writer(fh)

            fh.write("# 表1 活跃度排行\n")
            fh.write(f"# 说明: 近{days}天滑动窗口内每位玩家参与的对局次数, 按次数降序排列\n")
            writer.writerow(["排名", "玩家名称", f"近{days}天对局数"])
            for rank, (name, count) in enumerate(ranking, start=1):
                writer.writerow([rank, name, count])
            fh.write("\n")

            fh.write("# 表2 胜率统计\n")
            fh.write("# 说明: 胜率 = 获胜场数 / 已结束对局场数, 平局与未结束对局不计入获胜\n")
            writer.writerow(["玩家ID", "玩家名称", "游戏类型", "胜率", "已结束对局数"])
            finished = self.db.get_finished_games()
            for player_id, name in self.db.get_players():
                for game_type in (None, "gomoku", "xiangqi"):
                    rate = self.get_win_rate(player_id, game_type)
                    total = sum(1 for g in finished
                                if (game_type is None or g["game_type"] == game_type)
                                and player_id in (g["player1_id"], g["player2_id"]))
                    writer.writerow([player_id, name, GAME_TYPE_NAMES[game_type], f"{rate:.4f}", total])
            fh.write("\n")

            fh.write("# 表3 高频走法序列\n")
            fh.write("# 说明: 支持度 = 包含该连续走法序列的对局数, 最小支持度为2\n")
            writer.writerow(["游戏类型", "走法序列", "支持度"])
            for game_type in ("gomoku", "xiangqi"):
                for pattern, support in self.get_frequent_sequences(game_type):
                    writer.writerow([GAME_TYPE_NAMES[game_type], " ".join(pattern), support])
        return file_path
