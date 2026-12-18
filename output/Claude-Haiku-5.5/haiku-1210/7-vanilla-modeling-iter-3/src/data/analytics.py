"""Analysis centre: activity ranking, win rates, sequence mining, heatmap and CSV export."""

import csv
import os
import re
import time
from collections import Counter, deque

SECONDS_PER_DAY = 86400
OPENING_MOVES = 10
BOARD_SHAPES = {"gomoku": (15, 15), "xiangqi": (10, 9)}
PERIOD_FORMATS = {"weekly": "%Y-W%W", "monthly": "%Y-%m"}


def sliding_window_counts(events, window_seconds, now):
    """Counts keys of (timestamp, key) events inside the window [now - window_seconds, now].

    Events are processed in time order; a deque keeps the active window and expired
    entries are evicted from its left side as the window slides forward.
    """
    window = deque()
    counts = Counter()
    for ts, key in sorted(events, key=lambda e: e[0]):
        if ts > now:
            continue
        window.append((ts, key))
        counts[key] += 1
        while window and window[0][0] < ts - window_seconds:
            _, old_key = window.popleft()
            counts[old_key] -= 1
    start = now - window_seconds
    while window and window[0][0] < start:
        _, old_key = window.popleft()
        counts[old_key] -= 1
    return +counts


def prefix_span(sequences, min_support, max_length):
    """PrefixSpan sequential pattern mining.

    Returns a list of (pattern_tuple, support) where support is the number of
    sequences containing the pattern as a subsequence.
    """
    results = []

    def mine(prefix, projected):
        if len(prefix) >= max_length:
            return
        counts = Counter()
        for seq_idx, pos in projected:
            seen = set()
            for item in sequences[seq_idx][pos:]:
                if item not in seen:
                    seen.add(item)
                    counts[item] += 1
        for item in sorted(counts):
            support = counts[item]
            if support < min_support:
                continue
            new_prefix = prefix + [item]
            new_projected = []
            for seq_idx, pos in projected:
                seq = sequences[seq_idx]
                for k in range(pos, len(seq)):
                    if seq[k] == item:
                        new_projected.append((seq_idx, k + 1))
                        break
            results.append((tuple(new_prefix), support))
            mine(new_prefix, new_projected)

    mine([], [(i, 0) for i in range(len(sequences))])
    return results


def _parse_destination(game_type, token):
    """Returns the (row, col) destination of a move token, or None."""
    if game_type == "gomoku":
        m = re.fullmatch(r"([A-Oa-o])(\d{1,2})", token)
        if not m:
            return None
        row = int(m.group(2)) - 1
        col = ord(m.group(1).upper()) - 65
    else:
        m = re.fullmatch(r"([A-Ia-i])(\d)-([A-Ia-i])(\d)", token)
        if not m:
            return None
        row = int(m.group(4))
        col = ord(m.group(3).upper()) - 65
    rows, cols = BOARD_SHAPES[game_type]
    if 0 <= row < rows and 0 <= col < cols:
        return row, col
    return None


def _heat_symbol(count, peak):
    if count <= 0 or peak <= 0:
        return "."
    ratio = count / peak
    if ratio >= 1.0:
        return "@"
    if ratio >= 0.6:
        return "#"
    if ratio >= 0.4:
        return "*"
    if ratio >= 0.25:
        return "+"
    if ratio >= 0.12:
        return "="
    if ratio >= 0.05:
        return "-"
    return ":"


def _opponent_level(battle_count):
    if battle_count < 5:
        return "novice"
    if battle_count < 20:
        return "intermediate"
    return "expert"


