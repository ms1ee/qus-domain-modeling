"""Analytics center: activity ranking, win rates, move heatmap, sequence mining, CSV export."""

import csv
import math
import re
import time
from collections import Counter, defaultdict

SECONDS_PER_DAY = 86400
HEAT_CHARS = " .:-=+*#%@"
BOARD_SIZE = 15
COORD_PATTERN = re.compile(r"^([A-O])(\d{1,2})$")


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    def _player_names(self):
        return {pid: name for pid, name in self.db.list_players()}

    def _finished_games(self, game_type=None):
        return self.db.list_games(game_type=game_type, status="finished")

    def _player_finished_games(self, player_id, game_type=None):
        return [
            g for g in self._finished_games(game_type)
            if player_id in (g["player1_id"], g["player2_id"])
        ]

    @staticmethod
    def _sliding_window_count(sorted_times, low, high):
        """Count timestamps within [low, high] using a two-pointer sliding window."""
        left = 0
        last_right = -1
        for right, value in enumerate(sorted_times):
            if value > high:
                break
            last_right = right
            while left <= right and sorted_times[left] < low:
                left += 1
        return max(0, last_right - left + 1)

    # ------------------------------------------------------------------
    # Player activity
    # ------------------------------------------------------------------
    def get_activity_ranking(self, days=7, now=None):
        """Return [(player name, battle count)] for battles in the last `days` days, sorted desc."""
        now = time.time() if now is None else now
        low = now - days * SECONDS_PER_DAY
        timestamps = defaultdict(list)
        for game in self.db.list_games():
            for pid in (game["player1_id"], game["player2_id"]):
                timestamps[pid].append(game["start_time"])
        names = self._player_names()
        ranking = []
        for pid, times in timestamps.items():
            times.sort()
            count = self._sliding_window_count(times, low, now)
            if count > 0:
                ranking.append((names.get(pid, "玩家%s" % pid), count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ------------------------------------------------------------------
    # Win rate
    # ------------------------------------------------------------------
    def get_win_rate(self, player_id, game_type=None):
        games = self._player_finished_games(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Return {period_key: win_rate} for 'weekly' (ISO week) or 'monthly' buckets."""
        formats = {"weekly": "%G-W%V", "monthly": "%Y-%m"}
        if period not in formats:
            raise ValueError("period must be 'weekly' or 'monthly'")
        buckets = {}
        for game in self._player_finished_games(player_id, game_type):
            key = time.strftime(formats[period], time.localtime(game["start_time"]))
            wins, total = buckets.get(key, (0, 0))
            buckets[key] = (wins + (1 if game["winner_id"] == player_id else 0), total + 1)
        return {key: wins / total for key, (wins, total) in sorted(buckets.items())}

    def _overall_rates(self):
        stats = {}
        for game in self._finished_games():
            for pid in (game["player1_id"], game["player2_id"]):
                wins, total = stats.get(pid, (0, 0))
                stats[pid] = (wins + (1 if game["winner_id"] == pid else 0), total + 1)
        return {pid: wins / total for pid, (wins, total) in stats.items() if total}

    @staticmethod
    def _level_of(rate):
        if rate >= 0.6:
            return "高水平(胜率>=60%)"
        if rate >= 0.4:
            return "中水平(40%-60%)"
        return "低水平(胜率<40%)"

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return {opponent level: win rate}; opponent level is derived from their overall win rate."""
        rates = self._overall_rates()
        buckets = {
            "高水平(胜率>=60%)": [0, 0],
            "中水平(40%-60%)": [0, 0],
            "低水平(胜率<40%)": [0, 0],
        }
        for game in self._player_finished_games(player_id, game_type):
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            level = self._level_of(rates.get(opponent, 0.0))
            buckets[level][1] += 1
            if game["winner_id"] == player_id:
                buckets[level][0] += 1
        return {level: (wins / total if total else 0.0) for level, (wins, total) in buckets.items()}

    # ------------------------------------------------------------------
    # Opening heatmap
    # ------------------------------------------------------------------
    def get_opening_heatmap(self, game_type="gomoku"):
        """Count how often each board point was played across all games of the given type."""
        counts = [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        for game in self.db.list_games(game_type=game_type):
            for notation in self.db.get_moves(game["game_id"]):
                match = COORD_PATTERN.match(notation)
                if not match:
                    continue
                col = ord(match.group(1)) - ord("A")
                row = int(match.group(2)) - 1
                if 0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE:
                    counts[row][col] += 1
        return counts

    @staticmethod
    def render_heatmap(counts):
        """Render a 2D count matrix as an ASCII heatmap string."""
        max_count = max((max(row) for row in counts), default=0)
        size = len(counts[0]) if counts else 0
        lines = ["   " + "".join("%s " % chr(ord("A") + c) for c in range(size))]
        levels = len(HEAT_CHARS) - 1
        for r, row in enumerate(counts):
            cells = []
            for value in row:
                if value == 0 or max_count == 0:
                    char = HEAT_CHARS[0]
                else:
                    level = min(levels, max(1, math.ceil(value * levels / max_count)))
                    char = HEAT_CHARS[level]
                cells.append("%s " % char)
            lines.append("%2d " % (r + 1) + "".join(cells))
        lines.append("图例(低->高): '%s'" % HEAT_CHARS)
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Sequence pattern mining (PrefixSpan, SPMF-style)
    # ------------------------------------------------------------------
    @staticmethod
    def _prefixspan(sequences, min_support, max_length):
        results = []

        def grow(prefix, projected):
            if len(prefix) >= max_length:
                return
            support = Counter()
            for seq_index, pos in projected:
                support.update(set(sequences[seq_index][pos:]))
            for item in sorted(support):
                count = support[item]
                if count < min_support:
                    continue
                new_projected = []
                for seq_index, pos in projected:
                    seq = sequences[seq_index]
                    for j in range(pos, len(seq)):
                        if seq[j] == item:
                            new_projected.append((seq_index, j + 1))
                            break
                pattern = prefix + (item,)
                results.append((pattern, count))
                grow(pattern, new_projected)

        grow((), [(i, 0) for i in range(len(sequences))])
        return results

    def get_frequent_sequences(self, game_type="gomoku", min_support=2, max_length=3, top_n=20):
        """Return [(pattern tuple, support)] of frequent move sequences across games."""
        sequences = []
        for game in self.db.list_games(game_type=game_type):
            moves = self.db.get_moves(game["game_id"])
            if moves:
                sequences.append(moves)
        if not sequences:
            return []
        patterns = self._prefixspan(sequences, min_support, max_length)
        patterns.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return patterns[:top_n]

    # ------------------------------------------------------------------
    # CSV export
    # ------------------------------------------------------------------
    def export_csv(self, filepath, days=7, game_type="gomoku"):
        """Export all analysis results to a CSV file with description headers."""
        with open(filepath, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)

            writer.writerow(["# section: activity_ranking; fields: rank=排名, player_name=玩家名称, "
                             "battle_count=近%d天对局数" % days])
            writer.writerow(["rank", "player_name", "battle_count"])
            for rank, (name, count) in enumerate(self.get_activity_ranking(days), start=1):
                writer.writerow([rank, name, count])
            writer.writerow([])

            writer.writerow(["# section: win_rate; fields: player_id=玩家ID, player_name=玩家名称, "
                             "overall=总胜率, gomoku=五子棋胜率, xiangqi=象棋胜率"])
            writer.writerow(["player_id", "player_name", "overall", "gomoku", "xiangqi"])
            for pid, name in self.db.list_players():
                writer.writerow([
                    pid, name,
                    "%.4f" % self.get_win_rate(pid),
                    "%.4f" % self.get_win_rate(pid, "gomoku"),
                    "%.4f" % self.get_win_rate(pid, "xiangqi"),
                ])
            writer.writerow([])

            writer.writerow(["# section: frequent_sequences; fields: pattern=高频走法序列, "
                             "support=出现的对局数"])
            writer.writerow(["pattern", "support"])
            for pattern, support in self.get_frequent_sequences(game_type):
                writer.writerow([" ".join(pattern), support])
            writer.writerow([])

            writer.writerow(["# section: opening_heatmap; fields: row=行号, columns A-O=各落子点次数"])
            writer.writerow(["row"] + [chr(ord("A") + c) for c in range(BOARD_SIZE)])
            for r, row in enumerate(self.get_opening_heatmap(game_type), start=1):
                writer.writerow([r] + row)
