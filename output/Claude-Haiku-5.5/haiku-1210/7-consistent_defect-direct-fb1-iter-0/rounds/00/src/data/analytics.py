"""Data analysis center: activity ranking, win rates, heatmaps, sequence mining, export."""

import csv
import os
import time
from collections import Counter, deque
from datetime import datetime, timezone

from game.gomoku import BOARD_SIZE, COLUMN_LETTERS, parse_position

SECONDS_PER_DAY = 86400
BEGINNER_MAX_GAMES = 5
INTERMEDIATE_MAX_GAMES = 20
SHADES = ":-=+*#%@"
PERIODS = ("weekly", "monthly")


def _period_key(timestamp, period):
    moment = datetime.fromtimestamp(int(timestamp), tz=timezone.utc)
    if period == "weekly":
        year, week, _ = moment.isocalendar()
        return "%04d-W%02d" % (year, week)
    if period == "monthly":
        return "%04d-%02d" % (moment.year, moment.month)
    raise ValueError("unsupported period: %s" % period)


class AnalyticsCenter:
    """Computes statistics from the battle records stored in the database."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    # ----- helpers --------------------------------------------------------

    def _name_map(self):
        return {row["player_id"]: row["name"] for row in self.db_manager.list_player_rows()}

    @staticmethod
    def _name_of(player_id, names):
        return names.get(player_id, "未知玩家#%s" % player_id)

    def get_player_level(self, player_id):
        """Level based on the number of finished battles: beginner/intermediate/advanced."""
        finished = [
            g for g in self.db_manager.list_games(status="finished")
            if player_id in (g["player1_id"], g["player2_id"])
        ]
        count = len(finished)
        if count < BEGINNER_MAX_GAMES:
            return "beginner"
        if count < INTERMEDIATE_MAX_GAMES:
            return "intermediate"
        return "advanced"

    def _finished_games_of(self, player_id, game_type=None, period=None,
                           opponent_level=None, now=None, period_key=None):
        if period is not None and period not in PERIODS:
            raise ValueError("unsupported period: %s" % period)
        if now is None:
            now = int(time.time())
        if period is not None and period_key is None:
            period_key = _period_key(now, period)
        result = []
        for game in self.db_manager.list_games(status="finished"):
            if player_id not in (game["player1_id"], game["player2_id"]):
                continue
            if game_type is not None and game["game_type"] != game_type:
                continue
            if period is not None:
                stamp = game["end_time"] or game["start_time"]
                if _period_key(stamp, period) != period_key:
                    continue
            if opponent_level is not None:
                opponent_id = (game["player2_id"] if game["player1_id"] == player_id
                               else game["player1_id"])
                if self.get_player_level(opponent_id) != opponent_level:
                    continue
            result.append(game)
        return result

    # ----- activity -------------------------------------------------------

    def get_activity_ranking(self, days=7, now=None):
        """Sliding-window battle frequency ranking. Returns [(name, battle_count)]."""
        if now is None:
            now = int(time.time())
        window_seconds = int(days) * SECONDS_PER_DAY
        games = sorted(self.db_manager.list_games(), key=lambda g: g["start_time"])
        counts = Counter()
        window = deque()
        for game in games:
            if game["start_time"] > now:
                continue
            window.append(game)
            counts[game["player1_id"]] += 1
            counts[game["player2_id"]] += 1
            while window and window[0]["start_time"] < now - window_seconds:
                old = window.popleft()
                counts[old["player1_id"]] -= 1
                counts[old["player2_id"]] -= 1
        names = self._name_map()
        ranking = [
            (self._name_of(pid, names), count)
            for pid, count in counts.items() if count > 0
        ]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates ------------------------------------------------------

    def get_win_rate(self, player_id, game_type=None, period=None,
                     opponent_level=None, now=None):
        """Win rate of a player among finished battles.

        period: None (all time), 'weekly' or 'monthly' (current week/month).
        opponent_level: None, 'beginner', 'intermediate' or 'advanced'.
        """
        games = self._finished_games_of(player_id, game_type, period,
                                        opponent_level, now)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rates_by_period(self, player_id, period, game_type=None,
                                opponent_level=None):
        """Return {period_key: win_rate} for each week or month with battles."""
        if period not in PERIODS:
            raise ValueError("unsupported period: %s" % period)
        buckets = {}
        for game in self._finished_games_of(player_id, game_type, None, opponent_level):
            stamp = game["end_time"] or game["start_time"]
            key = _period_key(stamp, period)
            total, wins = buckets.get(key, (0, 0))
            buckets[key] = (total + 1, wins + (1 if game["winner_id"] == player_id else 0))
        return {key: wins / total for key, (total, wins) in sorted(buckets.items())}

    # ----- opening heatmap ------------------------------------------------

    def get_opening_heatmap(self, game_type="gomoku", opening_moves=None):
        """Count how many times each board point was played across all games."""
        grid = [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        for game in self.db_manager.list_games():
            if game["game_type"] != game_type:
                continue
            tokens = (game["move_sequence"] or "").split()
            if opening_moves is not None:
                tokens = tokens[:opening_moves]
            for token in tokens:
                pos = parse_position(token)
                if pos is not None:
                    grid[pos[0]][pos[1]] += 1
        return grid

    def render_heatmap(self, grid):
        """Return an ASCII heatmap string for a count grid."""
        max_count = max(max(row) for row in grid) if grid else 0
        lines = [
            "Opening Heatmap (落子次数热力图, '.' = 0次, 颜色由浅到深: %s)" % SHADES,
            "   " + " ".join(COLUMN_LETTERS),
        ]
        for r, row in enumerate(grid):
            cells = []
            for count in row:
                if count == 0 or max_count == 0:
                    cells.append(".")
                else:
                    index = min(len(SHADES) - 1, int(count * len(SHADES) / (max_count + 1)))
                    cells.append(SHADES[index])
            lines.append("%2d " % (r + 1) + " ".join(cells))
        lines.append("最大落子次数: %d" % max_count)
        return "\n".join(lines)

    # ----- sequence mining ------------------------------------------------

    def mine_frequent_sequences(self, game_type="gomoku", min_support=2,
                                max_length=3, opening_moves=10, top_n=10):
        """Mine frequent move subsequences in openings using PrefixSpan.

        Returns a list of (pattern_tuple, support) sorted by support.
        """
        sequences = []
        for game in self.db_manager.list_games():
            if game["game_type"] != game_type:
                continue
            tokens = (game["move_sequence"] or "").split()[:opening_moves]
            if tokens:
                sequences.append(tokens)
        results = []
        if sequences:
            self._prefix_span([], [(i, 0) for i in range(len(sequences))],
                              sequences, max(1, min_support), max_length, results)
        results.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return results[:top_n]

    def _prefix_span(self, prefix, projected, sequences, min_support,
                     max_length, results):
        if len(prefix) >= max_length:
            return
        candidates = {}
        for seq_index, start in projected:
            seq = sequences[seq_index]
            seen = set()
            for pos in range(start, len(seq)):
                item = seq[pos]
                if item in seen:
                    continue
                seen.add(item)
                candidates.setdefault(item, []).append((seq_index, pos + 1))
        for item in sorted(candidates):
            proj = candidates[item]
            support = len(proj)
            if support < min_support:
                continue
            new_prefix = prefix + [item]
            results.append((tuple(new_prefix), support))
            self._prefix_span(new_prefix, proj, sequences, min_support,
                              max_length, results)

    # ----- export ---------------------------------------------------------

    def export_csv(self, file_path, game_type="gomoku"):
        """Export analysis results to CSV with field description headers."""
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        names = self._name_map()
        with open(file_path, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)
            writer.writerow(["# Board Game Battle Data Analysis Export"])
            writer.writerow(["# Generated at", time.strftime("%Y-%m-%d %H:%M:%S")])
            writer.writerow([])

            writer.writerow(["# Section: 7-day battle frequency ranking"])
            writer.writerow(["# Description: player_name = player display name; "
                             "battle_count = battles in the last 7 days (sliding window)"])
            writer.writerow(["player_name", "battle_count"])
            for name, count in self.get_activity_ranking(7):
                writer.writerow([name, count])
            writer.writerow([])

            writer.writerow(["# Section: win rate"])
            writer.writerow(["# Description: player_id = player identifier; "
                             "win_rate = wins / finished battles (0.0 if none)"])
            writer.writerow(["player_id", "player_name", "win_rate"])
            for pid in sorted(names):
                writer.writerow([pid, names[pid], "%.4f" % self.get_win_rate(pid)])
            writer.writerow([])

            writer.writerow(["# Section: opening heatmap (%s)" % game_type])
            writer.writerow(["# Description: row = 1-based row label; col = column letter; "
                             "position = coordinate; move_count = times played at this point"])
            writer.writerow(["row", "col", "position", "move_count"])
            grid = self.get_opening_heatmap(game_type)
            for r, row in enumerate(grid):
                for c, count in enumerate(row):
                    if count > 0:
                        writer.writerow([r + 1, COLUMN_LETTERS[c],
                                         "%s%d" % (COLUMN_LETTERS[c], r + 1), count])
            writer.writerow([])

            writer.writerow(["# Section: frequent opening move sequences (PrefixSpan)"])
            writer.writerow(["# Description: pattern = move sequence (in order, not necessarily "
                             "adjacent); support = number of games containing the pattern"])
            writer.writerow(["pattern", "support"])
            for pattern, support in self.mine_frequent_sequences(game_type):
                writer.writerow([" ".join(pattern), support])
        return file_path
