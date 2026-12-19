"""Data analysis center: activity ranking, win rates, opening heatmap,
frequent move-sequence mining (PrefixSpan) and CSV export."""
import csv
import time
from collections import Counter, deque

from game.gomoku import BOARD_SIZE, COLUMN_LABELS, parse_gomoku_position
from game.xiangqi import COLS as XQ_COLS
from game.xiangqi import ROWS as XQ_ROWS
from game.xiangqi import parse_xiangqi_token

SECONDS_PER_DAY = 86400
BOARD_DIMENSIONS = {"gomoku": (BOARD_SIZE, BOARD_SIZE), "xiangqi": (XQ_ROWS, XQ_COLS)}
HEAT_SHADES = " .:-=+*#%@"


def prefixspan(sequences, min_support, max_length):
    """Pure-Python PrefixSpan sequential pattern mining.

    Returns a list of (pattern_tuple, support) where support is the number of
    sequences containing the pattern as a subsequence.
    """
    results = []

    def _grow(prefix, projections):
        candidates = {}
        for seq_index, start in projections:
            seq = sequences[seq_index]
            first_pos = {}
            for pos in range(start, len(seq)):
                item = seq[pos]
                if item not in first_pos:
                    first_pos[item] = pos
            for item, pos in first_pos.items():
                candidates.setdefault(item, []).append((seq_index, pos + 1))
        for item, projected in candidates.items():
            support = len({seq_index for seq_index, _ in projected})
            if support < min_support:
                continue
            pattern = prefix + (item,)
            results.append((pattern, support))
            if len(pattern) < max_length:
                _grow(pattern, projected)

    _grow((), [(index, 0) for index in range(len(sequences))])
    return results


def classify_opponent_level(games_played):
    if games_played < 5:
        return "novice"
    if games_played < 20:
        return "intermediate"
    return "expert"


def _resolve_id(player):
    """Accept either a player id or a Player-like object."""
    return getattr(player, "player_id", player)


