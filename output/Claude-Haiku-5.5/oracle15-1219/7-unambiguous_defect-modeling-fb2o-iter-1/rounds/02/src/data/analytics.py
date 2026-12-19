"""Data analysis center: activity ranking, win rates, sequence mining, heatmaps and CSV export."""

import bisect
import csv
import os
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from game.move_codec import (
    COL_LETTERS_GOMOKU,
    COL_LETTERS_XIANGQI,
    GOMOKU_SIZE,
    XIANGQI_COLS,
    XIANGQI_ROWS,
    parse_gomoku_token,
    parse_xiangqi_token,
)

SECONDS_PER_DAY = 86400
GAME_TYPES = ("gomoku", "xiangqi")
HEATMAP_SHADES = " .:-=+*#%@"
NOVICE_LIMIT = 5          # fewer than 5 finished battles -> novice
INTERMEDIATE_LIMIT = 20   # fewer than 20 -> intermediate, otherwise expert


@dataclass
class FrequencyRanking:
    window_days: int
    battle_count: int
    rank: int
    player_id: str
    player_name: str


@dataclass
class WinRateStatistic:
    player_id: str
    game_type: str
    period_type: str
    period_start: date
    opponent_level: str
    win_rate: float
    total_games: int


@dataclass
class SequencePattern:
    sequence: str
    support: int


@dataclass
class OpeningHeatmap:
    game_type: str
    ascii_output: str
    generated_at: datetime


@dataclass
class ExportFile:
    file_path: str
    format: str
    includes_header: bool
    exported_at: datetime


def _period_start(day, period_type):
    if period_type == "week":
        return day - timedelta(days=day.weekday())
    return day.replace(day=1)


def _opponent_level(finished_count):
    if finished_count < NOVICE_LIMIT:
        return "novice"
    if finished_count < INTERMEDIATE_LIMIT:
        return "intermediate"
    return "expert"


def _board_dimensions(game_type):
    if game_type == "gomoku":
        return GOMOKU_SIZE, GOMOKU_SIZE
    return XIANGQI_ROWS, XIANGQI_COLS


def _token_cell(game_type, token):
    """Map a stored move token to a board cell used by the heatmap."""
    if game_type == "gomoku":
        return parse_gomoku_token(token)
    parsed = parse_xiangqi_token(token)
    if parsed is None:
        return None
    return parsed[2], parsed[3]


def _cell_label(game_type, row, col):
    if game_type == "gomoku":
        return f"{COL_LETTERS_GOMOKU[col]}{row + 1}"
    return f"{COL_LETTERS_XIANGQI[col]}{row}"


def render_heatmap(game_type, counts):
    """Render a count grid as an ASCII heatmap."""
    rows = len(counts)
    cols = len(counts[0]) if rows else 0
    max_count = max((max(line) for line in counts), default=0)
    letters = COL_LETTERS_GOMOKU if game_type == "gomoku" else COL_LETTERS_XIANGQI
    shades = len(HEATMAP_SHADES)

    lines = [f"Opening Heatmap [{game_type}]  max={max_count}"]
    lines.append("   " + "".join(f"{letters[c]:<2}" for c in range(cols)))
    for r in range(rows):
        label = f"{r + 1:>2} " if game_type == "gomoku" else f"{r:>2} "
        cells = []
        for c in range(cols):
            count = counts[r][c]
            if count == 0 or max_count == 0:
                char = HEATMAP_SHADES[0]
            else:
                index = 1 + min(shades - 2, int(count * (shades - 2) / max_count))
                char = HEATMAP_SHADES[index]
            cells.append(char + " ")
        lines.append(label + "".join(cells).rstrip())
    lines.append(f"Legend: ' '=0  '@'=max({max_count})  ramp='{HEATMAP_SHADES[1:]}'")
    return "\n".join(lines)


