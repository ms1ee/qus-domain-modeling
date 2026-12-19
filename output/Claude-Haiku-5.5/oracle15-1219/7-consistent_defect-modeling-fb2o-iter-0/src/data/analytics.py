"""Data analysis center: activity ranking, win rates, opening heatmap, sequence mining and CSV export."""
import csv
import math
import os
import re
import time
from collections import Counter

DAY_SECONDS = 86400
BOARD_SIZE = 15
COLUMN_LABELS = "ABCDEFGHIJKLMNO"
INTENSITY_LEVELS = 9
PERIOD_FORMATS = {"weekly": "%G-W%V", "monthly": "%Y-%m"}
OPENING_MOVE_LIMIT = 12
TOKEN_PATTERN = re.compile(r"([A-O])(\d{1,2})")
OPPONENT_LEVELS = (("Novice", 0, 5), ("Intermediate", 5, 20), ("Expert", 20, float("inf")))
EXCLUDED_STATUSES = ("aborted",)


def parse_gomoku_token(token):
    """Convert a coordinate such as 'H8' into a 0-based (row, col) pair."""
    match = TOKEN_PATTERN.fullmatch(str(token).strip().upper())
    if match is None:
        return None
    col = COLUMN_LABELS.index(match.group(1))
    row = int(match.group(2)) - 1
    if not (0 <= row < BOARD_SIZE):
        return None
    return row, col


