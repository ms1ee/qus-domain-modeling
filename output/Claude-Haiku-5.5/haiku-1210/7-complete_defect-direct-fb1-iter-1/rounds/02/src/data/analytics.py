"""Data analysis center: activity ranking, win rates, opening patterns, heatmap and CSV export."""

import csv
import re
import time
from collections import Counter

from data.sequence_mining import prefixspan

SECONDS_PER_DAY = 86400
BOARD_SIZE = 15
COLUMN_LABELS = "ABCDEFGHIJKLMNO"
HEATMAP_RAMP = ".:-=+*#%@"
GOMOKU_TOKEN_PATTERN = re.compile(r"^([A-Oa-o])(\d{1,2})$")
OPPONENT_LEVELS = ("novice", "intermediate", "expert")
PERIOD_FORMATS = {"weekly": "%Y-W%W", "monthly": "%Y-%m"}


def opponent_level_of(finished_count):
    """Classify an opponent by the number of finished battles they have played."""
    if finished_count < 5:
        return "novice"
    if finished_count < 20:
        return "intermediate"
    return "expert"


def parse_gomoku_token(token):
    """Convert a move token such as 'H8' to a 0-based (row, col) or None."""
    match = GOMOKU_TOKEN_PATTERN.match(token)
    if not match:
        return None
    col = COLUMN_LABELS.index(match.group(1).upper())
    row = int(match.group(2)) - 1
    if not (0 <= row < BOARD_SIZE):
        return None
    return row, col


