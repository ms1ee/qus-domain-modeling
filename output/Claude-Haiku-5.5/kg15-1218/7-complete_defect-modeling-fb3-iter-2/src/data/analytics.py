"""Data analysis center: activity ranking, win rates, sequence mining, heatmaps and CSV export."""

import bisect
import csv
import datetime
import time
from dataclasses import dataclass

from data.database import DatabaseManager

DAY_SECONDS = 86400
BOARD_SHAPES = {"gomoku": (15, 15), "xiangqi": (10, 9)}
HEATMAP_NONZERO = ":-=+*#%@"
STRONG_THRESHOLD = 0.6
MEDIUM_THRESHOLD = 0.4


@dataclass
class WinRateStatistic:
    game_type: str
    period: str
    opponent_level: str
    win_rate: float
    battles: int


@dataclass
class MoveSequencePattern:
    sequence: str
    support: int


@dataclass
class OpeningHeatmap:
    game_type: str
    generated_at: float
    ascii_matrix: str


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager):
        if isinstance(db_manager, str):
            db_manager = DatabaseManager(db_manager)
        self.db = db_manager

    # ------------------------------------------------------- activity ranking
    def get_activity_ranking(self, days, now=None):
        """Return [(player name, battle count)] for battles inside a sliding window of `days`.
        Only players with at least one battle in the window are listed. Ties keep
        player creation order."""
        now = time.time() if now is None else now
        window_start = now - days * DAY_SECONDS
        players = self.db.list_players()
        names = {p["player_id"]: p["name"] for p in players}
        timestamps = {p["player_id"]: [] for p in players}
        for game in self.db.list_games():
            for pid in (game["player1_id"], game["player2_id"]):
                if pid in timestamps:
                    timestamps[pid].append(game["start_time"])
        ranking = []
        for order, p in enumerate(players):
            pid = p["player_id"]
            times = sorted(timestamps[pid])
            low = bisect.bisect_left(times, window_start)
            high = bisect.bisect_right(times, now)
            count = high - low
            if count > 0:
                ranking.append((order, names[pid], count))
        ranking.sort(key=lambda item: (-item[2], item[0]))
        return [(name, count) for _, name, count in ranking]

    # --------------------------------------------------------------- win rate
    def _finished_games(self, game_type=None):
        return self.db.list_games(game_type=game_type, status="finished")

    def get_win_rate(self, player_id, game_type=None):
        """Wins divided by all battles the player took part in (of the given type)."""
        played = 0
        wins = 0
        for game in self.db.list_games(game_type=game_type):
            if player_id in (game["player1_id"], game["player2_id"]):
                played += 1
                if game["winner_id"] == player_id:
                    wins += 1
        return wins / played if played else 0.0

    @staticmethod
    def _overall_rates(games):
        stats = {}
        for game in games:
            for pid in (game["player1_id"], game["player2_id"]):
                entry = stats.setdefault(pid, [0, 0])
                entry[0] += 1
                if game["winner_id"] == pid:
                    entry[1] += 1
        return {pid: wins / played for pid, (played, wins) in stats.items() if played}

    @staticmethod
    def _level_of(rate):
        if rate is None:
            return "unrated"
        if rate >= STRONG_THRESHOLD:
            return "strong"
        if rate >= MEDIUM_THRESHOLD:
            return "medium"
        return "weak"

    @staticmethod
    def _period_key(timestamp, period):
        dt = datetime.datetime.fromtimestamp(timestamp)
        if period == "weekly":
            year, week, _ = dt.isocalendar()
            return f"{year}-W{week:02d}"
        return dt.strftime("%Y-%m")

    def get_win_rate_statistics(self, game_type=None, period="monthly",
                                opponent_level=None, player_id=None):
        """Win rate grouped by game type, period (weekly/monthly) and opponent level."""
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        games = self.db.list_games(game_type=game_type)
        rates = self._overall_rates(self.db.list_games())
        aggregate = {}
        for game in games:
            period_key = self._period_key(game["start_time"], period)
            sides = ((game["player1_id"], game["player2_id"]),
                     (game["player2_id"], game["player1_id"]))
            for me, opponent in sides:
                if player_id and me != player_id:
                    continue
                level = self._level_of(rates.get(opponent))
                if opponent_level and level != opponent_level:
                    continue
                key = (game["game_type"], period_key, level)
                entry = aggregate.setdefault(key, [0, 0])
                entry[0] += 1
                if game["winner_id"] == me:
                    entry[1] += 1
        results = []
        for (gt, period_key, level), (battles, wins) in sorted(aggregate.items()):
            results.append(WinRateStatistic(gt, period_key, level, wins / battles, battles))
        return results

    # ------------------------------------------------- sequence mining (PrefixSpan)
    def get_opening_sequences(self, game_type, max_moves=10):
        sequences = []
        for game in self.db.list_games(game_type=game_type):
            tokens = game["move_sequence"].split()
            if tokens:
                sequences.append(tokens[:max_moves])
        return sequences

    def _prefix_span(self, projected, prefix, min_support, max_length, results):
        counts = {}
        for seq, pos in projected:
            seen = set()
            for item in seq[pos:]:
                if item not in seen:
                    seen.add(item)
                    counts[item] = counts.get(item, 0) + 1
        for item in sorted(counts):
            support = counts[item]
            if support < min_support:
                continue
            pattern = prefix + [item]
            results.append((tuple(pattern), support))
            if len(pattern) >= max_length:
                continue
            next_projection = []
            for seq, pos in projected:
                for j in range(pos, len(seq)):
                    if seq[j] == item:
                        next_projection.append((seq, j + 1))
                        break
            self._prefix_span(next_projection, pattern, min_support, max_length, results)

    def mine_frequent_sequences(self, game_type, min_support=2, max_length=3, max_moves=10):
        """Mine frequent (not necessarily contiguous) opening move sequences with PrefixSpan."""
        sequences = self.get_opening_sequences(game_type, max_moves)
        if not sequences:
            return []
        results = []
        self._prefix_span([(seq, 0) for seq in sequences], [],
                          max(1, min_support), max_length, results)
        patterns = [MoveSequencePattern(" ".join(p), support) for p, support in results]
        patterns.sort(key=lambda x: (-x.support, len(x.sequence), x.sequence))
        return patterns

    # ------------------------------------------------------------ heatmap
    @staticmethod
    def _token_cell(game_type, token):
        try:
            if game_type == "gomoku":
                col = ord(token[0].upper()) - ord("A")
                row = int(token[1:]) - 1
            else:
                col = ord(token[2].upper()) - ord("A")
                row = 9 - int(token[3])
        except (ValueError, IndexError):
            return None
        rows, cols = BOARD_SHAPES[game_type]
        if 0 <= row < rows and 0 <= col < cols:
            return row, col
        return None

    def build_opening_heatmap(self, game_type, max_moves=10, generated_at=None):
        rows, cols = BOARD_SHAPES[game_type]
        counts = [[0] * cols for _ in range(rows)]
        for sequence in self.get_opening_sequences(game_type, max_moves):
            for token in sequence:
                cell = self._token_cell(game_type, token)
                if cell:
                    counts[cell[0]][cell[1]] += 1
        matrix = self._render_heatmap(counts, game_type)
        return OpeningHeatmap(game_type, generated_at or time.time(), matrix)

    @staticmethod
    def _render_heatmap(counts, game_type):
        rows = len(counts)
        cols = len(counts[0])
        peak = max((max(line) for line in counts), default=0)
        if game_type == "gomoku":
            labels = [str(r + 1) for r in range(rows)]
        else:
            labels = [str(9 - r) for r in range(rows)]
        width = max(len(label) for label in labels)
        lines = [" " * (width + 1) + " ".join(chr(ord("A") + c) for c in range(cols))]
        for r in range(rows):
            cells = []
            for c in range(cols):
                value = counts[r][c]
                if value == 0 or peak == 0:
                    cells.append(".")
                else:
                    idx = min(len(HEATMAP_NONZERO) - 1,
                              round(value / peak * (len(HEATMAP_NONZERO) - 1)))
                    cells.append(HEATMAP_NONZERO[idx])
            lines.append(f"{labels[r]:>{width}} " + " ".join(cells))
        lines.append(f"Legend: '.' = 0 plays, ':-=+*#%@' = low -> high (peak = {peak})")
        return "\n".join(lines)

    # ------------------------------------------------------------ CSV export
    @staticmethod
    def _write_csv(path, description, header, rows):
        with open(path, "w", newline="", encoding="utf-8-sig") as fh:
            for line in description:
                fh.write(f"# {line}\n")
            writer = csv.writer(fh)
            writer.writerow(header)
            writer.writerows(rows)
        return path

    def export_activity_csv(self, path, days=7):
        ranking = self.get_activity_ranking(days)
        rows = [(rank, name, count, days) for rank, (name, count) in enumerate(ranking, 1)]
        description = [
            "Field description:",
            "rank: position in the activity ranking (1 = most active)",
            "player_name: display name of the player",
            "battle_count: number of battles started within the sliding window",
            f"window_days: length of the sliding window in days ({days})",
        ]
        return self._write_csv(path, description,
                               ["rank", "player_name", "battle_count", "window_days"], rows)

    def export_win_rate_csv(self, path, game_type=None, period="monthly"):
        stats = self.get_win_rate_statistics(game_type=game_type, period=period)
        rows = [(s.game_type, s.period, s.opponent_level, s.battles, f"{s.win_rate:.4f}")
                for s in stats]
        description = [
            "Field description:",
            "game_type: gomoku or xiangqi",
            "period: time bucket (ISO week or year-month)",
            "opponent_level: strong / medium / weak / unrated based on opponent overall win rate",
            "battles: number of player-battle records in this bucket",
            "win_rate: wins divided by battles (0-1)",
        ]
        return self._write_csv(path, description,
                               ["game_type", "period", "opponent_level", "battles", "win_rate"],
                               rows)

    def export_pattern_csv(self, path, game_type, min_support=2, max_length=3):
        patterns = self.mine_frequent_sequences(game_type, min_support, max_length)
        rows = [(i, p.sequence, p.support) for i, p in enumerate(patterns, 1)]
        description = [
            "Field description:",
            f"game_type: {game_type}",
            "rank: ordering by support",
            "sequence: frequent opening move sequence (space separated move tokens)",
            "support: number of battles containing the sequence",
        ]
        return self._write_csv(path, description, ["rank", "sequence", "support"], rows)
