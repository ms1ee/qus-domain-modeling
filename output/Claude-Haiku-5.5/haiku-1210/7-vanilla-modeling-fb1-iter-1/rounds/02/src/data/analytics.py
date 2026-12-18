"""Data analysis center: activity ranking, win rates, opening patterns, heatmaps and CSV export."""

import csv
import os
import re
import time
from collections import Counter, defaultdict, deque
from dataclasses import dataclass

SECONDS_PER_DAY = 86400
HEAT_LEVELS = ".:-=+*#%@"
OPENING_LENGTH = 12
PATTERN_MAX_LENGTH = 4
BOARD_SIZES = {"gomoku": (15, 15), "xiangqi": (10, 9)}
GOMOKU_TOKEN = re.compile(r"^([A-Oa-o])(\d{1,2})$")
XIANGQI_TOKEN = re.compile(r"^([a-i])(\d)([a-i])(\d)$")


@dataclass
class MovePattern:
    sequence: str
    frequency: int
    support: float


@dataclass
class ExportFile:
    format: str
    filePath: str
    headerDescription: str
    exportedAt: float


def _cells_for_move(game_type, token):
    """Convert a stored move token into board cells (row, col) it touches."""
    if game_type == "gomoku":
        match = GOMOKU_TOKEN.match(token)
        if not match:
            return []
        return [(int(match.group(2)) - 1, ord(match.group(1).upper()) - 65)]
    if game_type == "xiangqi":
        match = XIANGQI_TOKEN.match(token)
        if not match:
            return []
        return [
            (int(match.group(2)), ord(match.group(1)) - 97),
            (int(match.group(4)), ord(match.group(3)) - 97),
        ]
    return []


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    # ---------- helpers ----------
    def _player_names(self):
        return {p["player_id"]: p["name"] for p in self.db_manager.get_players()}

    def _participated_games(self, player_id, game_type=None):
        games = self.db_manager.list_games(only_finished=True, game_type=game_type)
        return [g for g in games if player_id in (g["player1_id"], g["player2_id"])]

    @staticmethod
    def _expire(window, counts, boundary):
        while window and window[0][0] < boundary:
            _, player_id = window.popleft()
            counts[player_id] -= 1

    # ---------- activity ----------
    def get_activity_ranking(self, days, now=None):
        """Sliding-window battle frequency ranking. Returns [(player name, battle count), ...].

        The window ends at `now`. By default the reference time is the start time of the
        most recent battle (falling back to the wall clock when there are no battles).
        """
        if days <= 0:
            return []
        all_games = self.db_manager.list_games()
        if now is None:
            start_times = [g["start_time"] for g in all_games if g["start_time"] is not None]
            now = max(start_times) if start_times else time.time()
        window_length = days * SECONDS_PER_DAY
        events = []
        for game in all_games:
            for player_id in {game["player1_id"], game["player2_id"]}:
                events.append((game["start_time"], player_id))
        events.sort()

        names = self._player_names()
        window = deque()
        counts = Counter()
        for timestamp, player_id in events:
            if timestamp > now:
                break
            window.append((timestamp, player_id))
            counts[player_id] += 1
            self._expire(window, counts, now - window_length)
        self._expire(window, counts, now - window_length)

        ranking = [(names.get(pid, pid), count) for pid, count in counts.items() if count > 0]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ---------- win rates ----------
    def get_win_rate_details(self, player_id, game_type=None):
        games = self._participated_games(player_id, game_type)
        total = len(games)
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return {
            "total_games": total,
            "wins": wins,
            "win_rate": (wins / total) if total else 0.0,
        }

    def get_win_rate(self, player_id, game_type=None):
        return self.get_win_rate_details(player_id, game_type)["win_rate"]

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        time_format = "%Y-W%W" if period == "weekly" else "%Y-%m"
        buckets = defaultdict(lambda: [0, 0])
        for game in self._participated_games(player_id, game_type):
            label = time.strftime(time_format, time.localtime(game["start_time"]))
            buckets[label][0] += 1
            if game["winner_id"] == player_id:
                buckets[label][1] += 1
        return {
            label: (wins / total) if total else 0.0
            for label, (total, wins) in sorted(buckets.items())
        }

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        levels = {p["player_id"]: p["level"] for p in self.db_manager.get_players()}
        buckets = defaultdict(lambda: [0, 0])
        for game in self._participated_games(player_id, game_type):
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            level = levels.get(opponent, 1)
            buckets[level][0] += 1
            if game["winner_id"] == player_id:
                buckets[level][1] += 1
        return {
            level: (wins / total) if total else 0.0
            for level, (total, wins) in sorted(buckets.items())
        }

    def get_player_statistics(self, game_type=None):
        rows = []
        for player in self.db_manager.get_players():
            details = self.get_win_rate_details(player["player_id"], game_type)
            if details["total_games"] == 0:
                continue
            rows.append([
                player["name"],
                game_type or "all",
                details["total_games"],
                details["wins"],
                f"{details['win_rate']:.4f}",
            ])
        return rows

    # ---------- opening behaviour ----------
    def get_opening_patterns(self, game_type, min_support=0.2, top_n=10):
        """Frequent contiguous move patterns in openings (GSP/SPMF-style support counting)."""
        sequences = []
        for game in self.db_manager.list_games(game_type=game_type):
            tokens = (game["key_move_sequence"] or "").split()[:OPENING_LENGTH]
            if tokens:
                sequences.append(tokens)
        total = len(sequences)
        if total == 0:
            return []

        document_counts = Counter()
        for tokens in sequences:
            seen = set()
            for length in range(2, PATTERN_MAX_LENGTH + 1):
                for start in range(len(tokens) - length + 1):
                    seen.add(tuple(tokens[start:start + length]))
            document_counts.update(seen)

        patterns = []
        for pattern, frequency in document_counts.items():
            support = frequency / total
            if support >= min_support:
                patterns.append(MovePattern(" ".join(pattern), frequency, round(support, 4)))
        patterns.sort(key=lambda p: (-p.frequency, -len(p.sequence), p.sequence))
        return patterns[:top_n]

    @staticmethod
    def _heat_char(count, max_count):
        if count <= 0 or max_count <= 0:
            return "."
        index = 1 + min(7, count * 8 // max_count)
        return HEAT_LEVELS[index]

    def build_opening_heatmap(self, game_type, opening_moves=OPENING_LENGTH):
        """Return an ASCII heatmap of square usage in the opening phase."""
        if game_type not in BOARD_SIZES:
            raise ValueError("unsupported game type")
        rows, cols = BOARD_SIZES[game_type]
        counts = [[0] * cols for _ in range(rows)]
        contributing_games = 0
        for game in self.db_manager.list_games(game_type=game_type):
            tokens = (game["key_move_sequence"] or "").split()[:opening_moves]
            if tokens:
                contributing_games += 1
            for token in tokens:
                for row, col in _cells_for_move(game_type, token):
                    if 0 <= row < rows and 0 <= col < cols:
                        counts[row][col] += 1

        max_count = max(max(line) for line in counts)
        if game_type == "gomoku":
            col_labels = [chr(65 + c) for c in range(cols)]
            row_labels = [str(r + 1) for r in range(rows)]
        else:
            col_labels = [chr(97 + c) for c in range(cols)]
            row_labels = [str(r) for r in range(rows)]
        label_width = max(len(label) for label in row_labels)

        lines = [f"Opening Heatmap - {game_type} (first {opening_moves} moves, {contributing_games} games)"]
        lines.append(" " * (label_width + 1) + " ".join(col_labels))
        for r in range(rows):
            cells = " ".join(self._heat_char(counts[r][c], max_count) for c in range(cols))
            lines.append(f"{row_labels[r].rjust(label_width)} {cells}")
        lines.append("Legend: '.' = unused, ':' (lowest) ... '@' (highest frequency)")
        return "\n".join(lines)

    # ---------- export ----------
    def _write_csv(self, file_path, headers, rows, descriptions):
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        with open(file_path, "w", newline="", encoding="utf-8-sig") as handle:
            handle.write("# Field descriptions:\n")
            for name, description in descriptions:
                handle.write(f"# {name}: {description}\n")
            writer = csv.writer(handle)
            writer.writerow(headers)
            writer.writerows(rows)
        header_description = "; ".join(f"{name}={desc}" for name, desc in descriptions)
        return ExportFile("CSV", file_path, header_description, time.time())

    def export_win_rate_csv(self, file_path, game_type=None):
        headers = ["player_name", "game_type", "total_games", "wins", "win_rate"]
        descriptions = [
            ("player_name", "Name of the player"),
            ("game_type", "Game type filter (gomoku, xiangqi or all)"),
            ("total_games", "Number of finished battles the player took part in"),
            ("wins", "Number of battles won"),
            ("win_rate", "Wins divided by total games (0-1)"),
        ]
        rows = self.get_player_statistics(game_type)
        return self._write_csv(file_path, headers, rows, descriptions)

    def export_pattern_csv(self, file_path, game_type):
        headers = ["sequence", "frequency", "support"]
        descriptions = [
            ("sequence", "Contiguous opening move sequence (space separated coordinates)"),
            ("frequency", "Number of games containing the sequence in the opening"),
            ("support", "Fraction of games containing the sequence (0-1)"),
        ]
        rows = [[p.sequence, p.frequency, p.support] for p in self.get_opening_patterns(game_type)]
        return self._write_csv(file_path, headers, rows, descriptions)
