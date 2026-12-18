"""Data analysis: activity ranking (sliding window), win rates, opening pattern mining,
ASCII opening heatmaps and CSV export."""

import bisect
import collections
import csv
import os
import time
from datetime import datetime, timedelta

from game.gomoku import parse_position, BOARD_SIZE, COLUMN_LETTERS
from game.xiangqi import parse_move_text, ROWS as XQ_ROWS, COLS as XQ_COLS, COLUMN_LETTERS as XQ_COLUMNS

SECONDS_PER_DAY = 86400
OPPONENT_THRESHOLDS = (("novice", 0), ("intermediate", 5), ("expert", 20))
HEAT_SCALE = ":-=+*#%@"


def sliding_window_counts(events, window_seconds, now):
    """Count player appearances inside the window (now - window_seconds, now].

    events: list of (timestamp, iterable_of_player_ids) sorted by timestamp.
    Two pointers located by binary search delimit the sliding window.
    """
    timestamps = [ts for ts, _ in events]
    left = bisect.bisect_left(timestamps, now - window_seconds)
    right = bisect.bisect_right(timestamps, now)
    counts = collections.Counter()
    for _, players in events[left:right]:
        counts.update(players)
    return counts


def prefixspan(sequences, min_support, max_length):
    """Mine frequent sequential patterns with PrefixSpan (SPMF-style projected database)."""
    results = []

    def grow(prefix, projections):
        counts = collections.Counter()
        for seq_index, pos in projections:
            counts.update(set(sequences[seq_index][pos:]))
        for item in sorted(counts):
            support = counts[item]
            if support < min_support:
                continue
            pattern = prefix + [item]
            results.append((pattern, support))
            if len(pattern) >= max_length:
                continue
            next_projections = []
            for seq_index, pos in projections:
                seq = sequences[seq_index]
                for k in range(pos, len(seq)):
                    if seq[k] == item:
                        next_projections.append((seq_index, k + 1))
                        break
            grow(pattern, next_projections)

    grow([], [(i, 0) for i in range(len(sequences))])
    return results


def _period_start(ts, period_type):
    dt = datetime.fromtimestamp(ts).replace(hour=0, minute=0, second=0, microsecond=0)
    if period_type == "monthly":
        dt = dt.replace(day=1)
    else:
        dt = dt - timedelta(days=dt.weekday())
    return dt.strftime("%Y-%m-%d")


