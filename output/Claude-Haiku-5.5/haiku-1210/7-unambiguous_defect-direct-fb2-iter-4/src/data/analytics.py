"""Data analysis center: activity ranking, win rates, sequence mining, heatmap and CSV export."""

import csv
import re
import time
from datetime import datetime

SECONDS_PER_DAY = 86400
BOARD_SIZE = 15
HEAT_RAMP = " .:-=+*#%@"
EXPERT_THRESHOLD = 0.6
INTERMEDIATE_THRESHOLD = 0.4
FINISHED_STATUSES = ("finished", "draw")
_GOMOKU_NOTATION_RE = re.compile(r"^([A-Oa-o])(\d{1,2})$")

CSV_DESCRIPTION_LINES = [
    "# Battle data analysis report",
    "# Field description:",
    "#   section: analysis category (activity_ranking, win_rate, opening_sequence, opening_heatmap)",
    "#   item: player name, move sequence, or board coordinate the row refers to",
    "#   metric: name of the measured quantity",
    "#   value: numeric result of the metric",
    "#   description: human-readable explanation of the metric",
]


def prefixspan(sequences, min_support=2, max_len=3):
    """PrefixSpan sequential pattern mining.

    sequences: list of sequences (lists/tuples of hashable items).
    Returns a list of (pattern_tuple, support) for every frequent pattern
    whose length does not exceed max_len.
    """
    results = []

    def mine(prefix, projected):
        if len(prefix) >= max_len:
            return
        candidates = {}
        for seq_index, pos in projected:
            seq = sequences[seq_index]
            seen = set()
            for j in range(pos, len(seq)):
                item = seq[j]
                if item in seen:
                    continue
                seen.add(item)
                candidates.setdefault(item, []).append((seq_index, j + 1))
        for item in sorted(candidates, key=str):
            proj = candidates[item]
            if len(proj) < min_support:
                continue
            new_prefix = prefix + (item,)
            results.append((new_prefix, len(proj)))
            mine(new_prefix, proj)

    mine((), [(i, 0) for i in range(len(sequences))])
    return results


def _sliding_window_count(sorted_times, lower, upper):
    """Count timestamps inside [lower, upper] using a two-pointer sliding window."""
    left = 0
    count = 0
    for right, ts in enumerate(sorted_times):
        if ts > upper:
            break
        while left <= right and sorted_times[left] < lower:
            left += 1
        count = right - left + 1
    return count


def _parse_gomoku_notation(text):
    match = _GOMOKU_NOTATION_RE.match(text.strip())
    if not match:
        return None
    col = ord(match.group(1).upper()) - ord("A")
    number = int(match.group(2))
    if not 1 <= number <= BOARD_SIZE:
        return None
    return BOARD_SIZE - number, col


