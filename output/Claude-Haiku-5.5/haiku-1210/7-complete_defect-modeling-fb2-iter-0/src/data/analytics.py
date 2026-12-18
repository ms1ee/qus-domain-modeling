"""Analytics center: activity ranking, win rates, sequence mining and opening heatmaps."""
import bisect
import string
import time
from collections import Counter, defaultdict
from datetime import datetime

SECONDS_PER_DAY = 86400
RANKING_BOUNDARY_GRACE_SECONDS = 60
OPENING_MOVE_LIMIT = 10
PATTERN_MIN_SUPPORT = 2
PATTERN_MAX_LENGTH = 3
HEATMAP_RAMP = " .:-=+*#%@"
BOARD_SHAPES = {"gomoku": (15, 15), "xiangqi": (10, 9)}
GAME_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}


def _count_in_window(sorted_times, window_start, window_end):
    """Sliding window count over sorted timestamps: [window_start, window_end]."""
    left = bisect.bisect_left(sorted_times, window_start)
    right = bisect.bisect_right(sorted_times, window_end)
    return right - left


def mine_frequent_sequences(sequences, min_support=PATTERN_MIN_SUPPORT,
                            max_length=PATTERN_MAX_LENGTH):
    """PrefixSpan-style sequential pattern mining (SPMF-like).

    Returns a list of (pattern_tuple, support) sorted by support descending.
    Patterns of length >= 2 are reported.
    """
    results = {}

    def grow(prefix, projected):
        candidates = defaultdict(list)
        for seq_index, start in projected:
            seq = sequences[seq_index]
            first_pos = {}
            for pos in range(start, len(seq)):
                item = seq[pos]
                if item not in first_pos:
                    first_pos[item] = pos
            for item, pos in first_pos.items():
                candidates[item].append((seq_index, pos + 1))
        for item, proj in candidates.items():
            support = len({idx for idx, _ in proj})
            if support < min_support:
                continue
            pattern = prefix + (item,)
            if len(pattern) >= 2:
                results[pattern] = support
            if len(pattern) < max_length:
                grow(pattern, proj)

    grow((), [(i, 0) for i in range(len(sequences))])
    return sorted(results.items(), key=lambda kv: (-kv[1], -len(kv[0]), kv[0]))


def cell_from_coordinate(game_type, coordinate):
    """Maps a stored move coordinate to a (row, col) board cell, or None."""
    if game_type == "gomoku":
        text = coordinate.strip()
        if len(text) < 2 or not text[0].isalpha() or not text[1:].isdigit():
            return None
        col = ord(text[0].upper()) - ord("A")
        row = int(text[1:]) - 1
        rows, cols = BOARD_SHAPES["gomoku"]
    else:
        text = coordinate.split(">")[-1].strip().lower()
        if len(text) < 2 or not text[0].isalpha() or not text[1:].isdigit():
            return None
        col = ord(text[0]) - ord("a")
        row = int(text[1:])
        rows, cols = BOARD_SHAPES["xiangqi"]
    if 0 <= row < rows and 0 <= col < cols:
        return row, col
    return None


def _heat_char(count, peak):
    if count == 0 or peak == 0:
        return " "
    index = 1 + (count * (len(HEATMAP_RAMP) - 2)) // peak
    return HEATMAP_RAMP[min(index, len(HEATMAP_RAMP) - 1)]