class AnalyticsCenter:
    def __init__(self, db_manager):
        self.db = db_manager

    # ----- helpers -----------------------------------------------------------
    def _player_names(self):
        return {row["player_id"]: row["name"] for row in self.db.list_players()}

    def _finished_games(self, game_type=None):
        """Games with a result: finished games, or any game with a recorded winner."""
        return [
            game for game in self.db.list_games(game_type=game_type)
            if game["status"] == "finished" or game["winner_id"] is not None
        ]

    def _participated(self, player_id, game_type=None):
        pid = _resolve_id(player_id)
        return [
            game for game in self._finished_games(game_type)
            if pid in (game["player1_id"], game["player2_id"])
        ]

    @staticmethod
    def _sliding_window_count(sorted_times, now, span):
        """Count timestamps inside the window [now - span, now] with a sliding window."""
        window = deque()
        for timestamp in sorted_times:
            if timestamp <= now:
                window.append(timestamp)
            while window and window[0] < now - span:
                window.popleft()
        return len(window)

    # ----- activity ----------------------------------------------------------
    def get_activity_ranking(self, days, now=None):
        """Return [(player name, battle count within the last `days` days)] sorted by count.

        The window ends at `now` (default: the newest recorded battle, or the
        current time when no battles exist)."""
        if days <= 0:
            raise ValueError("days must be positive")
        games = self.db.list_games()
        if now is None:
            if games:
                now = max(game["start_time"] for game in games)
            else:
                now = time.time()
        span = days * SECONDS_PER_DAY
        names = self._player_names()
        times = {pid: [] for pid in names}
        for game in games:
            for pid in (game["player1_id"], game["player2_id"]):
                if pid in times:
                    times[pid].append(game["start_time"])
        ranking = []
        for pid, timestamps in times.items():
            count = self._sliding_window_count(sorted(timestamps), now, span)
            if count > 0:
                ranking.append((names[pid], count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates ---------------------------------------------------------
    def get_win_rate(self, player_id, game_type=None):
        pid = _resolve_id(player_id)
        games = self._participated(pid, game_type)
        if not games:
            return 0.0
        wins = sum(1 for game in games if game["winner_id"] == pid)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        pid = _resolve_id(player_id)
        fmt = "%Y-W%W" if period == "weekly" else "%Y-%m"
        buckets = {}
        for game in self._participated(pid, game_type):
            key = time.strftime(fmt, time.localtime(game["start_time"]))
            wins, total = buckets.get(key, (0, 0))
            wins += 1 if game["winner_id"] == pid else 0
            buckets[key] = (wins, total + 1)
        return {key: wins / total for key, (wins, total) in sorted(buckets.items())}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        pid = _resolve_id(player_id)
        finished = self._finished_games(game_type)
        played = Counter()
        for game in finished:
            played[game["player1_id"]] += 1
            played[game["player2_id"]] += 1
        levels = {"novice": [0, 0], "intermediate": [0, 0], "expert": [0, 0]}
        for game in self._participated(pid, game_type):
            opponent = game["player2_id"] if game["player1_id"] == pid else game["player1_id"]
            level = classify_opponent_level(played[opponent])
            levels[level][1] += 1
            if game["winner_id"] == pid:
                levels[level][0] += 1
        return {level: (wins / total if total else 0.0) for level, (wins, total) in levels.items()}

    # ----- opening heatmap ---------------------------------------------------
    @staticmethod
    def _opening_cell(game_type, token):
        if game_type == "gomoku":
            return parse_gomoku_position(token)
        parsed = parse_xiangqi_token(token)
        if parsed is None:
            return None
        return parsed[2], parsed[3]

    def get_opening_heatmap(self, game_type):
        """Count every move played (by destination cell) across all recorded games."""
        if game_type not in BOARD_DIMENSIONS:
            raise ValueError(f"Unsupported game type: {game_type}")
        rows, cols = BOARD_DIMENSIONS[game_type]
        grid = [[0] * cols for _ in range(rows)]
        for game in self.db.list_games(game_type=game_type):
            for token in game["move_sequence"].split():
                cell = self._opening_cell(game_type, token)
                if cell is not None:
                    row, col = cell
                    if 0 <= row < rows and 0 <= col < cols:
                        grid[row][col] += 1
        return grid

    @staticmethod
    def render_heatmap(game_type, grid):
        """Render a count grid as an ASCII heatmap."""
        if game_type == "gomoku":
            col_labels = list(COLUMN_LABELS)
            row_labels = [str(i + 1) for i in range(len(grid))]
        else:
            col_labels = [chr(ord("a") + c) for c in range(len(grid[0]))] if grid else []
            row_labels = [str(r) for r in range(len(grid))]
        max_value = max((max(row) for row in grid), default=0)
        lines = [f"Opening heatmap ({game_type}), darker = more moves, max = {max_value}"]
        lines.append("    " + "".join(label.ljust(2) for label in col_labels))
        top = len(HEAT_SHADES) - 1
        for row_label, row in zip(row_labels, grid):
            cells = []
            for value in row:
                if value <= 0 or max_value == 0:
                    char = HEAT_SHADES[0]
                else:
                    index = max(1, min(top, int(round(value / max_value * top))))
                    char = HEAT_SHADES[index]
                cells.append(char * 2)
            lines.append(f"{row_label:>3} " + "".join(cells))
        lines.append(f"Legend: '{HEAT_SHADES[0]}' = 0 moves ... '{HEAT_SHADES[-1]}' = maximum")
        return "\n".join(lines)

    # ----- sequence mining ---------------------------------------------------
    def mine_frequent_sequences(self, game_type=None, min_support=2, max_length=3, opening_length=10):
        """Mine frequent opening move sequences (length >= 2) with PrefixSpan."""
        sequences = []
        for game in self.db.list_games(game_type=game_type):
            moves = game["move_sequence"].split()[:opening_length]
            if moves:
                sequences.append(moves)
        if not sequences:
            return []
        patterns = prefixspan(sequences, min_support, max_length)
        patterns = [(list(seq), support) for seq, support in patterns if len(seq) >= 2]
        patterns.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return patterns

    # ----- export ------------------------------------------------------------
    def export_csv(self, file_path, game_type="gomoku", days=7):
        """Export all analysis results to CSV with a field description header."""
        names = self._player_names()
        ranking = self.get_activity_ranking(days)
        with open(file_path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["# FIELD DESCRIPTION"])
            writer.writerow(["section", "field", "description"])
            writer.writerow(["activity_ranking", "player_name", "player nickname"])
            writer.writerow(["activity_ranking", "battle_count",
                             f"battles started in the last {days} days (sliding window)"])
            writer.writerow(["win_rate", "player_id", "unique player identifier"])
            writer.writerow(["win_rate", "games_played", "games with a result of the given game type"])
            writer.writerow(["win_rate", "win_rate", "wins divided by games played (0 if none)"])
            writer.writerow(["opening_heatmap", "row", "board row label"])
            writer.writerow(["opening_heatmap", "columns", "count of moves landing on each cell"])
            writer.writerow(["frequent_sequence", "pattern", "moves joined by ' -> '"])
            writer.writerow(["frequent_sequence", "support", "number of games containing the pattern"])
            writer.writerow([])

            writer.writerow([f"# ACTIVITY RANKING ({days}-day sliding window)"])
            writer.writerow(["rank", "player_name", "battle_count"])
            for rank, (name, count) in enumerate(ranking, 1):
                writer.writerow([rank, name, count])
            writer.writerow([])

            writer.writerow([f"# WIN RATE ({game_type})"])
            writer.writerow(["player_id", "player_name", "games_played", "win_rate"])
            for pid, name in sorted(names.items()):
                played = len(self._participated(pid, game_type))
                writer.writerow([pid, name, played, f"{self.get_win_rate(pid, game_type):.4f}"])
            writer.writerow([])

            writer.writerow([f"# OPENING HEATMAP ({game_type})"])
            grid = self.get_opening_heatmap(game_type)
            if game_type == "gomoku":
                col_labels = list(COLUMN_LABELS)
            else:
                col_labels = [chr(ord("a") + c) for c in range(XQ_COLS)]
            writer.writerow(["row"] + col_labels)
            for row_index, row in enumerate(grid):
                label = str(row_index + 1) if game_type == "gomoku" else str(row_index)
                writer.writerow([label] + row)
            writer.writerow([])

            writer.writerow([f"# FREQUENT SEQUENCES ({game_type})"])
            writer.writerow(["pattern", "support"])
            for pattern, support in self.mine_frequent_sequences(game_type):
                writer.writerow([" -> ".join(pattern), support])
        return file_path