def write_csv(path, description_lines, header, rows):
    """Write a CSV file preceded by '#' comment lines that describe every field."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        fh.write(f"# exported_at: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        for line in description_lines:
            fh.write(f"# {line}\n")
        writer = csv.writer(fh)
        writer.writerow(header)
        writer.writerows(rows)
    return path


class AnalyticsCenter:
    """Computes statistics over the battle records stored in the database."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ---------------- helpers ----------------
    def _pid(self, player_ref):
        """Resolve a player reference (Player object, ID or profile name) to the stored string ID."""
        raw = str(getattr(player_ref, "player_id", player_ref))
        known = {p["player_id"] for p in self.db.get_players()}
        if raw in known:
            return raw
        name = getattr(player_ref, "name", raw)
        for p in self.db.get_players():
            if p["name"] == name:
                return p["player_id"]
        return raw

    def _battles(self, game_type=None):
        """All battles that are not aborted (finished, in progress, ...)."""
        return [
            g for g in self.db.get_games(game_type=game_type)
            if g["status"] not in EXCLUDED_STATUSES
        ]

    def _player_games(self, player_id, game_type=None):
        pid = self._pid(player_id)
        return [
            g
            for g in self._battles(game_type)
            if pid in (str(g["player1_id"]), str(g["player2_id"]))
        ]

    @staticmethod
    def _opponent_level(finished_count):
        for name, low, high in OPPONENT_LEVELS:
            if low <= finished_count < high:
                return name
        return OPPONENT_LEVELS[-1][0]

    # ---------------- activity ranking ----------------
    def get_activity_ranking(self, days, now=None):
        """Return [(player name, battle count)] for every registered player.

        The window is `days` long and ends at `now`. When `now` is not given it is
        anchored to the most recent battle start time (or the current time if that is
        later), so that recorded battles are always evaluated consistently.
        Counts use a sliding window over each player's sorted battle timestamps.
        """
        if days <= 0:
            raise ValueError("days must be positive")
        battles = self._battles()
        if now is None:
            starts = [float(g["start_time"]) for g in battles]
            now = max(starts) if starts else time.time()
        window_start = now - days * DAY_SECONDS
        timeline = {}
        for game in battles:
            for pid in {str(game["player1_id"]), str(game["player2_id"])}:
                timeline.setdefault(pid, []).append(float(game["start_time"]))
        player_ids = [p["player_id"] for p in self.db.get_players()]
        for pid in timeline:
            if pid not in player_ids:
                player_ids.append(pid)
        ranked = []
        for order, pid in enumerate(player_ids):
            times = sorted(timeline.get(pid, []))
            count = self._sliding_window_count(times, window_start, now)
            ranked.append((-count, order, self.db.get_player_name(pid), count))
        ranked.sort(key=lambda item: (item[0], item[1]))
        return [(name, count) for _, _, name, count in ranked]

    @staticmethod
    def _sliding_window_count(sorted_times, window_start, window_end):
        """Two-pointer sliding window over sorted timestamps (inclusive bounds)."""
        n = len(sorted_times)
        right = 0
        while right < n and sorted_times[right] <= window_end:
            right += 1
        left = 0
        while left < right and sorted_times[left] < window_start:
            left += 1
        return right - left

    # ---------------- win rates ----------------
    def get_win_rate(self, player_id, game_type=None):
        pid = self._pid(player_id)
        games = self._player_games(pid, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if str(g["winner_id"]) == pid)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period, game_type=None):
        """Return [(period label, win rate, games)] grouped weekly or monthly."""
        if period not in PERIOD_FORMATS:
            raise ValueError(f"unknown period: {period}")
        fmt = PERIOD_FORMATS[period]
        pid = self._pid(player_id)
        buckets = {}
        for game in self._player_games(pid, game_type):
            label = time.strftime(fmt, time.localtime(game["start_time"]))
            wins, total = buckets.get(label, (0, 0))
            buckets[label] = (wins + (1 if str(game["winner_id"]) == pid else 0), total + 1)
        return [
            (label, wins / total, total) for label, (wins, total) in sorted(buckets.items())
        ]

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return [(opponent level, games, win rate)]; level is based on opponent experience."""
        pid = self._pid(player_id)
        battle_counts = Counter()
        for game in self._battles():
            battle_counts[str(game["player1_id"])] += 1
            battle_counts[str(game["player2_id"])] += 1
        buckets = {name: [0, 0] for name, _, _ in OPPONENT_LEVELS}
        for game in self._player_games(pid, game_type):
            p1, p2 = str(game["player1_id"]), str(game["player2_id"])
            opponent = p2 if p1 == pid else p1
            level = self._opponent_level(battle_counts[opponent])
            buckets[level][1] += 1
            if str(game["winner_id"]) == pid:
                buckets[level][0] += 1
        return [
            (level, total, (wins / total) if total else 0.0)
            for level, (wins, total) in buckets.items()
        ]

    # ---------------- opening heatmap ----------------
    def build_opening_heatmap(self, game_type="gomoku"):
        """Count every move played at each intersection across all games of the type."""
        counts = [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        for game in self.db.get_games(game_type=game_type):
            for token in game["move_sequence"].split():
                position = parse_gomoku_token(token)
                if position is not None:
                    row, col = position
                    counts[row][col] += 1
        return counts

    @staticmethod
    def render_heatmap(counts):
        peak = max((max(row) for row in counts), default=0)
        lines = [
            "Opening Heatmap (move counts per intersection)",
            "    " + " ".join(COLUMN_LABELS),
        ]
        for r, row in enumerate(counts):
            cells = []
            for value in row:
                if value == 0:
                    cells.append(".")
                else:
                    level = math.ceil(value * INTENSITY_LEVELS / peak)
                    cells.append(str(max(1, min(INTENSITY_LEVELS, level))))
            lines.append(f"{r + 1:>3} " + " ".join(cells))
        lines.append(f"Legend: '.' = 0 moves, 1-9 = relative intensity (peak = {peak} moves)")
        return "\n".join(lines)

    # ---------------- sequence pattern mining ----------------
    def mine_sequence_patterns(self, game_type="gomoku", min_support=2, max_length=3):
        """Mine frequent contiguous move sequences over the opening phase.

        Returns [(pattern text, support)] where support is the number of games containing it.
        """
        support = Counter()
        for game in self.db.get_games(game_type=game_type):
            tokens = game["move_sequence"].split()[:OPENING_MOVE_LIMIT]
            seen = set()
            for length in range(2, max_length + 1):
                for i in range(len(tokens) - length + 1):
                    seen.add(tuple(tokens[i:i + length]))
            support.update(seen)
        patterns = [
            (" -> ".join(seq), count) for seq, count in support.items() if count >= min_support
        ]
        patterns.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return patterns

    # ---------------- CSV export ----------------
    def export_activity_csv(self, path, days):
        ranking = self.get_activity_ranking(days)
        rows = [(rank, name, count) for rank, (name, count) in enumerate(ranking, 1)]
        description = [
            f"Report: {days}-day battle frequency ranking (sliding window, RFM Frequency)",
            "rank: position in the ranking (1 = most battles in the window)",
            "player_name: player profile name",
            "battle_count: number of battles started within the window",
        ]
        return write_csv(path, description, ["rank", "player_name", "battle_count"], rows)

    def export_win_rate_csv(self, path, player_id):
        pid = self._pid(player_id)
        rows = []
        for game_type in (None, "gomoku", "xiangqi"):
            label = game_type or "all"
            total = len(self._player_games(pid, game_type))
            rows.append(("game_type", label, total, round(self.get_win_rate(pid, game_type), 4)))
            for period in PERIOD_FORMATS:
                for period_label, rate, games in self.get_win_rate_by_period(pid, period, game_type):
                    rows.append((period, f"{label}:{period_label}", games, round(rate, 4)))
            for level, games, rate in self.get_win_rate_by_opponent_level(pid, game_type):
                rows.append(("opponent_level", f"{label}:{level}", games, round(rate, 4)))
        description = [
            f"Report: win rate statistics for player {self.db.get_player_name(pid)}",
            "dimension: game_type, weekly, monthly or opponent_level",
            "label: category value (game type prefix, period label or opponent level)",
            "games: number of battles in this category (aborted battles excluded)",
            "win_rate: wins divided by battles (0-1)",
        ]
        return write_csv(path, description, ["dimension", "label", "games", "win_rate"], rows)

    def export_pattern_csv(self, path, game_type="gomoku"):
        patterns = self.mine_sequence_patterns(game_type)
        description = [
            f"Report: frequent opening move sequences for {game_type}",
            "pattern: contiguous move sequence (coordinates joined by ->)",
            "support: number of games in which the pattern occurs",
        ]
        return write_csv(path, description, ["pattern", "support"], patterns)

    def export_heatmap_csv(self, path, game_type="gomoku"):
        counts = self.build_opening_heatmap(game_type)
        rows = []
        for r in range(BOARD_SIZE):
            for c in range(BOARD_SIZE):
                rows.append((f"{COLUMN_LABELS[c]}{r + 1}", counts[r][c]))
        description = [
            f"Report: opening heatmap for {game_type}",
            "position: intersection coordinate (column letter + row number)",
            "move_count: number of times a move was played at this position",
        ]
        return write_csv(path, description, ["position", "move_count"], rows)