class AnalyticsCenter:
    """Produces analysis results from the battle database."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ---------------------------------------------------- activity
    def get_activity_ranking(self, days=7, now=None):
        """Returns [(player name, battle count)] for the last `days` days, sorted descending."""
        now = time.time() if now is None else now
        players = self.db.list_players()
        names = {p["player_id"]: p["name"] for p in players}
        events = []
        for battle in self.db.get_battles():
            for pid in (battle["player1_id"], battle["player2_id"]):
                events.append((battle["start_time"], pid))
        counts = sliding_window_counts(events, days * SECONDS_PER_DAY, now)
        ranking = [(name, counts.get(pid, 0)) for pid, name in names.items()]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ------------------------------------------------------ win rate
    def _finished_games(self, player_id, game_type=None):
        battles = self.db.get_battles(status="finished", game_type=game_type)
        return [b for b in battles if player_id in (b["player1_id"], b["player2_id"])]

    def get_win_rate(self, player_id, game_type=None):
        games = self._finished_games(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="monthly", game_type=None):
        """Returns {period_key: win_rate} for 'weekly' or 'monthly' buckets."""
        if period not in PERIOD_FORMATS:
            raise ValueError(f"unsupported period: {period}")
        fmt = PERIOD_FORMATS[period]
        buckets = {}
        for game in self._finished_games(player_id, game_type):
            key = time.strftime(fmt, time.localtime(game["start_time"]))
            stats = buckets.setdefault(key, [0, 0])
            stats[1] += 1
            if game["winner_id"] == player_id:
                stats[0] += 1
        return {k: wins / total for k, (wins, total) in sorted(buckets.items())}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Returns {level: win_rate}; opponent level is based on opponent's finished battles."""
        counts = Counter()
        for battle in self.db.get_battles(status="finished"):
            counts[battle["player1_id"]] += 1
            counts[battle["player2_id"]] += 1
        buckets = {}
        for game in self._finished_games(player_id, game_type):
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            level = _opponent_level(counts[opponent])
            stats = buckets.setdefault(level, [0, 0])
            stats[1] += 1
            if game["winner_id"] == player_id:
                stats[0] += 1
        return {lvl: wins / total for lvl, (wins, total) in buckets.items()}

    # ---------------------------------------------------- behaviour
    def mine_sequence_patterns(self, game_type=None, min_support=2, max_length=3,
                               opening_moves=OPENING_MOVES, top_n=20):
        """Mines high-frequency opening move sequences. Returns [(sequence_str, support)]."""
        sequences = []
        for battle in self.db.get_battles(game_type=game_type):
            tokens = (battle["move_sequence"] or "").split()[:opening_moves]
            if tokens:
                sequences.append(tokens)
        if not sequences:
            return []
        raw = prefix_span(sequences, min_support, max_length)
        raw.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return [(" -> ".join(pattern), support) for pattern, support in raw[:top_n]]

    def generate_opening_heatmap(self, game_type="gomoku", opening_moves=OPENING_MOVES):
        """Returns an ASCII heatmap of destination squares used in the opening."""
        if game_type not in BOARD_SHAPES:
            raise ValueError(f"unsupported game type: {game_type}")
        rows, cols = BOARD_SHAPES[game_type]
        grid = [[0] * cols for _ in range(rows)]
        total = 0
        for battle in self.db.get_battles(game_type=game_type):
            for token in (battle["move_sequence"] or "").split()[:opening_moves]:
                pos = _parse_destination(game_type, token)
                if pos is None:
                    continue
                grid[pos[0]][pos[1]] += 1
                total += 1
        peak = max(max(row) for row in grid)
        col_labels = [chr(65 + c) for c in range(cols)]
        title = "Gomoku" if game_type == "gomoku" else "Xiangqi"
        lines = [f"Opening Heatmap ({title}, first {opening_moves} moves, {total} samples)",
                 "    " + " ".join(col_labels)]
        for r in range(rows):
            label = r + 1 if game_type == "gomoku" else r
            cells = [_heat_symbol(grid[r][c], peak) for c in range(cols)]
            lines.append(f"{label:>3} " + " ".join(cells))
        lines.append("Legend: . none  : very low  - low  = mid  + high  * higher  # very high  @ peak")
        return "\n".join(lines)

    # ------------------------------------------------------ export
    def export_csv(self, path, days=7, now=None):
        """Exports analysis results to CSV with a field description header. Returns path."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        rows = []
        for name, count in self.get_activity_ranking(days, now=now):
            rows.append(("activity_ranking", name, count,
                         f"number of battles in the last {days} days"))
        for player in self.db.list_players():
            rate = self.get_win_rate(player["player_id"])
            rows.append(("win_rate", player["name"], f"{rate:.4f}",
                         "overall win rate (draws count in denominator)"))
        for game_type in ("gomoku", "xiangqi"):
            for seq, support in self.mine_sequence_patterns(game_type):
                rows.append(("sequence_pattern", f"{game_type}: {seq}", support,
                             "frequent opening move sequence and its support"))
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write("# Field description: section = analysis category; "
                     "key = player name or pattern; value = metric (count, rate or support); "
                     "description = meaning of the metric\n")
            writer = csv.writer(fh)
            writer.writerow(["section", "key", "value", "description"])
            writer.writerows(rows)
        return path
