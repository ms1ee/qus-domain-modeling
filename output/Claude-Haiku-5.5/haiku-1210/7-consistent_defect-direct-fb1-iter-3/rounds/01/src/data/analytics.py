"""Analytics center: activity ranking, win rates, sequence mining, heatmaps, CSV export."""

import csv
import time
from collections import Counter, defaultdict, deque

from data.database import GAME_TYPES

SECONDS_PER_DAY = 86400
HEATMAP_SHADES = " .:-=+*#%@"
BOARD_SIZES = {"gomoku": (15, 15), "xiangqi": (10, 9)}


def parse_move_token(game_type, token):
    """Parse a stored move token.

    gomoku token: "row,col" -> ((row, col),)
    xiangqi token: "fr,fc>tr,tc" -> ((fr, fc), (tr, tc))
    Returns None when the token is malformed.
    """
    try:
        if game_type == "gomoku":
            row_text, col_text = token.split(",")
            return ((int(row_text), int(col_text)),)
        if game_type == "xiangqi":
            source, target = token.split(">")
            fr_text, fc_text = source.split(",")
            tr_text, tc_text = target.split(",")
            return ((int(fr_text), int(fc_text)), (int(tr_text), int(tc_text)))
    except ValueError:
        return None
    return None


def split_moves(text):
    return [token for token in (text or "").split(";") if token]


