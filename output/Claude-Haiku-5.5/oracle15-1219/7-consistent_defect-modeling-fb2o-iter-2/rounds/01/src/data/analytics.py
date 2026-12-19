"""Analytics: activity ranking, win rates, opening heatmap, sequence mining, CSV export."""

import csv
import datetime
import json
import math
import re
import time
from collections import Counter, deque

SECONDS_PER_DAY = 86400
BOARD_SHAPES = {"gomoku": (15, 15), "xiangqi": (10, 9)}
HEATMAP_SHADES = ".:-=+*#%@"


def count_in_sliding_window(timestamps, window_seconds, now):
    """Count timestamps inside the window [now - window_seconds, now] using a sliding window."""
    start = now - window_seconds
    window = deque()
    for ts in sorted(timestamps):
        if ts > now:
            break
        window.append(ts)
        while window and window[0] < start:
            window.popleft()
    while window and window[0] < start:
        window.popleft()
    return len(window)


def _period_key(timestamp, period_type):
    dt = datetime.datetime.fromtimestamp(float(timestamp))
    if period_type == "monthly":
        return dt.strftime("%Y-%m")
    year, week, _ = dt.isocalendar()
    return f"{year}-W{week:02d}"


def _parse_cell(game_type, coordinate):
    """Return (row, col) of the destination cell of a stored move coordinate."""
    text = coordinate.split("-")[-1].strip().upper()
    if game_type == "gomoku":
        match = re.fullmatch(r"([A-O])(\d{1,2})", text)
        if not match:
            return None
        row = int(match.group(2)) - 1
        col = ord(match.group(1)) - ord("A")
        rows, cols = BOARD_SHAPES["gomoku"]
    else:
        match = re.fullmatch(r"([A-I])(\d)", text)
        if not match:
            return None
        row = int(match.group(2))
        col = ord(match.group(1)) - ord("A")
        rows, cols = BOARD_SHAPES["xiangqi"]
    if 0 <= row < rows and 0 <= col < cols:
        return (row, col)
    return None


def _cell_label(game_type, cell):
    row, col = cell
    letter = chr(ord("A") + col)
    if game_type == "gomoku":
        return f"{letter}{row + 1}"
    return f"{letter}{row}"


