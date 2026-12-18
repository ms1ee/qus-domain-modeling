"""Statistics: sliding-window activity ranking, win rates, sequence pattern mining,
opening heatmap and CSV export."""
import csv
import json
import os
import time
from collections import Counter, deque
from datetime import datetime

SECONDS_PER_DAY = 86400
DEFAULT_ACTIVITY_DAYS = 7
OPENING_LENGTH = 8
MIN_SUPPORT = 2
MAX_PATTERN_LENGTH = 4
HEAT_LEVELS = " .:-=+*#%@"
GOMOKU_SIZE = 15
GOMOKU_COLUMNS = "ABCDEFGHIJKLMNO"
XIANGQI_ROWS = 10
XIANGQI_COLS = 9
XIANGQI_COLUMNS = "abcdefghi"
GAME_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
PERIOD_TYPES = ("weekly", "monthly")
DEFAULT_LEVEL = 1


def _player_id_of(player):
    """Accept either a player ID string or a Player-like object."""
    return getattr(player, "player_id", player)


def sliding_window_counts(events, window_seconds, end_time):
    """Count events per key inside the window (end_time - window_seconds, end_time].

    events: iterable of (timestamp, key). Uses a monotonic deque so each event enters
    and leaves the window at most once.
    """
    start_time = end_time - window_seconds
    window = deque()
    counts = Counter()
    for timestamp, key in sorted(events):
        if timestamp > end_time:
            break
        window.append((timestamp, key))
        counts[key] += 1
        while window and window[0][0] <= start_time:
            _, old_key = window.popleft()
            counts[old_key] -= 1
    return {key: value for key, value in counts.items() if value > 0}


def _sequence_patterns(sequences, min_support, max_length):
    """PrefixSpan-style sequential pattern mining over projected databases.

    Returns a dict mapping pattern tuples to their support (number of sequences containing them).
    """
    results = {}

    def project(projected, item):
        new_projection = []
        for index, position in projected:
            sequence = sequences[index]
            for j in range(position, len(sequence)):
                if sequence[j] == item:
                    new_projection.append((index, j + 1))
                    break
        return new_projection

    def grow(prefix, projected):
        if len(prefix) >= max_length:
            return
        support = Counter()
        for index, position in projected:
            support.update(set(sequences[index][position:]))
        for item in sorted(support):
            count = support[item]
            if count < min_support:
                continue
            pattern = prefix + (item,)
            results[pattern] = count
            grow(pattern, project(projected, item))

    if sequences:
        grow((), [(i, 0) for i in range(len(sequences))])
    return results


def _period_label(timestamp, period_type):
    moment = datetime.fromtimestamp(timestamp)
    if period_type == "weekly":
        year, week, _ = moment.isocalendar()
        return f"{year}-W{week:02d}"
    return f"{moment.year}-{moment.month:02d}"


def _parse_gomoku_token(token):
    if len(token) < 2 or token[0].upper() not in GOMOKU_COLUMNS:
        return None
    try:
        number = int(token[1:])
    except ValueError:
        return None
    if not 1 <= number <= GOMOKU_SIZE:
        return None
    return (GOMOKU_SIZE - number, GOMOKU_COLUMNS.index(token[0].upper()))


def _parse_xiangqi_destination(token):
    if len(token) != 4 or token[0] not in XIANGQI_COLUMNS or token[2] not in XIANGQI_COLUMNS:
        return None
    if not token[3].isdigit():
        return None
    row = int(token[3])
    col = XIANGQI_COLUMNS.index(token[2])
    if row >= XIANGQI_ROWS:
        return None
    return (row, col)


def _render_heatmap(values, row_labels, col_labels, title):
    max_value = max((v for row in values for v in row), default=0)
    lines = [title, "    " + "".join(f"{label:<2}" for label in col_labels)]
    for label, row in zip(row_labels, values):
        cells = []
        for value in row:
            if max_value == 0 or value == 0:
                char = " "
            else:
                index = 1 + int((value / max_value) * (len(HEAT_LEVELS) - 2))
                char = HEAT_LEVELS[min(index, len(HEAT_LEVELS) - 1)]
            cells.append(char * 2)
        lines.append(f"{label:>3} " + "".join(cells))
    lines.append(f"Legend: '{HEAT_LEVELS[0]}'=0 ... '{HEAT_LEVELS[-1]}'=max ({max_value})")
    return "\n".join(lines)


