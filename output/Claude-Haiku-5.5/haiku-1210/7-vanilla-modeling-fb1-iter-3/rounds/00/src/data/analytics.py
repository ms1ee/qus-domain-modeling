"""Data analysis center: activity ranking, win rates, sequence mining,
opening heatmaps and CSV export."""

import csv
import os
import time
from collections import Counter, defaultdict
from dataclasses import dataclass

DAY_SECONDS = 86400
ACTIVITY_WINDOW_DAYS = 7
OPENING_LENGTH = 10
PATTERN_MIN_SUPPORT = 2
PATTERN_NGRAM_LENGTHS = (2, 3)
PATTERN_TOP_K = 20
HEATMAP_RAMP = " .:-=+*#%@"
GOMOKU_LETTERS = "ABCDEFGHIJKLMNO"
XIANGQI_LETTERS = "ABCDEFGHI"
GRID_SIZES = {"gomoku": (15, 15), "xiangqi": (10, 9)}
TIME_PERIODS = ("weekly", "monthly")
OPPONENT_LEVEL_THRESHOLDS = ((10, "advanced"), (3, "intermediate"))
REPORT_TYPES = ("activity_ranking", "win_rate", "win_rate_by_period", "sequence_patterns")


@dataclass
class ActivityRanking:
    rank: int
    player_name: str
    battle_count_last_7_days: int


@dataclass
class WinRateStatistic:
    game_type: str
    time_period: str
    opponent_level: str
    win_rate: float
    total_games: int
    wins: int


@dataclass
class SequencePattern:
    move_sequence: str
    support_count: int


@dataclass
class OpeningHeatmap:
    ascii_output: str
    generated_at: float


def sliding_window_counts(events, window_seconds, now):
    """Count events inside the window (now - window_seconds, now].

    ``events`` is a list of (timestamp, key) tuples sorted by timestamp.
    A two-pointer sliding window adds events entering the window and
    removes events leaving it.
    """
    window_start = now - window_seconds
    counts = defaultdict(int)
    active = [event for event in events if event[0] <= now]
    left = 0
    for timestamp, key in active:
        counts[key] += 1
    while left < len(active) and active[left][0] <= window_start:
        counts[active[left][1]] -= 1
        left += 1
    return {key: value for key, value in counts.items() if value > 0}


def _split_moves(sequence):
    return [move for move in (sequence or "").split(",") if move]


def _parse_square(game_type, notation):
    """Return (row, col) of the square a notation refers to, or None.

    Gomoku: letter + row number (e.g. H8). Xiangqi: from+to (e.g. b2b4), the
    destination square is returned.
    """
    text = notation.strip().upper()
    try:
        if game_type == "gomoku":
            col = GOMOKU_LETTERS.index(text[0])
            row = int(text[1:]) - 1
        else:
            col = XIANGQI_LETTERS.index(text[2])
            row = int(text[3])
        return row, col
    except (ValueError, IndexError):
        return None


def _render_heatmap(counts, game_type):
    rows_n = len(counts)
    cols_n = len(counts[0]) if counts else 0
    max_value = max((max(row) for row in counts), default=0) or 1
    letters = GOMOKU_LETTERS if game_type == "gomoku" else XIANGQI_LETTERS.lower()
    title = "Gomoku" if game_type == "gomoku" else "Xiangqi"
    lines = [f"Opening Heatmap ({title}) - destination frequency of first moves"]
    lines.append("   " + "".join(f"{letter} " for letter in letters[:cols_n]).rstrip())
    for r in range(rows_n):
        cells = []
        for c in range(cols_n):
            value = counts[r][c]
            if value == 0:
                level = 0
            else:
                level = max(1, round(value / max_value * (len(HEATMAP_RAMP) - 1)))
            cells.append(HEATMAP_RAMP[level] + " ")
        label = r + 1 if game_type == "gomoku" else r
        lines.append(f"{label:>2} " + "".join(cells).rstrip())
    lines.append(f"Legend: ' '=0 '.'=low '@'=highest (max count {max_value})")
    return "\n".join(lines)