class AnalyticsCenter:
    """Computes analytics over stored battle records."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ----- player activity (sliding window frequency) -----
    def get_frequency_rankings(self, days=7, now=None):
        if days <= 0:
            raise ValueError("days must be positive")
        now = time.time() if now is None else now
        window_start = now - days * SECONDS_PER_DAY

        timelines = defaultdict(list)
        for game in self.db.list_games():
            start = float(game["start_time"])
            if start > now:
                continue
            timelines[game["player1_id"]].append(start)
            timelines[game["player2_id"]].append(start)

        names = self.db.get_player_names()
        counted = []
        for player_id, times in timelines.items():
            times.sort()
            low = bisect.bisect_left(times, window_start)
            high = bisect.bisect_right(times, now)
            count = high - low
            if count > 0:
                counted.append((player_id, count))

        counted.sort(key=lambda item: (-item[1], names.get(item[0], item[0])))
        rankings = []
        for index, (player_id, count) in enumerate(counted, start=1):
            rankings.append(FrequencyRanking(
                window_days=days,
                battle_count=count,
                rank=index,
                player_id=player_id,
                player_name=names.get(player_id, player_id),
            ))
        return rankings

    def get_activity_ranking(self, days=7):
        """Return [(player name, battle count)] for the last `days` days, most active first."""
        return [(item.player_name, item.battle_count) for item in self.get_frequency_rankings(days)]

    # ----- win rates -----
    def _finished_games_of(self, player_id, game_type=None):
        return [
            game for game in self.db.list_games(status="finished", game_type=game_type)
            if player_id in (game["player1_id"], game["player2_id"])
        ]

    def get_win_rate(self, player_id, game_type=None):
        games = self._finished_games_of(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for game in games if game["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_statistics(self, player_id, game_type=None, period_type="week"):
        if period_type not in ("week", "month"):
            raise ValueError("period_type must be 'week' or 'month'")
        finished = self.db.list_games(status="finished", game_type=game_type)

        played_counts = Counter()
        for game in finished:
            played_counts[game["player1_id"]] += 1
            played_counts[game["player2_id"]] += 1

        buckets = defaultdict(lambda: [0, 0])  # (game_type, period_start, level) -> [wins, total]
        for game in finished:
            p1, p2 = game["player1_id"], game["player2_id"]
            if player_id not in (p1, p2):
                continue
            opponent = p2 if player_id == p1 else p1
            period_start = _period_start(datetime.fromtimestamp(game["start_time"]).date(), period_type)
            level = _opponent_level(played_counts[opponent])
            key = (game["game_type"], period_start, level)
            buckets[key][1] += 1
            if game["winner_id"] == player_id:
                buckets[key][0] += 1

        statistics = []
        ordered = sorted(buckets.items(), key=lambda kv: (kv[0][1], kv[0][0], kv[0][2]))
        for (gtype, period_start, level), (wins, total) in ordered:
            statistics.append(WinRateStatistic(
                player_id=player_id,
                game_type=gtype,
                period_type=period_type,
                period_start=period_start,
                opponent_level=level,
                win_rate=wins / total if total else 0.0,
                total_games=total,
            ))
        return statistics

    # ----- behaviour analysis: sequence pattern mining -----
    def mine_sequence_patterns(self, game_type, prefix_len=6, min_length=2, max_length=3, min_support=2):
        """Mine frequent contiguous move subsequences from the opening phase (SPMF-style support counting)."""
        support = Counter()
        for game in self.db.list_games(status="finished", game_type=game_type):
            tokens = (game["move_sequence"] or "").split()[:prefix_len]
            seen = set()
            for length in range(min_length, max_length + 1):
                for start in range(len(tokens) - length + 1):
                    seen.add(tuple(tokens[start:start + length]))
            support.update(seen)

        patterns = [
            SequencePattern(sequence=" ".join(seq), support=count)
            for seq, count in support.items()
            if count >= min_support
        ]
        patterns.sort(key=lambda p: (-p.support, len(p.sequence), p.sequence))
        return patterns

    # ----- opening heatmap -----
    def count_opening_cells(self, game_type, prefix_len=10):
        rows, cols = _board_dimensions(game_type)
        counts = [[0] * cols for _ in range(rows)]
        for game in self.db.list_games(status="finished", game_type=game_type):
            for token in (game["move_sequence"] or "").split()[:prefix_len]:
                cell = _token_cell(game_type, token)
                if cell is not None:
                    r, c = cell
                    counts[r][c] += 1
        return counts

    def build_opening_heatmap(self, game_type, prefix_len=10):
        if game_type not in GAME_TYPES:
            raise ValueError("unsupported game type")
        counts = self.count_opening_cells(game_type, prefix_len)
        return OpeningHeatmap(
            game_type=game_type,
            ascii_output=render_heatmap(game_type, counts),
            generated_at=datetime.now(),
        )

    # ----- export -----
    def export_analysis_csv(self, file_path, days=7, period_type="month"):
        now = datetime.now()
        rows = []
        for item in self.get_frequency_rankings(days):
            rows.append(("activity_ranking", item.rank, item.player_name,
                         f"battles_in_last_{days}_days", item.battle_count))

        for player in self.db.list_players():
            for stat in self.get_win_rate_statistics(player["player_id"], None, period_type):
                metric = (f"{stat.game_type}|{stat.period_type}|{stat.period_start.isoformat()}|"
                          f"{stat.opponent_level}|games={stat.total_games}")
                rows.append(("win_rate", "", player["name"], metric, f"{stat.win_rate:.4f}"))

        for game_type in GAME_TYPES:
            for pattern in self.mine_sequence_patterns(game_type):
                rows.append(("sequence_pattern", "", game_type, pattern.sequence, pattern.support))
            counts = self.count_opening_cells(game_type)
            for r, line in enumerate(counts):
                for c, count in enumerate(line):
                    if count > 0:
                        rows.append(("opening_heatmap", "", game_type,
                                     _cell_label(game_type, r, c), count))

        header_lines = [
            "# Battle analysis export",
            f"# exported_at: {now.isoformat(timespec='seconds')}",
            "# Field description:",
            "#   section: analysis category (activity_ranking / win_rate / sequence_pattern / opening_heatmap)",
            "#   rank: ranking position (activity_ranking only)",
            "#   name: player name, or game type for sequence_pattern and opening_heatmap",
            "#   metric: measure description, pattern sequence or board cell",
            "#   value: battle count, win rate, pattern support or heatmap count",
        ]
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        with open(file_path, "w", newline="", encoding="utf-8") as handle:
            for line in header_lines:
                handle.write(line + "\n")
            writer = csv.writer(handle)
            writer.writerow(["section", "rank", "name", "metric", "value"])
            writer.writerows(rows)

        return ExportFile(file_path=file_path, format="csv", includes_header=True, exported_at=now)
