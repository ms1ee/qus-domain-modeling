"""Analytics center: activity ranking, win rates, sequence mining, heatmap and CSV export."""
import bisect
import collections
import csv
import os
import re
import time

SECONDS_PER_DAY = 86400
_COORD_RE = re.compile(r"([A-Oa-o])(\d{1,2})")
_SHADES = " .:-=+*#%@"


def prefixspan(sequences, min_support=2, max_length=3):
    """Mine frequent sequential patterns with a PrefixSpan-style projection algorithm.

    Returns a dict mapping pattern tuple -> support (number of sequences containing it).
    """
    results = {}

    def mine(prefix, projections):
        if len(prefix) >= max_length:
            return
        candidates = collections.OrderedDict()
        for seq_index, position in projections:
            seq = sequences[seq_index]
            seen = set()
            for j in range(position, len(seq)):
                item = seq[j]
                if item in seen:
                    continue
                seen.add(item)
                candidates.setdefault(item, []).append((seq_index, j + 1))
        for item, projected in candidates.items():
            support = len({seq_index for seq_index, _ in projected})
            if support >= min_support:
                new_prefix = prefix + [item]
                results[tuple(new_prefix)] = support
                mine(new_prefix, projected)

    mine([], [(index, 0) for index in range(len(sequences))])
    return results


def _normalize_player_id(player_id):
    return getattr(player_id, "player_id", player_id)


def _normalize_game_type(game_type):
    if game_type is None:
        return None
    game_type = str(game_type).strip().lower()
    return game_type or None


