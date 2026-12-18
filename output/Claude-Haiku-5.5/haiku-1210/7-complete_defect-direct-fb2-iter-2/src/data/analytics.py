"""Data analysis center: activity ranking, win rates, opening analysis, CSV export."""

import csv
import re
import time
from collections import Counter, defaultdict
from datetime import datetime

DAY_SECONDS = 86400
BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
HEATMAP_CHARS = " .:-=+*#%@"
_LABEL_RE = re.compile(r"^([A-Oa-o])(\d{1,2})$")


def _parse_label(token):
    match = _LABEL_RE.match(token.strip())
    if not match:
        return None
    row = int(match.group(2)) - 1
    col = ord(match.group(1).upper()) - ord("A")
    if 0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE:
        return row, col
    return None


class AnalyticsCenter:
    """Computes statistics over stored battle data."""

    def __init__(self, db_manager, clock=None):
        self.db = db_manager
        self._clock = clock if clock is not None else time.time

    # ----- helpers --------------------------------------------------------
    def _finished_games(self, player_id=None, game_type=None):
        sql = "SELECT * FROM games WHERE status = 'finished'"
        params = []
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        if player_id is not None:
            sql += " AND (player1_id = ? OR player2_id = ?)"
            params.extend([player_id, player_id])
        sql += " ORDER BY start_time, game_id"
        return [dict(r) for r in self.db.query(sql, params)]

    def _opening_sequences(self, opening_moves, game_type="gomoku"):
        rows = self.db.query(
            "SELECT move_sequence FROM games WHERE game_type = ? AND move_sequence <> ''",
            (game_type,),
        )
        sequences = []
        for row in rows:
            tokens = [t for t in row["move_sequence"].split(" ") if _parse_label(t)]
            if tokens:
                sequences.append(tokens[:opening_moves])
        return sequences

    # ----- player activity ------------------------------------------------
    def get_activity_ranking(self, days=7):
        """Battle count per player within the last `days` days.

        Uses a two-pointer sliding window over battles sorted by start time.
        Returns a list of (player name, battle count) sorted by count desc.
        """
        if days <= 0:
            return []
        now = self._clock()
        window = days * DAY_SECONDS
        begin = now - window
        rows = [dict(r) for r in self.db.query(
            "SELECT player1_id, player2_id, start_time FROM games "
            "ORDER BY start_time, game_id")]
        counts = Counter()
        left = 0
        for right, row in enumerate(rows):
            if row["start_time"] > now:
                break
            counts[row["player1_id"]] += 1
            counts[row["player2_id"]] += 1
            while left <= right and rows[left]["start_time"] < begin:
                counts[rows[left]["player1_id"]] -= 1
                counts[rows[left]["player2_id"]] -= 1
                left += 1
        names = {p["player_id"]: p["name"] for p in self.db.list_players()}
        ranking = [(names[pid], cnt) for pid, cnt in counts.items()
                   if cnt > 0 and pid in names]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates ------------------------------------------------------
    def get_win_rate(self, player_id, game_type=None):
        games = self._finished_games(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Returns {period_key: win_rate}; period is 'weekly' or 'monthly'."""
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        stats = {}
        for g in self._finished_games(player_id, game_type):
            stamp = g["end_time"] or g["start_time"]
            dt = datetime.fromtimestamp(stamp)
            if period == "weekly":
                year, week, _ = dt.isocalendar()
                key = f"{year}-W{week:02d}"
            else:
                key = f"{dt.year}-{dt.month:02d}"
            entry = stats.setdefault(key, [0, 0])
            entry[1] += 1
            if g["winner_id"] == player_id:
                entry[0] += 1
        return {k: wins / total for k, (wins, total) in sorted(stats.items())}

    def _level_of(self, opponent_id, cache):
        if opponent_id not in cache:
            rate = self.get_win_rate(opponent_id)
            if rate >= 0.6:
                cache[opponent_id] = "strong"
            elif rate >= 0.4:
                cache[opponent_id] = "medium"
            else:
                cache[opponent_id] = "weak"
        return cache[opponent_id]

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Returns {level: win_rate}. Level is based on opponent's overall win rate:
        strong (>=0.6), medium (>=0.4), weak (<0.4)."""
        stats = {}
        cache = {}
        for g in self._finished_games(player_id, game_type):
            opponent = g["player2_id"] if g["player1_id"] == player_id else g["player1_id"]
            level = self._level_of(opponent, cache)
            entry = stats.setdefault(level, [0, 0])
            entry[1] += 1
            if g["winner_id"] == player_id:
                entry[0] += 1
        return {lvl: wins / total for lvl, (wins, total) in stats.items()}

    # ----- opening analysis -----------------------------------------------
    def get_opening_heatmap(self, opening_moves=10):
        """Counts how often each intersection is used within the first moves."""
        grid = [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        for seq in self._opening_sequences(opening_moves):
            for token in seq:
                pos = _parse_label(token)
                if pos:
                    grid[pos[0]][pos[1]] += 1
        return grid

    @staticmethod
    def render_heatmap(grid):
        """ASCII visual heatmap: darker characters mean more frequent moves."""
        max_value = max((max(row) for row in grid), default=0)
        levels = len(HEATMAP_CHARS)
        lines = ["Opening Heatmap (darker = more frequent)",
                 "   " + " ".join(COLUMN_LETTERS[:len(grid[0])])]
        for r, row in enumerate(grid):
            cells = []
            for value in row:
                if max_value == 0 or value == 0:
                    idx = 0
                else:
                    idx = 1 + int((value / max_value) * (levels - 2))
                cells.append(HEATMAP_CHARS[min(idx, levels - 1)])
            lines.append(f"{r + 1:>2} " + " ".join(cells))
        lines.append(f"Legend: '{HEATMAP_CHARS[0]}'=0 ... '{HEATMAP_CHARS[-1]}'=max({max_value})")
        return "\n".join(lines)

    def mine_frequent_sequences(self, min_support=2, max_length=3, opening_moves=6,
                                top_n=20):
        """PrefixSpan-style sequential pattern mining over opening move sequences.

        Returns a list of (tuple_of_moves, support) sorted by support then length.
        """
        sequences = self._opening_sequences(opening_moves)
        results = []

        def project(projected, item):
            new_projected = []
            for idx, pos in projected:
                seq = sequences[idx]
                for j in range(pos, len(seq)):
                    if seq[j] == item:
                        new_projected.append((idx, j + 1))
                        break
            return new_projected

        def mine(prefix, projected):
            if len(prefix) >= max_length:
                return
            support = defaultdict(set)
            for idx, pos in projected:
                for item in set(sequences[idx][pos:]):
                    support[item].add(idx)
            for item, ids in support.items():
                if len(ids) < min_support:
                    continue
                new_prefix = prefix + [item]
                results.append((tuple(new_prefix), len(ids)))
                mine(new_prefix, project(projected, item))

        mine([], [(i, 0) for i in range(len(sequences))])
        results.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return results[:top_n]

    # ----- export ---------------------------------------------------------
    def export_csv(self, file_path, days=7):
        """Exports analysis results to CSV with a field description header."""
        names = {p["player_id"]: p["name"] for p in self.db.list_players()}
        rows = []
        for name, count in self.get_activity_ranking(days):
            rows.append(("activity_ranking", name, count,
                         f"Battles played in the last {days} days (sliding window)"))
        for pid, name in names.items():
            rows.append(("win_rate", name, f"{self.get_win_rate(pid):.4f}",
                         "Overall win rate (wins / finished battles)"))
            for key, rate in self.get_win_rate_by_period(pid, "weekly").items():
                rows.append(("win_rate_weekly", f"{name}@{key}", f"{rate:.4f}",
                             "Win rate in ISO week"))
            for key, rate in self.get_win_rate_by_period(pid, "monthly").items():
                rows.append(("win_rate_monthly", f"{name}@{key}", f"{rate:.4f}",
                             "Win rate in calendar month"))
            for level, rate in self.get_win_rate_by_opponent_level(pid).items():
                rows.append(("win_rate_opponent_level", f"{name}@{level}", f"{rate:.4f}",
                             "Win rate against opponents of this level "
                             "(strong>=0.6, medium>=0.4, weak<0.4)"))
        for seq, support in self.mine_frequent_sequences():
            rows.append(("opening_sequence", " ".join(seq), support,
                         "Number of games containing this opening move sequence"))

        with open(file_path, "w", newline="", encoding="utf-8-sig") as fh:
            fh.write("# Battle data analysis export\n")
            fh.write("# section: analysis category\n")
            fh.write("# item: player name, period key, or move sequence\n")
            fh.write("# value: count, win rate (0-1) or support count\n")
            fh.write("# description: meaning of value\n")
            writer = csv.writer(fh)
            writer.writerow(["section", "item", "value", "description"])
            writer.writerows(rows)
        return file_path
