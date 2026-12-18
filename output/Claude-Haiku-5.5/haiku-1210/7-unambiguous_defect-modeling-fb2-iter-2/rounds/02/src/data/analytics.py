"""Data analysis center: activity ranking, win rates, sequence mining, heatmaps, CSV export."""

import bisect
import collections
import csv
import datetime
import time
from dataclasses import dataclass

from game.notation import (
    BOARD_SHAPES,
    GOMOKU_COLUMNS,
    XIANGQI_FILES,
    parse_gomoku_position,
    parse_xiangqi_move,
)

SECONDS_PER_DAY = 86400
ACTIVITY_WINDOW_DAYS = 7
OPENING_MOVE_LIMIT = 10
MAX_PATTERN_LENGTH = 4
HEAT_SYMBOLS = " .:-=+*#%@"
STRONG_THRESHOLD = 0.6
INTERMEDIATE_THRESHOLD = 0.4
MIN_RATED_GAMES = 3


@dataclass
class WinRateStatistic:
    game_type: str
    period_type: str
    period_start: datetime.date
    opponent_level: str
    wins: int
    total_games: int
    win_rate: float


@dataclass
class ActivityRanking:
    rank: int
    battle_count_7_days: int
    window_start: datetime.date
    window_end: datetime.date


@dataclass
class SequencePattern:
    sequence: str
    support: int


@dataclass
class OpeningHeatmap:
    game_type: str
    generated_at: datetime.datetime
    ascii_output: str


def prefixspan(sequences, min_support, max_length=MAX_PATTERN_LENGTH):
    """Mine frequent (not necessarily contiguous) subsequences with PrefixSpan.

    Returns a list of (tuple_of_items, support) pairs.
    """
    results = []
    initial = [(index, 0) for index in range(len(sequences))]
    _prefixspan_recurse([], initial, sequences, min_support, max_length, results)
    return results


def _prefixspan_recurse(prefix, projected, sequences, min_support, max_length, results):
    counts = collections.Counter()
    for seq_index, start in projected:
        counts.update(set(sequences[seq_index][start:]))
    for item in sorted(counts):
        support = counts[item]
        if support < min_support:
            continue
        new_prefix = prefix + [item]
        results.append((tuple(new_prefix), support))
        if len(new_prefix) >= max_length:
            continue
        new_projected = []
        for seq_index, start in projected:
            sequence = sequences[seq_index]
            for pos in range(start, len(sequence)):
                if sequence[pos] == item:
                    new_projected.append((seq_index, pos + 1))
                    break
        _prefixspan_recurse(new_prefix, new_projected, sequences, min_support, max_length, results)


def _period_start(day, period_type):
    if period_type == "monthly":
        return day.replace(day=1)
    return day - datetime.timedelta(days=day.weekday())


def _symbol_for(count, peak):
    if count <= 0 or peak <= 0:
        return HEAT_SYMBOLS[0]
    index = max(1, round(count / peak * (len(HEAT_SYMBOLS) - 1)))
    return HEAT_SYMBOLS[min(index, len(HEAT_SYMBOLS) - 1)]


