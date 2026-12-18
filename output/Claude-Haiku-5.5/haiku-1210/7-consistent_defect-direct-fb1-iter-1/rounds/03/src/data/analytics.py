"""Data analysis center: activity ranking, win rates, move mining, heatmaps and CSV export."""

import csv
import os
import re
import time
from collections import Counter, defaultdict, deque

from data.database import STATUS_FINISHED
from utils.config import DEFAULT_DATA_DIR

SECONDS_PER_DAY = 86400
GRID_SHAPES = {"gomoku": (15, 15), "xiangqi": (10, 9)}
HEAT_LEVELS = " .:-=+*#%@"
PERIODS = ("week", "month")
_GOMOKU_TOKEN = re.compile(r"([A-Oa-o])(\d{1,2})")
_XIANGQI_TOKEN = re.compile(r"([a-i])(\d)([a-i])(\d)")


def sliding_window_count(timestamps, window_seconds, now):
    """Count timestamps inside the window (now - window_seconds, now] using a sliding deque."""
    window = deque()
    cutoff = now - window_seconds
    for stamp in sorted(timestamps):
        if stamp > now:
            break
        window.append(stamp)
        while window and window[0] <= cutoff:
            window.popleft()
    return len(window)


def prefixspan(sequences, min_support=2, max_len=3):
    """PrefixSpan sequential pattern mining.

    Returns a list of (pattern_tuple, support) where support is the number of
    sequences containing the pattern as a (not necessarily contiguous) subsequence.
    """
    results = []

    def _grow(prefix, projected):
        if len(prefix) >= max_len:
            return
        counts = Counter()
        for sid, pos in projected:
            counts.update(set(sequences[sid][pos:]))
        for item in sorted(counts):
            support = counts[item]
            if support < min_support:
                continue
            new_projected = []
            for sid, pos in projected:
                seq = sequences[sid]
                for idx in range(pos, len(seq)):
                    if seq[idx] == item:
                        new_projected.append((sid, idx + 1))
                        break
            pattern = prefix + [item]
            results.append((tuple(pattern), support))
            _grow(pattern, new_projected)

    _grow([], [(i, 0) for i in range(len(sequences))])
    return results


def parse_move_cell(game_type, token):
    """Return the destination (row, col) of a move token, or None if invalid."""
    rows, cols = GRID_SHAPES[game_type]
    if game_type == "gomoku":
        match = _GOMOKU_TOKEN.fullmatch(token.strip())
        if not match:
            return None
        row = int(match.group(2)) - 1
        col = ord(match.group(1).upper()) - ord("A")
    else:
        match = _XIANGQI_TOKEN.fullmatch(token.strip().lower())
        if not match:
            return None
        row = int(match.group(4))
        col = ord(match.group(3)) - ord("a")
    if 0 <= row < rows and 0 <= col < cols:
        return row, col
    return None


def render_heatmap(grid, game_type):
    """Render a count grid as an ASCII heatmap."""
    rows = len(grid)
    cols = len(grid[0]) if rows else 0
    peak = max((max(line) for line in grid), default=0)
    if game_type == "gomoku":
        col_labels = [chr(ord("A") + c) for c in range(cols)]
        row_labels = [str(r + 1) for r in range(rows)]
    else:
        col_labels = [chr(ord("a") + c) for c in range(cols)]
        row_labels = [str(r) for r in range(rows)]
    width = max((len(label) for label in row_labels), default=1)
    lines = [
        f"Opening Heatmap ({game_type}, peak = {peak})",
        " " * (width + 1) + " ".join(col_labels),
    ]
    for label, line in zip(row_labels, grid):
        cells = []
        for value in line:
            if value <= 0 or peak == 0:
                cells.append(" ")
            else:
                index = 1 + round(value / peak * (len(HEAT_LEVELS) - 2))
                cells.append(HEAT_LEVELS[index])
        lines.append(f"{label:>{width}} " + " ".join(cells))
    lines.append(f"Legend: ' ' = 0, '@' = peak ({peak}); darker = more moves")
    return "\n".join(lines)


