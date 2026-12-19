"""Data analysis center: activity ranking, win rates, opening patterns and CSV export."""
import bisect
import csv
import math
import os
import time
from collections import Counter, defaultdict
from datetime import datetime

from utils.notation import GOMOKU_COLUMNS, GOMOKU_SIZE, parse_gomoku_position

SECONDS_PER_DAY = 86400
HEAT_SCALE = ".:-=+*#%@"
OPPONENT_LEVELS = ("strong", "medium", "weak")


def sliding_window_count(sorted_timestamps, now, window_seconds):
    """Count timestamps inside the sliding window (now - window, now]."""
    low = bisect.bisect_right(sorted_timestamps, now - window_seconds)
    high = bisect.bisect_right(sorted_timestamps, now)
    return high - low


def level_for_rate(rate):
    if rate >= 0.6:
        return "strong"
    if rate >= 0.4:
        return "medium"
    return "weak"


def prefixspan(sequences, min_support, max_length=5):
    """PrefixSpan-style sequential pattern mining (SPMF family).

    Returns a list of (pattern_list, support_count) for all frequent
    sequential patterns whose support is at least min_support.
    """
    results = []

    def _mine(prefix, projected):
        counts = Counter()
        for idx, pos in projected:
            seq = sequences[idx]
            seen = set()
            for j in range(pos, len(seq)):
                item = seq[j]
                if item not in seen:
                    seen.add(item)
                    counts[item] += 1
        for item in sorted(counts):
            support = counts[item]
            if support < min_support:
                continue
            pattern = prefix + [item]
            results.append((pattern, support))
            if len(pattern) >= max_length:
                continue
            new_projected = []
            for idx, pos in projected:
                seq = sequences[idx]
                for j in range(pos, len(seq)):
                    if seq[j] == item:
                        new_projected.append((idx, j + 1))
                        break
            _mine(pattern, new_projected)

    if sequences and min_support > 0:
        _mine([], [(i, 0) for i in range(len(sequences))])
    return results


def render_heatmap(grid):
    """Render a square count grid as an ASCII heatmap."""
    size = len(grid)
    max_value = max((max(row) for row in grid), default=0)
    header = "    " + " ".join(GOMOKU_COLUMNS[c] for c in range(size))
    lines = [header]
    for r in range(size):
        cells = []
        for c in range(size):
            value = grid[r][c]
            if value == 0 or max_value == 0:
                index = 0
            else:
                index = max(1, min(len(HEAT_SCALE) - 1,
                                   math.ceil(value / max_value * (len(HEAT_SCALE) - 1))))
            cells.append(HEAT_SCALE[index])
        lines.append(f"{r + 1:>3} " + " ".join(cells))
    lines.append(f"图例: '{HEAT_SCALE[0]}'=0次, 字符越密集出现越频繁 (最大值 {max_value} 次)")
    return "\n".join(lines)


