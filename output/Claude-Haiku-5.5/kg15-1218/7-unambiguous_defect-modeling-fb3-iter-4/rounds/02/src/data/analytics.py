"""Data analysis center: activity ranking, win-rate statistics, opening analysis and CSV export."""
import bisect
import csv
import os
import time
from collections import Counter, defaultdict
from datetime import datetime

SECONDS_PER_DAY = 86400
WEEKLY = "weekly"
MONTHLY = "monthly"
PERIOD_TYPES = (WEEKLY, MONTHLY)
OPPONENT_LEVELS = ("novice", "intermediate", "expert")
HEATMAP_SHADES = " .:-=+*#%@"
GAME_BOARDS = {"gomoku": (15, 15), "xiangqi": (10, 9)}
GOMOKU_COLUMNS = "ABCDEFGHIJKLMNO"
XIANGQI_COLUMNS = "abcdefghi"


def sliding_window_count(sorted_times, window_seconds, window_end):
    """Count timestamps inside the window (window_end - window_seconds, window_end].

    sorted_times must be sorted ascending; bisect gives O(log n) window boundaries,
    which is the sliding-window frequency count used for the 7-day ranking.
    """
    window_start = window_end - window_seconds
    lo = bisect.bisect_right(sorted_times, window_start)
    hi = bisect.bisect_right(sorted_times, window_end)
    return hi - lo


def opponent_level_of(total_games):
    if total_games < 5:
        return "novice"
    if total_games < 20:
        return "intermediate"
    return "expert"


def target_square(game_type, notation):
    """Return the (row, col) landing square of a stored move notation, or None."""
    if game_type == "gomoku":
        if len(notation) < 2 or notation[0].upper() not in GOMOKU_COLUMNS:
            return None
        try:
            row = int(notation[1:]) - 1
        except ValueError:
            return None
        if not 0 <= row < 15:
            return None
        return (row, GOMOKU_COLUMNS.index(notation[0].upper()))
    if game_type == "xiangqi":
        if len(notation) != 4 or not notation[3].isdigit():
            return None
        col = XIANGQI_COLUMNS.find(notation[2])
        row = int(notation[3])
        if col < 0 or not 0 <= row < 10:
            return None
        return (row, col)
    return None