class AnalyticsCenter:
    """Computes statistics from the stored battle records."""

    def __init__(self, db_manager):
        self.db = db_manager

    def _participated(self, player_id, game_type=None):
        games = self.db.list_games(game_type=game_type, status=STATUS_FINISHED)
        return [g for g in games if player_id in (g["player1_id"], g["player2_id"])]

    # ----- player activity -----

    def get_activity_ranking(self, days=7):
        """Battle frequency ranking within the last `days` days (sliding window).

        Only players with at least one battle inside the window are listed.
        """
        now = time.time()
        window = days * SECONDS_PER_DAY
        stamps = defaultdict(list)
        for game in self.db.list_games():
            stamps[game["player1_id"]].append(game["start_time"])
            stamps[game["player2_id"]].append(game["start_time"])
        ranking = []
        for player in self.db.list_players():
            count = sliding_window_count(stamps[player["player_id"]], window, now)
            if count > 0:
                ranking.append((player["name"], count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----

    def get_win_rate(self, player_id, game_type=None):
        games = self._participated(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="week", game_type=None):
        if period not in PERIODS:
            raise ValueError(f"period must be one of {PERIODS}")
        fmt = "%Y-W%W" if period == "week" else "%Y-%m"
        totals = Counter()
        wins = Counter()
        for game in self._participated(player_id, game_type):
            stamp = game["end_time"] or game["start_time"]
            key = time.strftime(fmt, time.localtime(stamp))
            totals[key] += 1
            if game["winner_id"] == player_id:
                wins[key] += 1
        return {key: wins[key] / totals[key] for key in sorted(totals)}

    def player_level(self, player_id):
        """Level derived from finished wins: 1 + wins // 3, capped at 10."""
        wins = sum(
            1
            for g in self.db.list_games(status=STATUS_FINISHED)
            if g["winner_id"] == player_id
        )
        return min(10, 1 + wins // 3)

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        totals = Counter()
        wins = Counter()
        for game in self._participated(player_id, game_type):
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            level = self.player_level(opponent)
            totals[level] += 1
            if game["winner_id"] == player_id:
                wins[level] += 1
        return {level: wins[level] / totals[level] for level in sorted(totals)}

    # ----- behaviour analysis -----

    def get_frequent_move_sequences(self, game_type="gomoku", min_support=2, max_len=3, max_moves=10):
        """Mine frequent opening move subsequences with PrefixSpan."""
        sequences = []
        for game in self.db.list_games(game_type=game_type, status=STATUS_FINISHED):
            tokens = game["move_sequence"].split()[:max_moves]
            if tokens:
                sequences.append(tokens)
        patterns = prefixspan(sequences, min_support=min_support, max_len=max_len)
        patterns.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return patterns

    def get_opening_heatmap(self, game_type="gomoku"):
        """Count how many times each board cell was played across all games of a type."""
        if game_type not in GRID_SHAPES:
            raise ValueError(f"unknown game type: {game_type}")
        rows, cols = GRID_SHAPES[game_type]
        grid = [[0] * cols for _ in range(rows)]
        for game in self.db.list_games(game_type=game_type):
            for token in game["move_sequence"].split():
                cell = parse_move_cell(game_type, token)
                if cell is not None:
                    grid[cell[0]][cell[1]] += 1
        return grid

    # ----- export -----

    def export_report_csv(self, file_path=None, days=7):
        path = file_path or os.path.join(DEFAULT_DATA_DIR, "analysis_report.csv")
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        players = self.db.list_players()

        with open(path, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)

            writer.writerow(["# SECTION: activity_ranking"])
            writer.writerow([
                "# FIELD DESCRIPTION: rank = position in ranking; player_name = player display name; "
                f"battle_count = battles started within the last {days} days (sliding window)"
            ])
            writer.writerow(["rank", "player_name", "battle_count"])
            for rank, (name, count) in enumerate(self.get_activity_ranking(days), start=1):
                writer.writerow([rank, name, count])
            writer.writerow([])

            writer.writerow(["# SECTION: win_rate"])
            writer.writerow([
                "# FIELD DESCRIPTION: player_name = player display name; game_type = all/gomoku/xiangqi; "
                "win_rate = wins divided by finished battles (0-1); finished_battles = number of finished battles"
            ])
            writer.writerow(["player_name", "game_type", "win_rate", "finished_battles"])
            for player in players:
                for label, game_type in (("all", None), ("gomoku", "gomoku"), ("xiangqi", "xiangqi")):
                    total = len(self._participated(player["player_id"], game_type))
                    rate = self.get_win_rate(player["player_id"], game_type)
                    writer.writerow([player["name"], label, f"{rate:.4f}", total])
            writer.writerow([])

            writer.writerow(["# SECTION: frequent_move_sequences"])
            writer.writerow([
                "# FIELD DESCRIPTION: game_type = game category; sequence = space-separated move tokens "
                "(PrefixSpan on the first 10 moves); support = number of battles containing the sequence"
            ])
            writer.writerow(["game_type", "sequence", "support"])
            for game_type in GRID_SHAPES:
                for pattern, support in self.get_frequent_move_sequences(game_type):
                    writer.writerow([game_type, " ".join(pattern), support])
            writer.writerow([])

            writer.writerow(["# SECTION: opening_heatmap"])
            writer.writerow([
                "# FIELD DESCRIPTION: game_type = game category; row_label = board row label "
                "(gomoku 1-15 from top, xiangqi 0-9 from Black's back rank); col_label = board column label; "
                "move_count = number of times the cell was played"
            ])
            writer.writerow(["game_type", "row_label", "col_label", "move_count"])
            for game_type in GRID_SHAPES:
                grid = self.get_opening_heatmap(game_type)
                for r, line in enumerate(grid):
                    for c, value in enumerate(line):
                        if value == 0:
                            continue
                        if game_type == "gomoku":
                            row_label, col_label = str(r + 1), chr(ord("A") + c)
                        else:
                            row_label, col_label = str(r), chr(ord("a") + c)
                        writer.writerow([game_type, row_label, col_label, value])
        return path
