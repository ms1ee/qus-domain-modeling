"""Data analysis center: activity ranking, win rates, opening heatmap,
sequence pattern mining and CSV export."""

import csv
import os
import re
import time
from collections import Counter, defaultdict
from datetime import datetime

SECONDS_PER_DAY = 86400
BOARD_SHAPES = {"gomoku": (15, 15), "xiangqi": (10, 9)}
GOMOKU_LETTERS = "ABCDEFGHIJKLMNO"
XIANGQI_LETTERS = "abcdefghi"
HEAT_SCALE = " .:-=+*#%@"
REPORT_TYPES = ("FREQUENCY", "WIN_RATE", "BEHAVIOR")
PERIOD_TYPES = ("WEEKLY", "MONTHLY")


class AnalyticsCenter:
    """Computes player activity, win rates and opening behaviour statistics."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ----- player activity -----

    @staticmethod
    def _window_count(sorted_times, window_start, window_end):
        """Sliding window over time-sorted timestamps: count those inside [start, end]."""
        count = 0
        for timestamp in sorted_times:
            if timestamp > window_end:
                break
            if timestamp >= window_start:
                count += 1
        return count

    def get_activity_ranking(self, days=7, now=None):
        """Return [(player name, battle count)] for battles in the last `days` days,
        sorted by battle count (descending)."""
        if days <= 0:
            raise ValueError("统计天数必须为正整数")
        now = time.time() if now is None else now
        window_start = now - days * SECONDS_PER_DAY
        times = defaultdict(list)
        for game in self.db.list_games():
            times[game["player1_id"]].append(game["start_time"])
            times[game["player2_id"]].append(game["start_time"])
        ranking = []
        for player in self.db.list_players():
            timestamps = sorted(times.get(player["player_id"], []))
            count = self._window_count(timestamps, window_start, now)
            ranking.append((player["name"], count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----

    def _finished_for(self, player_id, game_type=None):
        return [
            game
            for game in self.db.list_finished_games(game_type)
            if player_id in (game["player1_id"], game["player2_id"])
        ]

    @staticmethod
    def _rate(games, player_id):
        if not games:
            return 0.0
        wins = sum(1 for game in games if game["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate(self, player_id, game_type=None):
        return self._rate(self._finished_for(str(player_id), game_type), str(player_id))

    @staticmethod
    def _period_label(timestamp, period_type):
        moment = datetime.fromtimestamp(timestamp)
        if period_type == "WEEKLY":
            year, week, _ = moment.isocalendar()
            return "%d-W%02d" % (year, week)
        return "%d-%02d" % (moment.year, moment.month)

    def get_period_win_rates(self, player_id, period_type="WEEKLY", game_type=None):
        """Return {period label: win rate} grouped by week or month."""
        period = str(period_type).upper()
        if period not in PERIOD_TYPES:
            raise ValueError("未知的周期类型: %s" % period_type)
        player_id = str(player_id)
        buckets = defaultdict(list)
        for game in self._finished_for(player_id, game_type):
            buckets[self._period_label(game["start_time"], period)].append(game)
        return {label: self._rate(games, player_id) for label, games in sorted(buckets.items())}

    @staticmethod
    def _level_of(rate):
        if rate >= 0.6:
            return "STRONG"
        if rate >= 0.4:
            return "MEDIUM"
        return "WEAK"

    def _overall_rates(self):
        rates = {}
        for player in self.db.list_players():
            pid = player["player_id"]
            rates[pid] = self._rate(self._finished_for(pid), pid)
        return rates

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return {opponent level: win rate}. Opponent level is derived from
        the opponent's overall win rate (STRONG >= 0.6, MEDIUM >= 0.4, WEAK otherwise)."""
        player_id = str(player_id)
        rates = self._overall_rates()
        buckets = defaultdict(list)
        for game in self._finished_for(player_id, game_type):
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            buckets[self._level_of(rates.get(opponent, 0.0))].append(game)
        return {level: self._rate(games, player_id) for level, games in sorted(buckets.items())}

    # ----- opening heatmap and sequence patterns -----

    @staticmethod
    def _token_position(game_type, token):
        """Map a move token to a (row, col) board position (destination for xiangqi)."""
        rows, cols = BOARD_SHAPES[game_type]
        if game_type == "gomoku":
            match = re.fullmatch(r"([A-Oa-o])(\d{1,2})", token)
            if not match:
                return None
            row = int(match.group(2)) - 1
            col = ord(match.group(1).upper()) - ord("A")
        else:
            match = re.fullmatch(r"([a-iA-I])(\d)([a-iA-I])(\d)", token)
            if not match:
                return None
            row = int(match.group(4))
            col = ord(match.group(3).lower()) - ord("a")
        if 0 <= row < rows and 0 <= col < cols:
            return row, col
        return None

    @staticmethod
    def _render_heatmap(game_type, matrix):
        letters = GOMOKU_LETTERS if game_type == "gomoku" else XIANGQI_LETTERS
        max_value = max((max(row) for row in matrix), default=0)
        lines = ["Opening Heatmap (%s)" % game_type]
        lines.append("   " + "".join("%s " % letter for letter in letters))
        for index, row in enumerate(matrix):
            cells = []
            for value in row:
                level = 0 if max_value == 0 else round(value / max_value * (len(HEAT_SCALE) - 1))
                cells.append(HEAT_SCALE[level] * 2)
            label = "%2d " % (index + 1) if game_type == "gomoku" else "%2d " % index
            lines.append(label + "".join(cells))
        lines.append("Scale: '%s' (0) -> '@' (max=%d)" % (HEAT_SCALE[1], max_value))
        return "\n".join(lines)

    def build_opening_heatmap(self, game_type, depth=10):
        """Count how often each board point is used within the first `depth` moves."""
        if game_type not in BOARD_SHAPES:
            raise ValueError("未知的游戏类型: %s" % game_type)
        rows, cols = BOARD_SHAPES[game_type]
        matrix = [[0] * cols for _ in range(rows)]
        games = 0
        for game in self.db.list_games():
            if game["game_type"] != game_type:
                continue
            games += 1
            for token in game["move_sequence"].split()[:depth]:
                position = self._token_position(game_type, token)
                if position is not None:
                    matrix[position[0]][position[1]] += 1
        return {
            "game_type": game_type,
            "games": games,
            "matrix": matrix,
            "ascii": self._render_heatmap(game_type, matrix),
        }

    def mine_sequence_patterns(self, game_type, min_support=2, max_length=3, prefix_length=10):
        """Frequent move-sequence mining over opening prefixes.

        Implements a self-contained frequent sequence miner in the spirit of SPMF:
        every contiguous subsequence of length 2..max_length inside each game's
        opening is counted once per game (support = number of games containing it).
        """
        counter = Counter()
        for game in self.db.list_games():
            if game["game_type"] != game_type:
                continue
            tokens = game["move_sequence"].split()[:prefix_length]
            found = set()
            for length in range(2, max_length + 1):
                for start in range(len(tokens) - length + 1):
                    found.add(tuple(tokens[start:start + length]))
            counter.update(found)
        frequent = [(seq, support) for seq, support in counter.items() if support >= min_support]
        frequent.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return [
            {
                "pattern_id": "SP%03d" % (index + 1),
                "move_sequence": " ".join(seq),
                "support": support,
            }
            for index, (seq, support) in enumerate(frequent)
        ]

    # ----- export -----

    def export_csv(self, report_type, file_path, game_type="gomoku"):
        """Export an analysis report to CSV with a field-description header block."""
        report = str(report_type).upper()
        if report not in REPORT_TYPES:
            raise ValueError("未知的报表类型: %s" % report_type)

        if report == "FREQUENCY":
            descriptions = [
                "Report: 7-day battle frequency ranking (sliding window on battle start time)",
                "Fields: rank - position in ranking; player_name - player display name; "
                "battle_count - battles started within the last 7 days",
            ]
            header = ["rank", "player_name", "battle_count"]
            rows = [
                [index, name, count]
                for index, (name, count) in enumerate(self.get_activity_ranking(7), start=1)
            ]
        elif report == "WIN_RATE":
            descriptions = [
                "Report: win rate statistics per player and game type",
                "Fields: player_name - player display name; game_type - gomoku, xiangqi or all; "
                "win_rate - wins divided by finished battles (0-1)",
            ]
            header = ["player_name", "game_type", "win_rate"]
            rows = []
            for player in self.db.list_players():
                for scope in (None, "gomoku", "xiangqi"):
                    rate = self.get_win_rate(player["player_id"], scope)
                    rows.append([player["name"], scope or "all", "%.4f" % rate])
        else:
            descriptions = [
                "Report: high-frequency opening move sequences (behavior analysis)",
                "Fields: pattern_id - pattern identifier; move_sequence - space separated moves; "
                "support - number of battles containing the sequence",
            ]
            header = ["pattern_id", "move_sequence", "support"]
            rows = [
                [pattern["pattern_id"], pattern["move_sequence"], pattern["support"]]
                for pattern in self.mine_sequence_patterns(game_type)
            ]

        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        with open(file_path, "w", newline="", encoding="utf-8") as handle:
            for line in descriptions:
                handle.write("# %s\n" % line)
            writer = csv.writer(handle)
            writer.writerow(header)
            writer.writerows(rows)
        return file_path
