"""Data analysis center: activity ranking, win rates, opening heatmap,
frequent move-sequence mining (PrefixSpan) and CSV export."""

import csv
import os
import re
import time

from data.database import STATUS_FINISHED
from utils.config import PROJECT_ROOT

SECONDS_PER_DAY = 86400
BOARD_SIZES = {"gomoku": (15, 15), "xiangqi": (10, 9)}
COLUMN_LABELS = {"gomoku": "ABCDEFGHIJKLMNO", "xiangqi": "abcdefghi"}
HEAT_SCALE = " .:-=+*#%@"
STRONG_THRESHOLD = 0.6
MEDIUM_THRESHOLD = 0.4
DEFAULT_EXPORT_PATH = os.path.join(PROJECT_ROOT, "data", "analysis_export.csv")

_GOMOKU_RE = re.compile(r"^([A-Oa-o])(\d{1,2})$")
_XIANGQI_RE = re.compile(r"^([a-i])(\d)([a-i])(\d)$")

EXPORT_DESCRIPTIONS = [
    ("category", "analysis module: activity_ranking | win_rate | opening_heatmap | frequent_sequence"),
    ("item", "subject: player name, board cell (e.g. H8) or move sequence (e.g. H8 I9 J10)"),
    ("metric", "measured quantity: battles_last_N_days | overall/gomoku/xiangqi | move_count | support"),
    ("value", "numeric result: battle count, win rate in [0,1], move count or support count"),
]


def parse_cell(game_type, text):
    """Return the (row, col) cell that receives a move, or None if malformed."""
    if game_type == "gomoku":
        match = _GOMOKU_RE.match(text.strip())
        if not match:
            return None
        return int(match.group(2)) - 1, COLUMN_LABELS["gomoku"].index(match.group(1).upper())
    match = _XIANGQI_RE.match(text.strip().lower())
    if not match:
        return None
    return int(match.group(4)), COLUMN_LABELS["xiangqi"].index(match.group(3))


def prefixspan(sequences, min_support=2, max_length=3):
    """PrefixSpan sequential pattern mining.

    Returns a list of (pattern_tuple, support) where support is the number of
    sequences containing the pattern as a (not necessarily contiguous) subsequence.
    """
    results = []

    def grow(prefix, projected):
        candidates = {}
        for seq_idx, start in projected:
            seq = sequences[seq_idx]
            seen = set()
            for pos in range(start, len(seq)):
                item = seq[pos]
                if item in seen:
                    continue
                seen.add(item)
                candidates.setdefault(item, []).append((seq_idx, pos + 1))
        for item in sorted(candidates):
            proj = candidates[item]
            support = len({idx for idx, _ in proj})
            if support < min_support:
                continue
            pattern = prefix + (item,)
            results.append((pattern, support))
            if len(pattern) < max_length:
                grow(pattern, proj)

    grow((), [(i, 0) for i in range(len(sequences))])
    return results


