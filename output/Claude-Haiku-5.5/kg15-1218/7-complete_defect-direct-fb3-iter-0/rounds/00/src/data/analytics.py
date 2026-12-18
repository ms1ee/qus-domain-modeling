"""Data analysis center: activity ranking, win rates, opening mining, heatmaps and CSV export."""

import csv
import time
from collections import Counter

SECONDS_PER_DAY = 86400
GRID_SHAPES = {"gomoku": (15, 15), "xiangqi": (10, 9)}
COLUMN_LABELS = {"gomoku": "ABCDEFGHIJKLMNO", "xiangqi": "abcdefghi"}
HEATMAP_SHADES = " .:-=+*#%@"
OPENING_PREFIX_LENGTH = 10
NOVICE_LIMIT = 5
INTERMEDIATE_LIMIT = 20


def split_moves(text):
    return [item for item in (text or "").split(";") if item.strip()]


def parse_move_token(token):
    try:
        return tuple(int(part) for part in token.split(","))
    except ValueError:
        return None


def humanize_token(game_type, token):
    parts = parse_move_token(token)
    if parts is None:
        return token
    labels = COLUMN_LABELS.get(game_type, "")
    if game_type == "gomoku" and len(parts) == 2:
        row, col = parts
        return f"{labels[col]}{row + 1}"
    if game_type == "xiangqi" and len(parts) == 4:
        fr, fc, tr, tc = parts
        return f"{labels[fc]}{fr}->{labels[tc]}{tr}"
    return token


def opponent_level(finished_count):
    if finished_count < NOVICE_LIMIT:
        return "novice"
    if finished_count < INTERMEDIATE_LIMIT:
        return "intermediate"
    return "expert"


def render_heatmap(game_type, grid):
    """Render a grid of counts as an ASCII heatmap."""
    rows = len(grid)
    cols = len(grid[0]) if rows else 0
    labels = COLUMN_LABELS.get(game_type, "")
    peak = max((max(row) for row in grid), default=0)
    lines = [f"Opening heatmap ({game_type}) - darker means more frequent, peak={peak}"]
    lines.append("   " + "".join(f"{labels[c]} " for c in range(cols)))
    for r in range(rows):
        label = str(r + 1) if game_type == "gomoku" else str(r)
        cells = []
        for c in range(cols):
            value = grid[r][c]
            if value <= 0 or peak <= 0:
                shade = HEATMAP_SHADES[0]
            else:
                index = min(len(HEATMAP_SHADES) - 1, 1 + int(value * (len(HEATMAP_SHADES) - 2) / peak))
                shade = HEATMAP_SHADES[index]
            cells.append(f"{shade} ")
        lines.append(f"{label:>2} " + "".join(cells))
    return "\n".join(lines)


