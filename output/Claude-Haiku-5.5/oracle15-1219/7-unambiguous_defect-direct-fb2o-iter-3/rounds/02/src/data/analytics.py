"""Data analysis center: activity ranking, win rates, sequence mining, heatmap, CSV export."""
import bisect
import csv
import os
import re
import time
from collections import Counter, defaultdict

SECONDS_PER_DAY = 86400
OPENING_LENGTH = 6
BOARD_SIZE = 15
COLUMNS = "ABCDEFGHIJKLMNO"
POSITION_RE = re.compile(r"^([A-O])(\d{1,2})$")
HEAT_RAMP = " .:-=+*#@"
PERIODS = ("weekly", "monthly")


def _opponent_level(finished_count):
    if finished_count < 5:
        return "novice"
    if finished_count < 20:
        return "intermediate"
    return "expert"


def prefixspan(sequences, min_support=2, max_length=3):
    """Mine frequent sequential patterns with the PrefixSpan projection method.

    Returns a list of (pattern_tuple, support) where support is the number of
    sequences containing the pattern as a (not necessarily contiguous) subsequence.
    """
    results = []

    def grow(prefix, projections):
        counts = Counter()
        for seq_index, pos in projections:
            seen = set()
            for item in sequences[seq_index][pos:]:
                if item not in seen:
                    seen.add(item)
                    counts[item] += 1
        for item in sorted(counts):
            support = counts[item]
            if support < min_support:
                continue
            pattern = prefix + (item,)
            results.append((pattern, support))
            if len(pattern) >= max_length:
                continue
            new_projections = []
            for seq_index, pos in projections:
                seq = sequences[seq_index]
                for k in range(pos, len(seq)):
                    if seq[k] == item:
                        new_projections.append((seq_index, k + 1))
                        break
            grow(pattern, new_projections)

    grow((), [(i, 0) for i in range(len(sequences))])
    return results


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ------------------------------------------------------- activity ranking
    def get_activity_ranking(self, days):
        """Battle frequency ranking over a sliding window of `days` days.

        Returns a list of (player name, battle count) sorted by count descending.
        """
        if days <= 0:
            raise ValueError("days must be positive")
        window_start = time.time() - days * SECONDS_PER_DAY
        start_times = defaultdict(list)
        for game in self.db.list_games():
            for pid in (game["player1_id"], game["player2_id"]):
                start_times[pid].append(game["start_time"])
        ranking = []
        for pid, times in start_times.items():
            times.sort()
            count = len(times) - bisect.bisect_left(times, window_start)
            if count > 0:
                name = self.db.get_player_name(pid) or f"player#{pid}"
                ranking.append((name, count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ---------------------------------------------------------------- winrate
    def _player_games(self, player_id, game_type=None):
        return [
            game for game in self.db.list_finished_games(game_type)
            if player_id in (game["player1_id"], game["player2_id"])
        ]

    def get_win_rate(self, player_id, game_type=None):
        games = self._player_games(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for game in games if game["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period, game_type=None):
        """Return {period_key: win_rate} for 'weekly' (ISO week) or 'monthly' buckets."""
        if period not in PERIODS:
            raise ValueError(f"period must be one of {PERIODS}")
        fmt = "%G-W%V" if period == "weekly" else "%Y-%m"
        buckets = defaultdict(lambda: [0, 0])
        for game in self._player_games(player_id, game_type):
            key = time.strftime(fmt, time.localtime(game["start_time"]))
            buckets[key][0] += 1
            if game["winner_id"] == player_id:
                buckets[key][1] += 1
        return {key: wins / total for key, (total, wins) in sorted(buckets.items())}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return {opponent_level: win_rate}; level is based on the opponent's finished battles."""
        totals = Counter()
        for game in self.db.list_finished_games():
            totals[game["player1_id"]] += 1
            totals[game["player2_id"]] += 1
        buckets = defaultdict(lambda: [0, 0])
        for game in self._player_games(player_id, game_type):
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            level = _opponent_level(totals[opponent])
            buckets[level][0] += 1
            if game["winner_id"] == player_id:
                buckets[level][1] += 1
        return {level: wins / total for level, (total, wins) in sorted(buckets.items())}

    # ------------------------------------------------------- behaviour mining
    def get_frequent_opening_sequences(self, min_support=2, max_length=3):
        """Frequent move subsequences in the opening (first 6 moves) of finished gomoku battles."""
        sequences = []
        for game in self.db.list_finished_games("gomoku"):
            tokens = game["move_sequence"].split()[:OPENING_LENGTH]
            if tokens:
                sequences.append(tokens)
        patterns = prefixspan(sequences, min_support, max_length)
        patterns.sort(key=lambda item: (-item[1], len(item[0]), item[0]))
        return patterns

    def get_opening_heatmap(self):
        """Count how often each board cell is used in the opening moves of gomoku battles."""
        matrix = [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        for game in self.db.list_games(game_type="gomoku"):
            for token in game["move_sequence"].split()[:OPENING_LENGTH]:
                match = POSITION_RE.match(token.upper())
                if not match:
                    continue
                col = COLUMNS.index(match.group(1))
                row = int(match.group(2)) - 1
                if 0 <= row < BOARD_SIZE:
                    matrix[row][col] += 1
        return matrix

    @staticmethod
    def render_heatmap(matrix):
        """Render a count matrix as an ASCII heatmap."""
        size = len(matrix)
        max_count = max((value for row in matrix for value in row), default=0)
        lines = [f"Opening Heatmap (first {OPENING_LENGTH} moves of gomoku battles)"]
        lines.append("    " + "".join(f"{col} " for col in COLUMNS[:size]))
        for r, row in enumerate(matrix):
            cells = []
            for count in row:
                if count <= 0 or max_count <= 0:
                    char = HEAT_RAMP[0]
                elif max_count == 1:
                    char = HEAT_RAMP[1]
                else:
                    idx = 1 + int((count - 1) * (len(HEAT_RAMP) - 2) / (max_count - 1))
                    char = HEAT_RAMP[min(idx, len(HEAT_RAMP) - 1)]
                cells.append(char + " ")
            lines.append(f"{r + 1:>3} " + "".join(cells))
        lines.append(f"Legend: '{HEAT_RAMP[0]}' = 0, '{HEAT_RAMP[1]}' = lowest ... "
                     f"'{HEAT_RAMP[-1]}' = highest (max count {max_count})")
        return "\n".join(lines)

    # ----------------------------------------------------------------- export
    def export_csv(self, filepath):
        """Export ranking, win rates and opening patterns to a CSV file with field descriptions."""
        folder = os.path.dirname(os.path.abspath(filepath))
        os.makedirs(folder, exist_ok=True)
        ranking = self.get_activity_ranking(7)
        players = self.db.list_players()
        patterns = self.get_frequent_opening_sequences()
        with open(filepath, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            handle.write("# Board Game Battle Analysis Export\n")
            handle.write(f"# Generated at: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
            handle.write("# Section 1: 7-day battle frequency ranking (sliding window, RFM Frequency)\n")
            handle.write("# Fields: rank = position in ranking; player_name = player name; "
                         "battle_count = battles started in the last 7 days\n")
            writer.writerow(["rank", "player_name", "battle_count"])
            for index, (name, count) in enumerate(ranking, 1):
                writer.writerow([index, name, count])
            handle.write("\n# Section 2: win rate statistics\n")
            handle.write("# Fields: player_name = player name; game_type = gomoku, xiangqi or all; "
                         "finished_battles = completed battles; wins = battles won; "
                         "win_rate = wins / finished_battles\n")
            writer.writerow(["player_name", "game_type", "finished_battles", "wins", "win_rate"])
            for player in players:
                for game_type in (None, "gomoku", "xiangqi"):
                    games = self._player_games(player["player_id"], game_type)
                    wins = sum(1 for g in games if g["winner_id"] == player["player_id"])
                    rate = wins / len(games) if games else 0.0
                    writer.writerow([player["name"], game_type or "all", len(games), wins,
                                     f"{rate:.4f}"])
            handle.write("\n# Section 3: frequent opening move sequences "
                         "(PrefixSpan over first 6 moves of gomoku battles)\n")
            handle.write("# Fields: sequence = moves joined by spaces; "
                         "support_battles = number of finished battles containing the sequence\n")
            writer.writerow(["sequence", "support_battles"])
            for pattern, support in patterns:
                writer.writerow([" ".join(pattern), support])
        return filepath
