"""Data analysis center: activity ranking, win rates, opening patterns and CSV export."""
import bisect
import csv
import datetime
import os
import re
import time

HEATMAP_CHARS = " .:-=+*#%@"
BOARD_SHAPES = {"gomoku": (15, 15), "xiangqi": (10, 9)}
PERIODS = ("weekly", "monthly")
STRONG_THRESHOLD = 0.6
MEDIUM_THRESHOLD = 0.4


def _pid(player):
    """Accept either a raw player_id or a Player-like object."""
    return getattr(player, "player_id", player)


class AnalyticsCenter:
    """Computes statistics over the battle records stored in the database."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    # ----- helpers -------------------------------------------------------
    def _player_names(self):
        rows = self.db_manager.fetch_all("SELECT player_id, name FROM players")
        return {row["player_id"]: row["name"] for row in rows}

    def _latest_timestamp(self):
        """Latest recorded battle timestamp (start or end), or None if there are no battles."""
        rows = self.db_manager.fetch_all(
            "SELECT MAX(start_time) AS s, MAX(end_time) AS e FROM games")
        if not rows:
            return None
        candidates = [value for value in (rows[0]["s"], rows[0]["e"]) if value is not None]
        return max(candidates) if candidates else None

    def _completed_games(self, player_id, game_type=None):
        """Games of the player that have ended (status finished or a winner recorded)."""
        sql = ("SELECT game_type, player1_id, player2_id, winner_id, start_time, end_time "
               "FROM games WHERE (status = 'finished' OR winner_id IS NOT NULL) "
               "AND (player1_id = ? OR player2_id = ?)")
        params = [player_id, player_id]
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        return self.db_manager.fetch_all(sql, tuple(params))

    # ----- activity ------------------------------------------------------
    def get_activity_ranking(self, days=7, now=None):
        """Return [(player name, battle count)] for battles inside the last `days` days.

        The window is anchored at `now` if given, otherwise at the most recent battle
        timestamp recorded in the database. Uses a sliding window over each player's
        sorted battle start times.
        """
        if days <= 0:
            return []
        if now is None:
            now = self._latest_timestamp()
            if now is None:
                return []
        window_start = now - days * 86400
        names = self._player_names()
        timestamps = {}
        rows = self.db_manager.fetch_all("SELECT player1_id, player2_id, start_time FROM games")
        for row in rows:
            for pid in (row["player1_id"], row["player2_id"]):
                timestamps.setdefault(pid, []).append(row["start_time"])

        ranking = []
        for pid, times in timestamps.items():
            if pid not in names:
                continue
            times.sort()
            upper = bisect.bisect_right(times, now)
            lower = bisect.bisect_left(times, window_start)
            count = upper - lower
            if count > 0:
                ranking.append((names[pid], count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----------------------------------------------------
    def get_win_rate(self, player_id, game_type=None):
        pid = _pid(player_id)
        rows = self._completed_games(pid, game_type)
        if not rows:
            return 0.0
        wins = sum(1 for row in rows if row["winner_id"] == pid)
        return wins / len(rows)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Return {period label: win rate} for 'weekly' or 'monthly' buckets."""
        if period not in PERIODS:
            raise ValueError("period must be 'weekly' or 'monthly'")
        pid = _pid(player_id)
        fmt = "%Y-W%W" if period == "weekly" else "%Y-%m"
        buckets = {}
        for row in self._completed_games(pid, game_type):
            stamp = row["end_time"] or row["start_time"]
            label = datetime.datetime.fromtimestamp(stamp).strftime(fmt)
            wins_total = buckets.setdefault(label, [0, 0])
            wins_total[1] += 1
            if row["winner_id"] == pid:
                wins_total[0] += 1
        return {label: wins / total for label, (wins, total) in sorted(buckets.items())}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return win rates against opponents grouped as strong / medium / weak.

        Opponent level is derived from the opponent's overall win rate.
        """
        pid = _pid(player_id)
        levels = {"strong": [0, 0], "medium": [0, 0], "weak": [0, 0]}
        cache = {}
        for row in self._completed_games(pid, game_type):
            opponent = row["player2_id"] if row["player1_id"] == pid else row["player1_id"]
            if opponent not in cache:
                cache[opponent] = self.get_win_rate(opponent)
            rate = cache[opponent]
            if rate >= STRONG_THRESHOLD:
                level = "strong"
            elif rate >= MEDIUM_THRESHOLD:
                level = "medium"
            else:
                level = "weak"
            levels[level][1] += 1
            if row["winner_id"] == pid:
                levels[level][0] += 1
        return {level: (wins / total if total else 0.0)
                for level, (wins, total) in levels.items()}

    # ----- opening analysis ----------------------------------------------
    @staticmethod
    def _contains_subsequence(sequence, pattern):
        iterator = iter(sequence)
        return all(item in iterator for item in pattern)

    def _mine_frequent_sequences(self, sequences, min_support, max_length):
        """Apriori-style mining of frequent ordered subsequences (SPMF-like)."""
        def support(pattern):
            return sum(1 for seq in sequences if self._contains_subsequence(seq, pattern))

        items = {token for seq in sequences for token in seq}
        level = {}
        for item in items:
            count = support((item,))
            if count >= min_support:
                level[(item,)] = count
        frequent = dict(level)
        frequent_items = [pattern[0] for pattern in level]
        for _ in range(2, max_length + 1):
            new_level = {}
            for pattern in level:
                for item in frequent_items:
                    candidate = pattern + (item,)
                    count = support(candidate)
                    if count >= min_support:
                        new_level[candidate] = count
            if not new_level:
                break
            frequent.update(new_level)
            level = new_level
        return frequent

    def _render_heatmap(self, grid, game_type):
        rows = len(grid)
        cols = len(grid[0]) if rows else 0
        max_value = max((max(row) for row in grid), default=0)
        if game_type == "gomoku":
            col_labels = [chr(65 + c) for c in range(cols)]
            row_label = lambda r: str(r + 1)
        else:
            col_labels = [chr(97 + c) for c in range(cols)]
            row_label = lambda r: str(r)
        lines = ["    " + " ".join(col_labels)]
        for r in range(rows):
            cells = []
            for c in range(cols):
                value = grid[r][c]
                if value == 0 or max_value == 0:
                    index = 0
                else:
                    index = max(1, round(value / max_value * (len(HEATMAP_CHARS) - 1)))
                cells.append(HEATMAP_CHARS[index])
            lines.append("%3s " % row_label(r) + " ".join(cells))
        lines.append("Legend: '%s' = 0, '%s' = max (%d)" % (
            HEATMAP_CHARS[0], HEATMAP_CHARS[-1], max_value))
        return "\n".join(lines)

    def get_opening_heatmap(self, game_type, opening_moves=6, min_support=2,
                            max_pattern_length=3, top_n=10):
        """Analyse opening moves: ASCII heatmap of destination cells and frequent sequences."""
        if game_type not in BOARD_SHAPES:
            raise ValueError("unsupported game type: %s" % game_type)
        rows_count, cols_count = BOARD_SHAPES[game_type]
        records = self.db_manager.fetch_all(
            "SELECT move_sequence FROM games WHERE game_type = ? AND move_sequence <> ''",
            (game_type,),
        )
        heat = [[0] * cols_count for _ in range(rows_count)]
        sequences = []
        for record in records:
            tokens = record["move_sequence"].split()[:opening_moves]
            for token in tokens:
                numbers = [int(x) for x in re.findall(r"\d+", token)]
                if len(numbers) < 2:
                    continue
                tr, tc = numbers[-2], numbers[-1]
                if 0 <= tr < rows_count and 0 <= tc < cols_count:
                    heat[tr][tc] += 1
            sequences.append(tokens)

        patterns = self._mine_frequent_sequences(sequences, min_support, max_pattern_length)
        top = sorted(patterns.items(), key=lambda kv: (-kv[1], len(kv[0]), kv[0]))[:top_n]
        return {
            "game_type": game_type,
            "games_analyzed": len(records),
            "heatmap": heat,
            "ascii_heatmap": self._render_heatmap(heat, game_type),
            "frequent_sequences": [(list(pattern), count) for pattern, count in top],
        }

    # ----- export --------------------------------------------------------
    def export_analysis_csv(self, file_path, days=7):
        """Export analysis results to CSV. Returns the number of data rows written."""
        rows = []
        for name, count in self.get_activity_ranking(days):
            rows.append(("activity", name, "battles_last_%d_days" % days, count,
                         "Battles inside the sliding window"))
        players = self.db_manager.fetch_all("SELECT player_id, name FROM players ORDER BY player_id")
        for player in players:
            overall = self.get_win_rate(player["player_id"])
            rows.append(("win_rate", player["name"], "overall_win_rate", round(overall, 4),
                         "Wins divided by completed battles"))
            for game_type in BOARD_SHAPES:
                rate = self.get_win_rate(player["player_id"], game_type)
                rows.append(("win_rate", player["name"], "%s_win_rate" % game_type,
                             round(rate, 4), "Win rate for one game type"))
        for game_type in BOARD_SHAPES:
            result = self.get_opening_heatmap(game_type)
            for pattern, support in result["frequent_sequences"]:
                rows.append(("opening_pattern", game_type, " ".join(pattern), support,
                             "Number of games containing this frequent opening sequence"))

        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        with open(file_path, "w", newline="", encoding="utf-8") as handle:
            handle.write("# Field description: section = analysis category; "
                         "key = player name or game type; metric = measured item; "
                         "value = numeric result; description = meaning of the metric\n")
            writer = csv.writer(handle)
            writer.writerow(["section", "key", "metric", "value", "description"])
            writer.writerows(rows)
        return len(rows)