class AnalyticsCenter:
    """Computes player activity, win rates, opening patterns and exports statistics."""

    def __init__(self, db_manager):
        self.db = db_manager
        self.min_support = MIN_SUPPORT
        self.max_pattern_length = MAX_PATTERN_LENGTH
        self.opening_length = OPENING_LENGTH

    def _names(self):
        return {row["player_id"]: row["name"] for row in self.db.list_player_rows()}

    def _levels(self):
        return {row["player_id"]: row["level"] for row in self.db.list_player_rows()}

    @staticmethod
    def _check_game_type(game_type):
        if game_type not in GAME_LABELS:
            raise ValueError(f"unknown game type: {game_type}")

    def _decided_games(self, game_type=None):
        """Games that have a recorded outcome (finished, or with a winner recorded)."""
        result = []
        for row in self.db.list_games():
            if game_type is not None and row["game_type"] != game_type:
                continue
            if row["status"] == "finished" or row["winner_id"] is not None:
                result.append(row)
        return result

    def get_activity_ranking(self, days=DEFAULT_ACTIVITY_DAYS, now=None):
        """Battle frequency ranking within the last `days` days using a sliding window.

        Returns a list of (player name, battle count) sorted by count descending.
        """
        if days <= 0:
            raise ValueError("days must be positive")
        end_time = time.time() if now is None else now
        events = []
        for row in self.db.list_games():
            events.append((row["start_time"], row["player1_id"]))
            events.append((row["start_time"], row["player2_id"]))
        counts = sliding_window_counts(events, days * SECONDS_PER_DAY, end_time)
        names = self._names()
        ranked = sorted(counts.items(), key=lambda item: (-item[1], names.get(item[0], item[0])))
        return [(names.get(pid, pid), count) for pid, count in ranked]

    def get_win_rate(self, player_id, game_type=None):
        """Wins divided by decided games played by the player (0.0 when no games)."""
        pid = _player_id_of(player_id)
        total = 0
        wins = 0
        for row in self._decided_games(game_type):
            if pid not in (row["player1_id"], row["player2_id"]):
                continue
            total += 1
            if row["winner_id"] == pid:
                wins += 1
        return wins / total if total else 0.0

    def get_win_rate_by_period(self, period_type="weekly", game_type=None):
        """Win rate per player per week or month. Returns a list of dictionaries."""
        if period_type not in PERIOD_TYPES:
            raise ValueError("period_type must be 'weekly' or 'monthly'")
        names = self._names()
        buckets = {}
        for row in self.db.fetch_finished_games(game_type):
            label = _period_label(row["start_time"], period_type)
            for pid in (row["player1_id"], row["player2_id"]):
                stats = buckets.setdefault((row["game_type"], label, pid), [0, 0])
                stats[0] += 1
                if row["winner_id"] == pid:
                    stats[1] += 1
        results = []
        for (gt, label, pid), (games, wins) in sorted(buckets.items()):
            results.append({
                "gameType": gt,
                "periodType": period_type,
                "periodLabel": label,
                "playerId": pid,
                "playerName": names.get(pid, pid),
                "games": games,
                "wins": wins,
                "winRate": round(wins / games, 4),
            })
        return results

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Win rate of a player grouped by opponent level. Returns {level: win_rate}."""
        pid = _player_id_of(player_id)
        levels = self._levels()
        buckets = {}
        for row in self.db.fetch_finished_games(game_type):
            if pid not in (row["player1_id"], row["player2_id"]):
                continue
            opponent = row["player2_id"] if row["player1_id"] == pid else row["player1_id"]
            level = levels.get(opponent, DEFAULT_LEVEL)
            games, wins = buckets.get(level, (0, 0))
            games += 1
            if row["winner_id"] == pid:
                wins += 1
            buckets[level] = (games, wins)
        return {level: round(wins / games, 4) for level, (games, wins) in sorted(buckets.items())}

    def _opening_sequences(self, game_type):
        sequences = []
        for row in self.db.fetch_finished_games(game_type):
            tokens = row["move_sequence"].split() if row["move_sequence"] else []
            if tokens:
                sequences.append(tokens[: self.opening_length])
        return sequences

    def mine_opening_patterns(self, game_type):
        """Mine frequent opening move sequences. Returns MoveSequencePattern-like dictionaries."""
        self._check_game_type(game_type)
        sequences = self._opening_sequences(game_type)
        if not sequences:
            return []
        patterns = _sequence_patterns(sequences, self.min_support, self.max_pattern_length)
        result = [
            {"sequence": " -> ".join(pattern), "support": support, "length": len(pattern)}
            for pattern, support in patterns.items()
        ]
        result.sort(key=lambda item: (-item["support"], -item["length"], item["sequence"]))
        return result

    def generate_opening_heatmap(self, game_type):
        """Build an OpeningHeatmap from frequent single-move opening patterns."""
        self._check_game_type(game_type)
        sequences = self._opening_sequences(game_type)
        patterns = _sequence_patterns(sequences, self.min_support, 1) if sequences else {}
        if game_type == "gomoku":
            values = [[0] * GOMOKU_SIZE for _ in range(GOMOKU_SIZE)]
            for (token,), support in patterns.items():
                cell = _parse_gomoku_token(token)
                if cell is not None:
                    values[cell[0]][cell[1]] += support
            row_labels = [str(GOMOKU_SIZE - r) for r in range(GOMOKU_SIZE)]
            col_labels = list(GOMOKU_COLUMNS)
            title = "Opening Heatmap - Gomoku (move frequency in openings)"
        else:
            values = [[0] * XIANGQI_COLS for _ in range(XIANGQI_ROWS)]
            for (token,), support in patterns.items():
                cell = _parse_xiangqi_destination(token)
                if cell is not None:
                    values[cell[0]][cell[1]] += support
            row_labels = [str(r) for r in range(XIANGQI_ROWS)]
            col_labels = list(XIANGQI_COLUMNS)
            title = "Opening Heatmap - Xiangqi (destination frequency in openings)"
        return {
            "gameType": game_type,
            "generatedAt": datetime.now().isoformat(timespec="seconds"),
            "cellValues": json.dumps(values),
            "heatmap": _render_heatmap(values, row_labels, col_labels, title),
            "patternCount": len(patterns),
        }

    def export_statistics_csv(self, file_path, days=DEFAULT_ACTIVITY_DAYS, period_type="weekly"):
        """Export statistics to CSV with a field-description header. Returns an ExportFile dictionary."""
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        names = self._names()
        rows = []
        for name, count in self.get_activity_ranking(days):
            rows.append(["activity_ranking", name, "all", f"last_{days}_days", "", "battle_count", count])
        for pid, name in names.items():
            for gt in (None, "gomoku", "xiangqi"):
                rate = self.get_win_rate(pid, gt)
                rows.append(["win_rate_overall", name, gt or "all", "all_time", "", "win_rate", round(rate, 4)])
            for level, rate in self.get_win_rate_by_opponent_level(pid).items():
                rows.append(["win_rate_opponent_level", name, "all", "all_time", level, "win_rate", rate])
        for item in self.get_win_rate_by_period(period_type):
            rows.append([
                "win_rate_period", item["playerName"], item["gameType"], item["periodLabel"],
                "", "win_rate", item["winRate"],
            ])
        description = [
            "# Field descriptions:",
            "# record_type: activity_ranking | win_rate_overall | win_rate_opponent_level | win_rate_period",
            "# player_name: display name of the player",
            "# game_type: gomoku, xiangqi or all",
            "# period: statistical window (last_N_days, all_time, or a weekly/monthly period label)",
            "# opponent_level: opponent level bucket (empty when not applicable)",
            "# metric: battle_count or win_rate",
            "# value: metric value (win_rate is between 0 and 1)",
        ]
        with open(file_path, "w", newline="", encoding="utf-8-sig") as handle:
            for line in description:
                handle.write(line + "\n")
            writer = csv.writer(handle)
            writer.writerow(["record_type", "player_name", "game_type", "period",
                             "opponent_level", "metric", "value"])
            writer.writerows(rows)
        return {
            "filePath": os.path.abspath(file_path),
            "format": "CSV",
            "createdAt": datetime.now().isoformat(timespec="seconds"),
            "rows": len(rows),
        }
