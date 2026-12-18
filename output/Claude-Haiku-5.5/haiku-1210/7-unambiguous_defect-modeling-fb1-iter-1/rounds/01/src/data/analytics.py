"""Data analysis center: activity ranking, win rates, opening heatmaps and CSV export."""

import csv
import os
import re
import time
from collections import Counter, defaultdict, deque
from dataclasses import dataclass
from datetime import datetime

SECONDS_PER_DAY = 86400
BOARD_DIMENSIONS = {"gomoku": (15, 15), "xiangqi": (10, 9)}
HEAT_CHARS = " .:-=+*#%@"
TOP_SEQUENCE_COUNT = 10


@dataclass
class WinRateStatistic:
    game_type: str
    period: str
    opponent_level: str
    win_rate: float
    games: int


@dataclass
class OpeningHeatmap:
    game_type: str
    ascii_output: str
    frequent_sequences: list


@dataclass
class CSVExport:
    file_path: str
    header_description: str
    exported_at: datetime


def opponent_level(games_played):
    """Classify an opponent by their number of finished battles."""
    if games_played < 5:
        return "novice"
    if games_played < 15:
        return "intermediate"
    return "advanced"


def mine_frequent_sequences(sequences, min_support=2, max_length=3):
    """PrefixSpan-style sequential pattern mining.

    Returns a dict mapping tuple patterns to their support (number of sequences
    containing the pattern as a subsequence).
    """
    results = {}

    def grow(prefix, projections):
        if len(prefix) >= max_length:
            return
        candidates = {}
        for seq_index, pos in projections:
            seq = sequences[seq_index]
            seen = set()
            for j in range(pos, len(seq)):
                item = seq[j]
                if item in seen:
                    continue
                seen.add(item)
                candidates.setdefault(item, []).append((seq_index, j + 1))
        for item, proj in candidates.items():
            support = len({idx for idx, _ in proj})
            if support < min_support:
                continue
            pattern = prefix + (item,)
            results[pattern] = support
            grow(pattern, proj)

    grow((), [(i, 0) for i in range(len(sequences))])
    return results


def _destination_cell(game_type, token):
    """Return (row, col) of the square a move token ends on, or None."""
    if game_type == "gomoku":
        match = re.fullmatch(r"([A-Oa-o])(\d{1,2})", token)
        if not match:
            return None
        return int(match.group(2)) - 1, ord(match.group(1).upper()) - ord("A")
    match = re.fullmatch(r"([a-i])(\d)([a-i])(\d)", token)
    if not match:
        return None
    return int(match.group(4)), ord(match.group(3)) - ord("a")


