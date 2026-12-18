"""Analytics: activity ranking, win rates, sequence mining, heatmaps and CSV export."""
import csv
import os
import re
import time
from collections import Counter, defaultdict, deque

SECONDS_PER_DAY = 86400
HEATMAP_SHADES = " .:-=+*#%@"
UNKNOWN_PLAYER = "未知玩家"
GOMOKU_COLUMNS = "ABCDEFGHIJKLMNO"
XIANGQI_COLUMNS = "abcdefghi"
GAME_SHAPES = {"gomoku": (15, 15), "xiangqi": (10, 9)}
# (minimum battle count, level name), checked from highest to lowest
LEVEL_THRESHOLDS = ((20, "expert"), (5, "intermediate"), (0, "novice"))


def parse_move_cells(game_type, text):
    """Convert a move text into a list of (row, col) cells it touches."""
    text = text.strip()
    if game_type == "gomoku":
        match = re.match(r"^([A-Oa-o])(\d{1,2})$", text)
        if not match:
            return []
        col = GOMOKU_COLUMNS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        return [(row, col)] if 0 <= row < 15 else []
    match = re.match(r"^([a-iA-I])(\d)([a-iA-I])(\d)$", text)
    if not match:
        return []
    cells = []
    for letter, digit in ((match.group(1), match.group(2)), (match.group(3), match.group(4))):
        cells.append((int(digit), XIANGQI_COLUMNS.index(letter.lower())))
    return cells


