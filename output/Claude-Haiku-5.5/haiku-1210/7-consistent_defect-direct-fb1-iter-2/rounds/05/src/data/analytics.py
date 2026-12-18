"""Analytics: sliding-window activity ranking, win rates, opening heatmap,
frequent move sequence mining (SPMF-style) and CSV export."""
import bisect
import csv
import re
import time
from collections import Counter, defaultdict

SECONDS_PER_DAY = 24 * 60 * 60
SHADES = " .:-=+*#%@"
BOARD_DIMENSIONS = {"gomoku": (15, 15), "xiangqi": (10, 9)}
COLUMN_LABELS = {"gomoku": "ABCDEFGHIJKLMNO", "xiangqi": "abcdefghi"}
GOMOKU_CELL_RE = re.compile(r"([A-Oa-o])(\d{1,2})")
XIANGQI_MOVE_RE = re.compile(r"([a-i])(\d)-?([a-i])(\d)", re.IGNORECASE)
MIN_GAMES_FOR_RATING = 5


class AnalyticsCenter:
    def __init__(self, db_manager):
        self.db = db_manager

    def _player_names(self):
        return {p["player_id"]: p["name"] for p in self.db.get_players()}

    def _finished_games_of(self, player_id, game_type=None):
        return [g for g in self.db.list_games(game_type=game_type, status="finished")
                if player_id in (g["player1_id"], g["player2_id"])]

    # ------------------------------------------------------------ activity
    def get_activity_ranking(self, days=7, now=None):
        """Sliding window over battle start times: returns [(player name, battle count)]
        sorted by count in the window, descending."""
        if now is None:
            now = time.time()
        cutoff = now - days * SECONDS_PER_DAY
        names = self._player_names()
        times = defaultdict(list)
        for game in self.db.list_games():
            for pid in (game["player1_id"], game["player2_id"]):
                times[pid].append(game["start_time"])
        ranking = []
        for pid, name in names.items():
            stamps = times.get(pid, [])
            stamps.sort()
            # Window [cutoff, now]: count of timestamps at or after the window start.
            count = len(stamps) - bisect.bisect_left(stamps, cutoff)
            ranking.append((name, count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ------------------------------------------------------------ win rate
    def get_win_rate(self, player_id, game_type=None):
        games = self._finished_games_of(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        formats = {"weekly": "%G-W%V", "monthly": "%Y-%m"}
        if period not in formats:
            raise ValueError("period must be 'weekly' or 'monthly'")
        buckets = defaultdict(lambda: [0, 0])
        for game in self._finished_games_of(player_id, game_type):
            ts = game["end_time"] or game["start_time"]
            key = time.strftime(formats[period], time.localtime(ts))
            buckets[key][1] += 1
            if game["winner_id"] == player_id:
                buckets[key][0] += 1
        return {key: wins / total for key, (wins, total) in sorted(buckets.items())}

    def _overall_rates(self):
        stats = defaultdict(lambda: [0, 0])
        for game in self.db.list_games(status="finished"):
            for pid in (game["player1_id"], game["player2_id"]):
                stats[pid][1] += 1
                if game["winner_id"] == pid:
                    stats[pid][0] += 1
        return stats

    @staticmethod
    def _level_of(player_id, stats):
        wins, total = stats.get(player_id, [0, 0])
        if total < MIN_GAMES_FOR_RATING:
            return "未评级"
        rate = wins / total
        if rate >= 0.6:
            return "高手"
        if rate >= 0.4:
            return "中等"
        return "新手"

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        stats = self._overall_rates()
        buckets = defaultdict(lambda: [0, 0])
        for game in self._finished_games_of(player_id, game_type):
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            level = self._level_of(opponent, stats)
            buckets[level][1] += 1
            if game["winner_id"] == player_id:
                buckets[level][0] += 1
        return {level: wins / total for level, (wins, total) in buckets.items()}

    # ------------------------------------------------------------- heatmap
    @staticmethod
    def _cell_of(position, game_type):
        """Return the (row, col) cell a recorded move lands on, or None."""
        if game_type == "gomoku":
            match = GOMOKU_CELL_RE.fullmatch(position.strip())
            if not match:
                return None
            col = "ABCDEFGHIJKLMNO".index(match.group(1).upper())
            row = int(match.group(2)) - 1
        else:
            match = XIANGQI_MOVE_RE.fullmatch(position.strip())
            if not match:
                return None
            col = "abcdefghi".index(match.group(3).lower())
            row = int(match.group(4))
        rows, cols = BOARD_DIMENSIONS[game_type]
        if 0 <= row < rows and 0 <= col < cols:
            return row, col
        return None

    def get_opening_heatmap(self, game_type):
        """Count how many times each board cell was played across all recorded games."""
        heat = Counter()
        for row in self.db.get_all_moves(game_type):
            cell = self._cell_of(row["position"], game_type)
            if cell is not None:
                heat[cell] += 1
        return heat

    def render_heatmap(self, game_type, heat=None):
        if heat is None:
            heat = self.get_opening_heatmap(game_type)
        rows, cols = BOARD_DIMENSIONS[game_type]
        letters = COLUMN_LABELS[game_type][:cols]
        max_value = max(heat.values(), default=0)
        lines = [f"开局热力图（{'五子棋' if game_type == 'gomoku' else '中国象棋'}，每个落点的累计次数）"]
        lines.append("    " + "".join(f"{ch} " for ch in letters).rstrip())
        for r in range(rows):
            label = r + 1 if game_type == "gomoku" else r
            cells = ""
            for c in range(cols):
                count = heat.get((r, c), 0)
                if max_value == 0 or count == 0:
                    idx = 0
                else:
                    idx = max(1, round(count / max_value * (len(SHADES) - 1)))
                cells += SHADES[idx] * 2
            lines.append(f"{label:>3} {cells}")
        lines.append(f"图例: ' '=0  '@'=最高频({max_value} 次)")
        return "\n".join(lines)

    # ---------------------------------------------------- sequence mining
    def _move_sequences(self, game_type=None):
        grouped = defaultdict(list)
        for row in self.db.get_all_moves(game_type):
            grouped[row["game_id"]].append(row["position"])
        return list(grouped.values())

    def get_frequent_sequences(self, game_type=None, length=3, min_support=2,
                               opening_moves=10, top_n=10):
        """Mine frequent contiguous move sequences within the opening of each game.
        Support is the number of games containing the pattern. Returns [(pattern, support)]."""
        support = Counter()
        for seq in self._move_sequences(game_type):
            opening = seq[:opening_moves]
            patterns = set()
            for k in range(2, length + 1):
                for i in range(len(opening) - k + 1):
                    patterns.add(tuple(opening[i:i + k]))
            support.update(patterns)
        result = [(list(p), c) for p, c in support.items() if c >= min_support]
        result.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return result[:top_n]

    # ------------------------------------------------------------- export
    def export_csv(self, filepath, game_type=None, days=7):
        rows = []
        for name, count in self.get_activity_ranking(days):
            rows.append(["activity_ranking", name, f"battles_last_{days}_days", count])
        for pid, name in self._player_names().items():
            rate = self.get_win_rate(pid, game_type)
            rows.append(["win_rate", name, "win_rate", f"{rate:.4f}"])
        for pattern, support in self.get_frequent_sequences(game_type=game_type):
            rows.append(["opening_sequence", " > ".join(pattern), "support_games", support])
        if game_type:
            heat = self.get_opening_heatmap(game_type)
            for (r, c), count in sorted(heat.items()):
                cell = f"{COLUMN_LABELS[game_type][c]}{r + 1 if game_type == 'gomoku' else r}"
                rows.append(["opening_heatmap", cell, "move_count", count])
        with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(["category", "subject", "metric", "value"])
            writer.writerow([
                "Analysis record type (activity_ranking / win_rate / opening_sequence / opening_heatmap)",
                "Player name, move sequence pattern, or board cell",
                "Metric name",
                "Metric value (battle count, win rate 0-1, support games, or move count)",
            ])
            writer.writerows(rows)
        return filepath
