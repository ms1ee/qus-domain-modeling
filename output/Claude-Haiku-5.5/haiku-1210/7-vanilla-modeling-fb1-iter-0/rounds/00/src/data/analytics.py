"""Data analysis center: activity ranking, win rates, sequence pattern mining,
opening heatmaps and CSV export."""

import csv
import datetime
import math
import time
from collections import Counter
from dataclasses import dataclass

SECONDS_PER_DAY = 86400
GOMOKU_SIZE = 15
GOMOKU_COLUMNS = "ABCDEFGHIJKLMNO"
XIANGQI_ROWS = 10
XIANGQI_COLS = 9
HEAT_SHADES = " .:-=+*#%@"


@dataclass
class MoveSequencePattern:
    sequence: str
    support: float
    frequency: int


def opponent_level(finished_games):
    """Classify an opponent by the number of finished battles they have played."""
    if finished_games < 5:
        return "novice"
    if finished_games < 20:
        return "intermediate"
    return "expert"


def mine_frequent_sequences(sequences, min_length=2, max_length=3, min_support=0.2):
    """Mine frequent contiguous move subsequences.

    Each game contributes a pattern at most once (support = games containing
    the pattern / total games). This is an in-process implementation of
    sequential pattern mining, since SPMF is a Java library and only the
    standard library is available.
    """
    total = len(sequences)
    if total == 0:
        return []
    counter = Counter()
    for seq in sequences:
        grams = set()
        for length in range(min_length, max_length + 1):
            for start in range(0, len(seq) - length + 1):
                grams.add(tuple(seq[start:start + length]))
        counter.update(grams)
    patterns = []
    for gram, freq in counter.items():
        support = freq / total
        if support >= min_support:
            patterns.append(MoveSequencePattern(" ".join(gram), round(support, 4), freq))
    patterns.sort(key=lambda p: (-p.frequency, -len(p.sequence.split()), p.sequence))
    return patterns


def parse_gomoku_token(token):
    """Convert a token such as 'H8' into a 0-based (row, col) pair."""
    text = token.strip().upper()
    if len(text) < 2 or text[0] not in GOMOKU_COLUMNS or not text[1:].isdigit():
        return None
    row = int(text[1:]) - 1
    if not 0 <= row < GOMOKU_SIZE:
        return None
    return row, GOMOKU_COLUMNS.index(text[0])


def parse_xiangqi_from_square(token):
    """Convert a token such as '6,4>5,4' into the from-square (row, col)."""
    head = token.split(">")[0]
    parts = head.split(",")
    if len(parts) != 2 or not all(p.isdigit() for p in parts):
        return None
    row, col = int(parts[0]), int(parts[1])
    if not (0 <= row < XIANGQI_ROWS and 0 <= col < XIANGQI_COLS):
        return None
    return row, col