class AnalyticsCenter:
    """Computes statistics over the stored battle records."""

    LEVEL_STRONG = 0.6
    LEVEL_MEDIUM = 0.4

    def __init__(self, db_manager):
        self.db_manager = db_manager

    # ----- activity -----
    def get_activity_ranking(self, days):
        """Rank players by battles started within the last `days` days (sliding window).

        Only players with at least one battle in the window are listed.
        Ties are ordered by registration order (player_id).
        """
        if days <= 0:
            raise ValueError("days 必须为正整数")
        now = time.time()
        window_start = now - days * SECONDS_PER_DAY
        names = {p["player_id"]: p["name"] for p in self.db_manager.list_players()}
        timestamps = collections.defaultdict(list)
        for row in self.db_manager.query("SELECT player1_id, player2_id, start_time FROM games"):
            timestamps[row["player1_id"]].append(row["start_time"])
            timestamps[row["player2_id"]].append(row["start_time"])
        ranking = []
        for player_id, times in timestamps.items():
            if player_id not in names:
                continue
            times.sort()
            low = bisect.bisect_left(times, window_start)
            high = bisect.bisect_right(times, now)
            count = high - low
            if count > 0:
                ranking.append((player_id, names[player_id], count))
        ranking.sort(key=lambda item: (-item[2], item[0]))
        return [(name, count) for _, name, count in ranking]

    # ----- win rates -----
    def _player_games(self, player_id, game_type=None):
        player_id = _normalize_player_id(player_id)
        game_type = _normalize_game_type(game_type)
        sql = ("SELECT * FROM games WHERE (status = 'finished' OR winner_id IS NOT NULL) "
               "AND (player1_id = ? OR player2_id = ?)")
        params = [player_id, player_id]
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        sql += " ORDER BY start_time"
        return self.db_manager.query(sql, tuple(params))

    def get_win_rate(self, player_id, game_type=None):
        player_id = _normalize_player_id(player_id)
        games = self._player_games(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for game in games if game["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly"):
        """Return {period_key: win_rate} for 'weekly' or 'monthly' periods."""
        player_id = _normalize_player_id(player_id)
        formats = {"weekly": "%Y-W%W", "monthly": "%Y-%m"}
        if period not in formats:
            raise ValueError("period 必须是 weekly 或 monthly")
        stats = {}
        for game in self._player_games(player_id):
            key = time.strftime(formats[period], time.localtime(game["start_time"]))
            wins, total = stats.get(key, (0, 0))
            won = 1 if game["winner_id"] == player_id else 0
            stats[key] = (wins + won, total + 1)
        return {key: wins / total for key, (wins, total) in sorted(stats.items())}

    def _level(self, rate):
        if rate >= self.LEVEL_STRONG:
            return "strong"
        if rate >= self.LEVEL_MEDIUM:
            return "medium"
        return "weak"

    def get_win_rate_by_opponent_level(self, player_id):
        """Win rate against opponents grouped by opponent level (strong/medium/weak).

        Opponent level is derived from the opponent's overall win rate.
        """
        player_id = _normalize_player_id(player_id)
        stats = {"strong": [0, 0], "medium": [0, 0], "weak": [0, 0]}
        cache = {}
        for game in self._player_games(player_id):
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            if opponent not in cache:
                cache[opponent] = self.get_win_rate(opponent)
            level = self._level(cache[opponent])
            stats[level][1] += 1
            if game["winner_id"] == player_id:
                stats[level][0] += 1
        return {level: wins / total for level, (wins, total) in stats.items() if total}

    # ----- behaviour analysis -----
    def get_opening_sequences(self, game_type="gomoku", opening_moves=10, min_support=2, max_length=3):
        """Mine frequent opening move sequences. Returns list of (pattern tuple, support)."""
        sequences = []
        for game in self.db_manager.get_finished_games(_normalize_game_type(game_type)):
            moves = game["move_sequence"].split()[:opening_moves]
            if moves:
                sequences.append(moves)
        patterns = prefixspan(sequences, min_support=min_support, max_length=max_length)
        return sorted(patterns.items(), key=lambda kv: (-kv[1], -len(kv[0]), kv[0]))

    def get_opening_heatmap(self, game_type="gomoku", opening_moves=10, size=15):
        """Count how often each board cell is used within the opening moves."""
        matrix = [[0] * size for _ in range(size)]
        for game in self.db_manager.get_finished_games(_normalize_game_type(game_type)):
            for token in game["move_sequence"].split()[:opening_moves]:
                match = _COORD_RE.fullmatch(token)
                if not match:
                    continue
                col = ord(match.group(1).upper()) - ord("A")
                row = int(match.group(2)) - 1
                if 0 <= row < size and 0 <= col < size:
                    matrix[row][col] += 1
        return matrix

    @staticmethod
    def _shade(value, peak):
        if value <= 0 or peak <= 0:
            return _SHADES[0]
        index = 1 + int((value / peak) * (len(_SHADES) - 2))
        return _SHADES[min(index, len(_SHADES) - 1)]

    def render_heatmap_ascii(self, matrix):
        size = len(matrix)
        peak = max((max(row) for row in matrix), default=0)
        lines = ["Opening Heatmap (ASCII)"]
        lines.append("    " + "".join(f"{chr(ord('A') + c):<2}" for c in range(size)))
        for r, row in enumerate(matrix):
            cells = "".join(self._shade(value, peak) * 2 for value in row)
            lines.append(f"{r + 1:>3} {cells}")
        lines.append(f"Legend: '{_SHADES[0]}' = 0 ... '{_SHADES[-1]}' = {peak} (max count)")
        return "\n".join(lines)

    # ----- export -----
    @staticmethod
    def _ensure_dir(path):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)

    def export_activity_csv(self, path, days=7):
        ranking = self.get_activity_ranking(days)
        self._ensure_dir(path)
        with open(path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow([
                "# description",
                f"rank: position in ranking; player_name: player name; "
                f"battle_count: battles started in the last {days} days (sliding window)",
            ])
            writer.writerow(["rank", "player_name", "battle_count"])
            for index, (name, count) in enumerate(ranking, start=1):
                writer.writerow([index, name, count])
        return path

    def export_win_rate_csv(self, path):
        self._ensure_dir(path)
        with open(path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow([
                "# description",
                "player_id: player identifier; player_name: player name; game_type: all/gomoku/xiangqi; "
                "finished_games: completed battles; win_rate: wins divided by finished battles",
            ])
            writer.writerow(["player_id", "player_name", "game_type", "finished_games", "win_rate"])
            for player in self.db_manager.list_players():
                for game_type in (None, "gomoku", "xiangqi"):
                    games = self._player_games(player["player_id"], game_type)
                    writer.writerow([
                        player["player_id"],
                        player["name"],
                        game_type or "all",
                        len(games),
                        f"{self.get_win_rate(player['player_id'], game_type):.4f}",
                    ])
        return path
