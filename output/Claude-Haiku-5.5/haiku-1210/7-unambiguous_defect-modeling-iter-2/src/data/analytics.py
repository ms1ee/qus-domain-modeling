"""Data analysis center: activity ranking, win rates, sequence mining, heatmaps and CSV export."""

import bisect
import csv
import os
import re
import time
from collections import Counter, defaultdict

SECONDS_PER_DAY = 86400
BOARD_SHAPES = {"gomoku": (15, 15), "xiangqi": (10, 9)}
HEAT_SHADES = ".:-=+*#%@"
GOMOKU_LETTERS = "ABCDEFGHIJKLMNO"
XIANGQI_LETTERS = "abcdefghi"
CSV_HEADER = [
    "player_id", "name", "recent_battles", "total_finished",
    "win_rate_all", "win_rate_gomoku", "win_rate_xiangqi",
]


def opponent_level(finished_count):
    """Classify an opponent by the number of finished battles they have played."""
    if finished_count < 5:
        return "novice"
    if finished_count < 20:
        return "intermediate"
    return "advanced"


def token_destination(game_type, token):
    """Return the (row, col) destination of a move token, or None if it cannot be parsed."""
    if game_type == "gomoku":
        m = re.fullmatch(r"([A-Oa-o])(\d{1,2})", token.strip())
        if not m:
            return None
        col = ord(m.group(1).upper()) - ord("A")
        row = BOARD_SHAPES["gomoku"][0] - int(m.group(2))
    elif game_type == "xiangqi":
        if len(token) < 4:
            return None
        m = re.fullmatch(r"([a-iA-I])([0-9])", token[2:4])
        if not m:
            return None
        col = ord(m.group(1).lower()) - ord("a")
        row = int(m.group(2))
    else:
        return None
    rows, cols = BOARD_SHAPES[game_type]
    if 0 <= row < rows and 0 <= col < cols:
        return (row, col)
    return None


