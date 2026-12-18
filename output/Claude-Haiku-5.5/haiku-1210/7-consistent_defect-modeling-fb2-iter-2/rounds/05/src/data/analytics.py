"""Data analysis center: activity ranking, win rates, sequence mining, heatmaps and CSV export."""
import bisect
import csv
import os
import time
from collections import Counter, defaultdict
from datetime import datetime

SECONDS_PER_DAY = 86400
HEATMAP_LEVELS = ":-=+*#%@"
HEATMAP_EMPTY = "."
BOARD_SPECS = {
    "gomoku": {"rows": 15, "cols": 15, "letters": "ABCDEFGHIJKLMNO", "row_base": 1},
    "xiangqi": {"rows": 10, "cols": 9, "letters": "abcdefghi", "row_base": 0},
}


def _raw_id(value):
    """Accept either a raw player identifier or a Player-like object exposing player_id."""
    return getattr(value, "player_id", value)


def _same_id(a, b):
    """Compare player identifiers tolerant of int/str representation differences."""
    a, b = _raw_id(a), _raw_id(b)
    if a is None or b is None:
        return False
    return a == b or str(a) == str(b)


class AnalyticsCenter:
    """Computes statistics over the battle records stored in the database."""

    def __init__(self, db_manager):
        self.db = db_manager
        self.analysis_date = None

    # ----- activity ranking (sliding window) -----
    def get_activity_ranking(self, days, now=None):
        """Return [(player name, battle count)] for every registered player.
        Counts are battles started within a sliding window of `days` days ending at the
        reference time (the latest recorded battle, or the current time when there are none).
        Sorted by count descending, ties by registration order."""
        games = self.db.list_games()
        if now is None:
            if games:
                now = max(game["start_time"] for game in games)
            else:
                now = time.time()
        window_start = now - days * SECONDS_PER_DAY
        players = self.db.list_players()
        timestamps = defaultdict(list)
        for game in games:
            for pid in (game["player1_id"], game["player2_id"]):
                timestamps[str(pid)].append(game["start_time"])
        ranking = []
        for index, row in enumerate(players):
            pid = str(row["player_id"])
            stamps = sorted(timestamps.get(pid, []))
            # Sliding window: count timestamps inside [window_start, now].
            count = bisect.bisect_right(stamps, now) - bisect.bisect_left(stamps, window_start)
            ranking.append((-count, index, row["name"]))
        ranking.sort()
        self.analysis_date = now
        return [(name, -neg_count) for neg_count, _, name in ranking]

    # ----- win rates -----
    def _player_games(self, player_id, game_type=None):
        """All recorded battles of the player (finished or not) for the given game type."""
        return [
            game
            for game in self.db.list_games(game_type=game_type)
            if _same_id(player_id, game["player1_id"]) or _same_id(player_id, game["player2_id"])
        ]

    def get_win_rate(self, player_id, game_type=None):
        games = self._player_games(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for game in games if _same_id(game["winner_id"], player_id))
        return wins / len(games)

    @staticmethod
    def _period_key(timestamp, period):
        moment = datetime.fromtimestamp(timestamp)
        if period == "weekly":
            year, week, _ = moment.isocalendar()
            return f"{year}-W{week:02d}"
        if period == "monthly":
            return f"{moment.year}-{moment.month:02d}"
        raise ValueError("period must be 'weekly' or 'monthly'")

    def get_win_rate_by_period(self, player_id, game_type=None, period="weekly"):
        buckets = defaultdict(lambda: [0, 0])  # [wins, total]
        for game in self._player_games(player_id, game_type):
            key = self._period_key(game["start_time"], period)
            buckets[key][1] += 1
            if _same_id(game["winner_id"], player_id):
                buckets[key][0] += 1
        return {key: wins / total for key, (wins, total) in sorted(buckets.items())}

    @staticmethod
    def _opponent_level(rate, games_count):
        if games_count == 0:
            return "unrated"
        if rate >= 0.6:
            return "high"
        if rate >= 0.4:
            return "medium"
        return "low"

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Win rate of the player grouped by opponent level (high/medium/low/unrated)."""
        stats = defaultdict(lambda: [0, 0])  # level -> [wins, total]
        level_cache = {}
        for game in self._player_games(player_id, game_type):
            if _same_id(game["player1_id"], player_id):
                opponent = game["player2_id"]
            else:
                opponent = game["player1_id"]
            key = str(opponent)
            if key not in level_cache:
                opp_games = self._player_games(opponent, game_type)
                opp_wins = sum(1 for g in opp_games if _same_id(g["winner_id"], opponent))
                rate = opp_wins / len(opp_games) if opp_games else 0.0
                level_cache[key] = self._opponent_level(rate, len(opp_games))
            level = level_cache[key]
            stats[level][1] += 1
            if _same_id(game["winner_id"], player_id):
                stats[level][0] += 1
        return {level: wins / total for level, (wins, total) in stats.items()}

    # ----- sequence pattern mining (PrefixSpan-style, SPMF inspired) -----
    @staticmethod
    def _prefixspan(sequences, min_support, max_length):
        results = []

        def mine(prefix, projected):
            if len(prefix) >= max_length:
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
                    candidates.setdefault(item, {})
                    if seq_index not in candidates[item]:
                        candidates[item][seq_index] = j + 1
            for item, occurrences in candidates.items():
                if len(occurrences) < min_support:
                    continue
                new_prefix = prefix + [item]
                results.append((tuple(new_prefix), len(occurrences)))
                mine(new_prefix, list(occurrences.items()))

        mine([], [(index, 0) for index in range(len(sequences))])
        return results

    def mine_sequence_patterns(self, game_type, min_support=2, max_length=3, top_n=20):
        """Return [(pattern string, support)] of frequent move sequences (length >= 2)."""
        sequences = []
        for game in self.db.list_games(game_type=game_type):
            tokens = game["move_sequence"].split()
            if tokens:
                sequences.append(tokens)
        raw = self._prefixspan(sequences, min_support, max_length)
        patterns = [(" -> ".join(seq), support) for seq, support in raw if len(seq) >= 2]
        patterns.sort(key=lambda item: (-item[1], item[0]))
        return patterns[:top_n]

    # ----- opening heatmap -----
    @staticmethod
    def _normalize_token(game_type, token):
        if game_type == "gomoku":
            return token.upper()
        # Xiangqi tokens look like "b7b4": the destination square is the last two characters.
        return token[2:].lower() if len(token) >= 4 else ""

    @staticmethod
    def _coord_to_index(game_type, coord):
        spec = BOARD_SPECS[game_type]
        if len(coord) < 2 or coord[0] not in spec["letters"] or not coord[1:].isdigit():
            return None
        row = int(coord[1:]) - spec["row_base"]
        col = spec["letters"].index(coord[0])
        if 0 <= row < spec["rows"] and 0 <= col < spec["cols"]:
            return row, col
        return None

    def build_opening_heatmap(self, game_type):
        """Count how many times each coordinate was played across all recorded games."""
        if game_type not in BOARD_SPECS:
            raise ValueError("game_type must be 'gomoku' or 'xiangqi'")
        counts = Counter()
        for game in self.db.list_games(game_type=game_type):
            for token in game["move_sequence"].split():
                coord = self._normalize_token(game_type, token)
                if self._coord_to_index(game_type, coord) is not None:
                    counts[coord] += 1
        return counts

    def render_heatmap(self, game_type):
        """Return an ASCII heatmap of play counts for every board coordinate."""
        spec = BOARD_SPECS[game_type]
        counts = self.build_opening_heatmap(game_type)
        maximum = max(counts.values(), default=0)
        total = sum(counts.values())
        lines = [f"Opening Heatmap ({game_type}), total plays: {total}"]
        lines.append("   " + "".join(letter + " " for letter in spec["letters"]))
        for row in range(spec["rows"]):
            label = row + spec["row_base"]
            cells = []
            for letter in spec["letters"]:
                count = counts.get(f"{letter}{label}", 0)
                if count == 0:
                    cells.append(HEATMAP_EMPTY + " ")
                else:
                    index = min(len(HEATMAP_LEVELS) - 1,
                                int((count - 1) * len(HEATMAP_LEVELS) / max(maximum, 1)))
                    cells.append(HEATMAP_LEVELS[index] + " ")
            lines.append(f"{label:>2} " + "".join(cells))
        lines.append("Legend: '.' = never played, ':' (low) ... '@' (highest frequency)")
        return "\n".join(lines)

    # ----- CSV export -----
    def _write_csv(self, file_path, description_lines, columns, rows):
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        exported_at = time.time()
        with open(file_path, "w", newline="", encoding="utf-8") as handle:
            for line in description_lines:
                handle.write(f"# {line}\n")
            writer = csv.writer(handle)
            writer.writerow(columns)
            writer.writerows(rows)
        return {
            "filePath": file_path,
            "headerDescription": " | ".join(description_lines),
            "exportedAt": exported_at,
        }

    def export_activity_ranking_csv(self, file_path, days=7):
        ranking = self.get_activity_ranking(days)
        description = [
            "Field description:",
            "rank: position in the activity ranking (1 = most active)",
            "player_name: display name of the player",
            f"battle_count: number of battles started in the last {days} days (sliding window)",
        ]
        rows = [(index, name, count) for index, (name, count) in enumerate(ranking, start=1)]
        return self._write_csv(file_path, description, ["rank", "player_name", "battle_count"], rows)

    def export_win_rate_csv(self, file_path, player_id, game_type=None, period="weekly"):
        by_period = self.get_win_rate_by_period(player_id, game_type, period)
        by_level = self.get_win_rate_by_opponent_level(player_id, game_type)
        description = [
            "Field description:",
            "category: 'period' or 'opponent_level'",
            "key: period label (weekly ISO week or monthly YYYY-MM) or opponent level",
            "win_rate: wins divided by recorded battles in that group (0.0 - 1.0)",
        ]
        rows = [("period", key, round(value, 4)) for key, value in by_period.items()]
        rows += [("opponent_level", key, round(value, 4)) for key, value in by_level.items()]
        return self._write_csv(file_path, description, ["category", "key", "win_rate"], rows)

    def export_patterns_csv(self, file_path, game_type, min_support=2, max_length=3):
        patterns = self.mine_sequence_patterns(game_type, min_support, max_length, top_n=1000)
        description = [
            "Field description:",
            "sequence: frequent move sequence, moves joined by ' -> '",
            "frequency: number of games in which the sequence occurs (support)",
        ]
        return self._write_csv(file_path, description, ["sequence", "frequency"], patterns)

    def export_heatmap_csv(self, file_path, game_type):
        counts = self.build_opening_heatmap(game_type)
        spec = BOARD_SPECS[game_type]
        description = [
            "Field description:",
            "coordinate: board coordinate (column letter + row label)",
            "play_count: number of times the coordinate was played in recorded games",
        ]
        rows = []
        for row in range(spec["rows"]):
            label = row + spec["row_base"]
            for letter in spec["letters"]:
                coord = f"{letter}{label}"
                rows.append((coord, counts.get(coord, 0)))
        return self._write_csv(file_path, description, ["coordinate", "play_count"], rows)