class AnalyticsCenter:
    """Computes statistics from stored battle records."""

    def __init__(self, db_manager):
        self.db = db_manager

    def _finished_for_player(self, player_id, game_type=None):
        return [
            game for game in self.db.list_finished_games(game_type)
            if player_id in (game["player1_id"], game["player2_id"])
        ]

    def get_activity_ranking(self, days=7, now=None):
        """Battle frequency ranking within a sliding time window of `days` days.

        Returns a list of (player name, battle count) sorted by count descending.
        """
        if days <= 0:
            raise ValueError("days must be positive")
        now = time.time() if now is None else now
        window_start = now - days * SECONDS_PER_DAY
        counts = Counter()
        for game in self.db.list_games():
            if window_start <= game["start_time"] <= now:
                counts[game["player1_id"]] += 1
                counts[game["player2_id"]] += 1
        names = {p["player_id"]: p["name"] for p in self.db.list_players()}
        ranking = [(names[pid], n) for pid, n in counts.items() if pid in names and n > 0]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    def get_win_rate(self, player_id, game_type=None):
        games = self._finished_for_player(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Returns a list of (period label, games, win rate) sorted by label."""
        if period == "weekly":
            fmt = "%Y-W%W"
        elif period == "monthly":
            fmt = "%Y-%m"
        else:
            raise ValueError("period must be 'weekly' or 'monthly'")
        buckets = {}
        for game in self._finished_for_player(player_id, game_type):
            key = time.strftime(fmt, time.localtime(game["start_time"]))
            bucket = buckets.setdefault(key, [0, 0])
            bucket[0] += 1
            if game["winner_id"] == player_id:
                bucket[1] += 1
        return [
            (key, total, wins / total if total else 0.0)
            for key, (total, wins) in sorted(buckets.items())
        ]

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Win rate grouped by opponent experience level (based on finished battle count).

        Returns {level: {"games": n, "win_rate": rate}} for levels novice/intermediate/expert.
        """
        totals = Counter()
        for game in self.db.list_finished_games(game_type):
            totals[game["player1_id"]] += 1
            totals[game["player2_id"]] += 1
        buckets = {"novice": [0, 0], "intermediate": [0, 0], "expert": [0, 0]}
        for game in self._finished_for_player(player_id, game_type):
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            level = opponent_level(totals[opponent])
            buckets[level][0] += 1
            if game["winner_id"] == player_id:
                buckets[level][1] += 1
        return {
            level: {"games": games, "win_rate": (wins / games if games else 0.0)}
            for level, (games, wins) in buckets.items()
        }

    def get_opening_patterns(self, game_type="gomoku", min_support=2,
                             length_range=(2, 3), prefix_length=OPENING_PREFIX_LENGTH):
        """Frequent contiguous move sequences in the openings (SPMF-style support counting).

        Returns a list of (tuple of readable moves, support) sorted by support descending.
        """
        low, high = length_range
        counter = Counter()
        for game in self.db.list_finished_games(game_type):
            moves = split_moves(game["move_sequence"])[:prefix_length]
            seen = set()
            for length in range(low, high + 1):
                for i in range(len(moves) - length + 1):
                    seen.add(tuple(moves[i:i + length]))
            counter.update(seen)
        patterns = []
        for pattern, support in counter.items():
            if support >= min_support:
                readable = tuple(humanize_token(game_type, token) for token in pattern)
                patterns.append((readable, support))
        patterns.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return patterns

    def get_opening_heatmap(self, game_type="gomoku", prefix_length=OPENING_PREFIX_LENGTH):
        """Counts of opening move destinations as a 2D list."""
        if game_type not in GRID_SHAPES:
            raise ValueError("unsupported game type")
        rows, cols = GRID_SHAPES[game_type]
        grid = [[0] * cols for _ in range(rows)]
        for game in self.db.list_finished_games(game_type):
            for token in split_moves(game["move_sequence"])[:prefix_length]:
                parts = parse_move_token(token)
                if parts is None:
                    continue
                if game_type == "gomoku" and len(parts) == 2:
                    r, c = parts
                elif game_type == "xiangqi" and len(parts) == 4:
                    r, c = parts[2], parts[3]
                else:
                    continue
                if 0 <= r < rows and 0 <= c < cols:
                    grid[r][c] += 1
        return grid

    def export_csv(self, path, days=7):
        """Export analysis results with a field description header. Returns the row count."""
        rows = []
        for rank, (name, count) in enumerate(self.get_activity_ranking(days), 1):
            rows.append(["activity_ranking", name, f"battles_last_{days}_days", count,
                         f"rank {rank}: battles started in the last {days} days"])
        for player in self.db.list_players():
            for game_type in (None, "gomoku", "xiangqi"):
                label = game_type or "all"
                rate = self.get_win_rate(player["player_id"], game_type)
                rows.append(["win_rate", player["name"], f"win_rate_{label}", f"{rate:.4f}",
                             "wins divided by finished battles (0-1)"])
        for game_type in ("gomoku", "xiangqi"):
            for pattern, support in self.get_opening_patterns(game_type):
                rows.append(["opening_pattern", "", game_type, support, " -> ".join(pattern)])

        with open(path, "w", newline="", encoding="utf-8-sig") as handle:
            handle.write("# Board game battle statistics export\n")
            handle.write("# Field descriptions:\n")
            handle.write("# section: statistic category (activity_ranking / win_rate / opening_pattern)\n")
            handle.write("# player_name: player name (empty for global patterns)\n")
            handle.write("# metric: measured quantity or game type\n")
            handle.write("# value: numeric result (battle count, support, or win rate between 0 and 1)\n")
            handle.write("# description: explanation of the row\n")
            writer = csv.writer(handle)
            writer.writerow(["section", "player_name", "metric", "value", "description"])
            writer.writerows(rows)
        return len(rows)