class AnalyticsCenter:
    """Computes statistics from the battle records stored in the database."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ----- raw data access -----
    def _battles(self, game_type=None):
        sql = "SELECT * FROM battles"
        params = ()
        if game_type:
            sql += " WHERE game_type = ?"
            params = (game_type,)
        return self.db.query(sql, params)

    def _finished_for_player(self, player_id, game_type=None):
        sql = "SELECT * FROM battles WHERE status = 'finished' AND (player1_id = ? OR player2_id = ?)"
        params = [player_id, player_id]
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        return self.db.query(sql, tuple(params))

    def _player_names(self):
        return {row["player_id"]: row["name"] for row in self.db.query("SELECT player_id, name FROM players")}

    # ----- activity ranking (sliding window) -----
    def _window_counts(self, days, now=None):
        """Count battles per player whose start time lies in the sliding window (now - days, now].

        Start times are kept sorted per player; the window boundaries are located with
        binary search, so each window query costs O(log n).
        """
        now = time.time() if now is None else now
        window_start = now - days * SECONDS_PER_DAY
        timeline = defaultdict(list)
        for battle in self._battles():
            timeline[battle["player1_id"]].append(battle["start_time"])
            if battle["player2_id"] != battle["player1_id"]:
                timeline[battle["player2_id"]].append(battle["start_time"])
        counts = {}
        for pid, times in timeline.items():
            times.sort()
            counts[pid] = bisect.bisect_right(times, now) - bisect.bisect_left(times, window_start)
        return counts

    def get_activity_ranking(self, days=7):
        """Return [(player name, battle count)] for the last `days` days, most active first."""
        counts = self._window_counts(days)
        names = self._player_names()
        ranking = [(names.get(pid, pid), count) for pid, count in counts.items() if count > 0]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----
    def get_win_rate(self, player_id, game_type=None):
        rows = self._finished_for_player(player_id, game_type)
        if not rows:
            return 0.0
        wins = sum(1 for r in rows if r["winner_id"] == player_id)
        return wins / len(rows)

    def get_win_rate_by_period(self, player_id, period_type="monthly", game_type=None):
        """Return a list of dicts (WinRateStatistic style) grouped by week or month."""
        if period_type not in ("weekly", "monthly"):
            raise ValueError("period_type must be 'weekly' or 'monthly'")
        fmt = "%G-W%V" if period_type == "weekly" else "%Y-%m"
        buckets = defaultdict(lambda: [0, 0])
        for row in self._finished_for_player(player_id, game_type):
            label = time.strftime(fmt, time.localtime(row["start_time"]))
            buckets[label][0] += 1
            if row["winner_id"] == player_id:
                buckets[label][1] += 1
        stats = []
        for label in sorted(buckets):
            total, wins = buckets[label]
            stats.append({
                "gameType": game_type or "all",
                "periodType": period_type,
                "periodStart": label,
                "totalGames": total,
                "winRate": wins / total if total else 0.0,
            })
        return stats

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return {level: {'totalGames': n, 'winRate': r}} based on opponent experience."""
        finished_counts = Counter()
        for row in self.db.query("SELECT player1_id, player2_id FROM battles WHERE status = 'finished'"):
            finished_counts[row["player1_id"]] += 1
            finished_counts[row["player2_id"]] += 1
        buckets = defaultdict(lambda: [0, 0])
        for row in self._finished_for_player(player_id, game_type):
            opponent = row["player2_id"] if row["player1_id"] == player_id else row["player1_id"]
            level = opponent_level(finished_counts.get(opponent, 0))
            buckets[level][0] += 1
            if row["winner_id"] == player_id:
                buckets[level][1] += 1
        result = {}
        for level, (total, wins) in buckets.items():
            result[level] = {"totalGames": total, "winRate": wins / total if total else 0.0}
        return result

    # ----- behaviour analysis -----
    def mine_sequence_patterns(self, game_type, min_support=2, max_length=3, prefix_length=10):
        """Mine frequent contiguous move sequences from the openings of recorded battles.

        A depth-first projected-database search (PrefixSpan style, contiguous matching) is used.
        Returns a list of dicts with keys sequence, length and support (number of battles).
        """
        sequences = []
        for battle in self._battles(game_type):
            tokens = battle["key_move_sequence"].split()
            if tokens:
                sequences.append(tokens[:prefix_length])

        results = []

        def grow(prefix, projected):
            if prefix:
                support = len({bi for bi, _ in projected})
                results.append({
                    "sequence": " ".join(prefix),
                    "length": len(prefix),
                    "support": support,
                })
            if len(prefix) >= max_length:
                return
            groups = defaultdict(list)
            for bi, pos in projected:
                if pos < len(sequences[bi]):
                    groups[sequences[bi][pos]].append((bi, pos + 1))
            for token in sorted(groups):
                proj = groups[token]
                if len({bi for bi, _ in proj}) >= min_support:
                    grow(prefix + [token], proj)

        initial = [(bi, pos) for bi, seq in enumerate(sequences) for pos in range(len(seq))]
        grow([], initial)
        results.sort(key=lambda r: (-r["support"], -r["length"], r["sequence"]))
        return results

    def build_opening_counts(self, game_type, prefix_length=10):
        rows, cols = BOARD_SHAPES[game_type]
        counts = [[0] * cols for _ in range(rows)]
        for battle in self._battles(game_type):
            for token in battle["key_move_sequence"].split()[:prefix_length]:
                dest = token_destination(game_type, token)
                if dest is not None:
                    counts[dest[0]][dest[1]] += 1
        return counts

    def generate_opening_heatmap(self, game_type, prefix_length=10):
        """Build an ASCII heatmap of opening move destinations.

        Returns a dict with keys heatmapId, gameType, gridData (multi-line string), generatedAt.
        """
        if game_type not in BOARD_SHAPES:
            raise ValueError("unsupported game type")
        counts = self.build_opening_counts(game_type, prefix_length)
        rows, cols = BOARD_SHAPES[game_type]
        peak = max((max(line) for line in counts), default=0)
        if game_type == "gomoku":
            letters = GOMOKU_LETTERS
            label_of = lambda r: str(rows - r)
        else:
            letters = XIANGQI_LETTERS
            label_of = lambda r: str(r)

        def shade(value):
            if value == 0 or peak == 0:
                return HEAT_SHADES[0]
            ratio = value / peak
            index = 1 + int(ratio * (len(HEAT_SHADES) - 2))
            return HEAT_SHADES[min(index, len(HEAT_SHADES) - 1)]

        lines = ["   " + " ".join(letters[:cols])]
        for r in range(rows):
            cells = " ".join(shade(counts[r][c]) for c in range(cols))
            lines.append(f"{label_of(r):>2} {cells}")
        lines.append(f"Legend: '.'=0, ':-=+*#%@' ascending; peak count={peak}; "
                     f"prefix={prefix_length} moves per battle")
        return {
            "heatmapId": f"HM{int(time.time() * 1000)}",
            "gameType": game_type,
            "gridData": "\n".join(lines),
            "generatedAt": time.time(),
        }

    # ----- export -----
    def export_analysis_csv(self, file_path, days=7):
        """Export per-player statistics to CSV with a descriptive comment header."""
        counts = self._window_counts(days)
        description = [
            "# Field description:",
            "# player_id: unique player identifier",
            "# name: player name",
            f"# recent_battles: battles started within the last {days} days (sliding window)",
            "# total_finished: number of finished battles",
            "# win_rate_all: overall win rate in [0,1]",
            "# win_rate_gomoku: gomoku win rate in [0,1]",
            "# win_rate_xiangqi: xiangqi win rate in [0,1]",
        ]
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        players = self.db.query("SELECT player_id, name FROM players ORDER BY player_id")
        with open(file_path, "w", newline="", encoding="utf-8") as fh:
            for line in description:
                fh.write(line + "\n")
            writer = csv.writer(fh)
            writer.writerow(CSV_HEADER)
            for player in players:
                pid = player["player_id"]
                total = len(self._finished_for_player(pid))
                writer.writerow([
                    pid,
                    player["name"],
                    counts.get(pid, 0),
                    total,
                    round(self.get_win_rate(pid), 4),
                    round(self.get_win_rate(pid, "gomoku"), 4),
                    round(self.get_win_rate(pid, "xiangqi"), 4),
                ])
        return {
            "exportId": f"EXP{int(time.time() * 1000)}",
            "filePath": file_path,
            "headerDescription": "\n".join(description),
            "exportedAt": time.time(),
        }
