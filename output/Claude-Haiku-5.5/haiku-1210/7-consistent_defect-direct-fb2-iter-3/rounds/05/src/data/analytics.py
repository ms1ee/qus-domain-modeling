"""Data analysis center: activity ranking, win rates, opening heatmap,
move sequence mining and CSV export."""
import bisect
import csv
import time
from collections import Counter

SECONDS_PER_DAY = 86400
GOMOKU_SIZE = 15
HEAT_RAMP = " .:-=+*#%@"
COL_LETTERS = "ABCDEFGHIJKLMNO"


def opponent_level(battle_count):
    """Classify an opponent by how many finished battles they have played."""
    if battle_count < 5:
        return "Novice(0-4)"
    if battle_count < 20:
        return "Intermediate(5-19)"
    return "Expert(20+)"


def cell_label(row, col):
    return "%s%d" % (COL_LETTERS[col], row + 1)


def render_heatmap(counts):
    """Render a 2D count matrix as an ASCII heatmap."""
    size = len(counts)
    max_value = max((max(row) for row in counts), default=0)
    lines = ["   " + " ".join(COL_LETTERS[c] for c in range(size))]
    for r in range(size):
        cells = []
        for c in range(size):
            value = counts[r][c]
            if value == 0 or max_value == 0:
                ch = HEAT_RAMP[0]
            else:
                idx = int(round(value / max_value * (len(HEAT_RAMP) - 1)))
                ch = HEAT_RAMP[max(1, idx)]
            cells.append(ch)
        lines.append("%2d %s" % (r + 1, " ".join(cells)))
    lines.append("Legend: ' ' = 0 moves, '@' = most played point (max=%d)" % max_value)
    return "\n".join(lines)


def _is_result_recorded(game):
    """A battle counts as completed when it is finished or has a recorded winner."""
    return game["status"] == "finished" or game["winner_id"] is not None


def _pid(value):
    """Accept either a player ID or a Player-like object with a player_id attribute."""
    if hasattr(value, "player_id"):
        return int(value.player_id)
    return int(value)