def _shade(count, max_count):
    if count == 0 or max_count == 0:
        return " "
    index = max(1, (count * (len(HEATMAP_SHADES) - 1)) // max_count)
    return HEATMAP_SHADES[min(index, len(HEATMAP_SHADES) - 1)]


def _render_heatmap(game_type, counts):
    rows, cols = BOARD_SHAPES[game_type]
    max_count = max(counts.values(), default=0)
    lines = [f"Opening heatmap ({game_type}): number of moves landing on each point"]
    lines.append("    " + " ".join(chr(ord("A") + c) for c in range(cols)))
    for r in range(rows):
        label = r + 1 if game_type == "gomoku" else r
        cells = [_shade(counts.get((r, c), 0), max_count) for c in range(cols)]
        lines.append(f"{label:>3} " + " ".join(cells))
    lines.append(f"Legend: ' ' = 0 moves, '.' = fewest ... '@' = most ({max_count} moves)")
    return "\n".join(lines)


def _prefixspan(sequences, min_count, max_length):
    """PrefixSpan sequential pattern mining. Returns [(tuple_of_items, support_count)]."""
    patterns = []

    def mine(prefix, projected):
        counts = Counter()
        for seq_index, pos in projected:
            seen = set()
            for item in sequences[seq_index][pos:]:
                if item not in seen:
                    seen.add(item)
                    counts[item] += 1
        for item in sorted(counts):
            count = counts[item]
            if count < min_count:
                continue
            new_prefix = prefix + [item]
            patterns.append((tuple(new_prefix), count))
            if len(new_prefix) >= max_length:
                continue
            new_projected = []
            for seq_index, pos in projected:
                seq = sequences[seq_index]
                for k in range(pos, len(seq)):
                    if seq[k] == item:
                        new_projected.append((seq_index, k + 1))
                        break
            mine(new_prefix, new_projected)

    mine([], [(i, 0) for i in range(len(sequences))])
    return patterns


class AnalyticsCenter:
    """Computes analysis results from the battle database."""

    def __init__(self, db_manager):
        self.db = db_manager

    def _names(self):
        return {p["player_id"]: p["name"] for p in self.db.get_players()}

    def _games_for_player(self, player_id, game_type=None):
        return [
            g
            for g in self.db.get_finished_games(game_type)
            if player_id in (g["player1_id"], g["player2_id"])
        ]

    # ------------------------------------------------------------------ #
    # Activity ranking (sliding window, RFM-style frequency)
    # ------------------------------------------------------------------ #
    def get_activity_ranking(self, days, now=None):
        """Return [(player name, battle count)] for battles within the last `days` days."""
        if days <= 0:
            raise ValueError("days must be positive")
        now = time.time() if now is None else now
        window = days * SECONDS_PER_DAY
        per_player = {}
        for game in self.db.get_all_games():
            for pid in (game["player1_id"], game["player2_id"]):
                per_player.setdefault(pid, []).append(float(game["start_time"]))
        names = self._names()
        entries = []
        for pid, timestamps in per_player.items():
            count = count_in_sliding_window(timestamps, window, now)
            if count > 0:
                entries.append((names.get(pid, pid), count))
        entries.sort(key=lambda entry: (-entry[1], entry[0]))
        return entries

    # ------------------------------------------------------------------ #
    # Win rates
    # ------------------------------------------------------------------ #
    def get_win_rate(self, player_id, game_type=None):
        games = self._games_for_player(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period_type="weekly", game_type=None):
        """Return {period_key: (games_played, win_rate)}."""
        if period_type not in ("weekly", "monthly"):
            raise ValueError("period_type must be 'weekly' or 'monthly'")
        buckets = {}
        for g in self._games_for_player(player_id, game_type):
            when = g["end_time"] if g["end_time"] is not None else g["start_time"]
            key = _period_key(when, period_type)
            games, wins = buckets.get(key, (0, 0))
            buckets[key] = (games + 1, wins + (1 if g["winner_id"] == player_id else 0))
        return {
            key: (games, wins / games) for key, (games, wins) in sorted(buckets.items())
        }

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return {opponent_level: (games_played, win_rate)}."""
        levels = {p["player_id"]: int(p["level"]) for p in self.db.get_players()}
        buckets = {}
        for g in self._games_for_player(player_id, game_type):
            opponent = g["player2_id"] if g["player1_id"] == player_id else g["player1_id"]
            level = levels.get(opponent, 1)
            games, wins = buckets.get(level, (0, 0))
            buckets[level] = (games + 1, wins + (1 if g["winner_id"] == player_id else 0))
        return {
            level: (games, wins / games) for level, (games, wins) in sorted(buckets.items())
        }

    # ------------------------------------------------------------------ #
    # Opening heatmap
    # ------------------------------------------------------------------ #
    def get_opening_heatmap(self, game_type):
        if game_type not in BOARD_SHAPES:
            raise ValueError(f"Unknown game type: {game_type}")
        counts = Counter()
        for coordinates in self.db.get_all_moves(game_type).values():
            for coordinate in coordinates:
                cell = _parse_cell(game_type, coordinate)
                if cell is not None:
                    counts[cell] += 1
        move_counts = {
            _cell_label(game_type, cell): n for cell, n in sorted(counts.items())
        }
        return {
            "gameType": game_type,
            "generatedAt": time.time(),
            "moveCounts": json.dumps(move_counts, ensure_ascii=False, sort_keys=True),
            "asciiRendering": _render_heatmap(game_type, counts),
        }

    # ------------------------------------------------------------------ #
    # Sequence pattern mining
    # ------------------------------------------------------------------ #
    def get_frequent_move_sequences(self, game_type, min_support=0.3, opening_moves=10, max_length=3):
        """Mine frequent move sequences in openings. Returns list of dicts
        with keys sequence, support, minSupport (support ratio)."""
        if not 0 < min_support <= 1:
            raise ValueError("min_support must be in (0, 1]")
        sequences = [
            coords[:opening_moves]
            for coords in self.db.get_all_moves(game_type).values()
            if coords
        ]
        total = len(sequences)
        if total == 0:
            return []
        min_count = max(1, math.ceil(min_support * total))
        patterns = _prefixspan(sequences, min_count, max_length)
        results = []
        for items, count in patterns:
            if len(items) < 2:
                continue
            results.append(
                {
                    "sequence": " -> ".join(items),
                    "support": count,
                    "minSupport": count / total,
                    "_length": len(items),
                }
            )
        results.sort(key=lambda r: (-r["support"], -r["_length"], r["sequence"]))
        for r in results:
            del r["_length"]
        return results

    # ------------------------------------------------------------------ #
    # CSV export
    # ------------------------------------------------------------------ #
    def export_csv(self, file_path, days=7):
        now = time.time()
        generated = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now))
        ranking = self.get_activity_ranking(days, now)
        with open(file_path, "w", newline="", encoding="utf-8") as handle:
            handle.write(
                f"# ActivityRanking: windowDays={days}, generatedAt={generated}\n"
            )
            handle.write(
                "# Field descriptions: rank=position by battle count in window; "
                "player_name=player display name; battle_count=battles started in window\n"
            )
            writer = csv.writer(handle)
            writer.writerow(["rank", "player_name", "battle_count"])
            for rank, (name, count) in enumerate(ranking, 1):
                writer.writerow([rank, name, count])
            handle.write("\n")
            handle.write(
                "# WinRateStatistic: all game types; win_rate=wins/games_played over finished battles\n"
            )
            handle.write(
                "# Field descriptions: player_name=player display name; "
                "games_played=finished battles; win_rate=win ratio in [0,1]\n"
            )
            writer.writerow(["player_name", "games_played", "win_rate"])
            for player in self.db.get_players():
                games = len(self._games_for_player(player["player_id"]))
                rate = self.get_win_rate(player["player_id"])
                writer.writerow([player["name"], games, f"{rate:.4f}"])
        return file_path
