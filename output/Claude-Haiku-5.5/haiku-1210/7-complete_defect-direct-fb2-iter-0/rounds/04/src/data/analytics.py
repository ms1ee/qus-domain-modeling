"""Data analysis center: activity ranking, win rates, opening mining, CSV export."""
import csv
import re
import time
from bisect import bisect_left
from collections import defaultdict

SECONDS_PER_DAY = 86400
BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
GOMOKU_TOKEN = re.compile(r"^([A-Oa-o])(\d{1,2})$")
HEATMAP_SHADES = ":-=+*#%@"
OPPONENT_LEVELS = (
    (5, "novice"),
    (20, "intermediate"),
)
EXPERT_LEVEL = "expert"


def _normalize_player_id(player):
    """Return an integer player id from an int, numeric string, or Player-like object."""
    if player is None:
        return None
    if hasattr(player, "player_id"):
        player = player.player_id
    if isinstance(player, str) and player.strip().lstrip("-").isdigit():
        return int(player.strip())
    return player


def _same_id(a, b):
    """Compare two player ids after normalizing types."""
    if a is None or b is None:
        return False
    return str(_normalize_player_id(a)) == str(_normalize_player_id(b))


def mine_frequent_sequences(sequences, min_support=2, max_len=3):
    """PrefixSpan-style sequential pattern mining.

    sequences: list of token lists. Support counts distinct sequences containing
    the (not necessarily contiguous) pattern. Returns list of (pattern_tuple, support)
    sorted by support descending.
    """
    results = []

    def _mine(prefix, projected):
        candidates = defaultdict(list)
        for seq_index, pos in projected:
            sequence = sequences[seq_index]
            first_next = {}
            for j in range(pos, len(sequence)):
                item = sequence[j]
                if item not in first_next:
                    first_next[item] = j + 1
            for item, nxt in first_next.items():
                candidates[item].append((seq_index, nxt))
        for item in sorted(candidates):
            proj = candidates[item]
            support = len({seq_index for seq_index, _ in proj})
            if support < min_support:
                continue
            pattern = prefix + (item,)
            results.append((pattern, support))
            if len(pattern) < max_len:
                _mine(pattern, proj)

    _mine((), [(index, 0) for index in range(len(sequences))])
    results.sort(key=lambda entry: (-entry[1], len(entry[0]), entry[0]))
    return results


def parse_gomoku_token(token):
    """Convert a gomoku coordinate token like 'H8' to (row, col), or None."""
    match = GOMOKU_TOKEN.match(token.strip())
    if not match:
        return None
    col = COLUMN_LETTERS.find(match.group(1).upper())
    row = int(match.group(2)) - 1
    if col < 0 or not (0 <= row < BOARD_SIZE):
        return None
    return row, col


def render_heatmap(grid):
    """Render a 2D count grid as an ASCII heatmap string."""
    max_value = max((max(row) for row in grid), default=0) or 1
    lines = ["Opening Heatmap (. = never played, darker = more frequent)"]
    lines.append("   " + " ".join(COLUMN_LETTERS[:len(grid[0])]))
    for r, row in enumerate(grid):
        cells = []
        for value in row:
            if value == 0:
                cells.append(".")
            else:
                index = min(len(HEATMAP_SHADES) - 1,
                            int(value / max_value * len(HEATMAP_SHADES)))
                cells.append(HEATMAP_SHADES[index])
        lines.append(f"{r + 1:>2} " + " ".join(cells))
    lines.append(f"Max count per cell: {max_value}")
    return "\n".join(lines)


