import bisect
import csv
import os
import re
import time
from collections import Counter, defaultdict
from itertools import combinations

BOARD_DIMS = {"gomoku": (15, 15), "xiangqi": (10, 9)}
HEAT_RAMP = " .:-=+*#%@"
OPENING_WINDOW = 12
HEATMAP_OPENING_MOVES = 6
STRONG_THRESHOLD = 0.6
MEDIUM_THRESHOLD = 0.4
DAY_SECONDS = 86400
_MOVE_RE = re.compile(r"([A-Za-z])(\d+)")


def classify_opponent_level(rate, games):
    if games == 0:
        return "unrated"
    if rate >= STRONG_THRESHOLD:
        return "strong"
    if rate >= MEDIUM_THRESHOLD:
        return "medium"
    return "weak"


class AnalyticsCenter:
    """Statistics, sequence pattern mining, opening heatmap and CSV export."""

    def __init__(self, db_manager):
        self.db = db_manager

    @staticmethod
    def _split_moves(sequence):
        return [m for m in (sequence or "").split(";") if m]

    @staticmethod
    def _records_by_player(games):
        """Return {player_id: [wins, total_games]} over the given finished games."""
        records = defaultdict(lambda: [0, 0])
        for g in games:
            records[g["player1_id"]][1] += 1
            records[g["player2_id"]][1] += 1
            if g["winner_id"]:
                records[g["winner_id"]][0] += 1
        return records

    def _finished_games(self, game_type=None):
        return self.db.get_all_games(game_type=game_type, status="finished")

    # ---- player activity (sliding window, RFM-style frequency) ----
    def get_activity_ranking(self, days, now=None):
        """Return [(player name, battle count)] sorted by count within the sliding window."""
        now = time.time() if now is None else now
        window_start = now - days * DAY_SECONDS
        timeline = defaultdict(list)
        for g in self.db.get_all_games():
            for pid in {g["player1_id"], g["player2_id"]}:
                timeline[pid].append(g["start_time"])
        result = []
        for p in self.db.list_players():
            ts = sorted(timeline.get(p["player_id"], []))
            count = bisect.bisect_right(ts, now) - bisect.bisect_left(ts, window_start)
            result.append((p["name"], count))
        result.sort(key=lambda item: (-item[1], item[0]))
        return result

    # ---- win rates ----
    def get_player_record(self, player_id, game_type=None):
        records = self._records_by_player(self._finished_games(game_type))
        wins, total = records.get(player_id, (0, 0))
        return wins, total

    def get_win_rate(self, player_id, game_type=None):
        wins, total = self.get_player_record(player_id, game_type)
        return wins / total if total else 0.0

    def get_win_rate_by_period(self, player_id, period_type="weekly", game_type=None):
        """Return [(period, win_rate, games)] for weekly or monthly buckets."""
        if period_type not in ("weekly", "monthly"):
            raise ValueError("period_type must be 'weekly' or 'monthly'")
        fmt = "%G-W%V" if period_type == "weekly" else "%Y-%m"
        buckets = defaultdict(lambda: [0, 0])
        for g in self._finished_games(game_type):
            if player_id not in (g["player1_id"], g["player2_id"]):
                continue
            key = time.strftime(fmt, time.localtime(g["start_time"]))
            buckets[key][1] += 1
            if g["winner_id"] == player_id:
                buckets[key][0] += 1
        return [
            (period, wins / total if total else 0.0, total)
            for period, (wins, total) in sorted(buckets.items())
        ]

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return {level: (win_rate, games)}; opponent level is based on their overall win rate."""
        finished = self._finished_games(game_type)
        overall = self._records_by_player(self._finished_games())
        levels = defaultdict(lambda: [0, 0])
        for g in finished:
            if player_id not in (g["player1_id"], g["player2_id"]):
                continue
            opponent = g["player2_id"] if g["player1_id"] == player_id else g["player1_id"]
            o_wins, o_total = overall.get(opponent, (0, 0))
            level = classify_opponent_level(o_wins / o_total if o_total else 0.0, o_total)
            levels[level][1] += 1
            if g["winner_id"] == player_id:
                levels[level][0] += 1
        return {
            lvl: (wins / total if total else 0.0, total)
            for lvl, (wins, total) in levels.items()
        }

    # ---- opening heatmap ----
    @staticmethod
    def _move_origin(game_type, move):
        m = _MOVE_RE.match(move)
        if not m:
            return None
        rows, cols = BOARD_DIMS[game_type]
        col = ord(m.group(1).upper()) - ord("A")
        number = int(m.group(2))
        row = number - 1 if game_type == "gomoku" else number
        if 0 <= row < rows and 0 <= col < cols:
            return row, col
        return None

    def build_opening_heatmap(self, game_type, opening_moves=HEATMAP_OPENING_MOVES):
        """Return (count_grid, ascii_heatmap_text) for the first moves of each game."""
        if game_type not in BOARD_DIMS:
            raise ValueError(f"unknown game type: {game_type}")
        rows, cols = BOARD_DIMS[game_type]
        counts = [[0] * cols for _ in range(rows)]
        for g in self.db.get_all_games(game_type=game_type):
            for move in self._split_moves(g["move_sequence"])[:opening_moves]:
                pos = self._move_origin(game_type, move)
                if pos is not None:
                    counts[pos[0]][pos[1]] += 1
        return counts, self._render_heatmap(counts, game_type)

    @staticmethod
    def _render_heatmap(counts, game_type):
        rows = len(counts)
        cols = len(counts[0]) if rows else 0
        peak = max((max(r) for r in counts), default=0)
        letters = " ".join(chr(ord("A") + c) for c in range(cols))
        lines = [
            f"Opening Heatmap ({game_type})  legend: '{HEAT_RAMP[0]}'=0 ... '{HEAT_RAMP[-1]}'=most frequent",
            "    " + letters,
        ]
        for r in range(rows):
            cells = []
            for c in range(cols):
                v = counts[r][c]
                if peak == 0 or v == 0:
                    cells.append(HEAT_RAMP[0])
                else:
                    idx = 1 + int((v / peak) * (len(HEAT_RAMP) - 2))
                    cells.append(HEAT_RAMP[min(idx, len(HEAT_RAMP) - 1)])
            label = r + 1 if game_type == "gomoku" else r
            lines.append(f"{label:>3} " + " ".join(cells))
        return "\n".join(lines)

    # ---- sequential pattern mining (ordered subsequences, support = number of games) ----
    def mine_sequence_patterns(self, game_type, min_support=2, max_length=3):
        """Return [(pattern, support)] of frequent ordered move subsequences in opening phases."""
        support = Counter()
        for g in self.db.get_all_games(game_type=game_type):
            moves = self._split_moves(g["move_sequence"])[:OPENING_WINDOW]
            found = set()
            for length in range(2, max_length + 1):
                for combo in combinations(moves, length):
                    found.add(combo)
            support.update(found)
        patterns = [
            (" -> ".join(seq), count)
            for seq, count in support.items()
            if count >= min_support
        ]
        patterns.sort(key=lambda p: (-p[1], p[0]))
        return patterns

    # ---- CSV export ----
    def export_csv(self, file_path, description, headers, rows):
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        with open(file_path, "w", newline="", encoding="utf-8-sig") as f:
            for line in description.splitlines():
                f.write("# " + line + "\n")
            writer = csv.writer(f)
            writer.writerow(headers)
            writer.writerows(rows)
        return file_path
