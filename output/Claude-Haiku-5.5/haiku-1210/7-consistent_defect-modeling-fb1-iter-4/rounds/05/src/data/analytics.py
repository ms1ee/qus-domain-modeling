"""Analytics center: activity ranking, win rates, opening heatmap, sequence mining, CSV export."""
import bisect
import csv
import os
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta

SECONDS_PER_DAY = 86400
BOARD_SIZES = {"gomoku": (15, 15), "xiangqi": (10, 9)}
SHADES = " .:-=+*#%@"
GOMOKU_TOKEN = re.compile(r"^([A-Oa-o])(\d{1,2})$")
XIANGQI_TOKEN = re.compile(r"^([a-i])(\d)([a-i])(\d)$")
EXPORT_HEADER_LINES = [
    "Field descriptions:",
    "ACTIVITY.rank: position in the sliding-window battle frequency ranking (1 = most battles)",
    "ACTIVITY.player_name: display name of the player",
    "ACTIVITY.battle_count: battles started inside the sliding window",
    "WIN_RATE.game_type: gomoku or xiangqi",
    "WIN_RATE.period_type: weekly or monthly",
    "WIN_RATE.period_start: first calendar date of the period",
    "WIN_RATE.opponent_level: strong / medium / weak / unrated, based on opponent historical win rate",
    "WIN_RATE.wins: wins in the bucket; total_games: games in the bucket; win_rate: wins / total_games",
    "SEQUENCE.sequence: consecutive opening move sequence (SPMF-style contiguous pattern mining)",
    "SEQUENCE.support: number of battles that contain the sequence",
]


@dataclass
class ActivityAnalysis:
    window_days: int
    generated_at: datetime
    ranking: list = field(default_factory=list)


@dataclass
class FrequencyEntry:
    rank: int
    player_name: str
    battle_count: int


@dataclass
class WinRateStatistic:
    game_type: str
    period_type: str
    period_start: object
    opponent_level: str
    wins: int
    total_games: int
    win_rate: float


@dataclass
class MoveSequencePattern:
    sequence: str
    support: int


@dataclass
class OpeningHeatmap:
    game_type: str
    generated_at: datetime
    counts: list

    def top_positions(self, limit=5):
        cells = []
        for r, row in enumerate(self.counts):
            for c, value in enumerate(row):
                if value > 0:
                    cells.append((value, r, c))
        cells.sort(key=lambda x: (-x[0], x[1], x[2]))
        return cells[:limit]

    def render_ascii(self):
        rows = len(self.counts)
        cols = len(self.counts[0]) if rows else 0
        peak = max((max(row) for row in self.counts), default=0)
        if self.game_type == "gomoku":
            col_labels = [chr(65 + c) for c in range(cols)]
            row_labels = [str(r + 1) for r in range(rows)]
        else:
            col_labels = [chr(97 + c) for c in range(cols)]
            row_labels = [str(r) for r in range(rows)]
        lines = [
            f"Opening heatmap ({self.game_type}) generated {self.generated_at:%Y-%m-%d %H:%M:%S}",
            "   " + "".join(f"{label:<2}" for label in col_labels),
        ]
        for r in range(rows):
            cells = []
            for c in range(cols):
                value = self.counts[r][c]
                if peak == 0 or value == 0:
                    index = 0
                else:
                    index = 1 + int((len(SHADES) - 2) * value / peak)
                cells.append(SHADES[index] * 2)
            lines.append(f"{row_labels[r]:>2} " + "".join(cells))
        lines.append("Legend: blank = 0 moves, '@' = most played position")
        for value, r, c in self.top_positions():
            label = f"{col_labels[c]}{row_labels[r]}"
            lines.append(f"  {label}: {value} move(s)")
        return "\n".join(lines)


@dataclass
class ExportReport:
    format: str
    file_path: str
    header_description: str


