"""Analytics: activity ranking, win rates, sequence mining, heatmaps and CSV export."""

import bisect
import csv
import time
from collections import defaultdict

from data.database import STATUS_FINISHED

SECONDS_PER_DAY = 86400
SHADE_LEVELS = ":-=+*#%@"
EMPTY_CELL = "."
GOMOKU_COLUMNS = "ABCDEFGHIJKLMNO"
GOMOKU_ROWS = tuple(range(1, 16))
XIANGQI_COLUMNS = "ABCDEFGHI"
XIANGQI_ROWS = tuple(range(0, 10))


def _prefix_span(sequences, min_support, max_length):
    """PrefixSpan-style sequential pattern mining (pseudo-projection).

    Returns dict: pattern tuple -> support (number of sequences containing it).
    """
    results = {}

    def mine(prefix, projections):
        support_count = {}
        first_positions = {}
        for seq_index, start in projections:
            sequence = sequences[seq_index]
            seen = set()
            for j in range(start, len(sequence)):
                item = sequence[j]
                if item in seen:
                    continue
                seen.add(item)
                support_count[item] = support_count.get(item, 0) + 1
                first_positions.setdefault(item, []).append((seq_index, j + 1))
        for item, count in support_count.items():
            if count < min_support:
                continue
            pattern = prefix + (item,)
            results[pattern] = count
            if len(pattern) < max_length:
                mine(pattern, first_positions[item])

    if sequences:
        mine((), [(i, 0) for i in range(len(sequences))])
    return results


class OpeningHeatmap:
    """Counts of every move played across games, with an ASCII renderer."""

    def __init__(self, game_type, counts, generated_at=None):
        self.game_type = game_type
        self.counts = dict(counts)
        self.max_count = max(self.counts.values(), default=0)
        self.generated_at = generated_at if generated_at is not None else time.time()

    def _shade(self, count):
        if count <= 0:
            return EMPTY_CELL
        index = int((count - 1) * len(SHADE_LEVELS) / self.max_count)
        return SHADE_LEVELS[min(index, len(SHADE_LEVELS) - 1)]

    def render_ascii(self):
        if self.game_type == "gomoku":
            columns, rows = GOMOKU_COLUMNS, GOMOKU_ROWS
        else:
            columns, rows = XIANGQI_COLUMNS, XIANGQI_ROWS
        lines = [
            f"Opening Heatmap [{self.game_type}]  max count = {self.max_count}",
            "    " + " ".join(columns),
        ]
        for row in rows:
            cells = [self._shade(self.counts.get(f"{col}{row}", 0)) for col in columns]
            lines.append(f"{row:>3} " + " ".join(cells))
        lines.append(f"Legend: '{EMPTY_CELL}' = 0, '{SHADE_LEVELS}' = low -> high")
        return "\n".join(lines)


