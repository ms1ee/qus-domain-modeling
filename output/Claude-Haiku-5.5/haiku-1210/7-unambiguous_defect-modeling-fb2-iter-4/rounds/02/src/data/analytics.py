"""Data analysis center: activity ranking, win rates, sequence mining, heatmap, export."""
import bisect
import csv
import datetime
import os
import re
import time
from collections import Counter, defaultdict

SECONDS_PER_DAY = 86400
BOARD_DIMENSIONS = {"gomoku": (15, 15), "xiangqi": (10, 9)}
HEAT_RAMP = ":-=+*#%@"


class AnalyticsCenter:
    """Analysis over stored battle data."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ----------------------------------------------------------- helpers
    def _player_names(self):
        return {p["player_id"]: p["name"] for p in self.db.list_players()}

    @staticmethod
    def _is_completed(game):
        return game["status"] == "finished" or game["end_time"] is not None

    def _completed_games(self, game_type=None):
        return [g for g in self.db.list_games(game_type=game_type) if self._is_completed(g)]

    def _finished_games_for(self, player_id, game_type=None):
        games = self._completed_games(game_type)
        return [g for g in games if player_id in (g["player1_id"], g["player2_id"])]

    @staticmethod
    def _opponent_level_from_count(count):
        if count < 5:
            return "beginner"
        if count < 20:
            return "intermediate"
        return "advanced"

    # -------------------------------------------------------- activity ranking
    def get_activity_ranking(self, days=7, now=None):
        """Sliding-window battle frequency ranking (RFM Frequency style).

        Returns a list of (player name, battle count) for players with at least one
        battle started within [now - days, now], sorted by count descending.
        """
        if days <= 0:
            raise ValueError("days must be positive")
        now = time.time() if now is None else now
        window_start = now - days * SECONDS_PER_DAY

        starts = defaultdict(list)
        for game in self.db.list_games():
            for pid in (game["player1_id"], game["player2_id"]):
                starts[pid].append(game["start_time"])

        names = self._player_names()
        ranking = []
        for pid, times in starts.items():
            times.sort()
            upper = bisect.bisect_right(times, now)
            lower = bisect.bisect_left(times, window_start)
            count = upper - lower
            if count > 0:
                ranking.append((names.get(pid, pid), count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ---------------------------------------------------------------- win rate
    def get_win_rate(self, player_id, game_type=None):
        games = self._finished_games_for(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period_type, game_type=None):
        """Returns a list of (period label, win rate, total games)."""
        if period_type not in ("weekly", "monthly"):
            raise ValueError("period_type must be 'weekly' or 'monthly'")
        buckets = defaultdict(lambda: [0, 0])
        for g in self._finished_games_for(player_id, game_type):
            when = datetime.datetime.fromtimestamp(g["start_time"])
            if period_type == "weekly":
                label = when.strftime("%G-W%V")
            else:
                label = when.strftime("%Y-%m")
            buckets[label][1] += 1
            if g["winner_id"] == player_id:
                buckets[label][0] += 1
        result = []
        for label in sorted(buckets):
            wins, total = buckets[label]
            result.append((label, wins / total, total))
        return result

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Returns {level: (win rate, total games)}.

        Opponent level is derived from the opponent's number of completed games:
        beginner (<5), intermediate (<20), advanced (>=20).
        """
        finished_counts = Counter()
        for g in self._completed_games():
            finished_counts[g["player1_id"]] += 1
            finished_counts[g["player2_id"]] += 1

        buckets = defaultdict(lambda: [0, 0])
        for g in self._finished_games_for(player_id, game_type):
            opponent = g["player2_id"] if g["player1_id"] == player_id else g["player1_id"]
            level = self._opponent_level_from_count(finished_counts[opponent])
            buckets[level][1] += 1
            if g["winner_id"] == player_id:
                buckets[level][0] += 1
        return {lvl: (wins / total, total) for lvl, (wins, total) in buckets.items() if total}

    # ------------------------------------------------------- sequence mining
    def get_frequent_sequences(self, game_type, min_support=2, length=3, opening_moves=10):
        """Mines high-frequency contiguous move subsequences (SPMF-style support counting).

        Support = number of games in which the sequence appears within the opening moves.
        Returns a list of (sequence, support) sorted by support descending.
        """
        counter = Counter()
        for g in self.db.list_games(game_type=game_type):
            moves = (g["move_sequence"] or "").split()[:opening_moves]
            seen = set()
            for n in range(2, max(2, length) + 1):
                for i in range(len(moves) - n + 1):
                    seen.add(" ".join(moves[i:i + n]))
            counter.update(seen)
        result = [(seq, sup) for seq, sup in counter.items() if sup >= min_support]
        result.sort(key=lambda item: (-item[1], item[0]))
        return result

    # ------------------------------------------------------------- heatmap
    @staticmethod
    def _token_target(game_type, token):
        if game_type == "gomoku":
            m = re.fullmatch(r"([A-Oa-o])(\d{1,2})", token)
            if not m:
                return None
            return int(m.group(2)) - 1, ord(m.group(1).upper()) - ord("A")
        m = re.fullmatch(r"[a-iA-I]\d([a-iA-I])(\d)", token)
        if not m:
            return None
        return int(m.group(2)), ord(m.group(1).lower()) - ord("a")

    def build_opening_heatmap(self, game_type, opening_moves=6):
        """Returns an ASCII heatmap of destination squares used in the opening moves."""
        if game_type not in BOARD_DIMENSIONS:
            raise ValueError("unknown game type")
        rows, cols = BOARD_DIMENSIONS[game_type]
        counts = [[0] * cols for _ in range(rows)]
        for g in self.db.list_games(game_type=game_type):
            for token in (g["move_sequence"] or "").split()[:opening_moves]:
                target = self._token_target(game_type, token)
                if target is None:
                    continue
                r, c = target
                if 0 <= r < rows and 0 <= c < cols:
                    counts[r][c] += 1
        peak = max((v for row in counts for v in row), default=0)

        if game_type == "gomoku":
            col_labels = [chr(ord("A") + c) for c in range(cols)]
            row_labels = [str(r + 1) for r in range(rows)]
        else:
            col_labels = [chr(ord("a") + c) for c in range(cols)]
            row_labels = [str(r) for r in range(rows)]

        lines = ["Opening Heatmap - " + ("五子棋" if game_type == "gomoku" else "中国象棋")]
        lines.append("   " + "".join(f"{lbl} " for lbl in col_labels))
        for r in range(rows):
            cells = []
            for c in range(cols):
                v = counts[r][c]
                if v == 0:
                    cells.append(". ")
                else:
                    idx = min(len(HEAT_RAMP) - 1, (v - 1) * len(HEAT_RAMP) // max(peak, 1))
                    cells.append(HEAT_RAMP[idx] + " ")
            lines.append(f"{row_labels[r]:>2} " + "".join(cells))
        lines.append(f"Legend: '.' none, '{HEAT_RAMP}' low->high, peak={peak}")
        return "\n".join(lines)

    # --------------------------------------------------------------- export
    def export_analysis_csv(self, file_path, days=7, now=None):
        """Exports analysis results to CSV; each section carries description header lines."""
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        names = self._player_names()
        with open(file_path, "w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.writer(fh)

            writer.writerow(["# SECTION: player_activity"])
            writer.writerow([f"# DESCRIPTION: rank = position by battle count; "
                             f"battle_count = battles started in the last {days} days (sliding window)"])
            writer.writerow(["rank", "player_name", "battle_count"])
            for rank, (name, count) in enumerate(self.get_activity_ranking(days, now), 1):
                writer.writerow([rank, name, count])
            writer.writerow([])

            writer.writerow(["# SECTION: win_rate"])
            writer.writerow(["# DESCRIPTION: win_rate = wins / completed games; game_type 'all' means every game type; "
                             "finished_games = number of completed games used"])
            writer.writerow(["player_name", "game_type", "win_rate", "finished_games"])
            for pid, name in names.items():
                for gt in (None, "gomoku", "xiangqi"):
                    total = len(self._finished_games_for(pid, gt))
                    writer.writerow([name, gt or "all", f"{self.get_win_rate(pid, gt):.4f}", total])
            writer.writerow([])

            writer.writerow(["# SECTION: move_sequence_patterns"])
            writer.writerow(["# DESCRIPTION: sequence = contiguous opening move subsequence; "
                             "support = number of games containing it"])
            writer.writerow(["sequence", "support", "game_type"])
            for gt in ("gomoku", "xiangqi"):
                for seq, support in self.get_frequent_sequences(gt):
                    writer.writerow([seq, support, gt])
        return file_path