def _token_squares(game_type, token):
    """Return grid squares (row, col) referenced by one stored move token."""
    if game_type == "gomoku":
        match = GOMOKU_TOKEN.match(token)
        if not match:
            return []
        return [(int(match.group(2)) - 1, ord(match.group(1).upper()) - 65)]
    match = XIANGQI_TOKEN.match(token)
    if not match:
        return []
    return [
        (int(match.group(2)), ord(match.group(1)) - 97),
        (int(match.group(4)), ord(match.group(3)) - 97),
    ]


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager, clock=time.time):
        self.db = db_manager
        self._clock = clock

    def _player_names(self):
        return {p["player_id"]: p["name"] for p in self.db.list_players()}

    def _finished_games(self, game_type=None):
        return self.db.list_games(game_type=game_type, status="finished")

    # ----- activity -----
    def get_activity_ranking(self, days=7, now=None):
        """Sliding-window battle frequency ranking: list of (player name, battle count)."""
        now = self._clock() if now is None else now
        window_start = now - days * SECONDS_PER_DAY
        times = {}
        for game in self.db.list_games():
            for pid in (game["player1_id"], game["player2_id"]):
                times.setdefault(pid, []).append(game["start_time"])
        names = self._player_names()
        ranking = []
        for pid, stamps in times.items():
            stamps.sort()
            upper = bisect.bisect_right(stamps, now)
            lower = bisect.bisect_left(stamps, window_start)
            count = upper - lower
            if count > 0:
                ranking.append((names.get(pid, pid), count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rate -----
    def get_win_rate(self, player_id, game_type=None):
        total = 0
        wins = 0
        for game in self._finished_games(game_type):
            if player_id in (game["player1_id"], game["player2_id"]):
                total += 1
                if game["winner_id"] == player_id:
                    wins += 1
        return wins / total if total else 0.0

    @staticmethod
    def opponent_level(wins, total):
        if total < 3:
            return "unrated"
        rate = wins / total
        if rate >= 0.6:
            return "strong"
        if rate >= 0.4:
            return "medium"
        return "weak"

    @staticmethod
    def period_start(timestamp, period_type):
        day = datetime.fromtimestamp(timestamp).date()
        if period_type == "monthly":
            return day.replace(day=1)
        return day - timedelta(days=day.weekday())

    def win_rate_statistics(self, period_type="weekly", game_type=None):
        if period_type not in ("weekly", "monthly"):
            raise ValueError("period_type must be 'weekly' or 'monthly'")
        games = self._finished_games(game_type)
        overall = {}
        for game in games:
            for pid in (game["player1_id"], game["player2_id"]):
                wins, total = overall.get(pid, (0, 0))
                overall[pid] = (wins + (1 if game["winner_id"] == pid else 0), total + 1)
        buckets = {}
        for game in games:
            start = self.period_start(game["start_time"], period_type)
            for pid, opp in ((game["player1_id"], game["player2_id"]),
                             (game["player2_id"], game["player1_id"])):
                won = 1 if game["winner_id"] == pid else 0
                opp_wins, opp_total = overall.get(opp, (0, 0))
                level = self.opponent_level(opp_wins, opp_total)
                key = (game["game_type"], start, level)
                bucket = buckets.setdefault(key, [0, 0])
                bucket[0] += won
                bucket[1] += 1
        stats = []
        for key in sorted(buckets.keys(), key=lambda k: (k[0], k[1], k[2])):
            wins, total = buckets[key]
            stats.append(WinRateStatistic(
                game_type=key[0],
                period_type=period_type,
                period_start=key[1],
                opponent_level=key[2],
                wins=wins,
                total_games=total,
                win_rate=wins / total if total else 0.0,
            ))
        return stats

    # ----- behaviour analysis -----
    def opening_heatmap(self, game_type, max_moves=None):
        if game_type not in BOARD_SIZES:
            raise ValueError("unsupported game type")
        rows, cols = BOARD_SIZES[game_type]
        counts = [[0] * cols for _ in range(rows)]
        for game in self.db.list_games(game_type=game_type):
            tokens = (game["move_sequence"] or "").split()
            if max_moves is not None:
                tokens = tokens[:max_moves]
            for token in tokens:
                for r, c in _token_squares(game_type, token):
                    if 0 <= r < rows and 0 <= c < cols:
                        counts[r][c] += 1
        return OpeningHeatmap(game_type, datetime.now(), counts)

    def mine_frequent_sequences(self, game_type=None, lengths=(2, 3), min_support=2,
                                opening_moves=12):
        """Mine frequent contiguous move sequences in openings (SPMF-style support counting)."""
        support = {}
        for game in self.db.list_games(game_type=game_type):
            tokens = (game["move_sequence"] or "").split()[:opening_moves]
            seen = set()
            for n in lengths:
                for i in range(len(tokens) - n + 1):
                    seen.add(" ".join(tokens[i:i + n]))
            for sequence in seen:
                support[sequence] = support.get(sequence, 0) + 1
        patterns = [MoveSequencePattern(seq, count)
                    for seq, count in support.items() if count >= min_support]
        patterns.sort(key=lambda p: (-p.support, p.sequence))
        return patterns

    # ----- export -----
    def export_csv(self, file_path, days=7, period_type="weekly", game_type=None):
        ranking = self.get_activity_ranking(days)
        stats = self.win_rate_statistics(period_type, game_type)
        patterns = self.mine_frequent_sequences(game_type)
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        with open(file_path, "w", newline="", encoding="utf-8") as fh:
            fh.write("# Battle analysis export\n")
            for line in EXPORT_HEADER_LINES:
                fh.write(f"# {line}\n")
            writer = csv.writer(fh)
            writer.writerow(["[ACTIVITY]"])
            writer.writerow(["rank", "player_name", "battle_count"])
            for index, (name, count) in enumerate(ranking, start=1):
                writer.writerow([index, name, count])
            writer.writerow([])
            writer.writerow(["[WIN_RATE]"])
            writer.writerow(["game_type", "period_type", "period_start", "opponent_level",
                             "wins", "total_games", "win_rate"])
            for stat in stats:
                writer.writerow([stat.game_type, stat.period_type, stat.period_start.isoformat(),
                                 stat.opponent_level, stat.wins, stat.total_games,
                                 f"{stat.win_rate:.4f}"])
            writer.writerow([])
            writer.writerow(["[SEQUENCE]"])
            writer.writerow(["sequence", "support"])
            for pattern in patterns:
                writer.writerow([pattern.sequence, pattern.support])
        return ExportReport("csv", file_path, "; ".join(EXPORT_HEADER_LINES))
