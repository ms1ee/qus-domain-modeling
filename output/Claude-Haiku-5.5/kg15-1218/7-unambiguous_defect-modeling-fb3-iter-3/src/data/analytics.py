"""Data analysis centre: frequency ranking, win rates, sequence mining, heatmap and CSV export."""

import bisect
import csv
import math
import re
import time
from collections import defaultdict
from datetime import datetime

DAY_SECONDS = 86400
OPENING_LENGTH = 6
DEFAULT_MIN_SUPPORT = 0.2
DEFAULT_MAX_PATTERN_LENGTH = 3
HEAT_CHARS = " .:-=+*#%@"
GAME_TYPES = ("gomoku", "xiangqi")
PERIODS = ("weekly", "monthly")
GOMOKU_SIZE = 15
XIANGQI_ROWS = 10
XIANGQI_COLUMNS = 9
GOMOKU_COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
XIANGQI_COLUMN_LETTERS = "abcdefghi"
GOMOKU_PATTERN = re.compile(r"^([A-O])(\d{1,2})$")
XIANGQI_PATTERN = re.compile(r"^([a-i])(\d)([a-i])(\d)$")


def opponent_level(finished_count):
    """Classify an opponent by how many battles they have played."""
    if finished_count < 5:
        return "novice"
    if finished_count < 15:
        return "intermediate"
    return "expert"


def notation_to_cell(game_type, notation):
    """Return the (row, col) board cell a notation refers to (destination for xiangqi)."""
    if not isinstance(notation, str):
        return None
    text = notation.strip()
    if game_type == "gomoku":
        match = GOMOKU_PATTERN.match(text.upper())
        if not match:
            return None
        row = int(match.group(2)) - 1
        col = GOMOKU_COLUMN_LETTERS.index(match.group(1))
        if 0 <= row < GOMOKU_SIZE:
            return row, col
        return None
    match = XIANGQI_PATTERN.match(text.lower())
    if not match:
        return None
    row = 9 - int(match.group(4))
    col = XIANGQI_COLUMN_LETTERS.index(match.group(3))
    if 0 <= row < XIANGQI_ROWS:
        return row, col
    return None


def _prefixspan(sequences, min_count, max_length):
    """PrefixSpan sequential pattern mining. Returns list of (pattern_tuple, support_count)."""
    results = []

    def project(prefix, projected):
        if len(prefix) >= max_length:
            return
        candidates = defaultdict(list)
        for seq_index, position in projected:
            sequence = sequences[seq_index]
            first_seen = {}
            for j in range(position, len(sequence)):
                item = sequence[j]
                if item not in first_seen:
                    first_seen[item] = j
            for item, j in first_seen.items():
                candidates[item].append((seq_index, j + 1))
        for item in sorted(candidates):
            projection = candidates[item]
            if len(projection) >= min_count:
                pattern = prefix + (item,)
                results.append((pattern, len(projection)))
                project(pattern, projection)

    project((), [(index, 0) for index in range(len(sequences))])
    return results


def _heat_char(value, peak):
    if value <= 0 or peak <= 0:
        return HEAT_CHARS[0]
    index = max(1, math.ceil(value / peak * (len(HEAT_CHARS) - 1)))
    return HEAT_CHARS[min(index, len(HEAT_CHARS) - 1)]


def _render_heatmap(game_type, grid):
    rows = len(grid)
    cols = len(grid[0])
    peak = max(max(line) for line in grid)
    if game_type == "gomoku":
        column_labels = GOMOKU_COLUMN_LETTERS
        row_labels = [str(r + 1) for r in range(rows)]
    else:
        column_labels = XIANGQI_COLUMN_LETTERS
        row_labels = [str(9 - r) for r in range(rows)]
    width = max(len(label) for label in row_labels)
    lines = [
        f"Opening Heatmap [{game_type}] (first {OPENING_LENGTH} moves per battle, peak={peak})",
        f"Legend (low -> high): '{HEAT_CHARS[0]}' none  " + " ".join(HEAT_CHARS[1:]),
        " " * (width + 1) + " ".join(column_labels[:cols]),
    ]
    for r in range(rows):
        chars = [_heat_char(grid[r][c], peak) for c in range(cols)]
        lines.append(row_labels[r].rjust(width) + " " + " ".join(chars))
    return "\n".join(lines)