def render_heatmap(grid, row_labels, col_labels, title):
    """Render a count grid as an ASCII heatmap."""
    peak = max((max(row) for row in grid), default=0)
    lines = [title, f"Peak count: {peak}  (legend: ' ' = 0 ... '@' = peak)"]
    lines.append("    " + " ".join(col_labels))
    for label, row in zip(row_labels, grid):
        cells = []
        for value in row:
            if value <= 0 or peak == 0:
                cells.append(" ")
            else:
                idx = math.ceil((len(HEAT_SHADES) - 1) * value / peak)
                idx = min(len(HEAT_SHADES) - 1, max(1, idx))
                cells.append(HEAT_SHADES[idx])
        lines.append(f"{label:>3} " + " ".join(cells))
    return "\n".join(lines)


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager):
        self.db = db_manager

    def _player_names(self):
        return {r["player_id"]: r["name"]
                for r in self.db.query("SELECT player_id, name FROM players")}

    def _finished_games(self, player_id=None, game_type=None):
        sql = "SELECT * FROM games WHERE status = 'finished'"
        params = []
        if player_id is not None:
            sql += " AND (player1_id = ? OR player2_id = ?)"
            params.extend([player_id, player_id])
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        sql += " ORDER BY start_time"
        return self.db.query(sql, params)

    # ----- activity ------------------------------------------------------
    def get_activity_ranking(self, days=7, now=None):
        """Rank players by battles started within the last `days` days.

        Uses a two-pointer sliding window over battle start times: the right
        pointer admits battles, the left pointer evicts battles that fall
        before the window start. Returns a list of (player name, battle count)
        sorted by count descending.
        """
        now = time.time() if now is None else now
        window_start = now - days * SECONDS_PER_DAY
        events = [
            (r["start_time"], r["player1_id"], r["player2_id"])
            for r in self.db.query(
                "SELECT start_time, player1_id, player2_id FROM games "
                "WHERE start_time <= ? ORDER BY start_time", (now,))
        ]
        counts = Counter()
        left = 0
        for right in range(len(events)):
            _, p1, p2 = events[right]
            counts[p1] += 1
            counts[p2] += 1
            while left <= right and events[left][0] < window_start:
                _, lp1, lp2 = events[left]
                counts[lp1] -= 1
                counts[lp2] -= 1
                left += 1
        names = self._player_names()
        ranking = [(names.get(pid, pid), cnt) for pid, cnt in counts.items() if cnt > 0]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----------------------------------------------------
    def get_win_rate(self, player_id, game_type=None):
        rows = self._finished_games(player_id, game_type)
        if not rows:
            return 0.0
        wins = sum(1 for r in rows if r["winner_id"] == player_id)
        return round(wins / len(rows), 4)

    def get_win_rate_by_period(self, player_id, period_type="weekly", game_type=None):
        """Return a list of (period start ISO date, win rate) tuples."""
        if period_type not in ("weekly", "monthly"):
            raise ValueError("period_type must be 'weekly' or 'monthly'")
        buckets = {}
        for row in self._finished_games(player_id, game_type):
            day = datetime.date.fromtimestamp(row["start_time"])
            if period_type == "weekly":
                key = day - datetime.timedelta(days=day.weekday())
            else:
                key = day.replace(day=1)
            bucket = buckets.setdefault(key, [0, 0])
            bucket[1] += 1
            if row["winner_id"] == player_id:
                bucket[0] += 1
        return [(key.isoformat(), round(wins / total, 4))
                for key, (wins, total) in sorted(buckets.items())]

    def _count_finished_for(self, player_id, cache):
        if player_id not in cache:
            cache[player_id] = self.db.query(
                "SELECT COUNT(*) AS n FROM games WHERE status = 'finished' "
                "AND (player1_id = ? OR player2_id = ?)", (player_id, player_id))[0]["n"]
        return cache[player_id]

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return a dict mapping opponent level -> win rate."""
        cache = {}
        buckets = {}
        for row in self._finished_games(player_id, game_type):
            opponent = row["player2_id"] if row["player1_id"] == player_id else row["player1_id"]
            level = opponent_level(self._count_finished_for(opponent, cache))
            bucket = buckets.setdefault(level, [0, 0])
            bucket[1] += 1
            if row["winner_id"] == player_id:
                bucket[0] += 1
        return {level: round(wins / total, 4) for level, (wins, total) in buckets.items()}

    # ----- behaviour analysis -------------------------------------------
    def get_move_patterns(self, game_type="gomoku", opening_moves=6,
                          min_length=2, max_length=3, min_support=0.2):
        rows = self._finished_games(game_type=game_type)
        sequences = [r["move_sequence"].split()[:opening_moves]
                     for r in rows if r["move_sequence"]]
        return mine_frequent_sequences(sequences, min_length, max_length, min_support)

    def get_opening_heatmap(self, game_type="gomoku", opening_moves=10):
        """Return an ASCII heatmap of the first `opening_moves` moves of finished games."""
        rows = self._finished_games(game_type=game_type)
        if game_type == "gomoku":
            grid = [[0] * GOMOKU_SIZE for _ in range(GOMOKU_SIZE)]
            for r in rows:
                for token in r["move_sequence"].split()[:opening_moves]:
                    pos = parse_gomoku_token(token)
                    if pos:
                        grid[pos[0]][pos[1]] += 1
            return render_heatmap(
                grid,
                [str(i + 1) for i in range(GOMOKU_SIZE)],
                list(GOMOKU_COLUMNS),
                "Gomoku opening heatmap (stone placement frequency)",
            )
        if game_type == "xiangqi":
            grid = [[0] * XIANGQI_COLS for _ in range(XIANGQI_ROWS)]
            for r in rows:
                for token in r["move_sequence"].split()[:opening_moves]:
                    pos = parse_xiangqi_from_square(token)
                    if pos:
                        grid[pos[0]][pos[1]] += 1
            return render_heatmap(
                grid,
                [str(i) for i in range(XIANGQI_ROWS)],
                list("abcdefghi"),
                "Xiangqi opening heatmap (from-square frequency)",
            )
        raise ValueError("unsupported game type")

    # ----- export --------------------------------------------------------
    def export_analysis_csv(self, file_path, days=7, game_type="gomoku"):
        """Export activity, win-rate and pattern results to a CSV file."""
        now = time.time()
        ranking = self.get_activity_ranking(days, now)
        names = self._player_names()
        patterns = self.get_move_patterns(game_type)
        with open(file_path, "w", newline="", encoding="utf-8") as handle:
            handle.write("# Battle data analysis export\n")
            handle.write("# Field descriptions:\n")
            handle.write("#   section: analysis category (activity_ranking, win_rate, move_pattern)\n")
            handle.write("#   label: rank number, period start date, opponent level or 'overall'\n")
            handle.write("#   subject: player name or move sequence\n")
            handle.write("#   metric: measured quantity (battle_count, win_rate, support)\n")
            handle.write("#   value: numeric result\n")
            handle.write("#   description: additional explanation\n")
            writer = csv.writer(handle)
            writer.writerow(["section", "label", "subject", "metric", "value", "description"])
            for rank, (name, count) in enumerate(ranking, 1):
                writer.writerow(["activity_ranking", rank, name, "battle_count", count,
                                 f"battles in last {days} days"])
            scope = game_type or "all"
            for pid, name in names.items():
                writer.writerow(["win_rate", "overall", name, "win_rate",
                                 self.get_win_rate(pid, game_type),
                                 f"game_type={scope}"])
                for period_start, rate in self.get_win_rate_by_period(pid, "weekly", game_type):
                    writer.writerow(["win_rate", period_start, name, "weekly_win_rate", rate,
                                     "week starting (Monday)"])
                for period_start, rate in self.get_win_rate_by_period(pid, "monthly", game_type):
                    writer.writerow(["win_rate", period_start, name, "monthly_win_rate", rate,
                                     "month starting"])
                for level, rate in self.get_win_rate_by_opponent_level(pid, game_type).items():
                    writer.writerow(["win_rate", level, name, "win_rate_vs_level", rate,
                                     "opponent level"])
            for pattern in patterns:
                writer.writerow(["move_pattern", "opening", pattern.sequence, "support",
                                 pattern.support, f"frequency={pattern.frequency}"])
        return file_path
