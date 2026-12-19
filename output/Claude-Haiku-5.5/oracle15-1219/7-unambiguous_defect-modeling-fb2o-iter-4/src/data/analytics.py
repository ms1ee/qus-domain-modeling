"""Data analysis center: activity ranking, win rates, sequence mining, heatmaps and CSV export."""

import csv
import datetime
import time
from collections import Counter, deque

from game.notation import (
    GOMOKU_COLUMNS,
    GOMOKU_SIZE,
    gomoku_parse,
    xiangqi_parse_move,
)

DAY_SECONDS = 86400
GAME_TYPES = ("gomoku", "xiangqi")
IN_PROGRESS = "in_progress"
PERIODS = ("weekly", "monthly")
HEAT_SCALE = ":-=+*#%@"
XIANGQI_COLUMN_LABELS = "abcdefghi"


def _as_id(value):
    """Accept either a raw player ID or a Player-like object."""
    if value is None:
        return None
    if hasattr(value, "player_id"):
        return value.player_id
    return str(value)


class AnalyticsCenter:
    """Computes statistics over the stored battle records."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ----- helpers -----

    def _games(self, game_type=None, completed_only=False):
        clauses, params = [], []
        if game_type is not None:
            clauses.append("game_type = ?")
            params.append(game_type)
        if completed_only:
            clauses.append("status != ?")
            params.append(IN_PROGRESS)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        return self.db.fetch_all(
            "SELECT * FROM games" + where + " ORDER BY start_time ASC, game_id ASC", params
        )

    @staticmethod
    def _board_dimensions(game_type):
        if game_type == "gomoku":
            return GOMOKU_SIZE, GOMOKU_SIZE
        return 10, 9

    @staticmethod
    def _cell_for_token(game_type, token):
        if game_type == "gomoku":
            return gomoku_parse(token)
        parsed = xiangqi_parse_move(token)
        if parsed is None:
            return None
        return parsed[2], parsed[3]

    @staticmethod
    def _heat_char(count, peak):
        if count <= 0 or peak <= 0:
            return "."
        index = (count * len(HEAT_SCALE) - 1) // peak
        return HEAT_SCALE[max(0, min(index, len(HEAT_SCALE) - 1))]

    def _player_names(self):
        return {p["player_id"]: p["name"] for p in self.db.list_players()}

    # ----- activity -----

    def get_activity_ranking(self, days, now=None):
        """Sliding-window ranking of battle counts per player over the last `days` days.

        The window is anchored to the most recent battle timestamp in the records
        (falling back to the current time when no battles exist), so the ranking
        reflects the recorded data rather than the moment of the query.
        Returns a list of (player name, battle count) sorted by count descending.
        """
        games = self._games()
        if now is None:
            starts = [g["start_time"] for g in games if g["start_time"] is not None]
            now = max(starts) if starts else time.time()
        cutoff = now - float(days) * DAY_SECONDS
        window = deque()
        counts = Counter()
        for game in games:
            start = game["start_time"]
            if start is None or start < cutoff or start > now:
                continue
            window.append(game)
            counts[game["player1_id"]] += 1
            counts[game["player2_id"]] += 1
            while window and window[0]["start_time"] < cutoff:
                expired = window.popleft()
                counts[expired["player1_id"]] -= 1
                counts[expired["player2_id"]] -= 1
        names = self._player_names()
        ids = set(names.keys()) | set(counts.keys())
        ranking = [(names.get(pid, pid), counts.get(pid, 0)) for pid in ids]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----

    def get_win_rate(self, player_id, game_type=None):
        pid = _as_id(player_id)
        played = 0
        wins = 0
        for game in self._games(game_type=game_type):
            if pid not in (game["player1_id"], game["player2_id"]):
                continue
            played += 1
            if game["winner_id"] == pid:
                wins += 1
        return wins / played if played else 0.0

    def get_win_rate_statistics(self, period="weekly", game_type=None):
        """Win rates grouped by game type, period (weekly/monthly) and opponent level."""
        if period not in PERIODS:
            raise ValueError(f"unsupported period: {period}")
        levels = {p["player_id"]: p["level"] for p in self.db.list_players()}
        aggregate = {}
        for game in self._games(game_type=game_type):
            if game["start_time"] is None:
                continue
            moment = datetime.datetime.fromtimestamp(game["start_time"])
            if period == "weekly":
                period_key = moment.strftime("%G-W%V")
            else:
                period_key = moment.strftime("%Y-%m")
            for me, opponent in ((game["player1_id"], game["player2_id"]),
                                 (game["player2_id"], game["player1_id"])):
                key = (game["game_type"], period_key, levels.get(opponent, 1))
                entry = aggregate.setdefault(key, [0, 0])
                entry[1] += 1
                if game["winner_id"] == me:
                    entry[0] += 1
        results = []
        for key in sorted(aggregate):
            wins, total = aggregate[key]
            results.append({
                "gameType": key[0],
                "period": key[1],
                "opponentLevel": key[2],
                "winRate": round(wins / total, 4),
                "games": total,
            })
        return results

    # ----- sequence mining -----

    def get_opening_sequences(self, game_type, opening_moves=10):
        sequences = []
        for game in self._games(game_type=game_type, completed_only=True):
            tokens = (game["key_move_sequence"] or "").split()
            if tokens:
                sequences.append(tuple(tokens[:opening_moves]))
        return sequences

    @classmethod
    def _prefixspan(cls, sequences, min_support, max_length, prefix, results):
        counts = Counter()
        for seq in sequences:
            counts.update(set(seq))
        for item in sorted(counts):
            support = counts[item]
            if support < min_support:
                continue
            pattern = prefix + [item]
            results.append((tuple(pattern), support))
            if len(pattern) >= max_length:
                continue
            projected = []
            for seq in sequences:
                if item in seq:
                    index = seq.index(item)
                    suffix = seq[index + 1:]
                    if suffix:
                        projected.append(suffix)
            if projected:
                cls._prefixspan(projected, min_support, max_length, pattern, results)

    def mine_sequence_patterns(self, game_type, min_support=2, max_length=3,
                               opening_moves=10, limit=20):
        """PrefixSpan-style frequent sequence mining over opening moves."""
        sequences = [list(seq) for seq in self.get_opening_sequences(game_type, opening_moves)]
        if not sequences:
            return []
        results = []
        self._prefixspan(sequences, min_support, max_length, [], results)
        results.sort(key=lambda item: (-item[1], len(item[0]), item[0]))
        return [(" -> ".join(pattern), support) for pattern, support in results[:limit]]

    # ----- heatmap -----

    def generate_opening_heatmap(self, game_type, opening_moves=10):
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        rows, cols = self._board_dimensions(game_type)
        counts = [[0] * cols for _ in range(rows)]
        sequences = self.get_opening_sequences(game_type, opening_moves)
        for seq in sequences:
            for token in seq:
                cell = self._cell_for_token(game_type, token)
                if cell is None:
                    continue
                r, c = cell
                if 0 <= r < rows and 0 <= c < cols:
                    counts[r][c] += 1
        peak = max((max(line) for line in counts), default=0)
        if game_type == "gomoku":
            labels = GOMOKU_COLUMNS[:cols]
        else:
            labels = XIANGQI_COLUMN_LABELS[:cols]
        lines = [
            f"Opening Heatmap [{game_type}] first {opening_moves} moves, {len(sequences)} games",
            "    " + " ".join(labels),
        ]
        for r in range(rows):
            label = f"{r + 1:>3} " if game_type == "gomoku" else f"{r:>3} "
            chars = [self._heat_char(counts[r][c], peak) for c in range(cols)]
            lines.append(label + " ".join(chars))
        lines.append(f"Legend: '.' = 0, ':' (low) ... '@' (peak = {peak})")
        return "\n".join(lines)

    # ----- export -----

    def export_csv(self, path, game_type=None, period="weekly"):
        types = [game_type] if game_type else list(GAME_TYPES)
        with open(path, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)
            writer.writerow(["# Section: ACTIVITY_RANKING (sliding window of 7 days)"])
            writer.writerow(["# Field description: player_name = display name; battle_count = battles in window"])
            writer.writerow(["player_name", "battle_count"])
            for name, count in self.get_activity_ranking(7):
                writer.writerow([name, count])
            writer.writerow([])

            writer.writerow(["# Section: WIN_RATE"])
            writer.writerow(["# Field description: game_type; period; opponent_level; win_rate (0-1); games (participations)"])
            writer.writerow(["game_type", "period", "opponent_level", "win_rate", "games"])
            for item in self.get_win_rate_statistics(period, game_type):
                writer.writerow([item["gameType"], item["period"], item["opponentLevel"],
                                 item["winRate"], item["games"]])
            writer.writerow([])

            writer.writerow(["# Section: HIGH_FREQUENCY_SEQUENCES"])
            writer.writerow(["# Field description: game_type; pattern (moves joined by ' -> '); support (games containing pattern)"])
            writer.writerow(["game_type", "pattern", "support"])
            for gt in types:
                for pattern, support in self.mine_sequence_patterns(gt):
                    writer.writerow([gt, pattern, support])
        return path
