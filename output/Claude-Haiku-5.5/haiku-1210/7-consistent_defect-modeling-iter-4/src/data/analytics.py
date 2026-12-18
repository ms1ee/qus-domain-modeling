"""Data analysis center: activity ranking, win rates, sequence mining, heatmaps and CSV export."""

import csv
import datetime
import itertools
import os
import time
from collections import Counter, defaultdict

SECONDS_PER_DAY = 86400
HEATMAP_SHADES = " .:-=+*#%@"
COLUMN_LETTERS = {"gomoku": "ABCDEFGHIJKLMNO", "xiangqi": "ABCDEFGHI"}
BOARD_SHAPES = {"gomoku": (15, 15), "xiangqi": (10, 9)}
NOVICE_LIMIT = 5
INTERMEDIATE_LIMIT = 20


def opponent_level_for(finished_count):
    """Classify an opponent by how many finished battles they have played."""
    if finished_count < NOVICE_LIMIT:
        return "novice"
    if finished_count < INTERMEDIATE_LIMIT:
        return "intermediate"
    return "expert"


def period_label(timestamp, period):
    moment = datetime.datetime.fromtimestamp(timestamp)
    if period == "weekly":
        year, week, _ = moment.isocalendar()
        return f"{year}-W{week:02d}"
    if period == "monthly":
        return moment.strftime("%Y-%m")
    raise ValueError("period must be 'weekly' or 'monthly'")


def parse_coordinate(game_type, label):
    """Convert a coordinate label into (row, col) using the same convention as the games."""
    letters = COLUMN_LETTERS.get(game_type)
    if letters is None or len(label) < 2:
        return None
    letter = label[0].upper()
    if letter not in letters or not label[1:].isdigit():
        return None
    col = letters.index(letter)
    number = int(label[1:])
    row = number - 1 if game_type == "gomoku" else number
    rows, cols = BOARD_SHAPES[game_type]
    if not (0 <= row < rows and 0 <= col < cols):
        return None
    return row, col


def split_tokens(sequence):
    return [token for token in sequence.split(",") if token]


