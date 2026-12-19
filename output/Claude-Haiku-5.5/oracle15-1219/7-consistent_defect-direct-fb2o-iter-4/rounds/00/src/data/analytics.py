"""Data analysis center: activity ranking, win rates, heatmaps, patterns and CSV export."""
import csv
import os
import re
import time
from collections import Counter, defaultdict

SECONDS_PER_DAY = 86400
BOARD_SHAPES = {"gomoku": (15, 15), "xiangqi": (10, 9)}
HEAT_SHADES = ".:-=+*#%@"


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager):
        self.db = db_manager

    @staticmethod
    def _split_moves(text):
        return [m for m in (text or "").split(",") if m]

    # ---------- activity (sliding window, RFM frequency) ----------
    @staticmethod
    def _count_in_window(sorted_times, window_start, window_end):
        """Two-pointer sliding window counting timestamps within [start, end]."""
        left = 0
        count = 0
        for right, stamp in enumerate(sorted_times):
            if stamp > window_end:
                break
            while left <= right and sorted_times[left] < window_start:
                left += 1
            count = right - left + 1
        return count

    def get_activity_ranking(self, days=7, now=None):
        """Return [(player name, battle count)] for battles in the last `days` days."""
        now = time.time() if now is None else now
        window_start = now - days * SECONDS_PER_DAY
        stamps = defaultdict(list)
        for game in self.db.list_games():
            for pid in {game["player1_id"], game["player2_id"]}:
                stamps[pid].append(game["start_time"])
        ranking = []
        for pid, times in stamps.items():
            count = self._count_in_window(sorted(times), window_start, now)
            if count > 0:
                ranking.append((self.db.get_player_name(pid), count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ---------- win rates ----------
    def _finished_games_for(self, player_id, game_type=None):
        return [
            g for g in self.db.get_finished_games(game_type)
            if player_id in (g["player1_id"], g["player2_id"])
        ]

    def get_win_rate(self, player_id, game_type=None):
        games = self._finished_games_for(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        if period == "weekly":
            fmt = "%Y-W%W"
        elif period == "monthly":
            fmt = "%Y-%m"
        else:
            raise ValueError("period must be 'weekly' or 'monthly'")
        buckets = defaultdict(lambda: [0, 0])
        for game in self._finished_games_for(player_id, game_type):
            stamp = game["end_time"] or game["start_time"]
            key = time.strftime(fmt, time.localtime(stamp))
            buckets[key][1] += 1
            if game["winner_id"] == player_id:
                buckets[key][0] += 1
        return {k: wins / total for k, (wins, total) in sorted(buckets.items())}

    @staticmethod
    def classify_opponent_level(battles):
        """Opponent level from total finished battles: novice / intermediate / advanced."""
        if battles < 5:
            return "novice"
        if battles < 15:
            return "intermediate"
        return "advanced"

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        finished = self.db.get_finished_games(game_type)
        experience = Counter()
        for g in finished:
            experience[g["player1_id"]] += 1
            experience[g["player2_id"]] += 1
        totals = {lvl: [0, 0] for lvl in ("novice", "intermediate", "advanced")}
        for g in self._finished_games_for(player_id, game_type):
            opponent = g["player2_id"] if g["player1_id"] == player_id else g["player1_id"]
            level = self.classify_opponent_level(experience[opponent])
            totals[level][1] += 1
            if g["winner_id"] == player_id:
                totals[level][0] += 1
        return {lvl: (w / t if t else 0.0) for lvl, (w, t) in totals.items()}

    # ---------- game behaviour ----------
    @staticmethod
    def parse_move_cells(game_type, text):
        """Return board cells (row, col) touched by a move token."""
        text = text.strip()
        if game_type == "gomoku":
            m = re.fullmatch(r"([A-Oa-o])(\d{1,2})", text)
            if not m:
                return []
            return [(int(m.group(2)) - 1, ord(m.group(1).upper()) - ord("A"))]
        m = re.fullmatch(r"([a-iA-I])(\d)\s*-?\s*([a-iA-I])(\d)", text)
        if not m:
            return []
        return [
            (int(m.group(2)), ord(m.group(1).lower()) - ord("a")),
            (int(m.group(4)), ord(m.group(3).lower()) - ord("a")),
        ]

    def get_opening_heatmap(self, game_type="gomoku"):
        """Count how many times each board cell was used across all games of a type."""
        rows, cols = BOARD_SHAPES[game_type]
        grid = [[0] * cols for _ in range(rows)]
        for game in self.db.list_games(game_type):
            for move in self._split_moves(game["key_moves"]):
                for r, c in self.parse_move_cells(game_type, move):
                    if 0 <= r < rows and 0 <= c < cols:
                        grid[r][c] += 1
        return grid

    @staticmethod
    def render_heatmap(grid, game_type="gomoku"):
        rows = len(grid)
        cols = len(grid[0]) if rows else 0
        max_value = max((max(row) for row in grid), default=0)
        if game_type == "gomoku":
            labels = [chr(ord("A") + c) for c in range(cols)]
        else:
            labels = [chr(ord("a") + c) for c in range(cols)]
        lines = ["   " + " ".join(labels)]
        for r, row in enumerate(grid):
            cells = []
            for value in row:
                if value == 0 or max_value == 0:
                    cells.append(".")
                else:
                    level = 1 + int(value * (len(HEAT_SHADES) - 2) / max_value)
                    cells.append(HEAT_SHADES[min(level, len(HEAT_SHADES) - 1)])
            label = f"{r + 1:>2}" if game_type == "gomoku" else f"{r:>2}"
            lines.append(f"{label} " + " ".join(cells))
        lines.append(f"Legend: '.' = unused, '@' = most frequent (max {max_value} uses)")
        return "\n".join(lines)

    def mine_sequence_patterns(self, game_type="gomoku", length=2, min_support=2, top_n=10):
        """Contiguous sequential pattern mining (SPMF-style support counting).

        Returns [(pattern tuple, support)] where support is the number of games
        in which the pattern occurs at least once.
        """
        support = Counter()
        for game in self.db.list_games(game_type):
            moves = self._split_moves(game["key_moves"])
            seen = {tuple(moves[i:i + length]) for i in range(len(moves) - length + 1)}
            support.update(seen)
        frequent = [(p, c) for p, c in support.items() if c >= min_support]
        frequent.sort(key=lambda item: (-item[1], item[0]))
        return frequent[:top_n]

    # ---------- export ----------
    def export_csv(self, file_path, game_type="gomoku", days=7, now=None):
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        with open(file_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["# Battle analysis report",
                             f"generated_at={time.strftime('%Y-%m-%d %H:%M:%S')}",
                             f"game_type={game_type}"])
            writer.writerow([])

            writer.writerow(["# Section: activity_ranking | player_name = player display name; "
                             f"battle_count = battles started in the last {days} days"])
            writer.writerow(["player_name", "battle_count"])
            for name, count in self.get_activity_ranking(days, now):
                writer.writerow([name, count])
            writer.writerow([])

            writer.writerow(["# Section: win_rate | player_id = unique player id; "
                             "game_type = all or game type; games_played = finished battles; "
                             "win_rate = wins / games_played (0-1)"])
            writer.writerow(["player_id", "player_name", "game_type", "games_played", "win_rate"])
            for player in self.db.list_players():
                for gt in (None, "gomoku", "xiangqi"):
                    games = self._finished_games_for(player["player_id"], gt)
                    writer.writerow([
                        player["player_id"], player["name"], gt or "all",
                        len(games), f"{self.get_win_rate(player['player_id'], gt):.4f}",
                    ])
            writer.writerow([])

            writer.writerow(["# Section: opening_heatmap | row = board row label; col = board column; "
                             "move_count = times a move touched this cell"])
            writer.writerow(["row", "col", "move_count"])
            grid = self.get_opening_heatmap(game_type)
            for r, row in enumerate(grid):
                for c, value in enumerate(row):
                    if value:
                        writer.writerow([r, c, value])
            writer.writerow([])

            writer.writerow(["# Section: sequence_patterns | pattern = consecutive moves joined by ' -> '; "
                             "support = number of games containing the pattern"])
            writer.writerow(["pattern", "support"])
            for pattern, support in self.mine_sequence_patterns(game_type, 2, 2, 50):
                writer.writerow([" -> ".join(pattern), support])
        return file_path