class AnalyticsCenter:
    """Computes statistics over the battle records."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ----- activity -----
    def get_activity_ranking(self, days=7, now=None):
        """Rank players by battles started inside a sliding window of `days` days.

        Returns a list of (player name, battle count) sorted by count descending.
        Only players with at least one battle in the window are listed.
        """
        if now is None:
            now = time.time()
        window_start = now - days * SECONDS_PER_DAY
        timestamps = defaultdict(list)
        for row in self.db.fetch_all("SELECT player1_id, player2_id, start_time FROM games"):
            timestamps[_normalize_player_id(row["player1_id"])].append(row["start_time"])
            timestamps[_normalize_player_id(row["player2_id"])].append(row["start_time"])
        names = {_normalize_player_id(p["id"]): p["name"] for p in self.db.list_players()}
        ranking = []
        for player_id, times in timestamps.items():
            times = sorted(times)
            # Sliding window over sorted start times: count those inside the window.
            count = len(times) - bisect_left(times, window_start)
            if count <= 0:
                continue
            name = names.get(player_id, f"Player#{player_id}")
            ranking.append((name, count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----
    def _games_for(self, player_id, game_type=None):
        player_id = _normalize_player_id(player_id)
        if game_type is None:
            rows = self.db.fetch_all("SELECT * FROM games ORDER BY start_time, id")
        else:
            rows = self.db.fetch_all(
                "SELECT * FROM games WHERE game_type = ? ORDER BY start_time, id",
                (game_type,))
        return [row for row in rows
                if _same_id(row["player1_id"], player_id)
                or _same_id(row["player2_id"], player_id)]

    def get_win_rate(self, player_id, game_type=None):
        player_id = _normalize_player_id(player_id)
        rows = self._games_for(player_id, game_type)
        if not rows:
            return 0.0
        wins = sum(1 for row in rows if _same_id(row["winner_id"], player_id))
        return wins / len(rows)

    def get_win_rate_by_period(self, player_id, period="week", game_type=None):
        """Win rate grouped by ISO week ('week') or calendar month ('month')."""
        if period not in ("week", "month"):
            raise ValueError("period must be 'week' or 'month'")
        player_id = _normalize_player_id(player_id)
        fmt = "%G-W%V" if period == "week" else "%Y-%m"
        buckets = defaultdict(lambda: [0, 0])
        for row in self._games_for(player_id, game_type):
            label = time.strftime(fmt, time.localtime(row["start_time"]))
            buckets[label][1] += 1
            if _same_id(row["winner_id"], player_id):
                buckets[label][0] += 1
        return {label: wins / total for label, (wins, total) in sorted(buckets.items())
                if total > 0}

    def _opponent_level(self, opponent_id):
        total = sum(1 for row in self.db.fetch_all("SELECT * FROM games")
                    if _same_id(row["player1_id"], opponent_id)
                    or _same_id(row["player2_id"], opponent_id))
        for threshold, label in OPPONENT_LEVELS:
            if total < threshold:
                return label
        return EXPERT_LEVEL

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Win rate grouped by opponent experience level (novice/intermediate/expert).

        Opponent level is based on the number of battles the opponent has played.
        """
        player_id = _normalize_player_id(player_id)
        buckets = defaultdict(lambda: [0, 0])
        for row in self._games_for(player_id, game_type):
            if _same_id(row["player1_id"], player_id):
                opponent = row["player2_id"]
            else:
                opponent = row["player1_id"]
            level = self._opponent_level(opponent)
            buckets[level][1] += 1
            if _same_id(row["winner_id"], player_id):
                buckets[level][0] += 1
        return {level: wins / total for level, (wins, total) in buckets.items() if total > 0}

    # ----- opening analysis -----
    def get_opening_heatmap(self, opening_moves=6, min_support=2):
        """Mine frequent opening sequences (gomoku) and build a position heatmap.

        Returns dict with keys: grid (15x15 counts), patterns (list of (tuple, support)),
        games (number of finished games analysed).
        """
        rows = self.db.fetch_all(
            "SELECT move_sequence FROM games WHERE status = 'finished' AND game_type = 'gomoku'"
        )
        openings = []
        for row in rows:
            tokens = row["move_sequence"].split()
            if tokens:
                openings.append(tokens[:opening_moves])
        grid = [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        for tokens in openings:
            for token in tokens:
                position = parse_gomoku_token(token)
                if position is not None:
                    grid[position[0]][position[1]] += 1
        patterns = mine_frequent_sequences(openings, min_support=min_support, max_len=3)
        patterns = [(pattern, support) for pattern, support in patterns if len(pattern) >= 2]
        return {"grid": grid, "patterns": patterns, "games": len(openings)}

    # ----- export -----
    def export_report_csv(self, filepath, days=7):
        """Export activity ranking and win rates to CSV with a field description header."""
        ranking = self.get_activity_ranking(days)
        players = self.db.list_players()
        with open(filepath, "w", newline="", encoding="utf-8") as handle:
            handle.write("# Field descriptions:\n")
            handle.write("# record_type: activity_ranking (7-day sliding-window frequency) "
                         "or win_rate (win statistics)\n")
            handle.write("# player_name: display name of the player\n")
            handle.write("# metric: measured quantity identifier\n")
            handle.write("# value: numeric result of the metric\n")
            handle.write("# description: explanation of the metric\n")
            writer = csv.writer(handle)
            writer.writerow(["record_type", "player_name", "metric", "value", "description"])
            for rank, (name, count) in enumerate(ranking, start=1):
                writer.writerow([
                    "activity_ranking", name, f"battles_last_{days}_days", count,
                    f"rank {rank} by battles started in the last {days} days",
                ])
            for player in players:
                name = player["name"]
                writer.writerow([
                    "win_rate", name, "win_rate_all", f"{self.get_win_rate(player['id']):.4f}",
                    "wins divided by battles across all game types",
                ])
                for game_type in ("gomoku", "xiangqi"):
                    writer.writerow([
                        "win_rate", name, f"win_rate_{game_type}",
                        f"{self.get_win_rate(player['id'], game_type):.4f}",
                        f"wins divided by {game_type} battles",
                    ])
        return filepath