class AnalyticsCenter:
    """Computes statistics over stored battle data."""

    def __init__(self, db_manager):
        self.db = db_manager
        self.generated_at = None

    # ------------------------------------------------------------ helpers
    def _resolve_player_id(self, identifier):
        """Accept a player_id; fall back to matching a player name."""
        players = self.db.list_players()
        for player in players:
            if player["player_id"] == identifier:
                return player["player_id"]
        for player in players:
            if player["name"] == identifier:
                return player["player_id"]
        return identifier

    def _battles_of(self, player_id=None, game_type=None, finished_only=False):
        result = []
        for battle in self.db.list_battles():
            if finished_only and battle["status"] != "finished":
                continue
            if game_type and battle["game_type"] != game_type:
                continue
            if player_id is not None and player_id not in (battle["player1_id"], battle["player2_id"]):
                continue
            result.append(battle)
        return result

    @staticmethod
    def _wins(battles, player_id):
        return sum(1 for battle in battles if battle["winner_id"] == player_id)

    # ---------------------------------------------------- activity ranking
    def get_activity_ranking(self, days=7, now=None):
        """Sliding-window battle frequency ranking. Returns list of (player name, battle count).

        Every registered player is listed; ties keep player creation order.
        """
        now = time.time() if now is None else now
        cutoff = now - days * DAY_SECONDS
        players = self.db.list_players()
        names = {p["player_id"]: p["name"] for p in players}
        timestamps = defaultdict(list)
        for player in players:
            timestamps[player["player_id"]]
        for battle in self.db.list_battles():
            for pid in (battle["player1_id"], battle["player2_id"]):
                timestamps[pid].append(battle["start_time"])
        order = {p["player_id"]: index for index, p in enumerate(players)}
        entries = []
        for pid, times in timestamps.items():
            times.sort()
            low = bisect.bisect_left(times, cutoff)
            high = bisect.bisect_right(times, now)
            entries.append((pid, high - low))
        entries.sort(key=lambda item: (-item[1], order.get(item[0], len(order))))
        ranking = [(names.get(pid, pid), count) for pid, count in entries]
        self.generated_at = now
        return ranking

    # ---------------------------------------------------------- win rates
    def get_win_rate(self, player_id, game_type=None):
        player_id = self._resolve_player_id(player_id)
        battles = self._battles_of(player_id, game_type, finished_only=False)
        if not battles:
            return 0.0
        return self._wins(battles, player_id) / len(battles)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        if period not in PERIODS:
            raise ValueError(f"unsupported period: {period}")
        player_id = self._resolve_player_id(player_id)
        pattern = "%G-W%V" if period == "weekly" else "%Y-%m"
        groups = defaultdict(list)
        for battle in self._battles_of(player_id, game_type, finished_only=False):
            key = time.strftime(pattern, time.localtime(battle["start_time"]))
            groups[key].append(battle)
        return {key: self._wins(groups[key], player_id) / len(groups[key]) for key in sorted(groups)}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        player_id = self._resolve_player_id(player_id)
        battle_counts = defaultdict(int)
        for battle in self._battles_of(None, None, finished_only=False):
            battle_counts[battle["player1_id"]] += 1
            battle_counts[battle["player2_id"]] += 1
        groups = defaultdict(list)
        for battle in self._battles_of(player_id, game_type, finished_only=False):
            opponent = battle["player2_id"] if battle["player1_id"] == player_id else battle["player1_id"]
            groups[opponent_level(battle_counts[opponent])].append(battle)
        order = ("novice", "intermediate", "expert")
        return {
            level: self._wins(groups[level], player_id) / len(groups[level])
            for level in order if groups[level]
        }

    # ------------------------------------------------- sequence mining
    def get_opening_patterns(self, game_type, min_support=DEFAULT_MIN_SUPPORT,
                             max_length=DEFAULT_MAX_PATTERN_LENGTH, opening_length=OPENING_LENGTH):
        """Mine frequent opening move sequences. Returns list of (sequence string, support)."""
        sequences = []
        for battle in self._battles_of(None, game_type, finished_only=True):
            moves = [m for m in battle["key_move_sequence"].split(";") if m][:opening_length]
            if moves:
                sequences.append(tuple(moves))
        if not sequences:
            return []
        min_count = max(1, math.ceil(min_support * len(sequences)))
        mined = _prefixspan(sequences, min_count, max_length)
        mined.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return [(" ".join(pattern), count / len(sequences)) for pattern, count in mined]

    # ----------------------------------------------------------- heatmap
    def opening_heat_grid(self, game_type, opening_length=OPENING_LENGTH):
        if game_type == "gomoku":
            rows, cols = GOMOKU_SIZE, GOMOKU_SIZE
        else:
            rows, cols = XIANGQI_ROWS, XIANGQI_COLUMNS
        grid = [[0] * cols for _ in range(rows)]
        for battle in self._battles_of(None, game_type, finished_only=True):
            moves = [m for m in battle["key_move_sequence"].split(";") if m][:opening_length]
            for notation in moves:
                cell = notation_to_cell(game_type, notation)
                if cell is not None:
                    grid[cell[0]][cell[1]] += 1
        return grid

    def build_opening_heatmap(self, game_type):
        """Return an ASCII heatmap of opening placements/destinations for a game type."""
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        return _render_heatmap(game_type, self.opening_heat_grid(game_type))

    # ------------------------------------------------------------ export
    def export_csv(self, file_path, days=7, game_type=None, now=None):
        """Export analysis results to CSV with description headers. Returns the file path."""
        now = time.time() if now is None else now
        exported_at = datetime.fromtimestamp(now).isoformat(timespec="seconds")
        with open(file_path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["# Board Game Battle Analysis Export"])
            writer.writerow(["# exported_at", exported_at])
            writer.writerow([])

            writer.writerow(["# section: FrequencyRanking (sliding window of days)",
                             "fields: rank=position, player_name=display name, "
                             "battle_count=battles started inside window, window_days=window length"])
            writer.writerow(["rank", "player_name", "battle_count", "window_days"])
            for position, (name, count) in enumerate(self.get_activity_ranking(days, now), 1):
                writer.writerow([position, name, count, days])
            writer.writerow([])

            writer.writerow(["# section: WinRateStatistic",
                             "fields: player_id, player_name, game_type (all = every game type), "
                             "win_rate = wins / battles (0..1)"])
            writer.writerow(["player_id", "player_name", "game_type", "win_rate"])
            types = [None] + list(GAME_TYPES)
            for player in self.db.list_players():
                for gt in types:
                    if game_type and gt not in (None, game_type):
                        continue
                    writer.writerow([player["player_id"], player["name"], gt or "all",
                                     f"{self.get_win_rate(player['player_id'], gt):.4f}"])
            writer.writerow([])

            writer.writerow(["# section: SequencePattern (opening move mining)",
                             "fields: game_type, sequence=space-separated move notations, "
                             "support=fraction of battles containing the sequence"])
            writer.writerow(["game_type", "sequence", "support"])
            for gt in GAME_TYPES:
                if game_type and gt != game_type:
                    continue
                for sequence, support in self.get_opening_patterns(gt):
                    writer.writerow([gt, sequence, f"{support:.4f}"])
        return file_path
