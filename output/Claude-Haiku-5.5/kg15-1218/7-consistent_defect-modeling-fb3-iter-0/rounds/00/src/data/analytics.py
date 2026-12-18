"""Data analysis center: sliding-window activity ranking, win rates, opening heatmap,
sequence pattern mining (PrefixSpan style, SPMF-like) and CSV export."""

import csv
import os
import re
import time
from collections import deque
from dataclasses import dataclass, field

SECONDS_PER_DAY = 86400
PERIODS = ("weekly", "monthly")
HEAT_RAMP = " .:-=+*#%@"
BOARD_SHAPES = {"gomoku": (15, 15), "xiangqi": (10, 9)}
GOMOKU_TOKEN = re.compile(r"^([A-Oa-o])(\d{1,2})$")
XIANGQI_TOKEN = re.compile(r"([a-iA-I])(\d)$")


@dataclass
class WinRateStatistic:
    game_type: str
    period: str
    opponent_level: int
    win_rate: float


@dataclass
class OpeningHeatmap:
    game_type: str
    generated_at: float
    counts: dict = field(default_factory=dict)


@dataclass
class SequencePattern:
    pattern: str
    support: int


@dataclass
class CsvExport:
    file_path: str
    exported_at: float
    header_description: str


class AnalyticsCenter:
    """Computes battle statistics from the database."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ----------------------------------------------------------- helpers
    def _player_names(self):
        return {row["player_id"]: row["name"] for row in self.db.list_players()}

    @staticmethod
    def _period_key(timestamp, period):
        if period == "monthly":
            return time.strftime("%Y-%m", time.localtime(timestamp))
        return time.strftime("%G-W%V", time.localtime(timestamp))

    @staticmethod
    def _token_cells(game_type, token):
        """Return board cells (row, col) touched by a move token."""
        if game_type == "gomoku":
            match = GOMOKU_TOKEN.match(token)
            if not match:
                return []
            col = "ABCDEFGHIJKLMNO".index(match.group(1).upper())
            row = int(match.group(2)) - 1
            return [(row, col)]
        match = XIANGQI_TOKEN.search(token)
        if not match:
            return []
        col = "abcdefghi".index(match.group(1).lower())
        row = int(match.group(2))
        return [(row, col)]

    @staticmethod
    def _cell_label(game_type, row, col):
        if game_type == "gomoku":
            return f"{'ABCDEFGHIJKLMNO'[col]}{row + 1}"
        return f"{'abcdefghi'[col]}{row}"

    # ------------------------------------------------------- activity ranking
    def get_activity_ranking(self, days):
        """Sliding-window battle frequency ranking over the last `days` days.

        Battle start times are scanned in chronological order while a window
        [now - days, now] slides forward; per-player counts are maintained
        incrementally as battles enter and leave the window.
        """
        if days <= 0:
            raise ValueError("days must be positive")
        now = time.time()
        window_start = now - days * SECONDS_PER_DAY
        events = sorted(self.db.get_game_start_times(), key=lambda e: e["start_time"])

        window = deque()
        counts = {}
        for event in events:
            ts = event["start_time"]
            if ts > now:
                continue
            participants = (event["player1_id"], event["player2_id"])
            window.append((ts, participants))
            for pid in participants:
                counts[pid] = counts.get(pid, 0) + 1
            while window and window[0][0] < window_start:
                _, old = window.popleft()
                for pid in old:
                    counts[pid] -= 1
                    if counts[pid] <= 0:
                        del counts[pid]

        names = self._player_names()
        ranking = [(names.get(pid, pid), count) for pid, count in counts.items() if count > 0]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ------------------------------------------------------------- win rates
    def get_win_rate(self, player_id, game_type=None):
        games = self.db.get_finished_games(game_type)
        involved = [g for g in games if player_id in (g["player1_id"], g["player2_id"])]
        if not involved:
            return 0.0
        wins = sum(1 for g in involved if g["winner_id"] == player_id)
        return wins / len(involved)

    def get_win_rate_statistics(self, player_id=None, game_type=None, period="weekly"):
        """Win rate grouped by game type, time period (week/month) and opponent level."""
        if period not in PERIODS:
            raise ValueError("period must be 'weekly' or 'monthly'")
        levels = {row["player_id"]: int(row["level"]) for row in self.db.list_players()}
        groups = {}
        for game in self.db.get_finished_games(game_type):
            period_key = self._period_key(game["start_time"], period)
            pairs = ((game["player1_id"], game["player2_id"]),
                     (game["player2_id"], game["player1_id"]))
            for me, opponent in pairs:
                if player_id and me != player_id:
                    continue
                key = (game["game_type"], period_key, levels.get(opponent, 1))
                stat = groups.setdefault(key, [0, 0])
                stat[1] += 1
                if game["winner_id"] == me:
                    stat[0] += 1
        results = []
        for (gtype, period_key, level), (wins, total) in sorted(groups.items()):
            results.append(WinRateStatistic(gtype, period_key, level, wins / total))
        return results

    # -------------------------------------------------------- opening heatmap
    def build_opening_heatmap(self, game_type):
        counts = {}
        for _gid, gtype, tokens in self.db.get_move_sequences(game_type):
            for token in tokens:
                for cell in self._token_cells(gtype, token):
                    counts[cell] = counts.get(cell, 0) + 1
        return OpeningHeatmap(game_type=game_type or "all", generated_at=time.time(), counts=counts)

    def render_opening_heatmap(self, game_type):
        if game_type not in BOARD_SHAPES:
            raise ValueError("game_type must be 'gomoku' or 'xiangqi'")
        heat = self.build_opening_heatmap(game_type)
        rows, cols = BOARD_SHAPES[game_type]
        counts = heat.counts
        max_count = max(counts.values(), default=0)

        def symbol(value):
            if value <= 0 or max_count <= 0:
                return HEAT_RAMP[0]
            index = 1 + round((value / max_count) * (len(HEAT_RAMP) - 2))
            return HEAT_RAMP[min(index, len(HEAT_RAMP) - 1)]

        if game_type == "gomoku":
            col_labels = list("ABCDEFGHIJKLMNO")[:cols]
            row_indices = list(range(rows - 1, -1, -1))
            row_labels = {r: str(r + 1) for r in row_indices}
        else:
            col_labels = list("abcdefghi")[:cols]
            row_indices = list(range(rows))
            row_labels = {r: str(r) for r in row_indices}
        width = max(len(label) for label in row_labels.values())
        lines = [f"Opening Heatmap ({game_type}) - total placements: {sum(counts.values())}"]
        lines.append(" " * (width + 1) + " ".join(col_labels))
        for r in row_indices:
            cells = [symbol(counts.get((r, c), 0)) for c in range(cols)]
            lines.append(f"{row_labels[r]:>{width}} " + " ".join(cells))
        lines.append(f"Legend: '{HEAT_RAMP[0]}'=0 ... '{HEAT_RAMP[-1]}'=most frequent")
        return "\n".join(lines)

    # ------------------------------------------------------ sequence mining
    @staticmethod
    def _prefix_span(sequences, min_support, max_length):
        """PrefixSpan-style frequent sequential pattern mining with pseudo-projection."""
        results = []

        def grow(prefix, projected):
            if len(prefix) >= max_length:
                return
            candidates = {}
            for seq_index, start in projected:
                sequence = sequences[seq_index]
                seen = set()
                for position in range(start, len(sequence)):
                    item = sequence[position]
                    if item in seen:
                        continue
                    seen.add(item)
                    candidates.setdefault(item, []).append((seq_index, position + 1))
            for item, proj in candidates.items():
                support = len({seq_index for seq_index, _ in proj})
                if support < min_support:
                    continue
                pattern = prefix + [item]
                results.append((tuple(pattern), support))
                grow(pattern, proj)

        grow([], [(index, 0) for index in range(len(sequences))])
        return results

    def mine_sequence_patterns(self, game_type=None, min_support=2, max_length=3, opening_moves=12):
        sequences = [
            tokens[:opening_moves]
            for _gid, _gtype, tokens in self.db.get_move_sequences(game_type, finished_only=True)
            if tokens
        ]
        if not sequences:
            return []
        raw = self._prefix_span(sequences, max(1, int(min_support)), max(1, int(max_length)))
        raw.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return [SequencePattern(" -> ".join(pattern), support) for pattern, support in raw]

    # ---------------------------------------------------------------- export
    def get_ranking_rows(self, days=7):
        return self.get_activity_ranking(days)

    def export_csv(self, file_path, days=7, period="weekly", min_support=2):
        """Export analysis results into a CSV report. Each section starts with a description header."""
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        exported_at = time.time()
        header_description = (
            "Battle analysis report: activity ranking, win rates, sequence patterns, opening heatmap"
        )
        names = self._player_names()
        with open(file_path, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)
            writer.writerow(["# report", header_description])
            writer.writerow(["# exported_at", time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(exported_at))])
            writer.writerow([])

            writer.writerow(["# section", f"activity_ranking (last {days} days, sliding window)"])
            writer.writerow(["# fields", "rank: position; player_name: nickname; battle_count: battles started in window"])
            writer.writerow(["rank", "player_name", "battle_count"])
            for index, (name, count) in enumerate(self.get_activity_ranking(days), 1):
                writer.writerow([index, name, count])
            writer.writerow([])

            writer.writerow(["# section", "win_rate"])
            writer.writerow(["# fields", "game_type: gomoku/xiangqi; period: time bucket; opponent_level: opponent level; win_rate: wins/games in [0,1]"])
            writer.writerow(["game_type", "period", "opponent_level", "win_rate"])
            for stat in self.get_win_rate_statistics(None, None, period):
                writer.writerow([stat.game_type, stat.period, stat.opponent_level, f"{stat.win_rate:.4f}"])
            writer.writerow([])

            writer.writerow(["# section", "sequence_patterns"])
            writer.writerow(["# fields", "pattern: consecutive-order move pattern (opening window); support: number of games containing it"])
            writer.writerow(["pattern", "support"])
            for gtype in ("gomoku", "xiangqi"):
                for pattern in self.mine_sequence_patterns(gtype, min_support=min_support):
                    writer.writerow([f"{gtype}: {pattern.pattern}", pattern.support])
            writer.writerow([])

            writer.writerow(["# section", "opening_heatmap"])
            writer.writerow(["# fields", "game_type; coordinate: board position; count: number of times played"])
            writer.writerow(["game_type", "coordinate", "count"])
            for gtype in ("gomoku", "xiangqi"):
                heat = self.build_opening_heatmap(gtype)
                for (row, col), count in sorted(heat.counts.items()):
                    writer.writerow([gtype, self._cell_label(gtype, row, col), count])
            writer.writerow([])

            writer.writerow(["# section", "player_directory"])
            writer.writerow(["# fields", "player_id; player_name"])
            writer.writerow(["player_id", "player_name"])
            for pid, name in sorted(names.items()):
                writer.writerow([pid, name])
        return CsvExport(file_path=file_path, exported_at=exported_at,
                         header_description=header_description)
