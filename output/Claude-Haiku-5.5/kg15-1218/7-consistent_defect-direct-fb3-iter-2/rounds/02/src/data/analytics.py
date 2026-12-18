"""Data analysis center: activity ranking, win rates, opening heatmap,
frequent move-sequence mining (SPMF-style contiguous pattern mining) and CSV export."""

import bisect
import csv
import re
import time
from collections import Counter, defaultdict
from datetime import datetime

from data.database import tokens_from_sequence

SECONDS_PER_DAY = 86400
BOARD_SHAPES = {"gomoku": (15, 15), "xiangqi": (10, 9)}
HEAT_LEGEND = ".:-=+*#%@"
GOMOKU_MOVE_RE = re.compile(r"([A-O])(\d{1,2})")
XIANGQI_MOVE_RE = re.compile(r"(\d),(\d)-(\d),(\d)")


def parse_move_cell(game_type, token):
    """Return the placed/destination cell (row, col) of a stored move token, or None."""
    token = token.strip().rstrip("*")
    if game_type == "gomoku":
        match = GOMOKU_MOVE_RE.fullmatch(token.upper())
        if not match:
            return None
        return int(match.group(2)) - 1, ord(match.group(1)) - ord("A")
    if game_type == "xiangqi":
        match = XIANGQI_MOVE_RE.fullmatch(token)
        if not match:
            return None
        return int(match.group(3)), int(match.group(4))
    return None


def opponent_level_name(battle_count):
    if battle_count < 5:
        return "新手(<5局)"
    if battle_count < 15:
        return "中级(5-14局)"
    return "高手(>=15局)"