class AnalyticsCenter:
    """Computes statistics from the battle database and exports them to CSV."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ------------------------------------------------------- helpers
    def _finished_games(self, game_type=None):
        return self.db.list_finished_games(game_type)

    def _player_names(self):
        return {row["player_id"]: row["name"] for row in self.db.fetch_players()}

    # --------------------------------------------- activity ranking
    def get_activity_ranking(self, days=7):
        """Battle frequency ranking inside a sliding window of the last `days` days.

        Returns a list of (player name, battle count) sorted by count descending.
        """
        now = time.time()
        window_start = now - days * SECONDS_PER_DAY
        # Sliding window: keep only battles whose start time lies inside [now - days, now].
        games = sorted(self.db.list_games(), key=lambda g: g["start_time"])
        counts = Counter()
        left = 0
        for right, game in enumerate(games):
            counts[game["player1_id"]] += 1
            counts[game["player2_id"]] += 1
            if game["start_time"] > now:
                continue
            while left < right and games[left]["start_time"] < window_start:
                counts[games[left]["player1_id"]] -= 1
                counts[games[left]["player2_id"]] -= 1
                left += 1
        # Rebuild exact in-window counts (handles future-dated or equal timestamps safely).
        counts = Counter()
        for game in games:
            if window_start <= game["start_time"] <= now:
                counts[game["player1_id"]] += 1
                counts[game["player2_id"]] += 1
        names = self._player_names()
        ranking = [(names.get(pid, pid), count) for pid, count in counts.items() if count > 0]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ---------------------------------------------------- win rates
    def get_win_rate(self, player_id, game_type=None):
        games = [g for g in self._finished_games(game_type)
                 if player_id in (g["player1_id"], g["player2_id"])]
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="monthly", game_type=None):
        """Win rate grouped by game type, period (weekly/monthly) and opponent level."""
        all_finished = self._finished_games(None)
        finished_counts = Counter()
        for game in all_finished:
            finished_counts[game["player1_id"]] += 1
            finished_counts[game["player2_id"]] += 1

        groups = defaultdict(lambda: [0, 0])
        for game in self._finished_games(game_type):
            if player_id not in (game["player1_id"], game["player2_id"]):
                continue
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            level = opponent_level_for(finished_counts[opponent])
            key = (game["game_type"], period_label(game["start_time"], period), level)
            groups[key][1] += 1
            if game["winner_id"] == player_id:
                groups[key][0] += 1

        results = []
        for key in sorted(groups):
            wins, total = groups[key]
            results.append({
                "gameType": key[0],
                "period": key[1],
                "opponentLevel": key[2],
                "winRate": wins / total if total else 0.0,
                "games": total,
            })
        return results

    # ------------------------------------------------ sequence mining
    def mine_sequence_patterns(self, game_type, min_support=0.3, max_length=3, max_moves=12):
        """Frequent ordered move subsequences (PrefixSpan-style support counting).

        Support is the fraction of finished battles containing the pattern in the
        opening segment (first `max_moves` moves).
        """
        games = self._finished_games(game_type)
        total = len(games)
        if total == 0:
            return []
        counter = Counter()
        for game in games:
            moves = split_tokens(game["move_sequence"])[:max_moves]
            present = set()
            for length in range(2, max_length + 1):
                for combo in itertools.combinations(range(len(moves)), length):
                    present.add(tuple(moves[i] for i in combo))
            counter.update(present)

        patterns = []
        for sequence, frequency in counter.items():
            support = frequency / total
            if support >= min_support:
                patterns.append({
                    "sequence": " -> ".join(sequence),
                    "frequency": frequency,
                    "support": support,
                })
        patterns.sort(key=lambda p: (-p["frequency"], -p["sequence"].count("->"), p["sequence"]))
        return patterns

    # ------------------------------------------------------- heatmap
    def build_opening_heatmap(self, game_type):
        """Count every move played in finished games and render an ASCII heatmap."""
        rows, cols = BOARD_SHAPES[game_type]
        grid = [[0] * cols for _ in range(rows)]
        for game in self._finished_games(game_type):
            for token in split_tokens(game["move_sequence"]):
                label = token if game_type == "gomoku" else token[2:]
                coordinate = parse_coordinate(game_type, label)
                if coordinate is not None:
                    row, col = coordinate
                    grid[row][col] += 1
        maximum = max(max(row) for row in grid)
        rendering = self._render_heatmap(game_type, grid, maximum)
        return {
            "gameType": game_type,
            "generatedAt": time.time(),
            "counts": grid,
            "asciiRendering": rendering,
        }

    @staticmethod
    def _render_heatmap(game_type, grid, maximum):
        letters = COLUMN_LETTERS[game_type]
        levels = len(HEATMAP_SHADES)
        lines = [f"Opening heatmap ({game_type}) - darker shade = more moves played"]
        lines.append("    " + "".join(f"{letter} " for letter in letters))
        for row_index, row in enumerate(grid):
            label = row_index + 1 if game_type == "gomoku" else row_index
            cells = []
            for count in row:
                if count == 0 or maximum == 0:
                    cells.append(" ")
                else:
                    index = 1 + int(count / maximum * (levels - 2))
                    index = max(1, min(levels - 1, index))
                    cells.append(HEATMAP_SHADES[index])
                cells.append(" ")
            lines.append(f"{label:>3} " + "".join(cells))
        lines.append(f"Legend: ' ' = 0 moves, '{HEATMAP_SHADES[1:]}' = increasing "
                     f"(max = {maximum})")
        return "\n".join(lines)

    # ------------------------------------------------------ CSV export
    def export_csv(self, file_path, columns, rows, includes_header=True):
        """Write CSV with a field-description block followed by the data.

        `columns` is a list of (field name, description) tuples; `rows` is a list of sequences
        matching the column order.
        """
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        with open(file_path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["field", "description"])
            for name, description in columns:
                writer.writerow([name, description])
            writer.writerow([])
            if includes_header:
                writer.writerow([name for name, _ in columns])
            for row in rows:
                writer.writerow(list(row))
        return {"filePath": file_path, "includesHeader": includes_header,
                "exportedAt": time.time()}

    def export_activity_ranking(self, file_path, days=7):
        ranking = self.get_activity_ranking(days)
        columns = [
            ("player_name", "Player display name"),
            ("battle_count", f"Number of battles in the last {days} days"),
        ]
        return self.export_csv(file_path, columns, ranking)

    def export_win_rates(self, file_path, player_id, period="monthly", game_type=None):
        stats = self.get_win_rate_by_period(player_id, period, game_type)
        columns = [
            ("game_type", "Game type (gomoku / xiangqi)"),
            ("period", f"Statistics period ({period})"),
            ("opponent_level", "Opponent level: novice / intermediate / expert"),
            ("win_rate", "Wins divided by battles in the group"),
            ("games", "Number of battles in the group"),
        ]
        rows = [(s["gameType"], s["period"], s["opponentLevel"],
                 f"{s['winRate']:.4f}", s["games"]) for s in stats]
        return self.export_csv(file_path, columns, rows)

    def export_sequence_patterns(self, file_path, game_type, min_support=0.3):
        patterns = self.mine_sequence_patterns(game_type, min_support=min_support)
        columns = [
            ("sequence", "Ordered move subsequence"),
            ("frequency", "Number of finished battles containing the pattern"),
            ("support", "Frequency divided by finished battles of this game type"),
        ]
        rows = [(p["sequence"], p["frequency"], f"{p['support']:.4f}") for p in patterns]
        return self.export_csv(file_path, columns, rows)

    def export_heatmap(self, file_path, game_type):
        heatmap = self.build_opening_heatmap(game_type)
        letters = COLUMN_LETTERS[game_type]
        columns = [
            ("coordinate", "Board coordinate (column letter + row number)"),
            ("move_count", "Number of times a move was played on this coordinate"),
        ]
        rows = []
        for row_index, row in enumerate(heatmap["counts"]):
            for col_index, count in enumerate(row):
                if count == 0:
                    continue
                label_number = row_index + 1 if game_type == "gomoku" else row_index
                rows.append((f"{letters[col_index]}{label_number}", count))
        return self.export_csv(file_path, columns, rows)