class AnalyticsCenter:
    def __init__(self, db_manager):
        self.db = db_manager

    # ------------------------------------------------------------- helpers
    def _names(self):
        return {r["player_id"]: r["name"] for r in self.db.list_player_rows()}

    def _name_of(self, player_id, names=None):
        names = names if names is not None else self._names()
        return names.get(player_id, "Player#%s" % player_id)

    def _completed_for_player(self, player_id, game_type=None, since=None):
        pid = _pid(player_id)
        games = self.db.list_games(game_type=game_type, since=since)
        return [
            g for g in games
            if _is_result_recorded(g)
            and pid in (g["player1_id"], g["player2_id"])
        ]

    def _battle_counts(self):
        counts = Counter()
        for g in self.db.list_games():
            if _is_result_recorded(g):
                counts[g["player1_id"]] += 1
                counts[g["player2_id"]] += 1
        return counts

    # ------------------------------------------------------ activity ranking
    def get_activity_ranking(self, days=7):
        """Sliding-window battle frequency ranking over the last `days` days.

        Battle start times are sorted; the window [now - days, now] is located
        with binary search and each battle inside it is counted for both
        participants (Frequency metric of RFM). Only players with at least one
        battle in the window are listed. Ties are ordered by player ID
        (creation order).
        Returns list of (player name, battle count) sorted by count desc.
        """
        now = time.time()
        window_start = now - days * SECONDS_PER_DAY
        games = self.db.list_games(since=window_start)
        times = [g["start_time"] for g in games]
        left = bisect.bisect_left(times, window_start)
        counts = Counter()
        for game in games[left:]:
            if game["start_time"] > now:
                continue
            counts[game["player1_id"]] += 1
            counts[game["player2_id"]] += 1
        names = self._names()
        ordered = sorted(
            ((pid, n) for pid, n in counts.items() if n > 0),
            key=lambda item: (-item[1], item[0]),
        )
        return [(self._name_of(pid, names), n) for pid, n in ordered]

    # ------------------------------------------------------------ win rates
    def get_win_rate(self, player_id, game_type=None):
        pid = _pid(player_id)
        games = self._completed_for_player(pid, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == pid)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Return {period_key: win_rate}; period is 'weekly' or 'monthly'."""
        pid = _pid(player_id)
        if period == "weekly":
            fmt = "%G-W%V"
        elif period == "monthly":
            fmt = "%Y-%m"
        else:
            raise ValueError("period must be 'weekly' or 'monthly'")
        buckets = {}
        for g in self._completed_for_player(pid, game_type):
            ts = g["end_time"] or g["start_time"]
            key = time.strftime(fmt, time.localtime(ts))
            wins, total = buckets.get(key, (0, 0))
            buckets[key] = (wins + (1 if g["winner_id"] == pid else 0), total + 1)
        return {k: w / t for k, (w, t) in sorted(buckets.items())}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return {opponent level label: win_rate}."""
        pid = _pid(player_id)
        battle_counts = self._battle_counts()
        buckets = {}
        for g in self._completed_for_player(pid, game_type):
            opponent = g["player2_id"] if g["player1_id"] == pid else g["player1_id"]
            level = opponent_level(battle_counts.get(opponent, 0))
            wins, total = buckets.get(level, (0, 0))
            buckets[level] = (wins + (1 if g["winner_id"] == pid else 0), total + 1)
        return {k: w / t for k, (w, t) in buckets.items()}

    # ------------------------------------------------- behaviour analysis
    def get_opening_heatmap(self):
        """Count how many times each Gomoku point was played across all games."""
        grid = [[0] * GOMOKU_SIZE for _ in range(GOMOKU_SIZE)]
        for game in self.db.list_games(game_type="gomoku"):
            for token in game["move_sequence"].split():
                parts = token.split(",")
                if len(parts) < 2:
                    continue
                try:
                    row, col = int(parts[0]), int(parts[1])
                except ValueError:
                    continue
                if 0 <= row < GOMOKU_SIZE and 0 <= col < GOMOKU_SIZE:
                    grid[row][col] += 1
        return grid

    def get_frequent_sequences(self, length=2, min_support=2, top_n=10, game_type="gomoku"):
        """Mine frequent contiguous move patterns (GSP/SPMF-style n-grams).

        Support is the number of battles containing the pattern.
        Returns list of (pattern string, support) sorted by support desc.
        """
        if length < 1:
            raise ValueError("length must be >= 1")
        support = Counter()
        for game in self.db.list_games(game_type=game_type):
            cells = []
            for token in game["move_sequence"].split():
                parts = token.split(",")
                if len(parts) < 2:
                    continue
                try:
                    cells.append(cell_label(int(parts[0]), int(parts[1])))
                except (ValueError, IndexError):
                    continue
            seen = set()
            for i in range(len(cells) - length + 1):
                seen.add(tuple(cells[i:i + length]))
            support.update(seen)
        result = [
            (" > ".join(pattern), count)
            for pattern, count in support.items()
            if count >= min_support
        ]
        result.sort(key=lambda item: (-item[1], item[0]))
        return result[:top_n]

    # ------------------------------------------------------------ export
    def export_csv(self, filepath, days=7):
        """Export analysis results to CSV. Returns number of data rows written."""
        rows = [["section", "item", "value", "description"]]
        for name, count in self.get_activity_ranking(days):
            rows.append([
                "activity_ranking", name, count,
                "Battles in the last %d days (sliding window frequency)" % days,
            ])
        for player in self.db.list_player_rows():
            pid, name = player["player_id"], player["name"]
            rows.append([
                "win_rate_overall", name, "%.4f" % self.get_win_rate(pid),
                "Wins divided by completed battles (all game types)",
            ])
            for gt in ("gomoku", "xiangqi"):
                rows.append([
                    "win_rate_%s" % gt, name, "%.4f" % self.get_win_rate(pid, gt),
                    "Win rate for game type %s" % gt,
                ])
            for key, rate in self.get_win_rate_by_period(pid, "weekly").items():
                rows.append([
                    "win_rate_weekly", "%s:%s" % (name, key), "%.4f" % rate,
                    "Win rate in ISO week",
                ])
            for key, rate in self.get_win_rate_by_period(pid, "monthly").items():
                rows.append([
                    "win_rate_monthly", "%s:%s" % (name, key), "%.4f" % rate,
                    "Win rate in calendar month",
                ])
            for level, rate in self.get_win_rate_by_opponent_level(pid).items():
                rows.append([
                    "win_rate_opponent_level", "%s:%s" % (name, level), "%.4f" % rate,
                    "Win rate against opponents of the given experience level",
                ])
        heatmap = self.get_opening_heatmap()
        for r in range(GOMOKU_SIZE):
            for c in range(GOMOKU_SIZE):
                if heatmap[r][c] > 0:
                    rows.append([
                        "opening_heatmap", cell_label(r, c), heatmap[r][c],
                        "Number of times this Gomoku point was played",
                    ])
        for pattern, support in self.get_frequent_sequences():
            rows.append([
                "frequent_sequence", pattern, support,
                "Number of battles containing this 2-move contiguous pattern",
            ])
        with open(filepath, "w", newline="", encoding="utf-8") as handle:
            csv.writer(handle).writerows(rows)
        return len(rows) - 1
