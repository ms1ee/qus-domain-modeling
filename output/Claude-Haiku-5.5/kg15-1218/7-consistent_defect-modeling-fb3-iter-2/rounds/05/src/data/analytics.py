"""Data analysis center: activity ranking, win rates, sequence mining, heatmaps and CSV export."""
import bisect
import csv
import os
import time
from collections import Counter

from game.gomoku import BOARD_SIZE, parse_coordinate
from game.xiangqi import COLS as XQ_COLS
from game.xiangqi import ROWS as XQ_ROWS
from game.xiangqi import parse_move

SECONDS_PER_DAY = 86400
HEAT_CHARS = " .:-=+*#%@"


class AnalyticsCenter:
    def __init__(self, db_manager):
        self.db = db_manager

    def _names(self):
        return {p["player_id"]: p["name"] for p in self.db.get_players()}

    # ---------- player activity (sliding window, RFM frequency) ----------
    def get_activity_ranking(self, days=7, now=None):
        """Return [(player name, battle count within the sliding window)] sorted by count desc.

        Every registered player appears in the ranking; players without battles
        in the window have a count of 0.
        """
        now = time.time() if now is None else now
        cutoff = now - days * SECONDS_PER_DAY
        players = self.db.get_players()
        names = {p["player_id"]: p["name"] for p in players}
        stamps = {pid: [] for pid in names}
        for game in self.db.list_games():
            ts = game["start_time"]
            for pid in (game["player1_id"], game["player2_id"]):
                stamps.setdefault(pid, []).append(ts)
        ranking = []
        for pid, times in stamps.items():
            times.sort()
            start = bisect.bisect_left(times, cutoff)
            end = bisect.bisect_right(times, now)
            count = max(0, end - start)
            ranking.append((names.get(pid, pid), count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ---------- win rates ----------
    def get_win_rate(self, player_id, game_type=None):
        """Wins divided by all battles the player took part in (finished or ongoing)."""
        if game_type:
            candidates = self.db.list_games()
            candidates = [g for g in candidates if g["game_type"] == game_type]
        else:
            candidates = self.db.list_games()
        games = [
            g for g in candidates
            if player_id in (g["player1_id"], g["player2_id"])
        ]
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    @staticmethod
    def _period_label(timestamp, period_type):
        local = time.localtime(timestamp)
        if period_type == "weekly":
            return f"{local.tm_year}-W{int(time.strftime('%W', local)):02d}"
        if period_type == "monthly":
            return f"{local.tm_year}-{local.tm_mon:02d}"
        raise ValueError("period_type must be 'weekly' or 'monthly'")

    def get_win_rate_by_period(self, game_type=None, period_type="weekly"):
        """Return [(player name, period, games, wins, win_rate)]."""
        names = self._names()
        stats = {}
        for game in self.db.get_finished_games(game_type):
            label = self._period_label(game["start_time"], period_type)
            for pid in (game["player1_id"], game["player2_id"]):
                entry = stats.setdefault((label, pid), [0, 0])
                entry[0] += 1
                if game["winner_id"] == pid:
                    entry[1] += 1
        result = []
        for (label, pid) in sorted(stats):
            games, wins = stats[(label, pid)]
            result.append((names.get(pid, pid), label, games, wins, wins / games))
        return result

    def get_win_rate_by_opponent_level(self, game_type=None):
        """Return [(player name, opponent level, games, wins, win_rate)]."""
        players = self.db.get_players()
        names = {p["player_id"]: p["name"] for p in players}
        levels = {p["player_id"]: p["level"] for p in players}
        stats = {}
        for game in self.db.get_finished_games(game_type):
            pairs = ((game["player1_id"], game["player2_id"]), (game["player2_id"], game["player1_id"]))
            for me, opp in pairs:
                level = levels.get(opp, 1)
                entry = stats.setdefault((me, level), [0, 0])
                entry[0] += 1
                if game["winner_id"] == me:
                    entry[1] += 1
        result = []
        for (pid, level) in sorted(stats, key=lambda k: (names.get(k[0], k[0]), k[1])):
            games, wins = stats[(pid, level)]
            result.append((names.get(pid, pid), level, games, wins, wins / games))
        return result

    # ---------- sequence pattern mining (SPMF-style frequent contiguous sequences) ----------
    def get_frequent_sequences(self, game_type=None, length_range=(2, 3),
                               min_support=2, opening_length=8, top_n=20):
        """Return [(pattern, support)] where support = number of games containing the pattern."""
        counter = Counter()
        low, high = length_range
        for seq in self.db.get_move_sequences(game_type):
            opening = seq[:opening_length]
            grams = set()
            for n in range(low, high + 1):
                for i in range(len(opening) - n + 1):
                    grams.add(tuple(opening[i:i + n]))
            counter.update(grams)
        patterns = [
            (" -> ".join(gram), support)
            for gram, support in counter.items() if support >= min_support
        ]
        patterns.sort(key=lambda item: (-item[1], item[0]))
        return patterns[:top_n]

    # ---------- opening heatmap ----------
    def get_opening_heatmap(self, game_type):
        """Build an ASCII heatmap counting every move played across finished games."""
        if game_type == "gomoku":
            rows = cols = BOARD_SIZE
        elif game_type == "xiangqi":
            rows, cols = XQ_ROWS, XQ_COLS
        else:
            raise ValueError("game_type must be 'gomoku' or 'xiangqi'")
        counts = [[0] * cols for _ in range(rows)]
        for seq in self.db.get_move_sequences(game_type):
            for text in seq:
                if game_type == "gomoku":
                    pos = parse_coordinate(text)
                    if pos:
                        counts[pos[0]][pos[1]] += 1
                else:
                    move = parse_move(text)
                    if move:
                        fr, fc, tr, tc = move
                        counts[fr][fc] += 1
                        counts[tr][tc] += 1
        max_value = max(max(row) for row in counts) or 1
        levels = len(HEAT_CHARS) - 2
        lines = []
        if game_type == "gomoku":
            header = "   " + "".join(f"{chr(ord('A') + c):>2}" for c in range(cols))
        else:
            header = "   " + "".join(f"{chr(ord('a') + c):>2}" for c in range(cols))
        lines.append(f"开局热力图 ({game_type})")
        lines.append(header)
        for r in range(rows):
            cells = []
            for c in range(cols):
                value = counts[r][c]
                idx = 0 if value == 0 else 1 + (value * levels) // max_value
                cells.append(HEAT_CHARS[min(idx, len(HEAT_CHARS) - 1)] * 2)
            label = f"{r:>2}" if game_type == "xiangqi" else f"{r + 1:>2}"
            lines.append(f"{label} " + "".join(cells))
        lines.append(f"图例: ' '=未出现  '@'=最高频（最大次数 {max_value}）")
        return "\n".join(lines)

    # ---------- CSV export ----------
    def export_analysis(self, file_path, section, game_type=None):
        """Export an analysis section to CSV with a field-description header. Returns file path."""
        if section == "activity":
            description = [
                "# 说明: 七日对战频次排行 (滑动窗口统计, 类似RFM中的F指标)",
                "# rank: 排名; player_name: 玩家名称; battle_count_7d: 最近7天参与对战场次",
            ]
            header = ["rank", "player_name", "battle_count_7d"]
            rows = [(i, name, count) for i, (name, count) in
                    enumerate(self.get_activity_ranking(7), 1)]
        elif section == "winrate":
            description = [
                "# 说明: 按月胜率统计",
                "# player_name: 玩家名称; period: 统计周期(YYYY-MM); games: 对局数; "
                "wins: 胜场数; win_rate: 胜率(0-1)",
            ]
            header = ["player_name", "period", "games", "wins", "win_rate"]
            rows = [(n, p, g, w, round(r, 4)) for n, p, g, w, r in
                    self.get_win_rate_by_period(game_type, "monthly")]
        elif section == "sequences":
            description = [
                "# 说明: 高频走法序列 (SPMF风格频繁连续子序列挖掘)",
                "# pattern: 走法序列; support: 包含该序列的对局数",
            ]
            header = ["pattern", "support"]
            rows = self.get_frequent_sequences(game_type)
        else:
            raise ValueError("section must be 'activity', 'winrate' or 'sequences'")

        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        with open(file_path, "w", newline="", encoding="utf-8") as handle:
            for line in description:
                handle.write(line + "\n")
            writer = csv.writer(handle)
            writer.writerow(header)
            writer.writerows(rows)
        return file_path
