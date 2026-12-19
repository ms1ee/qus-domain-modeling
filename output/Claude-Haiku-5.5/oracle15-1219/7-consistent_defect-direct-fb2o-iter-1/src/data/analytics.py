"""Data analysis center: activity ranking, win rates, sequence mining, heatmaps and CSV export."""

import csv
import datetime
import os
import re
import time
from collections import Counter, deque

SECONDS_PER_DAY = 86400
HEAT_SHADES = " .:-=+*#%@"
BOARD_SIZES = {"gomoku": (15, 15), "xiangqi": (10, 9)}
OPPONENT_LEVELS = ("novice", "intermediate", "expert")
_GOMOKU_TOKEN = re.compile(r"([A-Oa-o])(\d{1,2})")
_XIANGQI_TOKEN = re.compile(r"([a-iA-I])(\d)([a-iA-I])(\d)")


def _normalize_id(value):
    """Accept a raw player ID or a Player-like object exposing player_id."""
    return getattr(value, "player_id", value)


def _cell_label(game_type, row, col):
    if game_type == "gomoku":
        return str(row + 1), chr(65 + col)
    return str(row), chr(97 + col)


def render_heatmap(counts, game_type):
    """Render a counts dictionary {(row, col): n} as an ASCII heatmap."""
    rows, cols = BOARD_SIZES[game_type]
    row_labels = [_cell_label(game_type, r, 0)[0] for r in range(rows)]
    col_labels = [_cell_label(game_type, 0, c)[1] for c in range(cols)]
    width = max(len(label) for label in row_labels)
    max_value = max(counts.values()) if counts else 0
    total = sum(counts.values())
    lines = [
        f"Opening heatmap ({game_type}) - total recorded moves: {total}",
        "legend: ' ' none, '.' lowest ... '@' highest",
        " " * (width + 1) + " ".join(col_labels),
    ]
    levels = len(HEAT_SHADES) - 2
    for r in range(rows):
        cells = []
        for c in range(cols):
            value = counts.get((r, c), 0)
            if value == 0:
                cells.append(HEAT_SHADES[0])
            else:
                index = 1 + int((value / max_value) * levels + 0.5)
                cells.append(HEAT_SHADES[min(index, len(HEAT_SHADES) - 1)])
        lines.append(f"{row_labels[r]:>{width}} " + " ".join(cells))
    hot = sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:5]
    if hot:
        lines.append("Hot spots:")
        for (r, c), value in hot:
            row_label, col_label = _cell_label(game_type, r, c)
            lines.append(f"  {col_label}{row_label}: {value}")
    return "\n".join(lines)