def _render_heatmap(grid, game_type):
    rows = len(grid)
    cols = len(grid[0])
    max_value = max(max(row) for row in grid) or 1
    if game_type == "gomoku":
        col_labels = [chr(ord("A") + c) for c in range(cols)]
        row_labels = [str(r + 1) for r in range(rows)]
    else:
        col_labels = [chr(ord("a") + c) for c in range(cols)]
        row_labels = [str(r) for r in range(rows)]
    lines = ["    " + "".join(f"{label} " for label in col_labels)]
    for r in range(rows):
        cells = []
        for c in range(cols):
            value = grid[r][c]
            index = int(value / max_value * (len(HEAT_CHARS) - 1)) if value else 0
            cells.append(HEAT_CHARS[index] + " ")
        lines.append(f"{row_labels[r]:>3} " + "".join(cells))
    lines.append(f"图例: '{HEAT_CHARS[0]}'=0 ... '{HEAT_CHARS[-1]}'=最高频 (max={max_value})")
    return "\n".join(lines)


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager):
        self.db = db_manager
        self.window_days = 7
        self.generated_at = None

    # ----- helpers -------------------------------------------------------
    def _finished_games(self, game_type=None):
        return [
            game
            for game in self.db.fetch_games(game_type)
            if game["status"] == "finished"
        ]

    def _player_names(self):
        return {p["player_id"]: p["name"] for p in self.db.fetch_players()}

    @staticmethod
    def _period_key(timestamp, period):
        date = datetime.fromtimestamp(timestamp)
        if period == "month":
            return f"{date.year}-{date.month:02d}"
        iso = date.isocalendar()
        return f"{iso[0]}-W{iso[1]:02d}"

    # ----- activity ranking ---------------------------------------------
    def get_activity_ranking(self, days=7, now=None):
        """Battle frequency per player inside a sliding window of `days` days.

        Returns list of (player name, battle count) sorted by count descending.
        """
        now = time.time() if now is None else now
        self.window_days = days
        self.generated_at = datetime.fromtimestamp(now)
        window = days * SECONDS_PER_DAY
        names = self._player_names()
        windows = defaultdict(deque)
        games = sorted(self._finished_games() + self.db.fetch_unfinished_games(),
                       key=lambda g: g["start_time"])
        for game in games:
            if game["start_time"] > now:
                continue
            for pid in {game["player1_id"], game["player2_id"]}:
                dq = windows[pid]
                dq.append(game["start_time"])
                while dq and dq[0] < now - window:
                    dq.popleft()
        ranking = []
        for pid, dq in windows.items():
            while dq and dq[0] < now - window:
                dq.popleft()
            if dq:
                ranking.append((names.get(pid, pid), len(dq)))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----------------------------------------------------
    def get_win_rate(self, player_id, game_type=None):
        total = 0
        wins = 0
        for game in self._finished_games(game_type):
            if player_id in (game["player1_id"], game["player2_id"]):
                total += 1
                if game["winner_id"] == player_id:
                    wins += 1
        return wins / total if total else 0.0

    def get_win_rate_statistics(self, game_type=None, period="week"):
        """Win rates grouped by game type, time period and opponent level."""
        if period not in ("week", "month"):
            raise ValueError("period must be 'week' or 'month'")
        games = self._finished_games(game_type)
        played = Counter()
        for game in games:
            played[game["player1_id"]] += 1
            played[game["player2_id"]] += 1
        buckets = defaultdict(lambda: [0, 0])
        for game in games:
            period_key = self._period_key(game["start_time"], period)
            for me, opp in ((game["player1_id"], game["player2_id"]),
                            (game["player2_id"], game["player1_id"])):
                key = (game["game_type"], period_key, opponent_level(played[opp]))
                buckets[key][1] += 1
                if game["winner_id"] == me:
                    buckets[key][0] += 1
        stats = []
        for (gt, period_key, level), (wins, total) in sorted(buckets.items()):
            stats.append(WinRateStatistic(gt, period_key, level, wins / total, total))
        return stats

    # ----- opening heatmap -----------------------------------------------
    def get_opening_heatmap(self, game_type, opening_length=6, min_support=2):
        if game_type not in BOARD_DIMENSIONS:
            raise ValueError(f"unsupported game type: {game_type}")
        rows, cols = BOARD_DIMENSIONS[game_type]
        grid = [[0] * cols for _ in range(rows)]
        sequences = []
        for game in self._finished_games(game_type):
            tokens = game["move_sequence"].split()[:opening_length]
            if not tokens:
                continue
            sequences.append(tokens)
            for token in tokens:
                cell = _destination_cell(game_type, token)
                if cell and 0 <= cell[0] < rows and 0 <= cell[1] < cols:
                    grid[cell[0]][cell[1]] += 1
        patterns = mine_frequent_sequences(sequences, min_support=min_support, max_length=3)
        multi = [(p, s) for p, s in patterns.items() if len(p) >= 2]
        multi.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        top = [(" ".join(p), s) for p, s in multi[:TOP_SEQUENCE_COUNT]]
        ascii_output = _render_heatmap(grid, game_type)
        return OpeningHeatmap(game_type, ascii_output, top)

    # ----- CSV export ----------------------------------------------------
    def _write_csv(self, file_path, field_descriptions, headers, rows):
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        header_description = "; ".join(f"{name}={desc}" for name, desc in field_descriptions)
        with open(file_path, "w", newline="", encoding="utf-8") as fh:
            for name, desc in field_descriptions:
                fh.write(f"# {name}: {desc}\n")
            writer = csv.writer(fh)
            writer.writerow(headers)
            writer.writerows(rows)
        return CSVExport(file_path, header_description, datetime.now())

    def export_activity_ranking(self, file_path, days=7):
        ranking = self.get_activity_ranking(days)
        descriptions = [
            ("rank", "排名，按近期对战场次降序"),
            ("player_name", "玩家名称"),
            (f"battle_count_{days}days", f"滑动窗口内({days}天)的对战场次"),
        ]
        rows = [(i, name, count) for i, (name, count) in enumerate(ranking, 1)]
        return self._write_csv(file_path, descriptions,
                               ["rank", "player_name", "battle_count"], rows)

    def export_win_rates(self, file_path, game_type=None, period="week"):
        stats = self.get_win_rate_statistics(game_type, period)
        descriptions = [
            ("game_type", "游戏类型: gomoku/xiangqi"),
            ("period", "统计周期(周: ISO周, 月: YYYY-MM)"),
            ("opponent_level", "对手等级: novice/intermediate/advanced"),
            ("win_rate", "胜率(0-1)"),
            ("games", "该分组的对局数"),
        ]
        rows = [(s.game_type, s.period, s.opponent_level, round(s.win_rate, 4), s.games)
                for s in stats]
        return self._write_csv(file_path, descriptions,
                               ["game_type", "period", "opponent_level", "win_rate", "games"],
                               rows)

    def export_opening_sequences(self, file_path, game_type, opening_length=6, min_support=2):
        heatmap = self.get_opening_heatmap(game_type, opening_length, min_support)
        descriptions = [
            ("sequence", "高频开局走法序列(空格分隔)"),
            ("length", "序列包含的走法数"),
            ("support", "包含该序列的对局数"),
        ]
        rows = [(seq, len(seq.split()), support) for seq, support in heatmap.frequent_sequences]
        return self._write_csv(file_path, descriptions,
                               ["sequence", "length", "support"], rows)
