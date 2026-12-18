"""Data analysis center: activity ranking, win rates, opening heatmap,
sequential pattern mining and CSV export."""
import csv
import time
from collections import Counter

from data.database import split_moves

SECONDS_PER_DAY = 86400
HEAT_SHADES = ".:-=+*#%@"
GOMOKU_SIZE = 15
GOMOKU_COLS = "ABCDEFGHIJKLMNO"


def _gomoku_coord(text):
    text = text.strip().upper()
    if len(text) < 2 or text[0] not in GOMOKU_COLS or not text[1:].isdigit():
        return None
    row = int(text[1:]) - 1
    col = GOMOKU_COLS.index(text[0])
    if not (0 <= row < GOMOKU_SIZE):
        return None
    return row, col


def _prefixspan(sequences, min_support, max_length):
    """PrefixSpan-style sequential pattern mining.

    Returns a list of (pattern_tuple, support) sorted by support descending.
    """
    results = []

    def grow(prefix, projections):
        support = Counter()
        occurrences = {}
        for seq_idx, start in projections:
            seq = sequences[seq_idx]
            first_pos = {}
            for pos in range(start, len(seq)):
                item = seq[pos]
                if item not in first_pos:
                    first_pos[item] = pos
            for item, pos in first_pos.items():
                support[item] += 1
                occurrences.setdefault(item, []).append((seq_idx, pos + 1))
        for item in sorted(support):
            if support[item] < min_support:
                continue
            pattern = prefix + (item,)
            results.append((pattern, support[item]))
            if len(pattern) < max_length:
                grow(pattern, occurrences[item])

    grow((), [(i, 0) for i in range(len(sequences))])
    results.sort(key=lambda x: (-x[1], len(x[0]), x[0]))
    return results


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager):
        self.db = db_manager

    def get_activity_ranking(self, days=7, now=None):
        """Sliding-window frequency ranking of players by battles started in
        the last `days` days. Returns list of (player name, battle count)."""
        now = time.time() if now is None else now
        window_start = int(now - days * SECONDS_PER_DAY)
        players = self.db.list_players()
        names = {p["player_id"]: p["name"] for p in players}
        counts = {pid: 0 for pid in names}
        for game in self.db.query_games(since=window_start):
            for pid in (game["player1_id"], game["player2_id"]):
                if pid in counts:
                    counts[pid] += 1
        ranking = [(names[pid], cnt) for pid, cnt in counts.items()]
        ranking.sort(key=lambda x: (-x[1], x[0]))
        return ranking

    def get_win_rate(self, player_id, game_type=None):
        games = self.db.query_games(
            player_id=player_id, game_type=game_type, status="finished"
        )
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Win rate grouped by week ("weekly") or month ("monthly")."""
        fmt = {"weekly": "%Y-W%W", "monthly": "%Y-%m"}.get(period)
        if fmt is None:
            raise ValueError("period must be 'weekly' or 'monthly'")
        games = self.db.query_games(
            player_id=player_id, game_type=game_type, status="finished"
        )
        stats = {}
        for g in games:
            ts = g["end_time"] or g["start_time"]
            key = time.strftime(fmt, time.localtime(ts))
            entry = stats.setdefault(key, [0, 0])
            entry[1] += 1
            if g["winner_id"] == player_id:
                entry[0] += 1
        return {k: wins / total for k, (wins, total) in sorted(stats.items())}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Win rate grouped by opponent level (high/medium/low), where the
        level is derived from the opponent's overall win rate."""
        games = self.db.query_games(
            player_id=player_id, game_type=game_type, status="finished"
        )
        levels = {"high": [0, 0], "medium": [0, 0], "low": [0, 0]}
        rate_cache = {}
        for g in games:
            opp = g["player2_id"] if g["player1_id"] == player_id else g["player1_id"]
            if opp not in rate_cache:
                rate_cache[opp] = self.get_win_rate(opp)
            rate = rate_cache[opp]
            if rate >= 0.6:
                level = "high"
            elif rate >= 0.4:
                level = "medium"
            else:
                level = "low"
            levels[level][1] += 1
            if g["winner_id"] == player_id:
                levels[level][0] += 1
        return {k: (w / t) for k, (w, t) in levels.items() if t}

    def get_opening_heatmap(self, game_type="gomoku", opening_moves=3):
        """Count how often each board point appears among the opening moves."""
        grid = [[0] * GOMOKU_SIZE for _ in range(GOMOKU_SIZE)]
        for g in self.db.query_games(game_type=game_type):
            for mv in split_moves(g["move_sequence"])[:opening_moves]:
                coord = _gomoku_coord(mv)
                if coord is not None:
                    r, c = coord
                    grid[r][c] += 1
        return grid

    def render_heatmap(self, grid):
        """Render an opening heatmap grid as an ASCII visualization."""
        size = len(grid)
        maxv = max((max(row) for row in grid), default=0)
        lines = [
            "Opening Heatmap (Gomoku, first 3 moves)",
            "Legend: '.' = 0 occurrences, '@' = most frequent point",
            "    " + " ".join(GOMOKU_COLS[:size]),
        ]
        for r in range(size):
            cells = []
            for v in grid[r]:
                idx = 0 if v == 0 or maxv == 0 else 1 + int(v / maxv * 7)
                cells.append(HEAT_SHADES[idx])
            lines.append(f"{r + 1:>3} " + " ".join(cells))
        return "\n".join(lines)

    def mine_frequent_sequences(self, game_type=None, min_support=2,
                                max_length=3, max_moves=10):
        """Mine high-frequency move sequences (PrefixSpan) from the opening
        part of each battle. Returns list of (pattern tuple, support)."""
        sequences = []
        for g in self.db.query_games(game_type=game_type):
            seq = split_moves(g["move_sequence"])[:max_moves]
            if seq:
                sequences.append(seq)
        return _prefixspan(sequences, min_support, max_length)

    def export_csv(self, file_path, days=7):
        """Export analysis results to CSV with field description headers."""
        with open(file_path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow([
                f"# Section 1: activity ranking over a {days}-day sliding window. "
                "Fields: section=analysis category, rank=position, "
                "player_name=player name, battle_count=battles started in window."
            ])
            writer.writerow(["section", "rank", "player_name", "battle_count"])
            for rank, (name, count) in enumerate(self.get_activity_ranking(days), 1):
                writer.writerow(["activity", rank, name, count])

            writer.writerow([
                "# Section 2: win rates. Fields: section=analysis category, "
                "player_name=player name, game_type=gomoku/xiangqi/all, "
                "win_rate=wins divided by finished battles (0.0 to 1.0)."
            ])
            writer.writerow(["section", "player_name", "game_type", "win_rate"])
            for p in self.db.list_players():
                for gt in (None, "gomoku", "xiangqi"):
                    writer.writerow([
                        "win_rate", p["name"], gt or "all",
                        f"{self.get_win_rate(p['player_id'], gt):.4f}",
                    ])

            writer.writerow([
                "# Section 3: frequent move sequences (PrefixSpan, min support 2). "
                "Fields: section=analysis category, pattern=move sequence joined by '->', "
                "support=number of battles containing the pattern."
            ])
            writer.writerow(["section", "pattern", "support"])
            for pattern, support in self.mine_frequent_sequences():
                writer.writerow(["sequence", "->".join(pattern), support])
        return file_path
