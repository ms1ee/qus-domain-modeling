"""Data analysis center: activity ranking, win rates, opening patterns, heatmaps and CSV export."""

import csv
import datetime
import re
import time
from collections import Counter, defaultdict

SECONDS_PER_DAY = 86400
HEAT_SCALE = ".:-=+*#%@"
BOARD_DIMENSIONS = {"gomoku": (15, 15), "xiangqi": (10, 9)}


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ------------------------------------------------------------ helpers
    def _names(self):
        return {p["player_id"]: p["name"] for p in self.db.list_players()}

    def _finished_games(self, game_type=None):
        return self.db.list_games(status="finished", game_type=game_type)

    # ------------------------------------------------------ activity ranking
    def get_activity_ranking(self, days=7, now=None):
        """Sliding-window battle frequency ranking. Returns list of (player name, battle count)."""
        now = time.time() if now is None else now
        window_start = now - days * SECONDS_PER_DAY
        counter = Counter()
        for player in self.db.list_players():
            counter[player["player_id"]] += 0
        for game in self.db.list_games():
            start = game["start_time"]
            if start is None or start < window_start or start > now:
                continue
            counter[game["player1_id"]] += 1
            counter[game["player2_id"]] += 1
        names = self._names()
        ranking = sorted(counter.items(), key=lambda kv: (-kv[1], names.get(kv[0], kv[0])))
        return [(names.get(pid, pid), count) for pid, count in ranking]

    # ------------------------------------------------------------- win rates
    def get_win_rate(self, player_id, game_type=None):
        """Win rate of a player over finished games (optionally filtered by game type)."""
        total = 0
        wins = 0
        for game in self._finished_games(game_type):
            if player_id not in (game["player1_id"], game["player2_id"]):
                continue
            total += 1
            if game["winner_id"] == player_id:
                wins += 1
        return wins / total if total else 0.0

    def get_win_rate_by_period(self, game_type=None, period_type="weekly", player_id=None):
        """Win rates per weekly (ISO week) or monthly (YYYY-MM) period."""
        if period_type not in ("weekly", "monthly"):
            raise ValueError("period_type must be 'weekly' or 'monthly'")
        names = self._names()
        stats = defaultdict(lambda: [0, 0])
        for game in self._finished_games(game_type):
            if game["start_time"] is None:
                continue
            moment = datetime.datetime.fromtimestamp(game["start_time"])
            if period_type == "weekly":
                iso_year, iso_week, _ = moment.isocalendar()
                period = f"{iso_year}-W{iso_week:02d}"
            else:
                period = moment.strftime("%Y-%m")
            for pid in (game["player1_id"], game["player2_id"]):
                if player_id is not None and pid != player_id:
                    continue
                stats[(pid, period)][1] += 1
                if game["winner_id"] == pid:
                    stats[(pid, period)][0] += 1
        results = []
        for (pid, period), (wins, total) in stats.items():
            results.append({
                "player_id": pid,
                "player_name": names.get(pid, pid),
                "game_type": game_type or "all",
                "period_type": period_type,
                "period": period,
                "games": total,
                "win_rate": wins / total if total else 0.0,
            })
        results.sort(key=lambda r: (r["period"], r["player_name"]))
        return results

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Win rate of a player against opponents grouped by opponent level.

        Opponent level is derived from the opponent's overall win rate:
        'high' (>= 0.6), 'medium' (>= 0.4), 'low' (< 0.4).
        Returns dict level -> win rate.
        """
        games = self._finished_games(game_type)
        wins = Counter()
        totals = Counter()
        for game in games:
            for pid in (game["player1_id"], game["player2_id"]):
                totals[pid] += 1
                if game["winner_id"] == pid:
                    wins[pid] += 1

        def level_of(pid):
            if totals[pid] == 0:
                return "unrated"
            rate = wins[pid] / totals[pid]
            if rate >= 0.6:
                return "high"
            if rate >= 0.4:
                return "medium"
            return "low"

        stats = defaultdict(lambda: [0, 0])
        for game in games:
            if player_id not in (game["player1_id"], game["player2_id"]):
                continue
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            level = level_of(opponent)
            stats[level][1] += 1
            if game["winner_id"] == player_id:
                stats[level][0] += 1
        return {level: w / t for level, (w, t) in stats.items() if t}

    # ------------------------------------------------------ sequence mining
    def mine_opening_sequences(self, game_type, length=3, max_moves=10, min_support=0.1):
        """Frequent contiguous move sequences in the opening phase.

        A sliding-window sequence mining approach (SPMF-style frequent sequence mining,
        simplified to contiguous patterns) over the first `max_moves` moves of each game.
        Returns list of dicts: sequence, support, frequency.
        """
        tokens_list = []
        for game in self._finished_games(game_type):
            tokens = [t for t in (game["move_sequence"] or "").split(";") if t][:max_moves]
            tokens_list.append(tokens)
        total = len(tokens_list)
        if total == 0:
            return []
        counter = Counter()
        for tokens in tokens_list:
            seen = set()
            for k in range(2, length + 1):
                for i in range(len(tokens) - k + 1):
                    seen.add(" -> ".join(tokens[i:i + k]))
            counter.update(seen)
        results = []
        for sequence, frequency in counter.items():
            support = frequency / total
            if support >= min_support:
                results.append({
                    "sequence": sequence,
                    "support": round(support, 4),
                    "frequency": frequency,
                })
        results.sort(key=lambda r: (-r["frequency"], r["sequence"]))
        return results

    # ------------------------------------------------------------- heatmap
    @staticmethod
    def _destination(game_type, notation):
        text = notation.strip().upper()
        if game_type == "gomoku":
            match = re.fullmatch(r"([A-O])(\d{1,2})", text)
            if not match:
                return None
            col = ord(match.group(1)) - ord("A")
            row = int(match.group(2)) - 1
        else:
            match = re.fullmatch(r"([A-I])(\d)([A-I])(\d)", text)
            if not match:
                return None
            col = ord(match.group(3)) - ord("A")
            row = int(match.group(4))
        rows, cols = BOARD_DIMENSIONS[game_type]
        if 0 <= row < rows and 0 <= col < cols:
            return row, col
        return None

    def build_opening_heatmap(self, game_type, max_moves=10):
        """Build an ASCII heatmap of destination squares in the opening moves."""
        if game_type not in BOARD_DIMENSIONS:
            raise ValueError("unsupported game type")
        rows, cols = BOARD_DIMENSIONS[game_type]
        counts = [[0] * cols for _ in range(rows)]
        games = self._finished_games(game_type)
        for game in games:
            tokens = [t for t in (game["move_sequence"] or "").split(";") if t][:max_moves]
            for token in tokens:
                dest = self._destination(game_type, token)
                if dest is not None:
                    counts[dest[0]][dest[1]] += 1
        peak = max((max(line) for line in counts), default=0) or 1
        lines = [f"Opening Heatmap ({game_type}, first {max_moves} moves, {len(games)} finished games)"]
        if game_type == "gomoku":
            letters = [chr(ord("A") + c) for c in range(cols)]
            lines.append("    " + " ".join(letters))
            for r in range(rows):
                cells = " ".join(_heat_char(counts[r][c], peak) for c in range(cols))
                lines.append(f"{r + 1:>3} {cells}")
        else:
            letters = [chr(ord("A") + c) for c in range(cols)]
            lines.append("    " + " ".join(letters))
            for r in range(rows):
                cells = " ".join(_heat_char(counts[r][c], peak) for c in range(cols))
                lines.append(f"{r:>3} {cells}")
        lines.append(f"Legend: '.'=0  ':'(low) ... '@'(high), peak count={peak if any(any(l) for l in counts) else 0}")
        return "\n".join(lines)

    # ------------------------------------------------------------ CSV export
    def export_csv(self, file_path, game_type=None, days=7, max_moves=10):
        """Export analysis results to CSV with a field description header."""
        names = self._names()
        rows = []
        for name, count in self.get_activity_ranking(days=days):
            rows.append(["activity_ranking", name, f"{days}d", "battle_count", count])
        for pid, name in names.items():
            rows.append(["win_rate", name, "all", "win_rate",
                         round(self.get_win_rate(pid, game_type), 4)])
        for item in self.get_win_rate_by_period(game_type, "weekly"):
            rows.append(["period_win_rate", item["player_name"], item["period"],
                         "win_rate", round(item["win_rate"], 4)])
        for item in self.get_win_rate_by_period(game_type, "monthly"):
            rows.append(["period_win_rate", item["player_name"], item["period"],
                         "win_rate", round(item["win_rate"], 4)])
        for pattern in self.mine_opening_sequences(game_type or "gomoku", max_moves=max_moves) \
                if game_type else []:
            rows.append(["opening_pattern", pattern["sequence"], "opening",
                         "support", pattern["support"]])
        descriptions = [
            "# Field descriptions:",
            "# record_type: activity_ranking | win_rate | period_win_rate | opening_pattern",
            "# name: player name (or move sequence for opening_pattern)",
            "# period: rolling window in days, 'all', ISO week (YYYY-Wnn), month (YYYY-MM) or 'opening'",
            "# metric: battle_count | win_rate | support",
            "# value: numeric result of the metric",
            f"# exported_at: {time.strftime('%Y-%m-%d %H:%M:%S')}",
        ]
        with open(file_path, "w", newline="", encoding="utf-8") as handle:
            for line in descriptions:
                handle.write(line + "\n")
            writer = csv.writer(handle)
            writer.writerow(["record_type", "name", "period", "metric", "value"])
            writer.writerows(rows)
        return file_path


def _heat_char(count, peak):
    if count == 0:
        return "."
    level = 1 + int((count / peak) * (len(HEAT_SCALE) - 2))
    return HEAT_SCALE[min(level, len(HEAT_SCALE) - 1)]