class AnalyticsCenter:
    def __init__(self, db_manager):
        self.db = db_manager

    # ----- player activity -----
    def get_activity_ranking(self, days=7, now=None):
        """Sliding-window battle frequency ranking over the last `days` days.

        Returns a list of (player name, battle count) sorted by count descending.
        """
        now = time.time() if now is None else float(now)
        window_start = now - days * SECONDS_PER_DAY
        timestamps = defaultdict(list)
        for game in self.db.list_games():
            timestamps[game["player1_id"]].append(game["start_time"])
            if game["player2_id"] != game["player1_id"]:
                timestamps[game["player2_id"]].append(game["start_time"])
        names = {p["player_id"]: p["name"] for p in self.db.list_players()}
        ranking = []
        for player_id, times in timestamps.items():
            times.sort()
            # Sliding window [window_start, now] via binary search boundaries.
            count = bisect.bisect_right(times, now) - bisect.bisect_left(times, window_start)
            if count > 0:
                ranking.append((names.get(player_id, f"未知玩家{player_id}"), count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----
    def get_win_rate(self, player_id, game_type=None):
        games = [
            g for g in self.db.list_games(status="finished", game_type=game_type)
            if player_id in (g["player1_id"], g["player2_id"])
        ]
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Win rate per week (ISO week) or month. Returns {period_label: rate}."""
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        stats = defaultdict(lambda: [0, 0])
        for g in self.db.list_games(status="finished", game_type=game_type):
            if player_id not in (g["player1_id"], g["player2_id"]):
                continue
            moment = datetime.fromtimestamp(g["start_time"])
            if period == "monthly":
                key = moment.strftime("%Y-%m")
            else:
                year, week, _ = moment.isocalendar()
                key = f"{year}-W{week:02d}"
            stats[key][1] += 1
            if g["winner_id"] == player_id:
                stats[key][0] += 1
        return {key: wins / total for key, (wins, total) in sorted(stats.items()) if total}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Win rate grouped by the opponent's experience level. Returns {level: rate}."""
        battles = Counter()
        for g in self.db.list_games(game_type=game_type):
            battles[g["player1_id"]] += 1
            battles[g["player2_id"]] += 1
        stats = defaultdict(lambda: [0, 0])
        for g in self.db.list_games(status="finished", game_type=game_type):
            p1, p2 = g["player1_id"], g["player2_id"]
            if player_id not in (p1, p2):
                continue
            opponent = p2 if p1 == player_id else p1
            level = opponent_level_name(battles[opponent])
            stats[level][1] += 1
            if g["winner_id"] == player_id:
                stats[level][0] += 1
        return {level: wins / total for level, (wins, total) in stats.items() if total}

    # ----- behaviour analysis -----
    def get_opening_heatmap(self, game_type, max_moves=None):
        """Count how often each board cell receives a move across all games."""
        if game_type not in BOARD_SHAPES:
            raise ValueError(f"unsupported game type: {game_type}")
        rows, cols = BOARD_SHAPES[game_type]
        grid = [[0] * cols for _ in range(rows)]
        for g in self.db.list_games(game_type=game_type):
            tokens = tokens_from_sequence(g["move_sequence"])
            if max_moves is not None:
                tokens = tokens[:max_moves]
            for token in tokens:
                cell = parse_move_cell(game_type, token)
                if cell is None:
                    continue
                r, c = cell
                if 0 <= r < rows and 0 <= c < cols:
                    grid[r][c] += 1
        return grid

    def format_heatmap(self, grid, game_type):
        """Render a count grid as an ASCII heatmap."""
        rows = len(grid)
        cols = len(grid[0]) if rows else 0
        peak = max((v for line in grid for v in line), default=0)
        n = len(HEAT_LEGEND)
        if game_type == "gomoku":
            header = "   " + "".join(chr(ord("A") + c) + " " for c in range(cols))
        else:
            header = "   " + "".join(chr(ord("a") + c) + " " for c in range(cols))
        lines = [
            f"Opening Heatmap ({game_type})  peak={peak}",
            f"legend: '.'=0  ':' (low) ... '@' (high)",
            header.rstrip(),
        ]
        for r in range(rows):
            label = f"{r + 1:>2} " if game_type == "gomoku" else f"{r:>2} "
            cells = []
            for c in range(cols):
                value = grid[r][c]
                if value == 0 or peak == 0:
                    ch = HEAT_LEGEND[0]
                else:
                    idx = 1 + int(value * (n - 2) / peak)
                    ch = HEAT_LEGEND[min(idx, n - 1)]
                cells.append(ch + " ")
            lines.append((label + "".join(cells)).rstrip())
        return "\n".join(lines)

    def get_frequent_sequences(self, game_type=None, length=2, min_support=2, top=10):
        """Mine high-frequency contiguous move sequences.

        Support is the number of games in which the sequence appears (counted once per game).
        Returns a list of (tuple_of_moves, support) sorted by support descending.
        """
        if length < 1:
            raise ValueError("length must be >= 1")
        support = Counter()
        for g in self.db.list_games(game_type=game_type):
            tokens = tokens_from_sequence(g["move_sequence"])
            seen = {tuple(tokens[i:i + length]) for i in range(len(tokens) - length + 1)}
            support.update(seen)
        result = [(seq, count) for seq, count in support.items() if count >= min_support]
        result.sort(key=lambda item: (-item[1], item[0]))
        return result[:top]

    # ----- export -----
    def export_csv(self, path, days=7, game_type=None, now=None):
        """Export analysis results. Returns the number of data rows written."""
        rows = []
        for name, count in self.get_activity_ranking(days, now):
            rows.append(("activity_frequency", name, count,
                         f"最近{days}天对战次数（滑动窗口统计）"))
        for player in self.db.list_players():
            rate = self.get_win_rate(player["player_id"], game_type)
            rows.append(("win_rate", player["name"], round(rate, 4),
                         "胜率：胜场数/已完成对局数"))
        for sequence, count in self.get_frequent_sequences(game_type):
            rows.append(("frequent_sequence", " ".join(sequence), count,
                         "高频连续走法序列的支持度（出现的对局数）"))
        with open(path, "w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.writer(fh)
            writer.writerow(["metric", "key", "value", "description"])
            writer.writerows(rows)
        return len(rows)
