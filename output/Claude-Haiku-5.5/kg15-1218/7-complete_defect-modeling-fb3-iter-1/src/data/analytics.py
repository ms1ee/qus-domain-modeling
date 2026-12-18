"""Analytics center: activity ranking, win rates, sequence mining, heatmaps and CSV export."""
import bisect
import csv
import datetime
import itertools
import os
import re
import time
from collections import Counter, defaultdict
from dataclasses import dataclass

SECONDS_PER_DAY = 86400
OPPONENT_LEVELS = ("novice", "intermediate", "expert")
HEAT_SYMBOLS = ".:-=+*#%@"
GOMOKU_SIZE = 15
_COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
_NOTATION_RE = re.compile(r"^([A-Oa-o])(\d{1,2})$")


def parse_gomoku_notation(text):
    """Parse a gomoku notation such as 'H8' into 0-based (row, col), or None."""
    if not text:
        return None
    match = _NOTATION_RE.match(text.strip())
    if not match:
        return None
    col = ord(match.group(1).upper()) - ord("A")
    row = int(match.group(2)) - 1
    if not (0 <= row < GOMOKU_SIZE and 0 <= col < GOMOKU_SIZE):
        return None
    return row, col


def _opponent_level(finished_count):
    if finished_count < 5:
        return "novice"
    if finished_count < 20:
        return "intermediate"
    return "expert"


