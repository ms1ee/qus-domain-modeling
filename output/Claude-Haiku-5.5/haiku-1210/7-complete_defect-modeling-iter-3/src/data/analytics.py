"""Data analysis center: activity ranking, win rates, sequential pattern mining,
opening heatmaps and CSV export."""

import csv
import datetime
import os
import re
import time
from collections import Counter
from dataclasses import dataclass

SECONDS_PER_DAY = 86400
OPENING_DEPTH = 10
OPENING_MAX_LENGTH = 3
MIN_PATTERN_SUPPORT = 2
HEAT_LEVELS = ":-=+*#%@"
BOARD_SHAPES = {"gomoku": (15, 15), "xiangqi": (10, 9)}
COLUMN_LABELS = {"gomoku": "ABCDEFGHIJKLMNO", "xiangqi": "abcdefghi"}
GOMOKU_PATTERN = re.compile(r"([A-O])(\d{1,2})")
XIANGQI_PATTERN = re.compile(r"([a-i])(\d)([a-i])(\d)")


@dataclass(frozen=True)
class MoveSequencePattern:
    sequence: str
    support: int


def opponent_level(finished_games):
    """Classify an opponent by how many finished battles they have played."""
    if finished_games < 5:
        return "novice"
    if finished_games < 20:
        return "intermediate"
    return "expert"


def is_subsequence(pattern, sequence):
    iterator = iter(sequence)
    return all(item in iterator for item in pattern)


def mine_sequential_patterns(sequences, min_support=MIN_PATTERN_SUPPORT,
                             max_length=OPENING_MAX_LENGTH):
    """Level-wise (GSP-style) frequent sequential pattern mining.
    Returns a list of (tuple_pattern, support) sorted by support."""
    item_counts = Counter()
    for seq in sequences:
        item_counts.update(set(seq))
    frequent_items = sorted(item for item, count in item_counts.items() if count >= min_support)
    results = [((item,), item_counts[item]) for item in frequent_items]
    current = [(item,) for item in frequent_items]
    length = 1
    while current and length < max_length:
        length += 1
        next_level = []
        for prefix in current:
            for item in frequent_items:
                candidate = prefix + (item,)
                support = sum(1 for seq in sequences if is_subsequence(candidate, seq))
                if support >= min_support:
                    next_level.append((candidate, support))
        results.extend(next_level)
        current = [candidate for candidate, _ in next_level]
    results.sort(key=lambda entry: (-entry[1], -len(entry[0]), entry[0]))
    return results


def destination_of(game_type, notation):
    """Return (row, col) of the destination square of a notation, or None."""
    rows, cols = BOARD_SHAPES[game_type]
    if game_type == "gomoku":
        match = GOMOKU_PATTERN.fullmatch(notation.upper())
        if not match:
            return None
        row = int(match.group(2)) - 1
        col = ord(match.group(1)) - ord("A")
    else:
        match = XIANGQI_PATTERN.fullmatch(notation.lower())
        if not match:
            return None
        row = int(match.group(4))
        col = ord(match.group(3)) - ord("a")
    if 0 <= row < rows and 0 <= col < cols:
        return row, col
    return None


