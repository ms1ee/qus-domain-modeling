"""Data analysis: sliding-window activity ranking, win rates, sequence mining,
opening heatmaps and CSV export."""
import csv
import itertools
import math
import os
import re
import time
from collections import Counter, deque
from dataclasses import dataclass

SECONDS_PER_DAY = 86400
OPENING_PREFIX_LEN = 10
MAX_PATTERN_LENGTH = 3
MIN_PATTERN_SUPPORT = 2
TOP_PATTERN_COUNT = 10
HEAT_SCALE = ":-=+*#%@"
BOARD_DIMENSIONS = {"gomoku": (15, 15), "xiangqi": (10, 9)}
GOMOKU_COLUMNS = "ABCDEFGHIJKLMNO"
XIANGQI_COLUMNS = "abcdefghi"
GOMOKU_MOVE_RE = re.compile(r"([A-Oa-o])(\d{1,2})")
XIANGQI_MOVE_RE = re.compile(r"([a-iA-I])(\d)([a-iA-I])(\d)")


@dataclass
class PlayerActivityRanking:
    player_name: str
    window_days: int
    battle_frequency: int
    rank: int


@dataclass
class WinRateStatistic:
    game_type: str
    period: str
    opponent_level: str
    win_rate: float
    battles: int


@dataclass
class SequencePattern:
    sequence: str
    support: int


@dataclass
class OpeningHeatmap:
    game_type: str
    ascii_render: str


@dataclass
class AnalysisRecord:
    analysis_type: str
    subject: str
    metric: str
    value: object
    description: str


def opponent_level_for(battle_count):
    """Classify an opponent by the number of battles they have played."""
    if battle_count < 5:
        return "novice"
    if battle_count < 20:
        return "intermediate"
    return "advanced"


def parse_destination(game_type, token):
    """Return the (row, col) destination cell of a stored move token, or None."""
    if game_type == "gomoku":
        match = GOMOKU_MOVE_RE.fullmatch(token)
        if not match:
            return None
        col = GOMOKU_COLUMNS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if 0 <= row < BOARD_DIMENSIONS["gomoku"][0]:
            return row, col
        return None
    if game_type == "xiangqi":
        match = XIANGQI_MOVE_RE.fullmatch(token)
        if not match:
            return None
        col = XIANGQI_COLUMNS.index(match.group(3).lower())
        row = int(match.group(4))
        return row, col
    return None


def render_heatmap(game_type, counts):
    """Render a 2-D frequency grid as an ASCII heatmap."""
    rows = len(counts)
    cols = len(counts[0])
    peak = max(max(row) for row in counts) or 1
    if game_type == "gomoku":
        col_labels = GOMOKU_COLUMNS[:cols]
        label_of_row = lambda r: r + 1
    else:
        col_labels = XIANGQI_COLUMNS[:cols]
        label_of_row = lambda r: r
    lines = [
        f"开局热力图 ({game_type}, 前{OPENING_PREFIX_LEN}手, 峰值={peak})",
        "   " + " ".join(col_labels),
    ]
    for r in range(rows):
        cells = []
        for c in range(cols):
            value = counts[r][c]
            if value == 0:
                cells.append(".")
            else:
                level = max(1, min(len(HEAT_SCALE), math.ceil(value * len(HEAT_SCALE) / peak)))
                cells.append(HEAT_SCALE[level - 1])
        lines.append(f"{label_of_row(r):>2} " + " ".join(cells))
    lines.append(f"图例: . = 未出现, {HEAT_SCALE} = 频次由低到高")
    return "\n".join(lines)