class AnalyticsCenter:
    """Statistical analysis over stored battle records."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    # ----- helpers -----
    def _finished_games(self, game_type=None):
        return self.db_manager.list_games(status="finished", game_type=game_type)

    def _games_of(self, player_id, game_type=None):
        return [
            g for g in self._finished_games(game_type)
            if player_id in (g["player1_id"], g["player2_id"])
        ]

    def _battle_counts(self):
        counts = Counter()
        for game in self._finished_games():
            counts[game["player1_id"]] += 1
            counts[game["player2_id"]] += 1
        return counts

    @staticmethod
    def _moves_of(game):
        return [m for m in game["move_sequence"].split(";") if m]

    @staticmethod
    def _level_for(battle_count):
        for threshold, name in LEVEL_THRESHOLDS:
            if battle_count >= threshold:
                return name
        return "novice"

    @staticmethod
    def _expire(window, counts, cutoff):
        while window and window[0][0] < cutoff:
            _, pid1, pid2 = window.popleft()
            counts[pid1] -= 1
            counts[pid2] -= 1

    # ----- activity -----
    def get_activity_ranking(self, days=7, now=None):
        """Battle frequency ranking within a sliding window of `days` days.

        Returns a list of (player name, battle count) sorted by count descending.
        """
        if days <= 0:
            return []
        now = int(time.time()) if now is None else int(now)
        window_len = days * SECONDS_PER_DAY
        games = sorted(
            (g for g in self.db_manager.list_games() if g["start_time"] <= now),
            key=lambda g: (g["start_time"], g["game_id"]),
        )
        counts = defaultdict(int)
        window = deque()
        for game in games:
            ts = game["start_time"]
            self._expire(window, counts, ts - window_len)
            counts[game["player1_id"]] += 1
            counts[game["player2_id"]] += 1
            window.append((ts, game["player1_id"], game["player2_id"]))
        self._expire(window, counts, now - window_len)

        names = {p["player_id"]: p["name"] for p in self.db_manager.list_players()}
        ranking = [
            (names.get(pid, UNKNOWN_PLAYER), count)
            for pid, count in counts.items() if count > 0
        ]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----
    def get_win_rate(self, player_id, game_type=None):
        games = self._games_of(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="week", game_type=None):
        """Return {period label: win rate}; period is 'week' or 'month'."""
        if period not in ("week", "month"):
            raise ValueError("period must be 'week' or 'month'")
        fmt = "%G-W%V" if period == "week" else "%Y-%m"
        stats = {}
        for game in self._games_of(player_id, game_type):
            label = time.strftime(fmt, time.localtime(game["start_time"]))
            wins_total = stats.setdefault(label, [0, 0])
            wins_total[1] += 1
            if game["winner_id"] == player_id:
                wins_total[0] += 1
        return {label: stats[label][0] / stats[label][1] for label in sorted(stats)}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return {level: win rate} where level depends on the opponent's battle count."""
        counts = self._battle_counts()
        stats = {}
        for game in self._games_of(player_id, game_type):
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            level = self._level_for(counts[opponent])
            wins_total = stats.setdefault(level, [0, 0])
            wins_total[1] += 1
            if game["winner_id"] == player_id:
                wins_total[0] += 1
        return {level: wt[0] / wt[1] for level, wt in stats.items() if wt[1] > 0}

    # ----- sequence mining -----
    def get_frequent_sequences(self, game_type="gomoku", length=3, min_support=2,
                               max_position=10, top_k=10):
        """Mine frequent contiguous move patterns (SPMF-style support counting).

        Only the first `max_position` moves (the opening) of each finished game are used.
        Returns a list of (tuple of move texts, support) sorted by support descending.
        """
        support = Counter()
        for game in self._finished_games(game_type):
            moves = self._moves_of(game)[:max_position]
            seen = set()
            for size in range(1, length + 1):
                for start in range(len(moves) - size + 1):
                    seen.add(tuple(moves[start:start + size]))
            support.update(seen)
        results = [(seq, cnt) for seq, cnt in support.items() if cnt >= min_support]
        results.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return results[:top_k]

    # ----- heatmap -----
    def generate_opening_heatmap(self, game_type="gomoku", opening_moves=10):
        """Build an ASCII heatmap of how often each cell is used in the opening."""
        if game_type not in GAME_SHAPES:
            raise ValueError("unsupported game type")
        rows, cols = GAME_SHAPES[game_type]
        grid = [[0] * cols for _ in range(rows)]
        games = self._finished_games(game_type)
        for game in games:
            for text in self._moves_of(game)[:opening_moves]:
                for r, c in parse_move_cells(game_type, text):
                    if 0 <= r < rows and 0 <= c < cols:
                        grid[r][c] += 1
        max_value = max(max(row) for row in grid)
        labels = GOMOKU_COLUMNS if game_type == "gomoku" else XIANGQI_COLUMNS
        lines = [
            f"Opening Heatmap ({game_type}, first {opening_moves} moves, {len(games)} games)",
            "   " + " ".join(labels),
        ]
        top_index = len(HEATMAP_SHADES) - 1
        for r in range(rows):
            chars = []
            for c in range(cols):
                value = grid[r][c]
                if value == 0 or max_value == 0:
                    chars.append(" ")
                    continue
                idx = round(value / max_value * top_index)
                chars.append(HEATMAP_SHADES[max(1, min(idx, top_index))])
            row_label = r + 1 if game_type == "gomoku" else r
            lines.append(f"{row_label:>2} " + " ".join(chars))
        lines.append(f"Legend: ' ' = 0, '.' = low, '@' = max ({max_value} uses)")
        return "\n".join(lines)

    # ----- export -----
    def export_csv(self, file_path, kind="ranking", days=7, game_type=None):
        """Export analysis results to CSV with a field description header.

        kind: 'ranking' | 'win_rate' | 'sequences'
        """
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        if kind == "ranking":
            descriptions = [
                "rank: position in the activity ranking (1 = most battles)",
                "player_name: name of the player",
                f"battle_count: number of battles in the last {days} days (sliding window)",
            ]
            header = ["rank", "player_name", "battle_count"]
            rows = [
                [idx, name, count]
                for idx, (name, count) in enumerate(self.get_activity_ranking(days), 1)
            ]
        elif kind == "win_rate":
            descriptions = [
                "player_id: unique player identifier",
                "player_name: name of the player",
                "game_type: gomoku, xiangqi or all",
                "battle_count: number of finished battles",
                "win_count: number of battles won",
                "win_rate: win_count divided by battle_count",
            ]
            header = ["player_id", "player_name", "game_type", "battle_count", "win_count", "win_rate"]
            rows = []
            for player in self.db_manager.list_players():
                games = self._games_of(player["player_id"], game_type)
                wins = sum(1 for g in games if g["winner_id"] == player["player_id"])
                rate = wins / len(games) if games else 0.0
                rows.append([
                    player["player_id"], player["name"], game_type or "all",
                    len(games), wins, f"{rate:.4f}",
                ])
        elif kind == "sequences":
            seq_type = game_type or "gomoku"
            descriptions = [
                "pattern: space-separated move sequence found in openings",
                "length: number of moves in the pattern",
                "support: number of finished games containing the pattern",
            ]
            header = ["pattern", "length", "support"]
            rows = [
                [" ".join(seq), len(seq), cnt]
                for seq, cnt in self.get_frequent_sequences(game_type=seq_type)
            ]
        else:
            raise ValueError("kind must be 'ranking', 'win_rate' or 'sequences'")

        with open(file_path, "w", newline="", encoding="utf-8") as fh:
            fh.write("# Field description:\n")
            for line in descriptions:
                fh.write("# " + line + "\n")
            writer = csv.writer(fh)
            writer.writerow(header)
            writer.writerows(rows)
        return file_path