def _symbol(value, max_value):
    if value <= 0 or max_value <= 0:
        return HEAT_SYMBOLS[0]
    scale = len(HEAT_SYMBOLS) - 2
    index = 1 + min(scale, value * scale // max_value)
    return HEAT_SYMBOLS[index]


@dataclass
class ActivityAnalysis:
    window_days: int
    rank: int
    battle_count: int
    player_name: str = ""


@dataclass
class WinRateStatistic:
    game_type: str
    period_type: str
    period: str
    opponent_level: str
    win_rate: float


@dataclass
class MoveSequencePattern:
    sequence: str
    support: int


@dataclass
class OpeningHeatmap:
    rows: int
    columns: int
    intensity_matrix: list

    def render_ascii(self, title="开局热力图"):
        max_value = max((max(line) for line in self.intensity_matrix if line), default=0)
        letters = _COLUMN_LETTERS[:self.columns]
        lines = [title, "   " + "".join(f"{letter} " for letter in letters)]
        for r in range(self.rows):
            cells = "".join(f"{_symbol(self.intensity_matrix[r][c], max_value)} "
                            for c in range(self.columns))
            lines.append(f"{r + 1:>2} {cells}")
        lines.append(f"图例: '.'=0  ':' 至 '@'=最高强度（最高 {max_value} 次）")
        return "\n".join(lines)


@dataclass
class ExportReport:
    format: str
    file_path: str
    generated_at: datetime.datetime
    includes_field_header: bool


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ----- activity -----
    def get_activity_ranking(self, days=7, now=None):
        """Rank players by battles started in the sliding window [now - days, now]."""
        now = time.time() if now is None else now
        window_start = now - days * SECONDS_PER_DAY
        start_times = defaultdict(list)
        for game in self.db.list_games():
            for pid in (game["player1_id"], game["player2_id"]):
                start_times[pid].append(game["start_time"])
        results = []
        for player in self.db.list_players():
            times = sorted(start_times.get(player["player_id"], []))
            count = bisect.bisect_right(times, now) - bisect.bisect_left(times, window_start)
            results.append((player["name"], count))
        results.sort(key=lambda item: (-item[1], item[0]))
        return results

    # ----- win rates -----
    def get_win_rate(self, player_id, game_type=None):
        """Wins divided by finished games played by the player (0.0 when none)."""
        games = [g for g in self.db.list_games(status="finished", game_type=game_type)
                 if player_id in (g["player1_id"], g["player2_id"])]
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, game_type=None, period_type="monthly"):
        if period_type not in ("weekly", "monthly"):
            raise ValueError("period_type must be 'weekly' or 'monthly'")
        fmt = "%Y-%m" if period_type == "monthly" else "%Y-W%W"
        buckets = defaultdict(lambda: [0, 0])
        for game in self.db.list_games(status="finished", game_type=game_type):
            period = time.strftime(fmt, time.localtime(game["start_time"]))
            key = (game["game_type"], period)
            for pid in (game["player1_id"], game["player2_id"]):
                buckets[key][1] += 1
                if game["winner_id"] == pid:
                    buckets[key][0] += 1
        stats = []
        for (gtype, period) in sorted(buckets):
            wins, total = buckets[(gtype, period)]
            stats.append(WinRateStatistic(gtype, period_type, period, "all",
                                          wins / total if total else 0.0))
        return stats

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        finished = self.db.list_games(status="finished", game_type=game_type)
        finished_counts = Counter()
        for game in finished:
            finished_counts[game["player1_id"]] += 1
            finished_counts[game["player2_id"]] += 1
        buckets = {level: [0, 0] for level in OPPONENT_LEVELS}
        for game in finished:
            if player_id not in (game["player1_id"], game["player2_id"]):
                continue
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            level = _opponent_level(finished_counts[opponent])
            buckets[level][1] += 1
            if game["winner_id"] == player_id:
                buckets[level][0] += 1
        stats = []
        for level in OPPONENT_LEVELS:
            wins, total = buckets[level]
            if total:
                stats.append(WinRateStatistic(game_type or "all", "opponent", "all", level,
                                              wins / total))
        return stats

    # ----- sequence mining (SPMF-style frequent subsequence mining over openings) -----
    def mine_frequent_sequences(self, game_type="gomoku", min_support=2, max_length=3,
                                opening_moves=10):
        counter = Counter()
        for game in self.db.list_games(status="finished", game_type=game_type):
            notations = [t for t in (game["move_sequence"] or "").split() if t][:opening_moves]
            patterns = set()
            for k in range(2, max_length + 1):
                for combo in itertools.combinations(notations, k):
                    patterns.add(combo)
            counter.update(patterns)
        results = [MoveSequencePattern(" -> ".join(seq), support)
                   for seq, support in counter.items() if support >= min_support]
        results.sort(key=lambda p: (-p.support, p.sequence))
        return results

    # ----- heatmap -----
    def build_opening_heatmap(self, game_type="gomoku", opening_moves=10):
        matrix = [[0] * GOMOKU_SIZE for _ in range(GOMOKU_SIZE)]
        for game in self.db.list_games(game_type=game_type):
            notations = [t for t in (game["move_sequence"] or "").split() if t][:opening_moves]
            for notation in notations:
                position = parse_gomoku_notation(notation)
                if position is not None:
                    matrix[position[0]][position[1]] += 1
        return OpeningHeatmap(rows=GOMOKU_SIZE, columns=GOMOKU_SIZE, intensity_matrix=matrix)

    # ----- CSV export -----
    @staticmethod
    def _write_csv(path, descriptions, header, rows):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)
            writer.writerow(descriptions)
            writer.writerow(header)
            writer.writerows(rows)
        return ExportReport(format="CSV", file_path=os.path.abspath(path),
                            generated_at=datetime.datetime.now(), includes_field_header=True)

    def export_activity_csv(self, path, days=7):
        ranking = self.get_activity_ranking(days)
        rows = [(rank, name, count) for rank, (name, count) in enumerate(ranking, 1)]
        descriptions = [
            "rank: ranking position by battle frequency (1 = most active)",
            "player_name: display name of the player",
            f"battle_count: battles started within the last {days} days (sliding window)",
        ]
        return self._write_csv(path, descriptions, ["rank", "player_name", "battle_count"], rows)

    def export_win_rate_csv(self, path, game_type=None, period_type="monthly"):
        stats = self.get_win_rate_by_period(game_type, period_type)
        rows = [(s.game_type, s.period_type, s.period, s.win_rate) for s in stats]
        descriptions = [
            "game_type: gomoku or xiangqi",
            f"period_type: aggregation period ({period_type})",
            "period: period label (YYYY-MM or YYYY-Www)",
            "win_rate: wins divided by participations in the period (0-1)",
        ]
        return self._write_csv(path, descriptions,
                               ["game_type", "period_type", "period", "win_rate"], rows)

    def export_patterns_csv(self, path, game_type="gomoku"):
        patterns = self.mine_frequent_sequences(game_type)
        rows = [(p.sequence, p.support) for p in patterns]
        descriptions = [
            "sequence: frequent move subsequence within the opening moves",
            "support: number of finished games containing the subsequence",
        ]
        return self._write_csv(path, descriptions, ["sequence", "support"], rows)