def render_heatmap(game_type, counts):
    """Render a density grid as ASCII art."""
    rows = len(counts)
    cols = len(counts[0]) if rows else 0
    peak = max((max(row) for row in counts), default=0)
    if game_type == "gomoku":
        column_labels = list(GOMOKU_COLUMNS)
        row_order = list(range(rows - 1, -1, -1))
        row_label = lambda r: f"{r + 1:>2}"  # noqa: E731
    else:
        column_labels = list(XIANGQI_FILES)
        row_order = list(range(rows))
        row_label = lambda r: f"{r:>2}"  # noqa: E731

    lines = [
        f"Opening Heatmap [{game_type}] first {OPENING_MOVE_LIMIT} moves (peak = {peak})",
        "   " + "".join(f"{label:<2}" for label in column_labels[:cols]),
    ]
    for r in row_order:
        cells = "".join(_symbol_for(counts[r][c], peak) * 2 for c in range(cols))
        lines.append(f"{row_label(r)} {cells}".rstrip())
    lines.append("Legend: ' ' = 0 ... '@' = peak density")
    return "\n".join(lines)


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    # ------------------------------------------------------------------ helpers
    def _player_names(self):
        return {row["player_id"]: row["name"] for row in self.db_manager.list_players()}

    def _finished_games(self, game_type=None):
        return self.db_manager.get_finished_games(game_type)

    def _activity_counts(self, days, now=None):
        """Sliding window over game start times; returns [(player_id, count)] sorted desc."""
        if now is None:
            now = time.time()
        cutoff = now - days * SECONDS_PER_DAY
        timelines = collections.defaultdict(list)
        for game in self.db_manager.list_games():
            start = game["start_time"]
            if start is None or start > now:
                continue
            timelines[game["player1_id"]].append(start)
            timelines[game["player2_id"]].append(start)
        counts = {}
        for player_id, stamps in timelines.items():
            stamps.sort()
            counts[player_id] = len(stamps) - bisect.bisect_left(stamps, cutoff)
        names = self._player_names()
        for player_id in names:
            counts.setdefault(player_id, 0)
        return sorted(counts.items(), key=lambda kv: (-kv[1], names.get(kv[0], kv[0])))

    def _opponent_levels(self, game_type=None):
        stats = collections.defaultdict(lambda: [0, 0])
        for game in self._finished_games(game_type):
            for player_id in (game["player1_id"], game["player2_id"]):
                stats[player_id][1] += 1
                if game["winner_id"] == player_id:
                    stats[player_id][0] += 1
        levels = {}
        for player_id, (wins, total) in stats.items():
            if total < MIN_RATED_GAMES:
                levels[player_id] = "unrated"
                continue
            rate = wins / total
            if rate >= STRONG_THRESHOLD:
                levels[player_id] = "strong"
            elif rate >= INTERMEDIATE_THRESHOLD:
                levels[player_id] = "intermediate"
            else:
                levels[player_id] = "weak"
        return levels

    @staticmethod
    def _destination(game_type, notation):
        if game_type == "gomoku":
            return parse_gomoku_position(notation)
        parsed = parse_xiangqi_move(notation)
        if parsed is None:
            return None
        return parsed[2], parsed[3]

    # ------------------------------------------------------------------ activity
    def get_activity_ranking(self, days=ACTIVITY_WINDOW_DAYS):
        """Return [(player name, battle count)] for the last `days` days, most active first."""
        names = self._player_names()
        return [(names.get(pid, pid), count) for pid, count in self._activity_counts(days)]

    def get_activity_ranking_details(self, days=ACTIVITY_WINDOW_DAYS):
        now = time.time()
        window_end = datetime.date.fromtimestamp(now)
        window_start = datetime.date.fromtimestamp(now - days * SECONDS_PER_DAY)
        return [
            ActivityRanking(rank + 1, count, window_start, window_end)
            for rank, (_, count) in enumerate(self._activity_counts(days, now))
        ]

    # ------------------------------------------------------------------ win rate
    def get_win_rate(self, player_id, game_type=None):
        games = [
            g for g in self._finished_games(game_type)
            if player_id in (g["player1_id"], g["player2_id"])
        ]
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_statistics(self, player_id, game_type=None, period_type="weekly"):
        """Win rate grouped by game type, weekly/monthly period and opponent level."""
        if period_type not in ("weekly", "monthly"):
            raise ValueError("period_type must be 'weekly' or 'monthly'")
        levels = self._opponent_levels(game_type)
        buckets = {}
        for game in self._finished_games(game_type):
            if player_id not in (game["player1_id"], game["player2_id"]):
                continue
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            level = levels.get(opponent, "unrated")
            timestamp = game["end_time"] or game["start_time"]
            day = datetime.date.fromtimestamp(timestamp)
            key = (game["game_type"], _period_start(day, period_type), level)
            bucket = buckets.setdefault(key, [0, 0])
            bucket[1] += 1
            if game["winner_id"] == player_id:
                bucket[0] += 1
        statistics = []
        for (g_type, start, level), (wins, total) in sorted(
            buckets.items(), key=lambda kv: (kv[0][1], kv[0][0], kv[0][2])
        ):
            statistics.append(WinRateStatistic(
                game_type=g_type,
                period_type=period_type,
                period_start=start,
                opponent_level=level,
                wins=wins,
                total_games=total,
                win_rate=round(wins / total, 4),
            ))
        return statistics

    # ------------------------------------------------------------------ behaviour
    def get_opening_patterns(self, game_type=None, min_support=2, top_n=20):
        """Mine high-frequency opening move sequences with PrefixSpan."""
        sequences = []
        for game in self.db_manager.list_games(game_type=game_type):
            moves = game["move_sequence"].split()[:OPENING_MOVE_LIMIT]
            if moves:
                sequences.append(moves)
        if not sequences:
            return []
        raw = prefixspan(sequences, max(1, int(min_support)), MAX_PATTERN_LENGTH)
        patterns = [SequencePattern(" ".join(seq), support) for seq, support in raw]
        patterns.sort(key=lambda p: (-p.support, -len(p.sequence.split()), p.sequence))
        return patterns[:top_n]

    def generate_opening_heatmap(self, game_type):
        if game_type not in BOARD_SHAPES:
            raise ValueError(f"unknown game type: {game_type}")
        rows, cols = BOARD_SHAPES[game_type]
        counts = [[0] * cols for _ in range(rows)]
        for game in self.db_manager.list_games(game_type=game_type):
            for notation in game["move_sequence"].split()[:OPENING_MOVE_LIMIT]:
                cell = self._destination(game_type, notation)
                if cell is not None and 0 <= cell[0] < rows and 0 <= cell[1] < cols:
                    counts[cell[0]][cell[1]] += 1
        return OpeningHeatmap(
            game_type=game_type,
            generated_at=datetime.datetime.now(),
            ascii_output=render_heatmap(game_type, counts),
        )

    # ------------------------------------------------------------------ export
    def export_csv(self, filepath, headers, rows, descriptions=None):
        """Write rows to CSV preceded by a field description header block."""
        descriptions = descriptions or {}
        with open(filepath, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["# FIELD DESCRIPTIONS"])
            writer.writerow(["field", "description"])
            for header in headers:
                writer.writerow([header, descriptions.get(header, "")])
            writer.writerow([])
            writer.writerow(headers)
            writer.writerows(rows)
        return filepath
