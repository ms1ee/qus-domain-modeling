"""Data analysis center: activity ranking, win rates, pattern mining, heatmaps, CSV export."""

import csv
import re
import time
from collections import Counter
from datetime import date, datetime, timedelta

DAY_SECONDS = 86400
GOMOKU_SIZE = (15, 15)
XIANGQI_SIZE = (10, 9)
GOMOKU_CELL = re.compile(r"^([A-Oa-o])(\d{1,2})$")
XIANGQI_CELL = re.compile(r"^([a-iA-I])(\d)$")
HEAT_LEVELS = ":-=+*#%@"


class AnalyticsCenter:
    """Provides statistical analysis over stored battle data."""

    def __init__(self, db_manager):
        self.db = db_manager

    def _player_names(self):
        return {row["player_id"]: row["name"] for row in self.db.fetch_all(
            "SELECT player_id, name FROM players")}

    # ------------------------------------------------------------------
    # Player activity (sliding window, RFM frequency style)
    # ------------------------------------------------------------------
    def get_activity_ranking(self, days, now=None):
        """Return [(player name, battle count)] sorted by count within the sliding window."""
        current = time.time() if now is None else now
        window_start = int(current - days * DAY_SECONDS)
        rows = self.db.fetch_all(
            "SELECT player1_id, player2_id FROM games WHERE start_time >= ? AND start_time <= ?",
            (window_start, int(current) + DAY_SECONDS),
        )
        counts = Counter()
        for row in rows:
            counts[row["player1_id"]] += 1
            counts[row["player2_id"]] += 1
        names = self._player_names()
        ranking = [(names.get(pid, pid), count) for pid, count in counts.items()]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ------------------------------------------------------------------
    # Win rates
    # ------------------------------------------------------------------
    def _finished_games_for(self, player_id, game_type=None):
        sql = ("SELECT game_id, game_type, player1_id, player2_id, winner_id, start_time "
               "FROM games WHERE status = 'finished' AND (player1_id = ? OR player2_id = ?)")
        params = [player_id, player_id]
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        return self.db.fetch_all(sql, tuple(params))

    def get_win_rate(self, player_id, game_type=None):
        """Win rate of a player over finished battles (0.0 when no battles)."""
        rows = self._finished_games_for(player_id, game_type)
        if not rows:
            return 0.0
        wins = sum(1 for row in rows if row["winner_id"] == player_id)
        return wins / len(rows)

    def get_win_rate_by_period(self, player_id, game_type=None, period_type="weekly"):
        """Return sorted [(period_start date, battles, wins, win_rate)]."""
        rows = self._finished_games_for(player_id, game_type)
        buckets = {}
        for row in rows:
            day = datetime.fromtimestamp(row["start_time"]).date()
            if period_type == "monthly":
                start = day.replace(day=1)
            else:
                start = day - timedelta(days=day.weekday())
            total, wins = buckets.get(start, (0, 0))
            buckets[start] = (total + 1, wins + (1 if row["winner_id"] == player_id else 0))
        result = []
        for start in sorted(buckets):
            total, wins = buckets[start]
            result.append((start, total, wins, wins / total))
        return result

    def _battle_counts(self):
        counts = Counter()
        for row in self.db.fetch_all("SELECT player1_id, player2_id FROM games WHERE status = 'finished'"):
            counts[row["player1_id"]] += 1
            counts[row["player2_id"]] += 1
        return counts

    @staticmethod
    def opponent_level(battle_count):
        if battle_count < 5:
            return "novice"
        if battle_count < 20:
            return "intermediate"
        return "expert"

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return {level: (battles, win_rate)} grouped by opponent experience level."""
        counts = self._battle_counts()
        groups = {}
        for row in self._finished_games_for(player_id, game_type):
            opponent = row["player2_id"] if row["player1_id"] == player_id else row["player1_id"]
            level = self.opponent_level(counts.get(opponent, 0))
            total, wins = groups.get(level, (0, 0))
            groups[level] = (total + 1, wins + (1 if row["winner_id"] == player_id else 0))
        return {level: (total, wins / total) for level, (total, wins) in groups.items()}

    # ------------------------------------------------------------------
    # Sequence pattern mining (contiguous frequent subsequences)
    # ------------------------------------------------------------------
    def get_move_sequence_patterns(self, game_type=None, length_range=(2, 3),
                                   prefix_moves=10, min_support=2, top_n=10):
        """Return [(sequence, support)] of frequent contiguous move sequences in openings."""
        rows = self.db.list_finished_and_ongoing_with_moves()
        support = Counter()
        low, high = length_range
        for row in rows:
            if game_type and row["game_type"] != game_type:
                continue
            tokens = row["move_sequence"].split()[:prefix_moves]
            seen = set()
            for length in range(low, high + 1):
                for i in range(len(tokens) - length + 1):
                    seen.add(" ".join(tokens[i:i + length]))
            support.update(seen)
        patterns = [(seq, count) for seq, count in support.items() if count >= min_support]
        patterns.sort(key=lambda item: (-item[1], item[0]))
        return patterns[:top_n]

    # ------------------------------------------------------------------
    # Opening heatmap
    # ------------------------------------------------------------------
    @staticmethod
    def _cells_from_token(game_type, token):
        """Convert a move token into a list of (row, col) cells."""
        if game_type == "gomoku":
            match = GOMOKU_CELL.match(token)
            if not match:
                return []
            col = "ABCDEFGHIJKLMNO".index(match.group(1).upper())
            return [(int(match.group(2)) - 1, col)]
        cells = []
        for part in (token[0:2], token[2:4]):
            match = XIANGQI_CELL.match(part)
            if match:
                cells.append((int(match.group(2)), "abcdefghi".index(match.group(1).lower())))
        return cells

    def get_opening_heatmap(self, game_type, opening_moves=6):
        """Return an ASCII heatmap string of frequently used opening positions."""
        rows_n, cols_n = GOMOKU_SIZE if game_type == "gomoku" else XIANGQI_SIZE
        counts = Counter()
        for row in self.db.list_finished_and_ongoing_with_moves():
            if row["game_type"] != game_type:
                continue
            for token in row["move_sequence"].split()[:opening_moves]:
                for cell in self._cells_from_token(game_type, token):
                    counts[cell] += 1
        if game_type == "gomoku":
            letters = "ABCDEFGHIJKLMNO"[:cols_n]
            prefix = "   "
            sep = " "
        else:
            letters = "abcdefghi"[:cols_n]
            prefix = "   "
            sep = " "
        peak = max(counts.values(), default=0)
        lines = [f"Opening Heatmap ({game_type})", prefix + sep.join(letters)]
        for r in range(rows_n):
            cells = []
            for c in range(cols_n):
                count = counts.get((r, c), 0)
                if count == 0 or peak == 0:
                    cells.append(".")
                else:
                    index = min(len(HEAT_LEVELS) - 1,
                                int(count / peak * (len(HEAT_LEVELS) - 1)))
                    cells.append(HEAT_LEVELS[index])
            lines.append(f"{r + 1 if game_type == 'gomoku' else r:>2} " + sep.join(cells))
        lines.append(f"Legend: '.' none, '{HEAT_LEVELS[0]}' low ... '{HEAT_LEVELS[-1]}' high, peak={peak}")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # CSV export
    # ------------------------------------------------------------------
    @staticmethod
    def export_csv(path, fields, rows):
        """Write CSV with field description header. fields: [(name, description)]."""
        with open(path, "w", newline="", encoding="utf-8") as handle:
            handle.write("# Field descriptions\n")
            for name, description in fields:
                handle.write(f"# {name}: {description}\n")
            writer = csv.writer(handle)
            writer.writerow([name for name, _ in fields])
            for row in rows:
                writer.writerow(list(row))
        return path