class AnalyticsCenter:
    """Computes statistics over stored battle records."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    def _names(self):
        return {row["player_id"]: row["name"] for row in self.db_manager.list_players()}

    def _participated(self, player_id, game_type=None):
        return [
            game for game in self.db_manager.list_finished_games(game_type)
            if player_id in (game["player1_id"], game["player2_id"])
        ]

    # ----- activity -------------------------------------------------------

    def get_activity_ranking(self, days=7, now=None):
        """Battle counts per player within a sliding window of `days` days.

        Returns a list of (player name, battle count) sorted by count descending.
        """
        now = time.time() if now is None else now
        window = days * SECONDS_PER_DAY
        cutoff = now - window
        events = sorted(
            (game["start_time"], game["player1_id"], game["player2_id"])
            for game in self.db_manager.list_games_since(cutoff)
            if game["start_time"] <= now
        )
        names = self._names()
        counts = Counter()
        window_events = deque()
        for ts, player1, player2 in events:
            window_events.append((ts, player1, player2))
            counts[player1] += 1
            counts[player2] += 1
            while window_events and window_events[0][0] < ts - window:
                _, old1, old2 = window_events.popleft()
                counts[old1] -= 1
                counts[old2] -= 1
        ranking = [
            (names.get(pid, "Player %s" % pid), count)
            for pid, count in counts.items() if count > 0
        ]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates ------------------------------------------------------

    def get_win_rate(self, player_id, game_type=None):
        games = self._participated(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for game in games if game["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="monthly", game_type=None):
        """Return {period_key: win_rate}; period is 'weekly' or 'monthly'."""
        formats = {"weekly": "%Y-W%W", "monthly": "%Y-%m"}
        if period not in formats:
            raise ValueError("period must be 'weekly' or 'monthly'")
        buckets = defaultdict(lambda: [0, 0])
        for game in self._participated(player_id, game_type):
            stamp = game["end_time"] or game["start_time"]
            key = time.strftime(formats[period], time.localtime(stamp))
            buckets[key][1] += 1
            if game["winner_id"] == player_id:
                buckets[key][0] += 1
        return {key: wins / total for key, (wins, total) in sorted(buckets.items())}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return {level: win_rate} where opponent level is 'strong', 'medium' or 'weak'.

        An opponent's level is derived from their own overall win rate.
        """
        buckets = defaultdict(lambda: [0, 0])
        for game in self._participated(player_id, game_type):
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            opponent_rate = self.get_win_rate(opponent, game_type)
            if opponent_rate >= 0.6:
                level = "strong"
            elif opponent_rate >= 0.4:
                level = "medium"
            else:
                level = "weak"
            buckets[level][1] += 1
            if game["winner_id"] == player_id:
                buckets[level][0] += 1
        return {level: wins / total for level, (wins, total) in buckets.items() if total}

    # ----- behaviour analysis --------------------------------------------

    def get_frequent_move_sequences(self, game_type="gomoku", min_length=2,
                                    max_length=3, min_support=2, top_k=10):
        """Mine frequent contiguous move subsequences (SPMF-style support counting).

        Each pattern is counted at most once per game. Returns a list of
        (pattern tuple, support) sorted by support descending.
        """
        if min_length < 1 or max_length < min_length:
            raise ValueError("invalid sequence length range")
        support = Counter()
        for game in self.db_manager.list_games(game_type=game_type):
            tokens = split_moves(game.get("move_sequence"))
            found = set()
            for length in range(min_length, max_length + 1):
                for start in range(len(tokens) - length + 1):
                    found.add(tuple(tokens[start:start + length]))
            support.update(found)
        frequent = [(pattern, count) for pattern, count in support.items() if count >= min_support]
        frequent.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return frequent[:top_k]

    def get_opening_heatmap(self, game_type="gomoku"):
        """Count how many times each board cell was played across all games."""
        if game_type not in BOARD_SIZES:
            raise ValueError("unsupported game type: %r" % (game_type,))
        rows, cols = BOARD_SIZES[game_type]
        grid = [[0] * cols for _ in range(rows)]
        for game in self.db_manager.list_games(game_type=game_type):
            for token in split_moves(game.get("move_sequence")):
                cells = parse_move_token(game_type, token)
                if not cells:
                    continue
                row, col = cells[-1]
                if 0 <= row < rows and 0 <= col < cols:
                    grid[row][col] += 1
        return grid

    @staticmethod
    def render_heatmap(grid, row_offset=1, col_labels="ABCDEFGHIJKLMNO"):
        """Render a count grid as an ASCII heatmap."""
        cols = len(grid[0]) if grid else 0
        max_value = max((max(row) for row in grid), default=0)
        levels = len(HEATMAP_SHADES)
        lines = ["    " + "".join("%-2s" % col_labels[c] for c in range(cols))]
        for r, row in enumerate(grid):
            cells = []
            for value in row:
                if value <= 0 or max_value == 0:
                    shade = HEATMAP_SHADES[0]
                else:
                    index = min(levels - 1, 1 + int((value / max_value) * (levels - 2)))
                    shade = HEATMAP_SHADES[index]
                cells.append(shade * 2)
            lines.append("%3d " % (r + row_offset) + "".join(cells))
        lines.append("Legend: '%s' = 0 ... '%s' = max (%d)"
                     % (HEATMAP_SHADES[0], HEATMAP_SHADES[-1], max_value))
        return "\n".join(lines)

    # ----- export ---------------------------------------------------------

    def export_analysis_csv(self, path, days=7, now=None):
        """Export all analysis results to CSV. Returns the number of data rows written."""
        rows = []
        for name, count in self.get_activity_ranking(days, now):
            rows.append(("activity", name, count,
                         "Battles played by the player in the last %d days (sliding window)" % days))
        for pid, name in sorted(self._names().items()):
            for game_type in (None,) + GAME_TYPES:
                label = game_type or "all"
                rows.append(("win_rate", "%s|%s" % (name, label),
                             "%.4f" % self.get_win_rate(pid, game_type),
                             "Win rate = wins / finished battles (game type filter; 'all' = every type)"))
        for game_type in GAME_TYPES:
            for pattern, support in self.get_frequent_move_sequences(game_type):
                rows.append(("sequence", "%s:%s" % (game_type, " -> ".join(pattern)), support,
                             "Frequent contiguous move sequence; number of games containing it"))
            grid = self.get_opening_heatmap(game_type)
            for r, row in enumerate(grid):
                for c, value in enumerate(row):
                    if value:
                        rows.append(("heatmap", "%s:%d,%d" % (game_type, r, c), value,
                                     "Number of times a move was played at board cell (row,col)"))
        with open(path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["section", "key", "value", "description"])
            writer.writerows(rows)
        return len(rows)
