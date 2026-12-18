"""Data analysis center: activity ranking, win rates, opening analysis, CSV export."""
import csv
import os
import re
import time
from collections import Counter, defaultdict

SECONDS_PER_DAY = 86400
GOMOKU_SIZE = 15
GOMOKU_COLS = "ABCDEFGHIJKLMNO"
HEATMAP_CHARS = " .:-=+*#%@"
_GOMOKU_TOKEN_RE = re.compile(r"([A-O])(\d{1,2})")
OPPONENT_LEVELS = ("新手(0-2胜)", "进阶(3-9胜)", "高手(10胜以上)")


def _opponent_level(wins):
    if wins >= 10:
        return OPPONENT_LEVELS[2]
    if wins >= 3:
        return OPPONENT_LEVELS[1]
    return OPPONENT_LEVELS[0]


def _prefixspan(sequences, min_support, max_length):
    """Mine frequent sequential patterns (PrefixSpan-style projection)."""
    results = []

    def mine(prefix, projected):
        if len(prefix) >= max_length:
            return
        counts = Counter()
        for seq_idx, pos in projected:
            seen = set()
            for item in sequences[seq_idx][pos:]:
                if item not in seen:
                    seen.add(item)
                    counts[item] += 1
        for item in sorted(counts):
            support = counts[item]
            if support < min_support:
                continue
            new_prefix = prefix + (item,)
            results.append((new_prefix, support))
            new_projected = []
            for seq_idx, pos in projected:
                seq = sequences[seq_idx]
                for j in range(pos, len(seq)):
                    if seq[j] == item:
                        new_projected.append((seq_idx, j + 1))
                        break
            mine(new_prefix, new_projected)

    mine((), [(i, 0) for i in range(len(sequences))])
    return results


