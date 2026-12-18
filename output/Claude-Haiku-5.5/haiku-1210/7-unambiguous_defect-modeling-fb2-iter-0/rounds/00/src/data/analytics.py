"""Data analysis center: activity ranking, win rates, sequence mining, heatmaps and CSV export."""

import bisect
import csv
import re
import time
from collections import Counter
from dataclasses import dataclass

SECONDS_PER_DAY = 86400
HEAT_CHARS = " .:-=+*#%@"
GOMOKU_COLUMNS = "ABCDEFGHIJKLMNO"
XIANGQI_COLUMNS = "abcdefghi"
BOARD_DIMENSIONS = {"gomoku": (15, 15), "xiangqi": (10, 9)}
GOMOKU_POSITION = re.compile(r"^([A-O])(\d{1,2})$")
XIANGQI_MOVE = re.compile(r"^([a-i])(\d)([a-i])(\d)$")


def opponent_level(battle_count):
    """Classify an opponent by how many finished battles they have played."""
    if battle_count < 5:
        return "novice"
    if battle_count < 20:
        return "intermediate"
    return "expert"


def is_subsequence(pattern, sequence):
    iterator = iter(sequence)
    return all(item in iterator for item in pattern)


@dataclass
class MoveSequencePattern:
    sequence: str
    support: int


@dataclass
class OpeningHeatmap:
    game_type: str
    intensity_matrix: list
    ascii_output: str


def render_heatmap(game_type, matrix):
    """Render an intensity matrix as an ASCII heatmap."""
    rows, cols = len(matrix), len(matrix[0]) if matrix else 0
    labels = GOMOKU_COLUMNS if game_type == "gomoku" else XIANGQI_COLUMNS
    max_value = max((max(row) for row in matrix), default=0)
    lines = [f"Opening Heatmap ({game_type}) - opening moves intensity"]
    lines.append("   " + " ".join(labels[:cols]))
    for r in range(rows):
        cells = []
        for c in range(cols):
            value = matrix[r][c]
            if value == 0 or max_value == 0:
                cells.append(" ")
                continue
            level = round(value / max_value * (len(HEAT_CHARS) - 1))
            level = max(1, min(level, len(HEAT_CHARS) - 1))
            cells.append(HEAT_CHARS[level])
        lines.append(f"{r + 1:>2} " + " ".join(cells) if game_type == "gomoku"
                     else f"{r:>2} " + " ".join(cells))
    lines.append(f"Legend: ' ' = 0, '.' = low, '@' = high (max count = {max_value})")
    return "\n".join(lines)