def render_heatmap(game_type, grid):
    """Render a count grid as an ASCII heatmap."""
    rows = len(grid)
    cols = len(grid[0]) if rows else 0
    peak = max((max(row) for row in grid), default=0)
    if peak == 0:
        return "（暂无足够数据生成热力图）"
    labels = COLUMN_LABELS[game_type]
    offset = 1 if game_type == "gomoku" else 0
    width = len(str(rows - 1 + offset))
    lines = [" " * (width + 1) + " ".join(labels[:cols])]
    for r in range(rows):
        cells = []
        for c in range(cols):
            value = grid[r][c]
            if value == 0:
                cells.append(".")
            else:
                index = min(len(HEAT_LEVELS) - 1, value * len(HEAT_LEVELS) // (peak + 1))
                cells.append(HEAT_LEVELS[index])
        lines.append(f"{str(r + offset).rjust(width)} " + " ".join(cells))
    lines.append(f"图例: '.'=0次  '{HEAT_LEVELS[0]}'(低频) ... '{HEAT_LEVELS[-1]}'(峰值 {peak} 次)")
    return "\n".join(lines)


class AnalyticsCenter:
    def __init__(self, db_manager):
        self.db = db_manager

    # ----- activity ranking ----------------------------------------------------
    def get_activity_ranking(self, days=7):
        """Sliding-window frequency ranking: battles started within the last `days` days.
        The window's lower bound slides with the current time on every call.
        Returns list of (player name, battle count) sorted by count descending."""
        if not isinstance(days, int) or days < 1:
            raise ValueError("days must be a positive integer")
        window_start = time.time() - days * SECONDS_PER_DAY
        rows = self.db.query(
            "SELECT p.name AS name, COUNT(g.game_id) AS cnt "
            "FROM players p JOIN games g "
            "ON g.player1_id = p.player_id OR g.player2_id = p.player_id "
            "WHERE g.start_time >= ? "
            "GROUP BY p.player_id ORDER BY cnt DESC, p.name ASC",
            (window_start,),
        )
        return [(row["name"], row["cnt"]) for row in rows]

    # ----- win rates -----------------------------------------------------------
    def _finished_games_of(self, player_id, game_type=None):
        sql = ("SELECT game_id, game_type, start_time, winner_id, player1_id, player2_id "
               "FROM games WHERE status = 'finished' AND (player1_id = ? OR player2_id = ?)")
        params = [player_id, player_id]
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        return self.db.query(sql, tuple(params))

    def _finished_game_counts(self):
        rows = self.db.query(
            "SELECT pid, COUNT(*) AS cnt FROM ("
            " SELECT player1_id AS pid FROM games WHERE status = 'finished'"
            " UNION ALL"
            " SELECT player2_id AS pid FROM games WHERE status = 'finished'"
            ") GROUP BY pid"
        )
        return {row["pid"]: row["cnt"] for row in rows}

    def get_win_rate(self, player_id, game_type=None):
        rows = self._finished_games_of(player_id, game_type)
        if not rows:
            return 0.0
        wins = sum(1 for row in rows if row["winner_id"] == player_id)
        return wins / len(rows)

    def get_win_rate_by_period(self, player_id, period_type, game_type=None):
        """Returns list of (period label, win rate, games) for 'weekly' or 'monthly'."""
        if period_type == "weekly":
            fmt = "%G-W%V"
        elif period_type == "monthly":
            fmt = "%Y-%m"
        else:
            raise ValueError("period_type must be 'weekly' or 'monthly'")
        buckets = {}
        for row in self._finished_games_of(player_id, game_type):
            label = datetime.datetime.fromtimestamp(row["start_time"]).strftime(fmt)
            bucket = buckets.setdefault(label, [0, 0])
            bucket[1] += 1
            if row["winner_id"] == player_id:
                bucket[0] += 1
        return [(label, wins / total, total)
                for label, (wins, total) in sorted(buckets.items())]

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Returns dict level -> win rate, levels: novice / intermediate / expert."""
        counts = self._finished_game_counts()
        buckets = {"novice": [0, 0], "intermediate": [0, 0], "expert": [0, 0]}
        for row in self._finished_games_of(player_id, game_type):
            opponent = row["player2_id"] if row["player1_id"] == player_id else row["player1_id"]
            bucket = buckets[opponent_level(counts.get(opponent, 0))]
            bucket[1] += 1
            if row["winner_id"] == player_id:
                bucket[0] += 1
        return {level: wins / total for level, (wins, total) in buckets.items() if total}

    # ----- behaviour analysis --------------------------------------------------
    def _opening_sequences(self, game_type, depth=OPENING_DEPTH):
        rows = self.db.query(
            "SELECT move_sequence FROM games WHERE game_type = ? AND move_sequence != ''",
            (game_type,),
        )
        return [row["move_sequence"].split()[:depth] for row in rows]

    def get_opening_patterns(self, game_type, min_support=MIN_PATTERN_SUPPORT,
                             depth=OPENING_DEPTH):
        """Frequent sequential move patterns within the opening of battles."""
        sequences = self._opening_sequences(game_type, depth)
        if not sequences:
            return []
        mined = mine_sequential_patterns(sequences, min_support, OPENING_MAX_LENGTH)
        return [MoveSequencePattern(" -> ".join(pattern), support) for pattern, support in mined]

    def build_opening_heatmap(self, game_type, depth=OPENING_DEPTH):
        """ASCII heatmap of destination squares used in the opening."""
        if game_type not in BOARD_SHAPES:
            raise ValueError("unsupported game type")
        rows, cols = BOARD_SHAPES[game_type]
        grid = [[0] * cols for _ in range(rows)]
        for sequence in self._opening_sequences(game_type, depth):
            for notation in sequence:
                position = destination_of(game_type, notation)
                if position is not None:
                    r, c = position
                    grid[r][c] += 1
        return render_heatmap(game_type, grid)

    # ----- export --------------------------------------------------------------
    @staticmethod
    def export_csv(file_path, description, header, rows):
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        with open(file_path, "w", newline="", encoding="utf-8") as handle:
            for line in description.splitlines():
                handle.write("# " + line + "\n")
            writer = csv.writer(handle)
            writer.writerow(header)
            writer.writerows(rows)
        return file_path

    def export_activity_ranking(self, file_path, days=7):
        ranking = self.get_activity_ranking(days)
        rows = [(index, name, count) for index, (name, count) in enumerate(ranking, start=1)]
        description = (
            f"Field description: rank = ranking position (1 is most active); "
            f"player_name = player display name; battles_last_{days}_days = number of battles "
            f"started within the last {days} days."
        )
        return self.export_csv(file_path, description,
                               ["rank", "player_name", f"battles_last_{days}_days"], rows)

    def export_win_rates(self, file_path):
        rows = []
        for player in self.db.list_players():
            games = self._finished_games_of(player["player_id"])
            rate = self.get_win_rate(player["player_id"])
            rows.append((player["player_id"], player["name"], len(games), f"{rate:.4f}"))
        description = (
            "Field description: player_id = unique player identifier; player_name = display name; "
            "finished_games = number of finished battles; win_rate = wins divided by finished battles "
            "(0.0 when none)."
        )
        return self.export_csv(file_path, description,
                               ["player_id", "player_name", "finished_games", "win_rate"], rows)

    def export_opening_patterns(self, file_path, game_type):
        patterns = self.get_opening_patterns(game_type)
        rows = [(pattern.sequence, pattern.support) for pattern in patterns]
        description = (
            "Field description: sequence = frequent move pattern inside the opening (first 10 moves); "
            "support = number of battles containing the pattern."
        )
        return self.export_csv(file_path, description, ["sequence", "support"], rows)