class AnalyticsCenter:
    def __init__(self, db_manager):
        self.db = db_manager

    # ----- activity -----
    def get_activity_ranking(self, days=7, now=None):
        """Sliding-window count of battles per player over the last `days` days."""
        if days <= 0:
            raise ValueError("days must be positive")
        now = time.time() if now is None else now
        window_start = now - days * SECONDS_PER_DAY
        events = []
        for game in self.db.get_games():
            if game["start_time"] is None:
                continue
            for pid in (game["player1_id"], game["player2_id"]):
                events.append((game["start_time"], pid))
        events.sort()
        counts = defaultdict(int)
        left = 0
        for i, (ts, pid) in enumerate(events):
            if ts > now:
                break
            counts[pid] += 1
            while left <= i and events[left][0] < window_start:
                counts[events[left][1]] -= 1
                left += 1
        names = self.db.get_player_names()
        ranking = [
            (names.get(pid, "未知玩家"), cnt) for pid, cnt in counts.items() if cnt > 0
        ]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----
    def _participated_finished(self, player_id, game_type=None):
        return [
            g
            for g in self.db.get_games(status="finished", game_type=game_type)
            if player_id in (g["player1_id"], g["player2_id"])
        ]

    def get_win_rate(self, player_id, game_type=None):
        games = self._participated_finished(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_stats(self, player_id, game_type=None):
        games = self._participated_finished(player_id, game_type)
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        total = len(games)
        return total, wins, (wins / total if total else 0.0)

    def get_win_rate_by_period(self, player_id, period="week", game_type=None):
        """Return list of (period label, total, wins, win_rate)."""
        if period not in ("week", "month"):
            raise ValueError("period must be 'week' or 'month'")
        fmt = "%Y-W%W" if period == "week" else "%Y-%m"
        buckets = {}
        for g in sorted(self._participated_finished(player_id, game_type),
                        key=lambda x: x["start_time"]):
            label = time.strftime(fmt, time.localtime(g["start_time"]))
            bucket = buckets.setdefault(label, [0, 0])
            bucket[0] += 1
            if g["winner_id"] == player_id:
                bucket[1] += 1
        return [
            (label, total, wins, wins / total if total else 0.0)
            for label, (total, wins) in sorted(buckets.items())
        ]

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return dict level -> (total, wins, win_rate) against opponents of each level."""
        finished = self.db.get_games(status="finished", game_type=game_type)
        wins_by_player = Counter(
            g["winner_id"] for g in finished if g["winner_id"] is not None
        )
        buckets = {level: [0, 0] for level in OPPONENT_LEVELS}
        for g in self._participated_finished(player_id, game_type):
            opponent = g["player2_id"] if g["player1_id"] == player_id else g["player1_id"]
            bucket = buckets[_opponent_level(wins_by_player[opponent])]
            bucket[0] += 1
            if g["winner_id"] == player_id:
                bucket[1] += 1
        return {
            level: (total, wins, wins / total if total else 0.0)
            for level, (total, wins) in buckets.items()
        }

    # ----- opening behaviour -----
    def get_opening_heatmap(self, game_type="gomoku", opening_moves=10):
        """Count how often each board point is used within the opening moves."""
        grid = [[0] * GOMOKU_SIZE for _ in range(GOMOKU_SIZE)]
        for g in self.db.get_games(game_type=game_type):
            for token in (g["move_sequence"] or "").split()[:opening_moves]:
                match = _GOMOKU_TOKEN_RE.fullmatch(token)
                if not match:
                    continue
                col = GOMOKU_COLS.index(match.group(1))
                row = int(match.group(2)) - 1
                if 0 <= row < GOMOKU_SIZE:
                    grid[row][col] += 1
        return grid

    @staticmethod
    def render_heatmap(grid, title="开局热力图"):
        """Render a count grid as an ASCII heatmap (denser char = more frequent)."""
        size = len(grid)
        max_value = max((max(row) for row in grid), default=0)
        lines = [title, "   " + "".join(GOMOKU_COLS[c] + " " for c in range(size))]
        for r in range(size):
            cells = []
            for c in range(size):
                value = grid[r][c]
                if max_value == 0 or value == 0:
                    ch = HEATMAP_CHARS[0]
                else:
                    idx = 1 + int((value / max_value) * (len(HEATMAP_CHARS) - 2))
                    ch = HEATMAP_CHARS[min(idx, len(HEATMAP_CHARS) - 1)]
                cells.append(ch * 2)
            lines.append(f"{r + 1:>2} " + "".join(cells))
        lines.append("图例: ' '=未使用  '.'<-'@'=使用频率由低到高")
        return "\n".join(lines)

    def get_frequent_sequences(self, game_type="gomoku", opening_moves=10,
                               min_support=2, max_length=3, top_k=10):
        """Mine high-frequency opening move sequences (PrefixSpan-style)."""
        sequences = []
        for g in self.db.get_games(game_type=game_type):
            tokens = (g["move_sequence"] or "").split()[:opening_moves]
            if tokens:
                sequences.append(tokens)
        if not sequences:
            return []
        patterns = _prefixspan(sequences, min_support, max_length)
        patterns.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return patterns[:top_k]

    # ----- export -----
    def export_report(self, filepath=None, days=7):
        """Export analysis results to CSV with field description headers."""
        filepath = filepath or os.path.join("data", "analysis_report.csv")
        directory = os.path.dirname(os.path.abspath(filepath))
        os.makedirs(directory, exist_ok=True)
        with open(filepath, "w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.writer(fh)

            writer.writerow([f"# 报表1: 近{days}日对战频次排行(滑动窗口)"])
            writer.writerow(["player_name", "battle_count"])
            writer.writerow(["玩家名称", f"近{days}日对战场次"])
            for name, count in self.get_activity_ranking(days):
                writer.writerow([name, count])
            writer.writerow([])

            writer.writerow(["# 报表2: 玩家胜率统计"])
            writer.writerow(["player_id", "player_name", "total_games", "wins", "win_rate"])
            writer.writerow(["玩家ID", "玩家名称", "已完成对局数", "胜场数", "胜率(0-1)"])
            for player in self.db.list_players():
                total, wins, rate = self.get_win_rate_stats(player["id"])
                writer.writerow([player["id"], player["name"], total, wins, f"{rate:.4f}"])
            writer.writerow([])

            writer.writerow(["# 报表3: 开局高频走法序列"])
            writer.writerow(["pattern", "support"])
            writer.writerow(["走法序列(逗号分隔)", "支持度(出现的对局数)"])
            for pattern, support in self.get_frequent_sequences():
                writer.writerow([",".join(pattern), support])
            writer.writerow([])

            writer.writerow(["# 报表4: 开局热力图数据"])
            writer.writerow(["position", "row", "usage_count"])
            writer.writerow(["棋盘坐标(列字母+行号)", "行号", "开局使用次数"])
            grid = self.get_opening_heatmap()
            for r, row in enumerate(grid):
                for c, value in enumerate(row):
                    if value:
                        writer.writerow([f"{GOMOKU_COLS[c]}{r + 1}", r + 1, value])
        return filepath