class CsvExporter:
    """Writes analysis results to CSV with a field description header."""

    def __init__(self, output_file_path, includes_header=True):
        self.output_file_path = output_file_path
        self.includes_header = includes_header

    def export(self, columns, rows, field_descriptions=None):
        directory = os.path.dirname(os.path.abspath(self.output_file_path))
        os.makedirs(directory, exist_ok=True)
        with open(self.output_file_path, "w", newline="", encoding="utf-8-sig") as handle:
            if self.includes_header:
                handle.write("# Field description header\n")
                for name, description in field_descriptions or []:
                    handle.write(f"# {name}: {description}\n")
                writer = csv.writer(handle)
                writer.writerow(columns)
            else:
                writer = csv.writer(handle)
            writer.writerows(rows)
        return self.output_file_path


class AnalyticsCenter:
    """Computes statistics from stored battle data."""

    def __init__(self, db_manager, analysis_window_days=ACTIVITY_WINDOW_DAYS):
        self.db_manager = db_manager
        self.analysis_window_days = analysis_window_days

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _player_names(self):
        return {row["player_id"]: row["name"] for row in self.db_manager.list_players()}

    def _finished_games(self, game_type=None):
        return self.db_manager.finished_games(game_type)

    def _finished_games_for(self, player_id, game_type=None):
        sql = "SELECT * FROM games WHERE status = 'finished' AND (player1_id = ? OR player2_id = ?)"
        params = [player_id, player_id]
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        return self.db_manager.query(sql, params)

    @staticmethod
    def _level_for_count(count):
        for threshold, name in OPPONENT_LEVEL_THRESHOLDS:
            if count >= threshold:
                return name
        return "beginner"

    def _opponent_levels(self):
        rows = self.db_manager.query(
            "SELECT player1_id AS pid FROM games WHERE status = 'finished' "
            "UNION ALL SELECT player2_id AS pid FROM games WHERE status = 'finished'"
        )
        counts = Counter(row["pid"] for row in rows)
        return {pid: self._level_for_count(count) for pid, count in counts.items()}

    @staticmethod
    def _period_label(timestamp, period):
        local = time.localtime(timestamp)
        if period == "weekly":
            return time.strftime("%G-W%V", local)
        return time.strftime("%Y-%m", local)

    # ------------------------------------------------------------------
    # Player activity (sliding window, RFM-style frequency)
    # ------------------------------------------------------------------
    def get_activity_ranking(self, days=None, now=None):
        """Return [(player name, battle count)] for the last ``days`` days, descending."""
        days = self.analysis_window_days if days is None else days
        now = time.time() if now is None else now
        rows = self.db_manager.query(
            "SELECT player1_id, player2_id, start_time FROM games WHERE start_time <= ?",
            (now,),
        )
        events = []
        for row in rows:
            events.append((row["start_time"], row["player1_id"]))
            events.append((row["start_time"], row["player2_id"]))
        events.sort(key=lambda event: event[0])
        counts = sliding_window_counts(events, days * DAY_SECONDS, now)
        names = self._player_names()
        result = [(names.get(pid, pid), count) for pid, count in counts.items()]
        result.sort(key=lambda item: (-item[1], item[0]))
        return result

    def get_activity_rankings(self, days=None, now=None):
        ranking = self.get_activity_ranking(days, now)
        return [
            ActivityRanking(rank=index, player_name=name, battle_count_last_7_days=count)
            for index, (name, count) in enumerate(ranking, start=1)
        ]

    # ------------------------------------------------------------------
    # Win rates
    # ------------------------------------------------------------------
    def get_win_rate(self, player_id, game_type=None):
        games = self._finished_games_for(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for game in games if game["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_statistics(self, player_id, game_type=None, period="weekly", opponent_level=None):
        """Win rate grouped by game type, time period and opponent level."""
        if period not in TIME_PERIODS:
            raise ValueError(f"unsupported period: {period}")
        levels = self._opponent_levels()
        buckets = defaultdict(lambda: [0, 0])
        for game in self._finished_games_for(player_id, game_type):
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            level = levels.get(opponent, "beginner")
            if opponent_level and level != opponent_level:
                continue
            key = (game["game_type"], self._period_label(game["start_time"], period), level)
            buckets[key][0] += 1
            if game["winner_id"] == player_id:
                buckets[key][1] += 1
        result = []
        for (game_kind, label, level), (total, wins) in sorted(buckets.items(), key=lambda kv: kv[0]):
            result.append(WinRateStatistic(
                game_type=game_kind,
                time_period=label,
                opponent_level=level,
                win_rate=wins / total if total else 0.0,
                total_games=total,
                wins=wins,
            ))
        return result

    # ------------------------------------------------------------------
    # Sequence pattern mining and opening heatmap
    # ------------------------------------------------------------------
    def mine_sequence_patterns(self, game_type="gomoku", opening_length=OPENING_LENGTH,
                               min_support=PATTERN_MIN_SUPPORT,
                               ngram_lengths=PATTERN_NGRAM_LENGTHS, top_k=PATTERN_TOP_K):
        """Frequent contiguous opening sub-sequences across finished games."""
        support = defaultdict(int)
        for game in self._finished_games(game_type):
            moves = _split_moves(game["move_sequence"])[:opening_length]
            seen = set()
            for length in ngram_lengths:
                for index in range(len(moves) - length + 1):
                    seen.add(tuple(moves[index:index + length]))
            for sequence in seen:
                support[sequence] += 1
        patterns = [
            SequencePattern(move_sequence=",".join(sequence), support_count=count)
            for sequence, count in support.items()
            if count >= min_support
        ]
        patterns.sort(key=lambda p: (-p.support_count, -len(p.move_sequence.split(",")), p.move_sequence))
        return patterns[:top_k]

    def build_opening_heatmap(self, game_type="gomoku", opening_length=OPENING_LENGTH):
        if game_type not in GRID_SIZES:
            raise ValueError(f"unsupported game type: {game_type}")
        rows_n, cols_n = GRID_SIZES[game_type]
        counts = [[0] * cols_n for _ in range(rows_n)]
        for game in self._finished_games(game_type):
            for notation in _split_moves(game["move_sequence"])[:opening_length]:
                square = _parse_square(game_type, notation)
                if square and 0 <= square[0] < rows_n and 0 <= square[1] < cols_n:
                    counts[square[0]][square[1]] += 1
        return OpeningHeatmap(ascii_output=_render_heatmap(counts, game_type), generated_at=time.time())

    # ------------------------------------------------------------------
    # CSV export
    # ------------------------------------------------------------------
    def export_csv(self, report_type, output_path, game_type="gomoku"):
        if report_type == "activity_ranking":
            columns = ["rank", "player_name", "battle_count_last_7_days"]
            rows = [[r.rank, r.player_name, r.battle_count_last_7_days]
                    for r in self.get_activity_rankings()]
            descriptions = [
                ("rank", "Position in the descending list of battle counts"),
                ("player_name", "Player display name"),
                ("battle_count_last_7_days", "Number of battles started in the sliding 7-day window"),
            ]
        elif report_type == "win_rate":
            columns = ["player_name", "finished_games", "wins", "win_rate"]
            rows = []
            for player in self.db_manager.list_players():
                games = self._finished_games_for(player["player_id"])
                wins = sum(1 for g in games if g["winner_id"] == player["player_id"])
                rate = wins / len(games) if games else 0.0
                rows.append([player["name"], len(games), wins, f"{rate:.4f}"])
            descriptions = [
                ("player_name", "Player display name"),
                ("finished_games", "Number of finished battles of the player"),
                ("wins", "Number of battles won"),
                ("win_rate", "Wins divided by finished battles"),
            ]
        elif report_type == "win_rate_by_period":
            columns = ["player_name", "game_type", "time_period", "opponent_level",
                       "total_games", "wins", "win_rate"]
            rows = []
            for player in self.db_manager.list_players():
                for stat in self.get_win_rate_statistics(player["player_id"], period="weekly"):
                    rows.append([player["name"], stat.game_type, stat.time_period,
                                 stat.opponent_level, stat.total_games, stat.wins,
                                 f"{stat.win_rate:.4f}"])
            descriptions = [
                ("player_name", "Player display name"),
                ("game_type", "Game type: gomoku or xiangqi"),
                ("time_period", "ISO week label of the battles"),
                ("opponent_level", "Opponent level by finished battle count: beginner/intermediate/advanced"),
                ("total_games", "Finished battles in this bucket"),
                ("wins", "Battles won in this bucket"),
                ("win_rate", "Win rate in this bucket"),
            ]
        elif report_type == "sequence_patterns":
            columns = ["move_sequence", "support_count"]
            rows = [[p.move_sequence, p.support_count]
                    for p in self.mine_sequence_patterns(game_type)]
            descriptions = [
                ("move_sequence", "Contiguous opening move sequence (comma separated)"),
                ("support_count", "Number of finished games containing the sequence"),
            ]
        else:
            raise ValueError(f"unsupported report type: {report_type}")
        CsvExporter(output_path, includes_header=True).export(columns, rows, descriptions)
        return output_path
