"""Data analysis center: activity ranking, win rates, sequence mining and CSV export."""
import bisect
import csv
import os
import re
import time
from collections import Counter, defaultdict

DAY_SECONDS = 86400
OPENING_LENGTH = 10
HEAT_RAMP = " .:-=+*#%@"
GOMOKU_PATTERN = re.compile(r"([A-Oa-o])(\d{1,2})")
XIANGQI_PATTERN = re.compile(r"([a-iA-I])(\d)([a-iA-I])(\d)")


class AnalyticsCenter:
    """Read-only analytics over the battle records stored in the database."""

    def __init__(self, db_manager):
        self.db = db_manager

    def _names(self):
        return {row["player_id"]: row["name"] for row in self.db.list_players()}

    def _games_of(self, player_id, game_type=None):
        return [g for g in self.db.list_finished_games(game_type)
                if player_id in (g["player1_id"], g["player2_id"])]

    # ------------------------------------------------------- activity ranking
    def get_activity_ranking(self, days):
        """Battle frequency per player inside a sliding window of `days` days."""
        if days <= 0:
            return []
        window_start = time.time() - days * DAY_SECONDS
        timeline = defaultdict(list)
        for game in self.db.list_games():
            for pid in (game["player1_id"], game["player2_id"]):
                timeline[pid].append(game["start_time"])
        names = self._names()
        ranking = []
        for pid, stamps in timeline.items():
            if pid not in names:
                continue
            stamps.sort()
            count = len(stamps) - bisect.bisect_left(stamps, window_start)
            if count > 0:
                ranking.append((names[pid], count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # --------------------------------------------------------------- win rates
    def get_win_rate(self, player_id, game_type=None):
        games = self._games_of(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period, game_type=None):
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        fmt = "%G-W%V" if period == "weekly" else "%Y-%m"
        buckets = defaultdict(lambda: [0, 0])
        for game in self._games_of(player_id, game_type):
            label = time.strftime(fmt, time.localtime(game["start_time"]))
            buckets[label][0] += 1
            if game["winner_id"] == player_id:
                buckets[label][1] += 1
        return {label: wins / total for label, (total, wins) in sorted(buckets.items())}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Classify opponents by their overall win rate: strong / medium / weak."""
        all_finished = self.db.list_finished_games(game_type)
        opp_stats = defaultdict(lambda: [0, 0])  # opponent -> [games, wins]
        for game in all_finished:
            for pid in (game["player1_id"], game["player2_id"]):
                opp_stats[pid][0] += 1
                if game["winner_id"] == pid:
                    opp_stats[pid][1] += 1

        def level_of(rate):
            if rate >= 0.6:
                return "strong"
            if rate >= 0.4:
                return "medium"
            return "weak"

        result = {level: {"games": 0, "wins": 0, "win_rate": 0.0}
                  for level in ("strong", "medium", "weak")}
        for game in self._games_of(player_id, game_type):
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            total, wins = opp_stats[opponent]
            level = level_of(wins / total if total else 0.0)
            result[level]["games"] += 1
            if game["winner_id"] == player_id:
                result[level]["wins"] += 1
        for info in result.values():
            info["win_rate"] = info["wins"] / info["games"] if info["games"] else 0.0
        return result

    # -------------------------------------------------- opening heat & patterns
    def get_move_counts(self, game_type=None):
        """Count every move token played across all finished games."""
        counts = Counter()
        for game in self.db.list_finished_games(game_type):
            counts.update(game["move_sequence"].split())
        return counts

    def get_frequent_sequences(self, game_type=None, length=2, min_support=2):
        """Frequent consecutive move patterns in openings (SPMF-style support counting)."""
        if length < 2:
            raise ValueError("length must be at least 2")
        support = Counter()
        for game in self.db.list_finished_games(game_type):
            moves = game["move_sequence"].split()[:OPENING_LENGTH]
            patterns = {tuple(moves[i:i + length]) for i in range(len(moves) - length + 1)}
            support.update(patterns)
        result = [(pattern, count) for pattern, count in support.items() if count >= min_support]
        result.sort(key=lambda item: (-item[1], item[0]))
        return result

    def _heat_grid(self, game_type):
        if game_type == "gomoku":
            rows, cols = 15, 15
        else:
            rows, cols = 10, 9
        grid = [[0] * cols for _ in range(rows)]
        for token, count in self.get_move_counts(game_type).items():
            if game_type == "gomoku":
                match = GOMOKU_PATTERN.fullmatch(token)
                if match:
                    col = ord(match.group(1).upper()) - ord("A")
                    row = int(match.group(2)) - 1
                    if 0 <= row < rows and 0 <= col < cols:
                        grid[row][col] += count
            else:
                match = XIANGQI_PATTERN.fullmatch(token)
                if match:
                    for c_letter, r_digit in ((match.group(1), match.group(2)),
                                              (match.group(3), match.group(4))):
                        col = ord(c_letter.lower()) - ord("a")
                        row = int(r_digit)
                        if 0 <= row < rows and 0 <= col < cols:
                            grid[row][col] += count
        return grid

    def render_heatmap(self, game_type="gomoku"):
        """Return an ASCII heatmap of move frequencies for the given game type."""
        grid = self._heat_grid(game_type)
        peak = max((max(row) for row in grid), default=0) or 1
        levels = len(HEAT_RAMP) - 1
        lines = []
        if game_type == "gomoku":
            lines.append("   " + " ".join(chr(ord("A") + c) for c in range(15)))
            for r, row in enumerate(grid):
                chars = " ".join(self._heat_char(v, peak, levels) for v in row)
                lines.append(f"{r + 1:>2} {chars}")
        else:
            lines.append("   " + " ".join(chr(ord("a") + c) for c in range(9)))
            for r, row in enumerate(grid):
                chars = " ".join(self._heat_char(v, peak, levels) for v in row)
                lines.append(f"{r:>2} {chars}")
        lines.append(f"Legend: '{HEAT_RAMP[0]}' = 0 ... '{HEAT_RAMP[-1]}' = peak ({peak})")
        return "\n".join(lines)

    @staticmethod
    def _heat_char(value, peak, levels):
        if value <= 0:
            return HEAT_RAMP[0]
        index = max(1, round(value * levels / peak))
        return HEAT_RAMP[min(index, levels)]

    # ------------------------------------------------------------------ export
    def export_csv(self, file_path, days=7, game_type=None):
        """Export activity, win rate, opening and sequence results with a description header."""
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        ranking = self.get_activity_ranking(days)
        names = self._names()
        with open(file_path, "w", newline="", encoding="utf-8") as handle:
            handle.write("# Board game battle data analysis export\n")
            handle.write("# Field description:\n")
            handle.write("#   category - record type: activity / win_rate / opening / sequence\n")
            handle.write("#   key - player name, move token, or move pattern\n")
            handle.write("#   value - numeric result (battle count, win rate, frequency or support)\n")
            handle.write("#   description - meaning of the value\n")
            writer = csv.writer(handle)
            writer.writerow(["category", "key", "value", "description"])
            for name, count in ranking:
                writer.writerow(["activity", name, count,
                                 f"Battles in last {days} days (RFM frequency)"])
            for pid, name in sorted(names.items()):
                rate = self.get_win_rate(pid, game_type)
                writer.writerow(["win_rate", name, f"{rate:.4f}",
                                 "Win rate over finished games"])
            for token, count in self.get_move_counts(game_type).most_common():
                writer.writerow(["opening", token, count, "Times the move was played"])
            for length in (2, 3):
                for pattern, support in self.get_frequent_sequences(game_type, length, 2):
                    writer.writerow(["sequence", " ".join(pattern), support,
                                     "Number of games containing this opening sequence"])
        return file_path