def export_csv(path, description_lines, header, rows):
    """Write a CSV file whose first lines are '#' field descriptions followed by the header."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        for line in description_lines:
            fh.write("# " + line + "\n")
        writer = csv.writer(fh)
        writer.writerow(header)
        writer.writerows(rows)
    return path


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager):
        self.db = db_manager

    def _player_names(self):
        return {p["player_id"]: p["name"] for p in self.db.list_players()}

    def _finished_games(self, game_type=None):
        return self.db.list_games(status="finished", game_type=game_type)

    @staticmethod
    def _opponent_level(opponent_id, finished_counts):
        played = finished_counts.get(opponent_id, 0)
        level = OPPONENT_THRESHOLDS[0][0]
        for name, threshold in OPPONENT_THRESHOLDS:
            if played >= threshold:
                level = name
        return level

    # ------------------------------------------------------ activity ranking
    def get_activity_ranking(self, days=7, now=None):
        """Return [(player name, battle count)] for the last `days` days, most active first."""
        now = time.time() if now is None else now
        games = sorted(self.db.list_games(), key=lambda g: g["start_time"])
        events = [(g["start_time"], (g["player1_id"], g["player2_id"])) for g in games]
        counts = sliding_window_counts(events, days * SECONDS_PER_DAY, now)
        names = self._player_names()
        ranked = sorted(
            ((pid, c) for pid, c in counts.items() if c > 0),
            key=lambda item: (-item[1], names.get(item[0], item[0])),
        )
        return [(names.get(pid, pid), count) for pid, count in ranked]

    # ------------------------------------------------------------ win rates
    def get_win_rate(self, player_id, game_type=None):
        games = [
            g for g in self._finished_games(game_type)
            if player_id in (g["player1_id"], g["player2_id"])
        ]
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period_type="weekly", game_type=None):
        """Win rate grouped by weekly/monthly period and opponent level."""
        if period_type not in ("weekly", "monthly"):
            raise ValueError("period_type must be 'weekly' or 'monthly'")
        finished = self._finished_games(game_type)
        finished_counts = collections.Counter()
        for g in self._finished_games(None):
            finished_counts[g["player1_id"]] += 1
            finished_counts[g["player2_id"]] += 1

        buckets = {}
        for g in finished:
            if player_id not in (g["player1_id"], g["player2_id"]):
                continue
            opponent = g["player2_id"] if g["player1_id"] == player_id else g["player1_id"]
            ts = g["end_time"] if g["end_time"] is not None else g["start_time"]
            key = (_period_start(ts, period_type), self._opponent_level(opponent, finished_counts))
            bucket = buckets.setdefault(key, [0, 0])
            bucket[1] += 1
            if g["winner_id"] == player_id:
                bucket[0] += 1

        results = []
        for start, level in sorted(buckets):
            wins, total = buckets[(start, level)]
            results.append({
                "periodType": period_type,
                "periodStart": start,
                "opponentLevel": level,
                "wins": wins,
                "total": total,
                "winRate": round(wins / total, 4),
            })
        return results

    # ----------------------------------------------------- opening analysis
    def mine_opening_patterns(self, game_type, min_support=2, max_length=3, opening_moves=10):
        """Frequent opening move subsequences: [{'sequence': str, 'support': int}]."""
        sequences = []
        for g in self._finished_games(game_type):
            moves = g["move_sequence"].split()[:opening_moves]
            if moves:
                sequences.append(moves)
        if not sequences:
            return []
        patterns = prefixspan(sequences, max(1, min_support), max_length)
        patterns.sort(key=lambda p: (-p[1], -len(p[0]), p[0]))
        return [{"sequence": " ".join(seq), "support": sup} for seq, sup in patterns]

    @staticmethod
    def _destination(game_type, token):
        if game_type == "gomoku":
            return parse_position(token)
        parsed = parse_move_text(token)
        if parsed is None:
            return None
        return parsed[2], parsed[3]

    @staticmethod
    def _heat_char(count, max_count):
        if count <= 0 or max_count <= 0:
            return "."
        index = min(len(HEAT_SCALE) - 1, (count - 1) * len(HEAT_SCALE) // max_count)
        return HEAT_SCALE[index]

    def build_opening_heatmap(self, game_type, opening_moves=10):
        """Build an ASCII heatmap of destination squares used in the opening moves."""
        if game_type == "gomoku":
            rows, cols = BOARD_SIZE, BOARD_SIZE
            col_labels = COLUMN_LETTERS
            row_labels = [str(i + 1) for i in range(rows)]
        elif game_type == "xiangqi":
            rows, cols = XQ_ROWS, XQ_COLS
            col_labels = XQ_COLUMNS
            row_labels = [str(i) for i in range(rows)]
        else:
            raise ValueError("unsupported game type")

        counts = [[0] * cols for _ in range(rows)]
        game_count = 0
        total_moves = 0
        for g in self._finished_games(game_type):
            moves = g["move_sequence"].split()[:opening_moves]
            if not moves:
                continue
            game_count += 1
            for token in moves:
                cell = self._destination(game_type, token)
                total_moves += 1
                if cell is None:
                    continue
                r, c = cell
                if 0 <= r < rows and 0 <= c < cols:
                    counts[r][c] += 1

        max_count = max(max(row) for row in counts)
        title = f"Opening Heatmap ({game_type}, first {opening_moves} moves, {game_count} games)"
        lines = [title, "   " + " ".join(col_labels[:cols])]
        for r in range(rows):
            cells = " ".join(self._heat_char(counts[r][c], max_count) for c in range(cols))
            lines.append(f"{row_labels[r]:>2} {cells}")
        lines.append("Legend: '.' = 0, ':' lowest ... '@' highest")
        lines.append(f"Moves analysed: {total_moves}")
        return {
            "title": title,
            "generatedAt": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "asciiOutput": "\n".join(lines),
        }

    # ------------------------------------------------------------ export
    def export_ranking_csv(self, path, days=7, now=None):
        now = time.time() if now is None else now
        ranking = self.get_activity_ranking(days, now)
        window_start = datetime.fromtimestamp(now - days * SECONDS_PER_DAY).strftime("%Y-%m-%d %H:%M:%S")
        window_end = datetime.fromtimestamp(now).strftime("%Y-%m-%d %H:%M:%S")
        description = [
            "rank: position of the player in the activity ranking (1 = most active)",
            "player_name: display name of the player",
            "battle_count: number of battles the player took part in during the window",
            f"window_days: sliding window length in days ({days})",
            "window_start / window_end: boundaries of the sliding window",
        ]
        header = ["rank", "player_name", "battle_count", "window_days", "window_start", "window_end"]
        rows = [
            (i, name, count, days, window_start, window_end)
            for i, (name, count) in enumerate(ranking, 1)
        ]
        return export_csv(path, description, header, rows)

    def export_win_rate_csv(self, path, player_id, period_type="weekly", game_type=None):
        stats = self.get_win_rate_by_period(player_id, period_type, game_type)
        description = [
            "period_type: aggregation period (weekly or monthly)",
            "period_start: first day of the period (YYYY-MM-DD)",
            "opponent_level: novice (<5 finished games), intermediate (5-19), expert (>=20)",
            "wins: number of games won in the period",
            "total_games: number of finished games in the period",
            "win_rate: wins divided by total_games",
        ]
        header = ["period_type", "period_start", "opponent_level", "wins", "total_games", "win_rate"]
        rows = [
            (s["periodType"], s["periodStart"], s["opponentLevel"], s["wins"], s["total"], s["winRate"])
            for s in stats
        ]
        return export_csv(path, description, header, rows)