def _period_key(timestamp, period_type):
    dt = datetime.fromtimestamp(timestamp)
    if period_type == WEEKLY:
        iso = dt.isocalendar()
        return f"{iso[0]}-W{iso[1]:02d}"
    return dt.strftime("%Y-%m")


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager):
        self.db = db_manager

    def _games(self, game_type=None, finished_only=False):
        sql = "SELECT * FROM games WHERE 1=1"
        params = []
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        if finished_only:
            sql += " AND status = 'finished'"
        sql += " ORDER BY start_time ASC, game_id ASC"
        return self.db.query(sql, params)

    def _player_games(self, player_id, game_type=None):
        return [
            row for row in self._games(game_type, finished_only=True)
            if player_id in (row["player1_id"], row["player2_id"])
        ]

    def _player_names(self):
        return {row["player_id"]: row["name"]
                for row in self.db.query("SELECT player_id, name FROM players")}

    # ----- player activity -----
    def get_activity_ranking(self, days=7):
        """Return [(player name, battle count)] for battles in the last `days` days."""
        if days <= 0:
            return []
        now = time.time()
        timestamps = defaultdict(list)
        for row in self._games():
            timestamps[row["player1_id"]].append(row["start_time"])
            if row["player2_id"] != row["player1_id"]:
                timestamps[row["player2_id"]].append(row["start_time"])
        names = self._player_names()
        ranking = []
        for pid, times in timestamps.items():
            times.sort()
            count = sliding_window_count(times, days * SECONDS_PER_DAY, now)
            if count > 0:
                ranking.append((names.get(pid, pid), count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----
    def get_win_rate(self, player_id, game_type=None):
        games = self._player_games(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, game_type=None, period_type=WEEKLY):
        if period_type not in PERIOD_TYPES:
            raise ValueError(f"unsupported period type: {period_type}")
        totals = Counter()
        wins = Counter()
        for row in self._player_games(player_id, game_type):
            key = _period_key(row["start_time"], period_type)
            totals[key] += 1
            if row["winner_id"] == player_id:
                wins[key] += 1
        return {key: wins[key] / totals[key] for key in sorted(totals)}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        totals = Counter()
        for row in self._games(finished_only=True):
            totals[row["player1_id"]] += 1
            totals[row["player2_id"]] += 1
        results = {level: [0, 0] for level in OPPONENT_LEVELS}
        for row in self._player_games(player_id, game_type):
            opponent = row["player2_id"] if row["player1_id"] == player_id else row["player1_id"]
            level = opponent_level_of(totals[opponent])
            results[level][1] += 1
            if row["winner_id"] == player_id:
                results[level][0] += 1
        return {level: (wins / games if games else 0.0)
                for level, (wins, games) in results.items()}

    # ----- opening analysis -----
    def build_opening_heatmap(self, game_type, depth=6):
        """Return an ASCII heatmap of landing squares in the first `depth` moves."""
        if game_type not in GAME_BOARDS:
            raise ValueError(f"unsupported game type: {game_type}")
        rows, cols = GAME_BOARDS[game_type]
        counts = [[0] * cols for _ in range(rows)]
        for row in self._games(game_type, finished_only=True):
            for notation in row["move_sequence"].split()[:depth]:
                square = target_square(game_type, notation)
                if square is not None:
                    counts[square[0]][square[1]] += 1
        peak = max(max(line) for line in counts)
        letters = GOMOKU_COLUMNS if game_type == "gomoku" else XIANGQI_COLUMNS
        shades = HEATMAP_SHADES
        lines = [f"Opening heatmap ({game_type}), first {depth} moves, peak={peak}",
                 "    " + " ".join(letters[:cols])]
        for r in range(rows):
            label = r + 1 if game_type == "gomoku" else r
            cells = []
            for c in range(cols):
                value = counts[r][c]
                if peak == 0 or value == 0:
                    cells.append(shades[0])
                else:
                    cells.append(shades[1 + value * (len(shades) - 2) // peak])
            lines.append(f"{label:>3} " + " ".join(cells))
        lines.append("Legend: ' ' = none, '@' = most frequent")
        return "\n".join(lines)

    def mine_opening_sequences(self, game_type, depth=6, min_support=2, max_length=3):
        """Mine frequent contiguous move sequences in openings.

        Uses a pattern-growth style support count: each battle contributes at most once
        per distinct sub-sequence (length 2..max_length) found in its first `depth` moves.
        Returns a list of (sequence, support) sorted by support descending.
        """
        support = Counter()
        for row in self._games(game_type, finished_only=True):
            tokens = row["move_sequence"].split()[:depth]
            seen = set()
            for length in range(2, max_length + 1):
                for start in range(len(tokens) - length + 1):
                    seen.add(" ".join(tokens[start:start + length]))
            support.update(seen)
        patterns = [(seq, sup) for seq, sup in support.items() if sup >= min_support]
        patterns.sort(key=lambda item: (-item[1], -len(item[0].split()), item[0]))
        return patterns

    # ----- export -----
    def export_analysis_csv(self, file_path, game_type=None):
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        with open(file_path, "w", newline="", encoding="utf-8") as fh:
            fh.write("# Field descriptions: section = analysis category; key = subject "
                     "(rank/player/sequence); value = metric value; "
                     "description = meaning of the metric\n")
            writer = csv.writer(fh)
            writer.writerow(["section", "key", "value", "description"])
            for rank, (name, count) in enumerate(self.get_activity_ranking(7), 1):
                writer.writerow(["activity_ranking_7d", f"{rank}. {name}", count,
                                 "number of battles in the last 7 days"])
            suffix = f" ({game_type})" if game_type else ""
            for pid, name in self._player_names().items():
                rate = self.get_win_rate(pid, game_type)
                writer.writerow(["win_rate", name, f"{rate:.4f}",
                                 f"win rate of finished battles{suffix}"])
            types = [game_type] if game_type else list(GAME_BOARDS)
            for gt in types:
                for seq, sup in self.mine_opening_sequences(gt)[:50]:
                    writer.writerow([f"opening_sequence_{gt}", seq, sup,
                                     "support: number of battles containing this opening sequence"])
        return file_path