class AnalyticsCenter:
    """Computes statistics from the battle records stored in the database."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ----- helpers -----
    def _finished_games(self, game_type=None):
        return self.db.list_games(status="finished", game_type=game_type)

    def _player_games(self, player_id, game_type=None):
        return [
            game for game in self._finished_games(game_type)
            if player_id in (game["player1_id"], game["player2_id"])
        ]

    @staticmethod
    def _window_count(sorted_times, window_start, window_end):
        """Two-pointer sliding window: count timestamps within [window_start, window_end]."""
        count = 0
        left = 0
        for right, value in enumerate(sorted_times):
            if value > window_end:
                break
            while left <= right and sorted_times[left] < window_start:
                left += 1
            count = right - left + 1
        return max(count, 0)

    # ----- activity -----
    def get_activity_ranking(self, days, now=None):
        """Return [(player name, battle count)] sorted by battle count within the last `days` days.

        Only players with at least one battle inside the window are listed.
        """
        if days <= 0:
            raise ValueError("days must be positive")
        if now is None:
            now = time.time()
        window_start = now - days * SECONDS_PER_DAY
        players = {row["player_id"]: row["name"] for row in self.db.list_player_rows()}
        start_times = {pid: [] for pid in players}
        for game in self.db.list_games():
            for pid in (game["player1_id"], game["player2_id"]):
                if pid in start_times:
                    start_times[pid].append(game["start_time"])
        ranking = []
        for pid, name in players.items():
            times = sorted(start_times[pid])
            count = self._window_count(times, window_start, now)
            if count > 0:
                ranking.append((name, count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----
    def get_win_rate(self, player_id, game_type=None):
        games = self._player_games(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for game in games if game["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Return {period_key: win_rate} for 'weekly' or 'monthly' periods."""
        fmt = PERIOD_FORMATS.get(period)
        if fmt is None:
            raise ValueError("period must be 'weekly' or 'monthly'")
        stats = {}
        for game in self._player_games(player_id, game_type):
            key = time.strftime(fmt, time.localtime(game["start_time"]))
            wins, total = stats.get(key, (0, 0))
            stats[key] = (wins + int(game["winner_id"] == player_id), total + 1)
        return {key: wins / total for key, (wins, total) in sorted(stats.items())}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return {level: win_rate} where level describes the opponent's experience."""
        totals = Counter()
        for game in self._finished_games():
            totals[game["player1_id"]] += 1
            totals[game["player2_id"]] += 1
        stats = {}
        for game in self._player_games(player_id, game_type):
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            level = opponent_level_of(totals[opponent])
            wins, total = stats.get(level, (0, 0))
            stats[level] = (wins + int(game["winner_id"] == player_id), total + 1)
        return {
            level: stats[level][0] / stats[level][1]
            for level in OPPONENT_LEVELS if level in stats
        }

    # ----- behaviour analysis -----
    def get_opening_patterns(self, game_type="gomoku", opening_length=6, min_support=2):
        """Mine frequent move subsequences inside the opening of finished games."""
        sequences = []
        for game in self._finished_games(game_type):
            tokens = game["move_sequence"].split()[:opening_length]
            if tokens:
                sequences.append(tokens)
        patterns = prefixspan(sequences, min_support, max_len=opening_length)
        patterns = [(pattern, support) for pattern, support in patterns if len(pattern) >= 2]
        patterns.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return patterns

    def get_opening_heatmap(self, opening_moves=10, game_type="gomoku"):
        """Count how often each intersection is used within the first moves of finished games."""
        grid = [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        for game in self._finished_games(game_type):
            for token in game["move_sequence"].split()[:opening_moves]:
                pos = parse_gomoku_token(token)
                if pos is not None:
                    row, col = pos
                    grid[row][col] += 1
        return grid

    @staticmethod
    def render_heatmap(grid):
        """Render a count grid as an ASCII heatmap."""
        peak = max(max(row) for row in grid) if grid else 0
        header = "    " + "".join(f"{label} " for label in COLUMN_LABELS[:len(grid[0])])
        lines = [header]
        size = len(HEATMAP_RAMP)
        for r, row in enumerate(grid):
            cells = []
            for value in row:
                if value <= 0 or peak == 0:
                    cells.append(" ")
                else:
                    idx = min(size - 1, int(value * size / peak))
                    cells.append(HEATMAP_RAMP[idx])
            lines.append(f"{r + 1:>3} " + "".join(f"{ch} " for ch in cells))
        lines.append(
            f"Legend: ' ' = 0, '.' = low ... '@' = high (peak = {peak})"
        )
        return "\n".join(lines)

    # ----- export -----
    def export_csv(self, path, days=7, game_type="gomoku", opening_length=6,
                   min_support=2, now=None):
        """Export activity ranking, win rates and opening patterns to a CSV file."""
        with open(path, "w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(["# Section: activity_ranking"])
            writer.writerow(["# Field description: player_name = player display name"])
            writer.writerow(["# Field description: battle_count = battles started within the "
                             f"last {days} days (sliding window)"])
            writer.writerow(["player_name", "battle_count"])
            for name, count in self.get_activity_ranking(days, now):
                writer.writerow([name, count])
            writer.writerow([])

            writer.writerow(["# Section: win_rate"])
            writer.writerow(["# Field description: player_name = player display name"])
            writer.writerow(["# Field description: game_type = all, gomoku or xiangqi"])
            writer.writerow(["# Field description: win_rate = wins / finished battles (0-1)"])
            writer.writerow(["# Field description: battles = finished battles counted"])
            writer.writerow(["player_name", "game_type", "win_rate", "battles"])
            for row in self.db.list_player_rows():
                for label, gt in (("all", None), ("gomoku", "gomoku"), ("xiangqi", "xiangqi")):
                    games = self._player_games(row["player_id"], gt)
                    rate = self.get_win_rate(row["player_id"], gt)
                    writer.writerow([row["name"], label, f"{rate:.4f}", len(games)])
            writer.writerow([])

            writer.writerow(["# Section: opening_patterns"])
            writer.writerow(["# Field description: pattern = frequent move subsequence in openings"])
            writer.writerow(["# Field description: support = number of games containing it"])
            writer.writerow(["pattern", "support"])
            for pattern, support in self.get_opening_patterns(
                    game_type, opening_length, min_support):
                writer.writerow([" -> ".join(pattern), support])
        return path