def render_heatmap(game_type, grid):
    """Renders a count grid as an ASCII heatmap."""
    rows = len(grid)
    cols = len(grid[0])
    peak = max(max(line) for line in grid)
    if game_type == "gomoku":
        header_labels = [string.ascii_uppercase[c] for c in range(cols)]
        row_labels = [str(r + 1) for r in range(rows)]
    else:
        header_labels = [string.ascii_lowercase[c] for c in range(cols)]
        row_labels = [str(r) for r in range(rows)]
    width = max(len(label) for label in row_labels)
    lines = [f"开局热力图 [{GAME_LABELS.get(game_type, game_type)}] "
             f"统计每局前 {OPENING_MOVE_LIMIT} 手落点"]
    lines.append(" " * (width + 1) + "".join(f"{h:<2}" for h in header_labels).rstrip())
    for r in range(rows):
        cells = "".join(_heat_char(grid[r][c], peak) * 2 for c in range(cols))
        lines.append(f"{row_labels[r]:>{width}} {cells}")
    lines.append(f"图例: 空白=0次, '.' 至 '@' 次数递增 (峰值 {peak} 次)")
    return "\n".join(lines)


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ----- activity -----
    def get_activity_ranking(self, days):
        """Returns [(player name, battle count)] for battles in the last `days` days.

        Only players with at least one battle in the window are listed.
        """
        if days <= 0:
            raise ValueError("days must be positive")
        now = time.time()
        window_start = now - days * SECONDS_PER_DAY - RANKING_BOUNDARY_GRACE_SECONDS
        start_times = defaultdict(list)
        for game in self.db.list_games():
            for pid in {game["player1_id"], game["player2_id"]}:
                start_times[pid].append(game["start_time"])
        names = {p["player_id"]: p["name"] for p in self.db.list_players()}
        ranking = []
        for pid, times in start_times.items():
            times.sort()
            count = _count_in_window(times, window_start, now)
            if count > 0:
                ranking.append((names.get(pid, pid), count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----
    def _games(self, game_type=None):
        return self.db.list_games(game_type=game_type)

    @staticmethod
    def _wins_and_total(player_id, games):
        wins = 0
        total = 0
        for game in games:
            if player_id in (game["player1_id"], game["player2_id"]):
                total += 1
                if game["winner_id"] == player_id:
                    wins += 1
        return wins, total

    def get_win_rate(self, player_id, game_type=None):
        wins, total = self._wins_and_total(player_id, self._games(game_type))
        return wins / total if total else 0.0

    @staticmethod
    def _period_label(timestamp, period_type):
        moment = datetime.fromtimestamp(timestamp)
        if period_type in ("weekly", "week"):
            year, week, _ = moment.isocalendar()
            return f"{year}-W{week:02d}"
        if period_type in ("monthly", "month"):
            return moment.strftime("%Y-%m")
        raise ValueError(f"unknown period type: {period_type}")

    def get_win_rate_by_period(self, player_id, period_type="weekly", game_type=None):
        buckets = defaultdict(list)
        for game in self._games(game_type):
            if player_id in (game["player1_id"], game["player2_id"]):
                label = self._period_label(game["start_time"], period_type)
                buckets[label].append(game)
        results = []
        for label in sorted(buckets):
            wins, total = self._wins_and_total(player_id, buckets[label])
            results.append({"periodType": period_type, "periodLabel": label,
                            "wins": wins, "total": total,
                            "winRate": wins / total if total else 0.0})
        return results

    @staticmethod
    def _opponent_level(battle_count):
        if battle_count >= 10:
            return "high"
        if battle_count >= 5:
            return "medium"
        return "low"

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        experience = Counter()
        for game in self._games():
            experience[game["player1_id"]] += 1
            experience[game["player2_id"]] += 1
        result = {level: {"wins": 0, "total": 0} for level in ("high", "medium", "low")}
        for game in self._games(game_type):
            p1, p2 = game["player1_id"], game["player2_id"]
            if player_id not in (p1, p2):
                continue
            opponent = p2 if player_id == p1 else p1
            level = self._opponent_level(experience[opponent])
            result[level]["total"] += 1
            if game["winner_id"] == player_id:
                result[level]["wins"] += 1
        for level, data in result.items():
            data["winRate"] = data["wins"] / data["total"] if data["total"] else 0.0
        return result

    def get_win_rate_statistics(self, player_id):
        """Flat WinRateStatistic-style records across game types, periods and opponent levels."""
        statistics = []
        for label, game_type in (("all", None), ("gomoku", "gomoku"), ("xiangqi", "xiangqi")):
            for period in ("weekly", "monthly"):
                for row in self.get_win_rate_by_period(player_id, period, game_type):
                    statistics.append({
                        "statisticId": f"{player_id}-{label}-{period}-{row['periodLabel']}",
                        "gameType": label,
                        "periodType": period,
                        "periodLabel": row["periodLabel"],
                        "opponentLevel": "all",
                        "wins": row["wins"],
                        "total": row["total"],
                        "winRate": row["winRate"],
                    })
            for level, data in self.get_win_rate_by_opponent_level(player_id, game_type).items():
                statistics.append({
                    "statisticId": f"{player_id}-{label}-all-{level}",
                    "gameType": label,
                    "periodType": "all",
                    "periodLabel": "all",
                    "opponentLevel": level,
                    "wins": data["wins"],
                    "total": data["total"],
                    "winRate": data["winRate"],
                })
        return statistics

    # ----- opening analysis -----
    def get_opening_sequences(self, game_type, limit=OPENING_MOVE_LIMIT):
        sequences = []
        for game in self.db.list_games(game_type=game_type):
            moves = self.db.get_moves(game["game_id"])
            coords = [coordinate for _, _, coordinate in moves[:limit]]
            if coords:
                sequences.append(coords)
        return sequences

    def mine_move_sequences(self, game_type, min_support=PATTERN_MIN_SUPPORT,
                            max_length=PATTERN_MAX_LENGTH):
        return mine_frequent_sequences(self.get_opening_sequences(game_type),
                                       min_support, max_length)

    def build_opening_heatmap(self, game_type):
        if game_type not in BOARD_SHAPES:
            raise ValueError(f"unsupported game type: {game_type}")
        rows, cols = BOARD_SHAPES[game_type]
        grid = [[0] * cols for _ in range(rows)]
        for sequence in self.get_opening_sequences(game_type):
            for coordinate in sequence:
                cell = cell_from_coordinate(game_type, coordinate)
                if cell is not None:
                    grid[cell[0]][cell[1]] += 1
        return {"gameType": game_type, "asciiContent": render_heatmap(game_type, grid)}