class AnalyticsCenter:
    ACTIVITY_WINDOW_DAYS = 7
    OPPONENT_LEVELS = ((5, "novice"), (20, "intermediate"))
    OPPONENT_TOP_LEVEL = "expert"

    def __init__(self, db_manager):
        self.db_manager = db_manager

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    def _names(self):
        return {r["player_id"]: r["name"] for r in self.db_manager.list_player_rows()}

    def _resolve_player_id(self, identifier):
        """Accept a player_id; if it is unknown but matches a player name, use that ID."""
        rows = self.db_manager.list_player_rows()
        for row in rows:
            if row["player_id"] == identifier:
                return identifier
        for row in rows:
            if row["name"] == identifier:
                return row["player_id"]
        return identifier

    def _all_games(self, game_type=None):
        return [
            g for g in self.db_manager.list_games()
            if game_type is None or g["game_type"] == game_type
        ]

    def _finished_games(self, game_type=None):
        return [g for g in self._all_games(game_type) if g["status"] == STATUS_FINISHED]

    def _player_games(self, player_id, game_type=None):
        return [
            g for g in self._finished_games(game_type)
            if player_id in (g["player1_id"], g["player2_id"])
        ]

    def _player_battles(self, player_id, game_type=None):
        return [
            g for g in self._all_games(game_type)
            if player_id in (g["player1_id"], g["player2_id"])
        ]

    @staticmethod
    def _opponent_id(game, player_id):
        return game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]

    # ------------------------------------------------------------------
    # activity ranking (sliding window over battle start times)
    # ------------------------------------------------------------------
    def get_activity_ranking(self, days=ACTIVITY_WINDOW_DAYS, now=None):
        """Return list of (player name, battle count) within the last `days` days."""
        now = time.time() if now is None else now
        cutoff = now - days * SECONDS_PER_DAY
        names = self._names()
        timestamps = defaultdict(list)
        for game in self.db_manager.list_games():
            for pid in (game["player1_id"], game["player2_id"]):
                timestamps[pid].append(game["start_time"])
        ranking = []
        for pid, times in timestamps.items():
            times.sort()
            count = len(times) - bisect.bisect_left(times, cutoff)
            if count > 0:
                ranking.append((names.get(pid, pid), count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ------------------------------------------------------------------
    # win rates
    # ------------------------------------------------------------------
    def get_win_rate(self, player_id, game_type=None):
        """Wins divided by all recorded battles of the player (unfinished battles are non-wins)."""
        pid = self._resolve_player_id(player_id)
        battles = self._player_battles(pid, game_type)
        if not battles:
            return 0.0
        wins = sum(1 for g in battles if g["winner_id"] == pid)
        return wins / len(battles)

    def get_win_rate_by_period(self, player_id, period_type="weekly", game_type=None):
        pid = self._resolve_player_id(player_id)
        if period_type == "weekly":
            pattern = "%G-W%V"
        elif period_type == "monthly":
            pattern = "%Y-%m"
        else:
            raise ValueError("period_type must be 'weekly' or 'monthly'")
        totals, wins = defaultdict(int), defaultdict(int)
        for game in self._player_games(pid, game_type):
            key = time.strftime(pattern, time.localtime(game["start_time"]))
            totals[key] += 1
            if game["winner_id"] == pid:
                wins[key] += 1
        return {k: wins[k] / totals[k] for k in sorted(totals)}

    def _opponent_level(self, opponent_id, game_type=None):
        battles = len(self._player_games(opponent_id, game_type))
        for limit, label in self.OPPONENT_LEVELS:
            if battles < limit:
                return label
        return self.OPPONENT_TOP_LEVEL

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return dict level -> win rate. Levels are based on opponent's finished battle count:
        novice (<5), intermediate (5-19), expert (>=20)."""
        pid = self._resolve_player_id(player_id)
        totals, wins = defaultdict(int), defaultdict(int)
        for game in self._player_games(pid, game_type):
            level = self._opponent_level(self._opponent_id(game, pid), game_type)
            totals[level] += 1
            if game["winner_id"] == pid:
                wins[level] += 1
        return {k: wins[k] / totals[k] for k in totals}

    # ------------------------------------------------------------------
    # sequence pattern mining and opening heatmap
    # ------------------------------------------------------------------
    def mine_move_sequences(self, game_type=None, min_support=2, max_length=3, opening_moves=10):
        """Mine frequent (not necessarily contiguous) move sequences in openings.

        Returns list of (sequence string, support count) with length >= 2,
        sorted by support descending.
        """
        sequences = []
        for game in self._finished_games(game_type):
            moves = game["move_sequence"].split()
            if opening_moves:
                moves = moves[:opening_moves]
            if moves:
                sequences.append(moves)
        patterns = _prefix_span(sequences, min_support, max_length)
        result = [(" ".join(p), s) for p, s in patterns.items() if len(p) >= 2]
        result.sort(key=lambda item: (-item[1], -len(item[0].split()), item[0]))
        return result

    def build_opening_heatmap(self, game_type, opening_moves=None):
        if game_type not in ("gomoku", "xiangqi"):
            raise ValueError("game_type must be 'gomoku' or 'xiangqi'")
        counts = defaultdict(int)
        for game in self._finished_games(game_type):
            moves = game["move_sequence"].split()
            if opening_moves:
                moves = moves[:opening_moves]
            for coord in moves:
                counts[coord] += 1
        return OpeningHeatmap(game_type, counts, time.time())

    # ------------------------------------------------------------------
    # CSV export
    # ------------------------------------------------------------------
    def export_csv(self, file_path, game_type=None):
        generated = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
        rows = []
        for name, count in self.get_activity_ranking(self.ACTIVITY_WINDOW_DAYS):
            rows.append(("activity_ranking_7d", name, count,
                         "number of battles in the last 7 days"))
        for row in self.db_manager.list_player_rows():
            rate = self.get_win_rate(row["player_id"], game_type)
            rows.append(("win_rate", row["name"], f"{rate:.4f}",
                         "win rate (wins / recorded battles)"))
            for period in ("weekly", "monthly"):
                for key, value in self.get_win_rate_by_period(
                        row["player_id"], period, game_type).items():
                    rows.append((f"win_rate_{period}", f"{row['name']}|{key}",
                                 f"{value:.4f}", f"{period} win rate"))
            for level, value in self.get_win_rate_by_opponent_level(
                    row["player_id"], game_type).items():
                rows.append(("win_rate_opponent_level", f"{row['name']}|{level}",
                             f"{value:.4f}", "win rate against opponent level"))
        for pattern, support in self.mine_move_sequences(game_type):
            rows.append(("sequence_pattern", pattern, support,
                         "number of games containing this opening move sequence"))
        if game_type in ("gomoku", "xiangqi"):
            heat = self.build_opening_heatmap(game_type)
            for coord, count in sorted(heat.counts.items()):
                rows.append(("opening_heatmap", coord, count,
                             "times this coordinate was played in openings"))

        with open(file_path, "w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(["# Board Game Battle Analysis Export"])
            writer.writerow(["# exported_at", generated])
            writer.writerow(["# FIELD DESCRIPTIONS"])
            writer.writerow(["# section: analysis category"])
            writer.writerow(["# key: player name, period, level, sequence or coordinate"])
            writer.writerow(["# value: metric value (count, rate or support)"])
            writer.writerow(["# description: meaning of the metric"])
            writer.writerow(["section", "key", "value", "description"])
            for row in rows:
                writer.writerow(row)
        return file_path