class AnalyticsCenter:
    """Computes player statistics and behaviour analysis from stored battles."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    # ---- helpers -------------------------------------------------------
    def _player_names(self):
        rows = self.db_manager.query("SELECT player_id, name FROM players")
        return {row["player_id"]: row["name"] for row in rows}

    def _battle_counts(self):
        rows = self.db_manager.query("SELECT player1_id, player2_id FROM battles")
        counter = Counter()
        for row in rows:
            counter[row["player1_id"]] += 1
            counter[row["player2_id"]] += 1
        return counter

    def _finished_games(self, player_id=None, game_type=None):
        sql = "SELECT * FROM battles WHERE status = 'finished'"
        params = []
        if player_id is not None:
            sql += " AND (player1_id = ? OR player2_id = ?)"
            params.extend([player_id, player_id])
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        sql += " ORDER BY end_time, game_id"
        return self.db_manager.query(sql, tuple(params))

    # ---- activity ranking (sliding window) -----------------------------
    def get_activity_rankings(self, days=7, now=None):
        """Rank players by battle count inside a sliding window of `days` days."""
        if days <= 0:
            raise ValueError("days must be positive")
        now = time.time() if now is None else now
        window_len = days * SECONDS_PER_DAY
        rows = self.db_manager.query(
            "SELECT player1_id, player2_id, start_time FROM battles "
            "WHERE start_time <= ? ORDER BY start_time, game_id",
            (int(now),),
        )
        window = deque()
        counts = Counter()

        def expire_before(boundary):
            while window and window[0][0] < boundary:
                _, p1, p2 = window.popleft()
                counts[p1] -= 1
                counts[p2] -= 1

        for row in rows:
            ts = row["start_time"]
            window.append((ts, row["player1_id"], row["player2_id"]))
            counts[row["player1_id"]] += 1
            counts[row["player2_id"]] += 1
            expire_before(ts - window_len)
        expire_before(now - window_len)

        names = self._player_names()
        ordered = sorted(
            ((pid, cnt) for pid, cnt in counts.items() if cnt > 0),
            key=lambda item: (-item[1], names.get(item[0], item[0])),
        )
        return [
            PlayerActivityRanking(names.get(pid, pid), days, cnt, index)
            for index, (pid, cnt) in enumerate(ordered, 1)
        ]

    def get_activity_ranking(self, days=7):
        """Return [(player name, battle count)] for the last `days` days, ranked."""
        return [(r.player_name, r.battle_frequency) for r in self.get_activity_rankings(days)]

    # ---- win rates -----------------------------------------------------
    def get_win_rate(self, player_id, game_type=None):
        games = self._finished_games(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for game in games if game["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_statistics(self, player_id, period="weekly", game_type=None):
        """Win rates grouped by period (weekly/monthly), game type and opponent level."""
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        time_format = "%Y-W%W" if period == "weekly" else "%Y-%m"
        counts = self._battle_counts()
        groups = {}
        for game in self._finished_games(player_id, game_type):
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            stamp = game["end_time"] or game["start_time"]
            key = (
                time.strftime(time_format, time.localtime(stamp)),
                game["game_type"],
                opponent_level_for(counts[opponent]),
            )
            stat = groups.setdefault(key, [0, 0])
            stat[1] += 1
            if game["winner_id"] == player_id:
                stat[0] += 1
        results = []
        for key, (wins, total) in sorted(groups.items()):
            per, gtype, level = key
            results.append(WinRateStatistic(gtype, per, level, wins / total, total))
        return results

    # ---- sequence mining & heatmap -------------------------------------
    def mine_opening_patterns(self, game_type, prefix_len=OPENING_PREFIX_LEN,
                              max_length=MAX_PATTERN_LENGTH,
                              min_support=MIN_PATTERN_SUPPORT, top_n=TOP_PATTERN_COUNT):
        """Mine frequent order-preserving move subsequences from game openings.

        Each game contributes at most once per pattern (support = number of games).
        """
        games = self.db_manager.query(
            "SELECT move_sequence FROM battles WHERE game_type = ? AND status = 'finished'",
            (game_type,),
        )
        support = Counter()
        for game in games:
            moves = game["move_sequence"].split()[:prefix_len]
            seen = set()
            for length in range(1, min(max_length, len(moves)) + 1):
                for combo in itertools.combinations(moves, length):
                    seen.add(" ".join(combo))
            support.update(seen)
        patterns = [
            SequencePattern(sequence, count)
            for sequence, count in support.items()
            if count >= min_support
        ]
        patterns.sort(key=lambda p: (-p.support, -len(p.sequence.split()), p.sequence))
        return patterns[:top_n]

    def build_opening_heatmap(self, game_type, prefix_len=OPENING_PREFIX_LEN):
        if game_type not in BOARD_DIMENSIONS:
            raise ValueError(f"unsupported game type: {game_type}")
        rows, cols = BOARD_DIMENSIONS[game_type]
        counts = [[0] * cols for _ in range(rows)]
        games = self.db_manager.query(
            "SELECT move_sequence FROM battles WHERE game_type = ?", (game_type,)
        )
        for game in games:
            for token in game["move_sequence"].split()[:prefix_len]:
                cell = parse_destination(game_type, token)
                if cell is not None:
                    counts[cell[0]][cell[1]] += 1
        return OpeningHeatmap(game_type, render_heatmap(game_type, counts))

    # ---- export --------------------------------------------------------
    def build_export_records(self, days=7):
        records = []
        for ranking in self.get_activity_rankings(days):
            records.append(AnalysisRecord(
                "activity_ranking", ranking.player_name,
                f"battle_frequency_{days}d", ranking.battle_frequency,
                f"Battles in the last {days} days (sliding window); rank {ranking.rank}",
            ))
        for row in self.db_manager.query("SELECT player_id, name FROM players ORDER BY player_id"):
            overall = self.get_win_rate(row["player_id"])
            records.append(AnalysisRecord(
                "win_rate", row["name"], "win_rate_overall", round(overall, 4),
                "Wins divided by finished battles (all game types)",
            ))
        for game_type in BOARD_DIMENSIONS:
            for pattern in self.mine_opening_patterns(game_type):
                records.append(AnalysisRecord(
                    "sequence_pattern", pattern.sequence, f"{game_type}_support",
                    pattern.support, "Number of games containing this opening move subsequence",
                ))
        return records


class CsvExporter:
    """Writes analysis records to a CSV file with an optional field description header."""

    COLUMNS = ("analysis_type", "subject", "metric", "value", "description")
    FIELD_DESCRIPTION = (
        "# Field descriptions: analysis_type=analysis category; "
        "subject=player name or move sequence; metric=measured quantity; "
        "value=numeric result; description=meaning of the metric"
    )

    def __init__(self, file_path, include_header=True):
        self.file_path = file_path
        self.include_header = include_header

    def export(self, records):
        directory = os.path.dirname(os.path.abspath(self.file_path))
        os.makedirs(directory, exist_ok=True)
        with open(self.file_path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            if self.include_header:
                handle.write(self.FIELD_DESCRIPTION + "\n")
                writer.writerow(self.COLUMNS)
            for record in records:
                writer.writerow([
                    record.analysis_type, record.subject, record.metric,
                    record.value, record.description,
                ])
        return len(records)
