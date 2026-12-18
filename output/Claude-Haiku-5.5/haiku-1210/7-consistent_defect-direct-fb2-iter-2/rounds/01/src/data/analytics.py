"""Data analysis center: activity ranking, win rates, sequence mining, heatmaps and CSV export."""

import bisect
import csv
import math
import re
import time
from collections import defaultdict

SECONDS_PER_DAY = 86400
HEATMAP_SHADES = " .:-=+*#%@"
PERIOD_FORMATS = {"weekly": "%Y-W%W", "monthly": "%Y-%m"}
# (level key, minimum finished games, maximum finished games or None)
OPPONENT_LEVELS = (
    ("novice", 0, 4),
    ("intermediate", 5, 19),
    ("expert", 20, None),
)
GOMOKU_TOKEN = re.compile(r"^([A-Oa-o])(\d{1,2})$")
XIANGQI_TOKEN = re.compile(r"^([a-i])(\d)([a-i])(\d)$")


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ------------------------------------------------------------------
    # Player activity (sliding window over battle timestamps, RFM-style frequency)
    # ------------------------------------------------------------------
    def _recent_battle_counts(self, days=7, now=None):
        now = time.time() if now is None else now
        window_start = now - days * SECONDS_PER_DAY
        timeline = defaultdict(list)
        for row in self.db.fetch_games():
            for pid in (row["player1_id"], row["player2_id"]):
                timeline[pid].append(row["start_time"])
        counts = {}
        for pid, times in timeline.items():
            times.sort()
            # Sliding window [window_start, now] answered by two binary searches.
            left = bisect.bisect_left(times, window_start)
            right = bisect.bisect_right(times, now)
            counts[pid] = right - left
        return counts

    def get_activity_ranking(self, days=7, now=None):
        counts = self._recent_battle_counts(days, now)
        names = {row["player_id"]: row["name"] for row in self.db.fetch_players()}
        ranking = [
            (names.get(pid, f"玩家#{pid}"), count)
            for pid, count in counts.items()
            if count > 0
        ]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ------------------------------------------------------------------
    # Win rate statistics
    # ------------------------------------------------------------------
    def _finished_games_of(self, player_id, game_type=None):
        rows = self.db.fetch_games(game_type=game_type, status="finished")
        return [r for r in rows if player_id in (r["player1_id"], r["player2_id"])]

    def get_win_rate(self, player_id, game_type=None):
        games = self._finished_games_of(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for game in games if game["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        if period not in PERIOD_FORMATS:
            raise ValueError("period must be 'weekly' or 'monthly'")
        fmt = PERIOD_FORMATS[period]
        tallies = {}
        for game in self._finished_games_of(player_id, game_type):
            label = time.strftime(fmt, time.localtime(game["start_time"]))
            entry = tallies.setdefault(label, [0, 0])
            entry[0] += 1
            if game["winner_id"] == player_id:
                entry[1] += 1
        return {label: wins / total for label, (total, wins) in sorted(tallies.items())}

    @staticmethod
    def _level_of(finished_count):
        for key, low, high in OPPONENT_LEVELS:
            if finished_count >= low and (high is None or finished_count <= high):
                return key
        return OPPONENT_LEVELS[0][0]

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        all_finished = self.db.fetch_games(status="finished")
        experience = defaultdict(int)
        for row in all_finished:
            experience[row["player1_id"]] += 1
            experience[row["player2_id"]] += 1

        tallies = {key: [0, 0] for key, _, _ in OPPONENT_LEVELS}
        for game in self._finished_games_of(player_id, game_type):
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            entry = tallies[self._level_of(experience[opponent])]
            entry[0] += 1
            if game["winner_id"] == player_id:
                entry[1] += 1
        return {
            key: {"games": total, "win_rate": (wins / total) if total else 0.0}
            for key, (total, wins) in tallies.items()
        }

    # ------------------------------------------------------------------
    # Sequence pattern mining (PrefixSpan-style, SPMF-like frequent sequences)
    # ------------------------------------------------------------------
    @staticmethod
    def mine_frequent_sequences(sequences, min_support, max_length=3):
        """Return [(pattern_tuple, support)] for frequent (gapped) subsequences."""
        results = {}

        def grow(prefix, projected):
            if len(prefix) >= max_length:
                return
            support = defaultdict(int)
            next_pos = defaultdict(dict)
            for seq_index, start in projected:
                seq = sequences[seq_index]
                first_seen = {}
                for j in range(start, len(seq)):
                    first_seen.setdefault(seq[j], j)
                for item, j in first_seen.items():
                    support[item] += 1
                    next_pos[item][seq_index] = j + 1
            for item in sorted(support):
                count = support[item]
                if count < min_support:
                    continue
                pattern = prefix + (item,)
                results[pattern] = count
                grow(pattern, list(next_pos[item].items()))

        grow((), [(index, 0) for index in range(len(sequences))])
        return sorted(results.items(), key=lambda kv: (-kv[1], -len(kv[0]), kv[0]))

    def get_opening_patterns(self, game_type, max_length=3, opening_length=10, min_support=None):
        sequences = []
        for row in self.db.fetch_games(game_type=game_type):
            tokens = row["move_sequence"].split()[:opening_length]
            if tokens:
                sequences.append(tokens)
        if not sequences:
            return []
        if min_support is None:
            min_support = max(2, int(math.ceil(0.2 * len(sequences))))
        patterns = self.mine_frequent_sequences(sequences, min_support, max_length)
        return [(pattern, support) for pattern, support in patterns if len(pattern) >= 2]

    # ------------------------------------------------------------------
    # Opening heatmap
    # ------------------------------------------------------------------
    @staticmethod
    def _shape(game_type):
        if game_type == "gomoku":
            return 15, 15
        if game_type == "xiangqi":
            return 10, 9
        raise ValueError(f"unsupported game type: {game_type}")

    @staticmethod
    def _parse_cell(game_type, token):
        """Return (row, col) of the square a move token places a piece on, or None."""
        if game_type == "gomoku":
            match = GOMOKU_TOKEN.match(token)
            if not match:
                return None
            col = ord(match.group(1).upper()) - ord("A")
            row = int(match.group(2)) - 1
            if 0 <= row < 15 and 0 <= col < 15:
                return row, col
            return None
        match = XIANGQI_TOKEN.match(token.lower())
        if not match:
            return None
        row = int(match.group(4))
        col = ord(match.group(3)) - ord("a")
        if 0 <= row < 10 and 0 <= col < 9:
            return row, col
        return None

    def build_heatmap(self, game_type):
        rows, cols = self._shape(game_type)
        grid = [[0] * cols for _ in range(rows)]
        for row in self.db.fetch_games(game_type=game_type):
            for token in row["move_sequence"].split():
                cell = self._parse_cell(game_type, token)
                if cell is not None:
                    grid[cell[0]][cell[1]] += 1
        return grid

    @staticmethod
    def _shade(count, max_value):
        if count <= 0 or max_value <= 0:
            return " "
        index = 1 + int((count / max_value) * (len(HEATMAP_SHADES) - 2))
        return HEATMAP_SHADES[min(index, len(HEATMAP_SHADES) - 1)]

    def render_heatmap(self, game_type):
        grid = self.build_heatmap(game_type)
        max_value = max((max(row) for row in grid), default=0)
        total = sum(sum(row) for row in grid)
        if game_type == "gomoku":
            header = "ABCDEFGHIJKLMNO"
            labels = [f"{r + 1:>2}" for r in range(len(grid))]
        else:
            header = "abcdefghi"
            labels = [f"{r:>2}" for r in range(len(grid))]
        lines = [
            f"开局热力图 Opening Heatmap ({'五子棋' if game_type == 'gomoku' else '中国象棋'}), 统计落子总数: {total}",
            "   " + "".join(f"{ch} " for ch in header),
        ]
        for label, row in zip(labels, grid):
            cells = "".join(self._shade(count, max_value) + " " for count in row)
            lines.append(f"{label} {cells}")
        lines.append(f"图例: ' '=0  '.'~'@' 按出现次数递增，最大值 = {max_value}")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # CSV export
    # ------------------------------------------------------------------
    def export_csv(self, filepath, days=7):
        try:
            recent = self._recent_battle_counts(days)
            finished = self.db.fetch_games(status="finished")
            players = self.db.fetch_players()
            stats = defaultdict(lambda: [0, 0])  # pid -> [finished games, wins]
            for game in finished:
                for pid in (game["player1_id"], game["player2_id"]):
                    stats[pid][0] += 1
                    if game["winner_id"] == pid:
                        stats[pid][1] += 1
            patterns = []
            for game_type in ("gomoku", "xiangqi"):
                for pattern, support in self.get_opening_patterns(game_type):
                    patterns.append((game_type, " -> ".join(pattern), support))

            with open(filepath, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.writer(handle)
                writer.writerow(["# Battle Data Analysis Report"])
                writer.writerow(["# Section 1: player_summary"])
                writer.writerow(["# Field descriptions:"])
                writer.writerow(["# player_id: unique player identifier"])
                writer.writerow([f"# recent_battles_{days}d: battles started within the last {days} days (sliding window)"])
                writer.writerow(["# finished_games: number of completed battles"])
                writer.writerow(["# wins: number of battles won"])
                writer.writerow(["# win_rate: wins / finished_games (0.0 if none)"])
                writer.writerow(["player_id", "player_name", f"recent_battles_{days}d",
                                 "finished_games", "wins", "win_rate"])
                for player in players:
                    pid = player["player_id"]
                    total, wins = stats[pid]
                    rate = wins / total if total else 0.0
                    writer.writerow([pid, player["name"], recent.get(pid, 0), total, wins, f"{rate:.4f}"])
                writer.writerow([])
                writer.writerow(["# Section 2: opening_patterns"])
                writer.writerow(["# Field descriptions:"])
                writer.writerow(["# game_type: gomoku or xiangqi"])
                writer.writerow(["# pattern: frequent move subsequence in the first 10 moves"])
                writer.writerow(["# support: number of games containing the pattern"])
                writer.writerow(["game_type", "pattern", "support"])
                for game_type, text, support in patterns:
                    writer.writerow([game_type, text, support])
            return True
        except OSError:
            return False
