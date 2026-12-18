"""Analytics: activity ranking, win rates, sequence pattern mining, heatmap and CSV export."""
import bisect
import csv
import datetime
import os
import re
import time
from collections import Counter, defaultdict

from utils.config import EXPORT_DIR

SECONDS_PER_DAY = 86400
GOMOKU_SIZE = 15
GOMOKU_COLS = "ABCDEFGHIJKLMNO"
HEATMAP_RAMP = ".:-=+*#@"
REPORT_TYPES = ("activity", "winrate", "patterns", "battles")
_GOMOKU_TOKEN = re.compile(r"([A-O])(\d{1,2})")


def opponent_level_label(finished_battles):
    """Classify an opponent by the number of finished battles they have played."""
    if finished_battles < 5:
        return "新手"
    if finished_battles < 20:
        return "进阶"
    return "高手"


class AnalyticsCenter:
    """Computes statistics over the battle database."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ----- helpers -----
    def _player_names(self):
        return {row["player_id"]: row["name"] for row in self.db.list_players()}

    def _finished_games(self, player_id=None, game_type=None):
        sql = "SELECT * FROM games WHERE status = 'finished'"
        params = []
        if player_id is not None:
            sql += " AND (player1_id = ? OR player2_id = ?)"
            params.extend([player_id, player_id])
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        sql += " ORDER BY start_time, game_id"
        return self.db.fetch_all(sql, params)

    def _games_of_type(self, game_type):
        return self.db.fetch_all(
            "SELECT * FROM games WHERE game_type = ? ORDER BY game_id", (game_type,)
        )

    @staticmethod
    def period_label(timestamp, period="weekly"):
        dt = datetime.datetime.fromtimestamp(timestamp)
        if period == "monthly":
            return dt.strftime("%Y-%m")
        iso_year, iso_week, _ = dt.isocalendar()
        return "%04d-W%02d" % (iso_year, iso_week)

    # ----- activity -----
    def get_activity_ranking(self, days=7, now=None):
        """Sliding-window battle frequency ranking. Returns list of (player name, battle count)."""
        now = time.time() if now is None else now
        window_start = now - days * SECONDS_PER_DAY
        rows = self.db.fetch_all(
            "SELECT player1_id, player2_id, start_time FROM games WHERE start_time >= ?",
            (window_start,),
        )
        timestamps = defaultdict(list)
        for row in rows:
            for pid in (row["player1_id"], row["player2_id"]):
                timestamps[pid].append(row["start_time"])
        names = self._player_names()
        ranking = []
        for pid, times in timestamps.items():
            times.sort()
            left = bisect.bisect_left(times, window_start)
            count = len(times) - left
            if count > 0:
                ranking.append((names.get(pid, pid), count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rate -----
    def get_win_rate(self, player_id, game_type=None):
        games = self._finished_games(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for game in games if game["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        buckets = defaultdict(lambda: [0, 0])
        for game in self._finished_games(player_id, game_type):
            label = self.period_label(game["start_time"], period)
            buckets[label][1] += 1
            if game["winner_id"] == player_id:
                buckets[label][0] += 1
        result = []
        for label in sorted(buckets):
            wins, total = buckets[label]
            result.append({"period": label, "wins": wins, "battles": total,
                           "win_rate": wins / total if total else 0.0})
        return result

    def get_win_rate_statistics(self, player_id, period="weekly"):
        """Win rate grouped by game type, period and opponent level."""
        opponent_cache = {}
        buckets = defaultdict(lambda: [0, 0])
        for game in self._finished_games(player_id):
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            if opponent not in opponent_cache:
                opponent_cache[opponent] = len(self._finished_games(opponent))
            level = opponent_level_label(opponent_cache[opponent])
            key = (game["game_type"], self.period_label(game["start_time"], period), level)
            buckets[key][1] += 1
            if game["winner_id"] == player_id:
                buckets[key][0] += 1
        stats = []
        for key in sorted(buckets):
            wins, total = buckets[key]
            stats.append({
                "gameType": key[0],
                "period": key[1],
                "opponentLevel": key[2],
                "winRate": wins / total if total else 0.0,
                "battles": total,
            })
        return stats

    # ----- sequence pattern mining -----
    def mine_frequent_patterns(self, game_type="gomoku", opening_length=10, min_support=2,
                               max_len=3, top_n=20):
        """Frequent contiguous move sub-sequences (length 2..max_len) within openings.

        Support is the number of battles containing the pattern (counted once per battle).
        Returns list of (sequence, support) sorted by support descending.
        """
        support = Counter()
        for game in self._games_of_type(game_type):
            tokens = game["move_sequence"].split()[:opening_length]
            seen = set()
            for k in range(2, max_len + 1):
                for i in range(len(tokens) - k + 1):
                    seen.add(" ".join(tokens[i:i + k]))
            support.update(seen)
        patterns = [(seq, cnt) for seq, cnt in support.items() if cnt >= min_support]
        patterns.sort(key=lambda item: (-item[1], -len(item[0].split()), item[0]))
        return patterns[:top_n]

    # ----- opening heatmap -----
    def build_opening_heatmap(self, opening_length=10):
        """ASCII heatmap of Gomoku opening placements over all battles."""
        grid = [[0] * GOMOKU_SIZE for _ in range(GOMOKU_SIZE)]
        for game in self._games_of_type("gomoku"):
            for token in game["move_sequence"].split()[:opening_length]:
                match = _GOMOKU_TOKEN.fullmatch(token.upper())
                if not match:
                    continue
                row = int(match.group(2)) - 1
                col = GOMOKU_COLS.index(match.group(1))
                if 0 <= row < GOMOKU_SIZE:
                    grid[row][col] += 1
        max_count = max(max(row) for row in grid) or 1
        lines = ["开局热力图 (五子棋前 %d 手, 按落点频次着色)" % opening_length]
        lines.append("   " + " ".join(GOMOKU_COLS))
        levels = len(HEATMAP_RAMP) - 1
        for r in range(GOMOKU_SIZE):
            cells = []
            for c in range(GOMOKU_SIZE):
                value = grid[r][c]
                if value == 0:
                    cells.append(HEATMAP_RAMP[0])
                else:
                    idx = 1 + int((value / max_count) * (levels - 1))
                    cells.append(HEATMAP_RAMP[min(idx, levels)])
            lines.append("%2d " % (r + 1) + " ".join(cells))
        lines.append("图例: '.' 无开局落子; ':' 到 '@' 频次递增, '@' 最高")
        return "\n".join(lines)

    # ----- export -----
    def export_csv(self, report_type, file_path=None):
        """Export an analysis result to CSV with a field description header. Returns file path."""
        if report_type not in REPORT_TYPES:
            raise ValueError("unknown report type: %r" % (report_type,))
        if file_path is None:
            os.makedirs(EXPORT_DIR, exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            file_path = os.path.join(EXPORT_DIR, "%s_%s.csv" % (report_type, stamp))
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)

        if report_type == "activity":
            descriptions = [
                "rank: 排名 (按7日对局次数降序)",
                "player_name: 玩家名称",
                "battle_count_7d: 最近7天参与对局次数",
            ]
            header = ["rank", "player_name", "battle_count_7d"]
            rows = [(i, name, count) for i, (name, count) in enumerate(self.get_activity_ranking(7), 1)]
        elif report_type == "winrate":
            descriptions = [
                "player_name: 玩家名称",
                "game_type: 游戏类型 (gomoku/xiangqi)",
                "period: 统计周期 (ISO周, 如 2024-W05)",
                "opponent_level: 对手水平 (新手/进阶/高手)",
                "battles: 完成对局数",
                "win_rate: 胜率 (0-1)",
            ]
            header = ["player_name", "game_type", "period", "opponent_level", "battles", "win_rate"]
            rows = []
            for pid, name in self._player_names().items():
                for stat in self.get_win_rate_statistics(pid):
                    rows.append((name, stat["gameType"], stat["period"], stat["opponentLevel"],
                                 stat["battles"], round(stat["winRate"], 4)))
        elif report_type == "patterns":
            descriptions = [
                "sequence: 高频连续走法序列 (空格分隔)",
                "support: 包含该序列的对局数",
            ]
            header = ["sequence", "support"]
            rows = self.mine_frequent_patterns(top_n=1000)
        else:
            descriptions = [
                "game_id: 对局编号",
                "game_type: 游戏类型",
                "player1_id: 玩家1编号 (黑方/红方)",
                "player2_id: 玩家2编号 (白方/黑方)",
                "start_time: 开始时间戳",
                "end_time: 结束时间戳",
                "total_moves: 总步数",
                "winner_id: 胜者编号",
                "result: 结果",
                "key_move_sequence: 关键走法序列",
                "status: 对局状态",
            ]
            header = ["game_id", "game_type", "player1_id", "player2_id", "start_time", "end_time",
                      "total_moves", "winner_id", "result", "key_move_sequence", "status"]
            rows = [tuple(g[col] for col in header) for g in self.db.list_games()]

        with open(file_path, "w", newline="", encoding="utf-8-sig") as handle:
            for description in descriptions:
                handle.write("# " + description + "\n")
            writer = csv.writer(handle)
            writer.writerow(header)
            writer.writerows(rows)
        return file_path