def _heat_index(value, peak):
    if value <= 0 or peak <= 0:
        return 0
    levels = len(HEAT_SCALE) - 2
    return 1 + min(levels, int(value * levels / peak))


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    # ----- helpers -----
    def _finished_games(self, game_type=None):
        return self.db_manager.list_games(status=STATUS_FINISHED, game_type=game_type)

    def _player_games(self, player_id, game_type=None):
        return [g for g in self._finished_games(game_type)
                if player_id in (g["player1_id"], g["player2_id"])]

    def _overall_rates(self):
        totals, wins = {}, {}
        for game in self._finished_games():
            for pid in (game["player1_id"], game["player2_id"]):
                totals[pid] = totals.get(pid, 0) + 1
                if game["winner_id"] == pid:
                    wins[pid] = wins.get(pid, 0) + 1
        return {pid: wins.get(pid, 0) / count for pid, count in totals.items()}

    def _moves_of(self, game):
        if game["status"] == STATUS_FINISHED and game["move_sequence"]:
            return game["move_sequence"].split()
        return self.db_manager.load_moves(game["game_id"])

    # ----- activity -----
    def get_activity_ranking(self, days=7, now=None):
        """Sliding-window battle frequency ranking over the last `days` days.

        Returns a list of (player name, battle count) sorted by count descending.
        """
        now = int(time.time() if now is None else now)
        cutoff = now - int(days) * SECONDS_PER_DAY
        players = self.db_manager.list_players()
        stamps = {p["player_id"]: [] for p in players}
        for game in self.db_manager.list_games():
            ts = game["start_time"]
            if ts is None or ts > now:
                continue
            for pid in (game["player1_id"], game["player2_id"]):
                if pid in stamps:
                    stamps[pid].append(ts)
        ranking = []
        for player in players:
            times = sorted(stamps[player["player_id"]])
            left, count = 0, len(times)
            # Slide the window start forward past timestamps older than the cutoff.
            while left < count and times[left] < cutoff:
                left += 1
            ranking.append((player["name"], count - left))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----
    def get_win_rate(self, player_id, game_type=None):
        games = self._player_games(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="week", game_type=None):
        """Return {period_label: win_rate} for period 'week' (ISO) or 'month'."""
        if period not in ("week", "month"):
            raise ValueError("period must be 'week' or 'month'")
        fmt = "%G-W%V" if period == "week" else "%Y-%m"
        buckets = {}
        for game in self._player_games(player_id, game_type):
            ts = game["end_time"] or game["start_time"]
            label = time.strftime(fmt, time.localtime(ts))
            wins_total = buckets.setdefault(label, [0, 0])
            wins_total[1] += 1
            if game["winner_id"] == player_id:
                wins_total[0] += 1
        return {label: wins / total for label, (wins, total) in sorted(buckets.items())}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return win rates against opponents grouped by their overall win rate.

        Levels: 'strong' (>= 0.6), 'medium' (>= 0.4), 'weak' (< 0.4).
        """
        rates = self._overall_rates()
        buckets = {"strong": [0, 0], "medium": [0, 0], "weak": [0, 0]}
        for game in self._player_games(player_id, game_type):
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            rate = rates.get(opponent, 0.0)
            if rate >= STRONG_THRESHOLD:
                level = "strong"
            elif rate >= MEDIUM_THRESHOLD:
                level = "medium"
            else:
                level = "weak"
            buckets[level][1] += 1
            if game["winner_id"] == player_id:
                buckets[level][0] += 1
        return {level: (wins / total if total else 0.0)
                for level, (wins, total) in buckets.items()}

    # ----- opening heatmap and sequences -----
    def get_opening_heatmap(self, game_type="gomoku", opening_moves=None):
        """Count how often each board cell receives a move across all games.

        For xiangqi the destination square of each move is counted.
        Returns a 2-D list of counts indexed as counts[row][col].
        """
        rows, cols = BOARD_SIZES[game_type]
        counts = [[0] * cols for _ in range(rows)]
        for game in self.db_manager.list_games(game_type=game_type):
            moves = self._moves_of(game)
            if opening_moves:
                moves = moves[:opening_moves]
            for text in moves:
                cell = parse_cell(game_type, text)
                if cell is None:
                    continue
                row, col = cell
                if 0 <= row < rows and 0 <= col < cols:
                    counts[row][col] += 1
        return counts

    def render_heatmap(self, counts, game_type="gomoku"):
        """Render the heatmap as ASCII art."""
        rows = len(counts)
        cols = len(counts[0]) if rows else 0
        labels = COLUMN_LABELS[game_type]
        peak = max((max(row) for row in counts), default=0)
        total = sum(sum(row) for row in counts)
        lines = [f"开局热力图（{game_type}，每格为该位置的落子次数）"]
        lines.append("   " + "".join(f"{labels[c]} " for c in range(cols)).rstrip())
        for r in range(rows):
            label = f"{r + 1:>2}" if game_type == "gomoku" else f"{r:>2}"
            cells = "".join(HEAT_SCALE[_heat_index(v, peak)] + " " for v in counts[r])
            lines.append(f"{label} {cells}".rstrip())
        lines.append(f"图例: '{HEAT_SCALE}' 由低到高  峰值={peak}  总落子数={total}")
        return "\n".join(lines)

    def mine_frequent_sequences(self, game_type="gomoku", min_support=2,
                                max_length=3, opening_moves=10):
        """Mine high-frequency move sequences from the opening phase of every game.

        Returns a list of (tuple_of_moves, support) sorted by support descending.
        """
        sequences = []
        for game in self.db_manager.list_games(game_type=game_type):
            moves = self._moves_of(game)[:opening_moves]
            if moves:
                sequences.append(moves)
        results = prefixspan(sequences, min_support=min_support, max_length=max_length)
        results.sort(key=lambda item: (-item[1], len(item[0]), item[0]))
        return results

    # ----- export -----
    def export_analysis_csv(self, path=None, days=7):
        """Export all analysis results to CSV. Returns the written path."""
        path = path or DEFAULT_EXPORT_PATH
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", newline="", encoding="utf-8") as handle:
            for name, description in EXPORT_DESCRIPTIONS:
                handle.write(f"# {name}: {description}\n")
            writer = csv.writer(handle)
            writer.writerow(["category", "item", "metric", "value"])
            for name, count in self.get_activity_ranking(days=days):
                writer.writerow(["activity_ranking", name,
                                 f"battles_last_{days}_days", count])
            for player in self.db_manager.list_players():
                pid, name = player["player_id"], player["name"]
                writer.writerow(["win_rate", name, "overall", f"{self.get_win_rate(pid):.4f}"])
                for game_type in ("gomoku", "xiangqi"):
                    if self._player_games(pid, game_type):
                        writer.writerow(["win_rate", name, game_type,
                                         f"{self.get_win_rate(pid, game_type):.4f}"])
            counts = self.get_opening_heatmap("gomoku")
            for r, row in enumerate(counts):
                for c, value in enumerate(row):
                    if value:
                        writer.writerow(["opening_heatmap", f"{COLUMN_LABELS['gomoku'][c]}{r + 1}",
                                         "move_count", value])
            for pattern, support in self.mine_frequent_sequences("gomoku")[:50]:
                writer.writerow(["frequent_sequence", " ".join(pattern), "support", support])
        return path