class AnalyticsCenter:
    """Computes statistics from the battle records stored by DatabaseManager."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ------------------------------------------------------------ helpers
    def _player_names(self):
        return {row["player_id"]: row["name"] for row in self.db.list_players()}

    def _finished_games(self, player_id=None, game_type=None):
        sql = "SELECT * FROM games WHERE status IN ('finished', 'draw')"
        params = []
        if player_id is not None:
            sql += " AND (player1_id=? OR player2_id=?)"
            params.extend([player_id, player_id])
        if game_type:
            sql += " AND game_type=?"
            params.append(game_type)
        sql += " ORDER BY start_time, game_id"
        return [dict(r) for r in self.db.query(sql, tuple(params))]

    @staticmethod
    def classify_level(win_rate):
        if win_rate >= EXPERT_THRESHOLD:
            return "expert"
        if win_rate >= INTERMEDIATE_THRESHOLD:
            return "intermediate"
        return "novice"

    # --------------------------------------------------- activity analysis
    def get_activity_ranking(self, days=7, now=None):
        """Rank players by battles in the last `days` days using a sliding time window.

        Returns a list of (player name, battle count) sorted by count descending.
        """
        if days <= 0:
            return []
        now_ts = int(time.time()) if now is None else int(now)
        lower = now_ts - days * SECONDS_PER_DAY
        names = self._player_names()
        rows = self.db.query(
            "SELECT player1_id, player2_id, start_time FROM games "
            "WHERE start_time >= ? AND start_time <= ?",
            (lower, now_ts),
        )
        times = {}
        for row in rows:
            for pid in {row["player1_id"], row["player2_id"]}:
                times.setdefault(pid, []).append(row["start_time"])
        ranking = []
        for pid, ts_list in times.items():
            if pid not in names:
                continue
            ts_list.sort()
            count = _sliding_window_count(ts_list, lower, now_ts)
            if count > 0:
                ranking.append((names[pid], count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ------------------------------------------------------- win statistics
    def get_win_rate(self, player_id, game_type=None):
        games = self._finished_games(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Return {period_label: win_rate}; period is 'weekly' or 'monthly'."""
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        buckets = {}
        for g in self._finished_games(player_id, game_type):
            dt = datetime.fromtimestamp(g["start_time"])
            if period == "weekly":
                iso = dt.isocalendar()
                label = f"{iso[0]}-W{iso[1]:02d}"
            else:
                label = dt.strftime("%Y-%m")
            bucket = buckets.setdefault(label, [0, 0])
            bucket[1] += 1
            if g["winner_id"] == player_id:
                bucket[0] += 1
        return {label: wins / total for label, (wins, total) in sorted(buckets.items())}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return {level: win_rate} where level is expert / intermediate / novice.

        An opponent's level is derived from that opponent's overall win rate.
        """
        levels = {}
        opponent_rates = {}
        for g in self._finished_games(player_id, game_type):
            opponent = g["player2_id"] if g["player1_id"] == player_id else g["player1_id"]
            if opponent not in opponent_rates:
                opponent_rates[opponent] = self.get_win_rate(opponent)
            level = self.classify_level(opponent_rates[opponent])
            bucket = levels.setdefault(level, [0, 0])
            bucket[1] += 1
            if g["winner_id"] == player_id:
                bucket[0] += 1
        order = ("expert", "intermediate", "novice")
        return {lvl: levels[lvl][0] / levels[lvl][1] for lvl in order if lvl in levels}

    # --------------------------------------------------- behaviour analysis
    def get_opening_sequences(self, game_type="gomoku", min_support=2, max_len=3, opening_len=10):
        """Mine frequent opening move sequences (length >= 2) with PrefixSpan.

        Returns a list of (tuple_of_moves, support) sorted by support descending.
        """
        rows = self.db.query(
            "SELECT move_sequence FROM games WHERE game_type=? "
            "AND status IN ('finished', 'draw')",
            (game_type,),
        )
        sequences = []
        for row in rows:
            moves = [m for m in (row["move_sequence"] or "").split() if m]
            if moves:
                sequences.append(tuple(moves[:opening_len]))
        patterns = prefixspan(sequences, min_support=min_support, max_len=max_len)
        patterns = [(p, s) for p, s in patterns if len(p) >= 2]
        patterns.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return patterns

    def get_opening_heatmap(self, game_type="gomoku", opening_len=10):
        """Count how often each board point is played within the first opening_len moves."""
        grid = [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        if game_type != "gomoku":
            return grid
        rows = self.db.query(
            "SELECT move_sequence FROM games WHERE game_type=? "
            "AND status IN ('finished', 'draw')",
            (game_type,),
        )
        for row in rows:
            moves = [m for m in (row["move_sequence"] or "").split() if m]
            for notation in moves[:opening_len]:
                pos = _parse_gomoku_notation(notation)
                if pos is not None:
                    grid[pos[0]][pos[1]] += 1
        return grid

    def render_heatmap(self, grid):
        """Render a count grid as an ASCII heatmap using the ramp ' .:-=+*#%@'."""
        size = len(grid)
        max_value = max((max(row) for row in grid), default=0)
        if max_value == 0:
            return "（暂无开局数据）"
        ramp_top = len(HEAT_RAMP) - 1
        lines = ["   " + "".join(f"{chr(65 + c)} " for c in range(size))]
        for r in range(size):
            cells = []
            for value in grid[r]:
                if value <= 0:
                    char = HEAT_RAMP[0]
                else:
                    index = 1 + int((value / max_value) * (len(HEAT_RAMP) - 2))
                    char = HEAT_RAMP[min(index, ramp_top)]
                cells.append(f"{char} ")
            lines.append(f"{size - r:>2} " + "".join(cells))
        lines.append(f"图例: ' '=0  '@'=最高频({max_value}次)  ramp=\"{HEAT_RAMP}\"")
        return "\n".join(lines)

    # ------------------------------------------------------------- export
    def export_csv(self, file_path, days=7, game_type="gomoku"):
        """Export analysis results to a CSV file with a field description header."""
        names = self._player_names()
        with open(file_path, "w", newline="", encoding="utf-8") as fh:
            for line in CSV_DESCRIPTION_LINES:
                fh.write(line + "\n")
            writer = csv.writer(fh)
            writer.writerow(["section", "item", "metric", "value", "description"])

            for name, count in self.get_activity_ranking(days):
                writer.writerow([
                    "activity_ranking", name, f"battle_count_{days}d", count,
                    f"number of battles in the last {days} days (sliding window)",
                ])

            for pid, name in sorted(names.items(), key=lambda item: item[1]):
                games = self._finished_games(pid)
                writer.writerow([
                    "win_rate", name, "win_rate", f"{self.get_win_rate(pid):.4f}",
                    f"wins divided by finished battles ({len(games)} battles)",
                ])
                for label, rate in self.get_win_rate_by_period(pid, "weekly").items():
                    writer.writerow([
                        "win_rate", name, f"weekly_win_rate:{label}", f"{rate:.4f}",
                        "win rate within the ISO week",
                    ])
                for label, rate in self.get_win_rate_by_period(pid, "monthly").items():
                    writer.writerow([
                        "win_rate", name, f"monthly_win_rate:{label}", f"{rate:.4f}",
                        "win rate within the calendar month",
                    ])
                for level, rate in self.get_win_rate_by_opponent_level(pid).items():
                    writer.writerow([
                        "win_rate", name, f"opponent_level_win_rate:{level}", f"{rate:.4f}",
                        "win rate against opponents of this skill level",
                    ])

            for pattern, support in self.get_opening_sequences(game_type):
                writer.writerow([
                    "opening_sequence", " -> ".join(pattern), "support", support,
                    "number of battles containing this move sequence in the opening",
                ])

            grid = self.get_opening_heatmap(game_type)
            for r, row in enumerate(grid):
                for c, value in enumerate(row):
                    if value > 0:
                        coord = f"{chr(65 + c)}{BOARD_SIZE - r}"
                        writer.writerow([
                            "opening_heatmap", coord, "opening_move_count", value,
                            "times this point was played in the first 10 moves",
                        ])
        return file_path