class AnalyticsCenter:
    """Computes statistics from the DataStore (DatabaseManager)."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    def _player_names(self):
        return {p["player_id"]: p["name"] for p in self.db_manager.list_players()}

    def _finished_games_for(self, player_id, game_type=None):
        games = self.db_manager.fetch_games(game_type=game_type, status="finished")
        return [g for g in games if player_id in (g["player1_id"], g["player2_id"])]

    # ------------------------------------------------------------------
    # Player activity (sliding window over recent battles)
    # ------------------------------------------------------------------
    def get_activity_ranking(self, days=7):
        """Return [(player name, battle count)] for battles inside the last `days` days."""
        now = time.time()
        games = sorted(self.db_manager.fetch_games(), key=lambda g: g["start_time"])
        times = [g["start_time"] for g in games]
        window_start = now - days * SECONDS_PER_DAY
        left = bisect.bisect_left(times, window_start)
        right = bisect.bisect_right(times, now)
        counts = Counter()
        for game in games[left:right]:
            counts[game["player1_id"]] += 1
            counts[game["player2_id"]] += 1
        names = self._player_names()
        ordered = sorted(counts.items(), key=lambda item: (-item[1], names.get(item[0], item[0])))
        return [(names.get(pid, pid), count) for pid, count in ordered]

    # ------------------------------------------------------------------
    # Win rates
    # ------------------------------------------------------------------
    def get_win_rate(self, player_id, game_type=None):
        games = self._finished_games_for(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, game_type=None, period="weekly"):
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        fmt = "%G-W%V" if period == "weekly" else "%Y-%m"
        buckets = {}
        for game in self._finished_games_for(player_id, game_type):
            key = time.strftime(fmt, time.localtime(game["start_time"]))
            wins, total = buckets.get(key, (0, 0))
            buckets[key] = (wins + (1 if game["winner_id"] == player_id else 0), total + 1)
        return {key: wins / total for key, (wins, total) in sorted(buckets.items())}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        all_finished = self.db_manager.fetch_games(status="finished")
        battle_counts = Counter()
        for game in all_finished:
            battle_counts[game["player1_id"]] += 1
            battle_counts[game["player2_id"]] += 1
        buckets = {}
        for game in self._finished_games_for(player_id, game_type):
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            level = opponent_level(battle_counts.get(opponent, 0))
            wins, total = buckets.get(level, (0, 0))
            buckets[level] = (wins + (1 if game["winner_id"] == player_id else 0), total + 1)
        return {level: wins / total for level, (wins, total) in buckets.items()}

    # ------------------------------------------------------------------
    # Sequential pattern mining (GSP-style level-wise mining)
    # ------------------------------------------------------------------
    def mine_frequent_sequences(self, game_type, min_support=2, max_length=3,
                                opening_moves=10, top_n=10):
        sequences = []
        for game in self.db_manager.fetch_games(game_type=game_type, status="finished"):
            moves = game["move_sequence"].split()[:opening_moves]
            if moves:
                sequences.append(moves)
        if not sequences:
            return []

        item_support = Counter()
        for seq in sequences:
            for item in set(seq):
                item_support[item] += 1
        current = {(item,): sup for item, sup in item_support.items() if sup >= min_support}
        if not current:
            return []
        all_patterns = dict(current)
        frequent_items = [pattern[0] for pattern in current]

        for _ in range(2, max_length + 1):
            candidates = {prefix + (item,) for prefix in current for item in frequent_items}
            next_level = {}
            for candidate in candidates:
                support = sum(1 for seq in sequences if is_subsequence(candidate, seq))
                if support >= min_support:
                    next_level[candidate] = support
            if not next_level:
                break
            all_patterns.update(next_level)
            current = next_level

        multi = {p: s for p, s in all_patterns.items() if len(p) >= 2}
        chosen = multi if multi else all_patterns
        ordered = sorted(chosen.items(), key=lambda kv: (-kv[1], -len(kv[0]), kv[0]))
        return [MoveSequencePattern(sequence=" -> ".join(p), support=s) for p, s in ordered[:top_n]]

    # ------------------------------------------------------------------
    # Opening heatmap
    # ------------------------------------------------------------------
    @staticmethod
    def _destination(game_type, coordinate):
        if game_type == "gomoku":
            match = GOMOKU_POSITION.match(coordinate)
            if not match:
                return None
            row = int(match.group(2)) - 1
            col = ord(match.group(1)) - ord("A")
        else:
            match = XIANGQI_MOVE.match(coordinate)
            if not match:
                return None
            col = ord(match.group(3)) - ord("a")
            row = int(match.group(4))
        return row, col

    def build_opening_heatmap(self, game_type, opening_moves=10):
        if game_type not in BOARD_DIMENSIONS:
            raise ValueError(f"unsupported game type: {game_type}")
        rows, cols = BOARD_DIMENSIONS[game_type]
        matrix = [[0] * cols for _ in range(rows)]
        for game in self.db_manager.fetch_games(game_type=game_type):
            for coordinate in game["move_sequence"].split()[:opening_moves]:
                dest = self._destination(game_type, coordinate)
                if dest is not None and 0 <= dest[0] < rows and 0 <= dest[1] < cols:
                    matrix[dest[0]][dest[1]] += 1
        return OpeningHeatmap(game_type=game_type, intensity_matrix=matrix,
                              ascii_output=render_heatmap(game_type, matrix))

    # ------------------------------------------------------------------
    # CSV export
    # ------------------------------------------------------------------
    def export_csv(self, file_path, days=7):
        ranking = self.get_activity_ranking(days=days)
        players = self.db_manager.list_players()
        with open(file_path, "w", newline="", encoding="utf-8") as handle:
            handle.write(f"# Section 1: player activity ranking (window = last {days} days)\n")
            handle.write("# Field descriptions: rank = position in ranking (1 = most active); "
                         "player_name = display name; battle_count = battles started inside the window\n")
            writer = csv.writer(handle)
            writer.writerow(["rank", "player_name", "battle_count"])
            for rank, (name, count) in enumerate(ranking, 1):
                writer.writerow([rank, name, count])
            handle.write("\n")

            handle.write("# Section 2: win rates\n")
            handle.write("# Field descriptions: player_id = player identifier; player_name = display name; "
                         "game_type = all/gomoku/xiangqi; win_rate = wins divided by finished battles (0-1)\n")
            writer.writerow(["player_id", "player_name", "game_type", "win_rate"])
            for player in players:
                for game_type in (None, "gomoku", "xiangqi"):
                    rate = self.get_win_rate(player["player_id"], game_type)
                    writer.writerow([player["player_id"], player["name"], game_type or "all", f"{rate:.4f}"])
            handle.write("\n")

            handle.write("# Section 3: frequent opening move sequences\n")
            handle.write("# Field descriptions: game_type = gomoku/xiangqi; sequence = ordered opening moves; "
                         "support = number of finished battles containing the sequence\n")
            writer.writerow(["game_type", "sequence", "support"])
            for game_type in ("gomoku", "xiangqi"):
                for pattern in self.mine_frequent_sequences(game_type):
                    writer.writerow([game_type, pattern.sequence, pattern.support])
        return file_path