class AnalyticsCenter:
    def __init__(self, db_manager):
        self.db_manager = db_manager

    # ----- helpers --------------------------------------------------------
    def _player_names(self):
        rows = self.db_manager.fetch_all("SELECT player_id, name FROM players")
        return {row["player_id"]: row["name"] for row in rows}

    def _finished_rows(self, game_type=None):
        sql = ("SELECT game_id, game_type, player1_id, player2_id, winner_id, "
               "start_time, end_time FROM games WHERE status = 'finished'")
        params = []
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        return self.db_manager.fetch_all(sql, params)

    def _participations(self, player_id, game_type=None):
        return [row for row in self._finished_rows(game_type)
                if player_id in (row["player1_id"], row["player2_id"])]

    def _record(self, player_id, game_type=None):
        games = self._participations(player_id, game_type)
        wins = sum(1 for row in games if row["winner_id"] == player_id)
        return wins, len(games)

    # ----- player activity ------------------------------------------------
    def get_activity_ranking(self, days=7, now=None):
        """Return [(player name, battle count)] for battles in the last `days` days."""
        if now is None:
            now = time.time()
        window = days * SECONDS_PER_DAY
        rows = self.db_manager.fetch_all(
            "SELECT player1_id, player2_id, start_time FROM games WHERE start_time >= ?",
            (now - window,),
        )
        timestamps = defaultdict(list)
        for row in rows:
            timestamps[row["player1_id"]].append(row["start_time"])
            timestamps[row["player2_id"]].append(row["start_time"])
        names = self._player_names()
        ranking = []
        for pid, stamps in timestamps.items():
            stamps.sort()
            count = sliding_window_count(stamps, now, window)
            if count > 0:
                ranking.append((names.get(pid, str(pid)), count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates ------------------------------------------------------
    def get_win_rate(self, player_id, game_type=None):
        wins, total = self._record(player_id, game_type)
        if total == 0:
            return 0.0
        return wins / total

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        buckets = defaultdict(lambda: [0, 0])
        for row in self._participations(player_id, game_type):
            ts = row["end_time"] or row["start_time"]
            moment = datetime.fromtimestamp(ts)
            if period == "weekly":
                year, week, _ = moment.isocalendar()
                key = f"{year}-W{week:02d}"
            else:
                key = f"{moment.year}-{moment.month:02d}"
            buckets[key][1] += 1
            if row["winner_id"] == player_id:
                buckets[key][0] += 1
        return {key: wins / total for key, (wins, total) in sorted(buckets.items()) if total}

    def _opponent_levels(self):
        stats = defaultdict(lambda: [0, 0])
        for row in self._finished_rows(None):
            for pid in (row["player1_id"], row["player2_id"]):
                stats[pid][1] += 1
                if row["winner_id"] == pid:
                    stats[pid][0] += 1
        return {pid: level_for_rate(wins / total)
                for pid, (wins, total) in stats.items() if total}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Win rate grouped by the opponent's level (strong/medium/weak)."""
        levels = self._opponent_levels()
        buckets = defaultdict(lambda: [0, 0])
        for row in self._participations(player_id, game_type):
            opponent = row["player2_id"] if row["player1_id"] == player_id else row["player1_id"]
            level = levels.get(opponent, "medium")
            buckets[level][1] += 1
            if row["winner_id"] == player_id:
                buckets[level][0] += 1
        return {level: buckets[level][0] / buckets[level][1]
                for level in OPPONENT_LEVELS if buckets[level][1]}

    # ----- behaviour analysis --------------------------------------------
    def get_opening_report(self, game_type="gomoku", opening_length=5, min_support_ratio=0.2):
        rows = self.db_manager.fetch_all(
            "SELECT move_sequence FROM games WHERE game_type = ?", (game_type,))
        sequences = []
        for row in rows:
            moves = [m for m in (row["move_sequence"] or "").split(";") if m][:opening_length]
            if moves:
                sequences.append(moves)
        heat = [[0] * GOMOKU_SIZE for _ in range(GOMOKU_SIZE)]
        if game_type == "gomoku":
            for seq in sequences:
                for move in seq:
                    pos = parse_gomoku_position(move)
                    if pos is not None:
                        heat[pos[0]][pos[1]] += 1
        min_support = max(2, math.ceil(len(sequences) * min_support_ratio)) if sequences else 0
        patterns = [(pattern, support)
                    for pattern, support in prefixspan(sequences, min_support, opening_length)
                    if len(pattern) >= 2]
        patterns.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return {
            "sequence_count": len(sequences),
            "heatmap": heat,
            "heatmap_text": render_heatmap(heat),
            "patterns": patterns[:10],
        }

    def get_opening_heatmap_text(self, game_type="gomoku", opening_length=5):
        return self.get_opening_report(game_type, opening_length)["heatmap_text"]

    # ----- export ---------------------------------------------------------
    def export_report(self, path, days=7, game_type="gomoku", opening_length=5):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        now = time.time()
        with open(path, "w", newline="", encoding="utf-8-sig") as handle:
            handle.write("# 棋类对战数据统计报告\n")
            handle.write(f"# 生成时间: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(now))}\n")
            writer = csv.writer(handle)

            handle.write(f"# 字段说明[ACTIVITY]: rank=排名; player_name=玩家名称; "
                         f"battle_count=最近{days}天参与对局次数\n")
            writer.writerow(["section", "rank", "player_name", "battle_count"])
            for index, (name, count) in enumerate(self.get_activity_ranking(days, now), 1):
                writer.writerow(["ACTIVITY", index, name, count])

            handle.write("# 字段说明[WIN_RATE]: player_name=玩家名称; game_type=游戏类型(all为全部); "
                         "finished_games=已完成对局数; wins=获胜次数; win_rate=胜率(0-1)\n")
            writer.writerow(["section", "player_name", "game_type", "finished_games",
                             "wins", "win_rate"])
            names = self._player_names()
            for pid, name in sorted(names.items()):
                for gt in (None, "gomoku", "xiangqi"):
                    wins, total = self._record(pid, gt)
                    if total:
                        writer.writerow(["WIN_RATE", name, gt or "all", total, wins,
                                         round(wins / total, 4)])

            handle.write(f"# 字段说明[OPENING_PATTERN]: pattern=高频走法序列(前{opening_length}步); "
                         "support=出现的对局数\n")
            writer.writerow(["section", "pattern", "support"])
            report = self.get_opening_report(game_type, opening_length)
            for pattern, support in report["patterns"]:
                writer.writerow(["OPENING_PATTERN", " -> ".join(pattern), support])
        return path