class AnalyticsCenter:
    """Computes statistics from the database; never mutates stored records."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ------------------------------------------------------------ helpers
    def _player_names(self):
        return {p["player_id"]: p["name"] for p in self.db.list_players()}

    def _all_games(self, game_type=None):
        sql = "SELECT * FROM games"
        params = []
        if game_type:
            sql += " WHERE game_type = ?"
            params.append(game_type)
        sql += " ORDER BY start_time, game_id"
        return [dict(r) for r in self.db.fetch_all(sql, tuple(params))]

    def _finished_games(self, game_type=None):
        return [g for g in self._all_games(game_type) if g["status"] == "finished"]

    def _player_games(self, player_id, game_type=None):
        pid = _normalize_id(player_id)
        return [
            g
            for g in self._all_games(game_type)
            if pid in (g["player1_id"], g["player2_id"])
        ]

    @staticmethod
    def _slide(window, counts, cutoff):
        """Drop events older than the cutoff from the sliding window."""
        while window and window[0][0] < cutoff:
            _, first, second = window.popleft()
            counts[first] -= 1
            counts[second] -= 1

    @staticmethod
    def _opponent_level(appearances):
        if appearances < 5:
            return "novice"
        if appearances < 20:
            return "intermediate"
        return "expert"

    def _token_cells(self, game_type, token):
        rows, cols = BOARD_SIZES[game_type]
        if game_type == "gomoku":
            match = _GOMOKU_TOKEN.fullmatch(token)
            if not match:
                return []
            row = int(match.group(2)) - 1
            col = ord(match.group(1).upper()) - ord("A")
            if 0 <= row < rows and 0 <= col < cols:
                return [(row, col)]
            return []
        match = _XIANGQI_TOKEN.fullmatch(token)
        if not match:
            return []
        origin = (int(match.group(2)), ord(match.group(1).lower()) - ord("a"))
        target = (int(match.group(4)), ord(match.group(3).lower()) - ord("a"))
        return [origin, target]

    def _sequences(self, game_type):
        return [
            g["move_sequence"].split()
            for g in self._finished_games(game_type)
            if g["move_sequence"] and g["move_sequence"].strip()
        ]

    # ------------------------------------------------------------ activity
    def get_activity_ranking(self, days=7, now=None):
        """Return [(player name, battle count)] for battles in the last `days` days.

        A sliding window over chronologically ordered battles is maintained:
        battles entering the window increase counts, expired battles are removed.
        """
        if now is None:
            now = time.time()
        span = days * SECONDS_PER_DAY
        events = self.db.fetch_all(
            "SELECT player1_id, player2_id, start_time FROM games "
            "WHERE start_time <= ? ORDER BY start_time, game_id",
            (now,),
        )
        window = deque()
        counts = Counter()
        for event in events:
            stamp = event["start_time"]
            window.append((stamp, event["player1_id"], event["player2_id"]))
            counts[event["player1_id"]] += 1
            counts[event["player2_id"]] += 1
            self._slide(window, counts, stamp - span)
        self._slide(window, counts, now - span)
        names = self._player_names()
        ranking = [
            (names.get(pid, f"#{pid}"), count) for pid, count in counts.items() if count > 0
        ]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ------------------------------------------------------------ win rates
    def get_win_rate(self, player_id, game_type=None):
        """Wins divided by decided battles (draws without a winner are excluded)."""
        pid = _normalize_id(player_id)
        games = [g for g in self._player_games(pid, game_type) if g["winner_id"] is not None]
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == pid)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        pid = _normalize_id(player_id)
        buckets = {}
        for game in self._player_games(pid, game_type):
            if game["winner_id"] is None:
                continue
            stamp = datetime.datetime.fromtimestamp(game["start_time"])
            if period == "weekly":
                iso_year, iso_week, _ = stamp.isocalendar()
                label = f"{iso_year}-W{iso_week:02d}"
            else:
                label = stamp.strftime("%Y-%m")
            wins, total = buckets.get(label, (0, 0))
            buckets[label] = (wins + int(game["winner_id"] == pid), total + 1)
        return {label: wins / total for label, (wins, total) in sorted(buckets.items())}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        pid = _normalize_id(player_id)
        appearances = Counter()
        for game in self._all_games(game_type):
            appearances[game["player1_id"]] += 1
            appearances[game["player2_id"]] += 1
        buckets = {level: [0, 0] for level in OPPONENT_LEVELS}
        for game in self._player_games(pid, game_type):
            if game["winner_id"] is None:
                continue
            opponent = game["player2_id"] if game["player1_id"] == pid else game["player1_id"]
            level = self._opponent_level(appearances[opponent])
            buckets[level][1] += 1
            if game["winner_id"] == pid:
                buckets[level][0] += 1
        return {level: (wins / total if total else 0.0) for level, (wins, total) in buckets.items()}

    # ------------------------------------------------------------ behaviour analysis
    def get_position_counts(self, game_type="gomoku"):
        """Count how many times each board position was played across finished games."""
        counts = Counter()
        for sequence in self._sequences(game_type):
            for token in sequence:
                for cell in self._token_cells(game_type, token):
                    counts[cell] += 1
        return counts

    def frequent_sequences(self, game_type="gomoku", length=2, min_support=2, top_n=10):
        """Mine frequent contiguous move sequences (level-wise, SPMF-style).

        Support is the number of finished games containing the pattern.
        Returns a list of (tuple_of_moves, support) sorted by support.
        """
        if length < 1:
            raise ValueError("length must be >= 1")
        support = Counter()
        for sequence in self._sequences(game_type):
            grams = {
                tuple(sequence[i : i + length]) for i in range(len(sequence) - length + 1)
            }
            support.update(grams)
        patterns = [(p, s) for p, s in support.items() if s >= min_support]
        patterns.sort(key=lambda item: (-item[1], item[0]))
        return patterns[:top_n]

    def build_opening_heatmap(self, game_type="gomoku"):
        return render_heatmap(self.get_position_counts(game_type), game_type)

    # ------------------------------------------------------------ export
    def export_csv(self, path, field_descriptions, headers, rows):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", newline="", encoding="utf-8") as handle:
            handle.write("# Field descriptions\n")
            for name, description in field_descriptions:
                handle.write(f"# {name}: {description}\n")
            writer = csv.writer(handle)
            writer.writerow(headers)
            writer.writerows(rows)
        return path

    def export_ranking_csv(self, path, days=7):
        ranking = self.get_activity_ranking(days=days)
        rows = [(rank, name, count) for rank, (name, count) in enumerate(ranking, start=1)]
        return self.export_csv(
            path,
            [
                ("rank", "position in the activity ranking (1 = most active)"),
                ("player_name", "registered player name"),
                ("battle_count", f"number of battles in the last {days} days"),
            ],
            ["rank", "player_name", "battle_count"],
            rows,
        )

    def export_win_rate_csv(self, path, player_id, game_type=None):
        rows = [("overall", "all periods", round(self.get_win_rate(player_id, game_type), 4))]
        for level, value in self.get_win_rate_by_opponent_level(player_id, game_type).items():
            rows.append(("opponent_level", level, round(value, 4)))
        for label, value in self.get_win_rate_by_period(player_id, "weekly", game_type).items():
            rows.append(("weekly", label, round(value, 4)))
        return self.export_csv(
            path,
            [
                ("category", "metric group: overall, opponent_level or weekly"),
                ("label", "period label or opponent level"),
                ("win_rate", "wins divided by decided battles (0-1)"),
            ],
            ["category", "label", "win_rate"],
            rows,
        )

    def export_heatmap_csv(self, path, game_type="gomoku"):
        counts = self.get_position_counts(game_type)
        rows = []
        for (r, c), value in sorted(counts.items()):
            row_label, col_label = _cell_label(game_type, r, c)
            rows.append((row_label, col_label, value))
        return self.export_csv(
            path,
            [
                ("row_label", "board row label"),
                ("col_label", "board column label"),
                ("move_count", "number of times this position was played in finished games"),
            ],
            ["row_label", "col_label", "move_count"],
            rows,
        )
