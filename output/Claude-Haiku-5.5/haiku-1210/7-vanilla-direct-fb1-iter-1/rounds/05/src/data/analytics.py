"""Player activity, win-rate, opening-pattern analysis and CSV export."""
import bisect
import csv
import time
from collections import Counter, defaultdict

SECONDS_PER_DAY = 86400
GOMOKU_COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
GOMOKU_SIZE = 15
HEAT_CHARS = " .:-=+*#%@"


def opponent_level(finished_count):
    """Classify an opponent by how many finished battles they have played."""
    if finished_count < 5:
        return "新手"
    if finished_count < 20:
        return "进阶"
    return "高手"


def _prefixspan(prefix, projected, min_support, max_length, results):
    """Recursive PrefixSpan-style mining over projected sequences.

    projected: list of (sequence, start_position) pairs.
    """
    if len(prefix) >= max_length:
        return
    counts = Counter()
    for seq, pos in projected:
        seen = set()
        for item in seq[pos:]:
            if item not in seen:
                seen.add(item)
                counts[item] += 1
    for item in sorted(counts):
        support = counts[item]
        if support < min_support:
            continue
        new_prefix = prefix + (item,)
        results.append((new_prefix, support))
        new_projected = []
        for seq, pos in projected:
            for j in range(pos, len(seq)):
                if seq[j] == item:
                    new_projected.append((seq, j + 1))
                    break
        _prefixspan(new_prefix, new_projected, min_support, max_length, results)


class AnalyticsCenter:
    def __init__(self, db_manager):
        self.db = db_manager

    def _player_names(self):
        return {p["player_id"]: p["name"] for p in self.db.list_players()}

    def _games_of(self, player_id, game_type=None, status="finished"):
        return [
            g for g in self.db.list_games(game_type=game_type, status=status)
            if player_id in (g["player1_id"], g["player2_id"])
        ]

    # ----- activity ------------------------------------------------------
    def get_activity_ranking(self, days=7, now=None):
        """Battle counts per player within the trailing window (sliding window).

        Returns a list of (player name, battle count) for every registered player,
        sorted by count descending. Inactive players appear with a count of 0.
        """
        now = time.time() if now is None else now
        window_start = now - days * SECONDS_PER_DAY
        timeline = defaultdict(list)
        for game in self.db.list_games():
            ts = game["start_time"]
            timeline[game["player1_id"]].append(ts)
            timeline[game["player2_id"]].append(ts)
        ranking = []
        for player in self.db.list_players():
            pid = player["player_id"]
            times = sorted(timeline.get(pid, []))
            index = bisect.bisect_left(times, window_start)
            count = len(times) - index
            ranking.append((player["name"], count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----------------------------------------------------
    def get_win_rate(self, player_id, game_type=None):
        games = self._games_of(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="month", game_type=None):
        if period not in ("week", "month"):
            raise ValueError("period must be 'week' or 'month'")
        fmt = "%Y-W%W" if period == "week" else "%Y-%m"
        buckets = defaultdict(lambda: [0, 0])
        for g in self._games_of(player_id, game_type):
            label = time.strftime(fmt, time.localtime(g["start_time"]))
            buckets[label][0] += 1
            if g["winner_id"] == player_id:
                buckets[label][1] += 1
        return {
            label: wins / played
            for label, (played, wins) in sorted(buckets.items())
            if played
        }

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        finished = self.db.list_games(game_type=game_type, status="finished")
        experience = Counter()
        for g in finished:
            experience[g["player1_id"]] += 1
            experience[g["player2_id"]] += 1
        tally = defaultdict(lambda: [0, 0])
        for g in self._games_of(player_id, game_type):
            opponent = g["player2_id"] if g["player1_id"] == player_id else g["player1_id"]
            level = opponent_level(experience[opponent])
            tally[level][0] += 1
            if g["winner_id"] == player_id:
                tally[level][1] += 1
        return {level: wins / played for level, (played, wins) in tally.items() if played}

    # ----- behaviour mining ----------------------------------------------
    def mine_frequent_patterns(self, game_type="gomoku", opening_length=10,
                               min_support=2, max_length=3):
        """Frequent ordered move subsequences within each game's opening."""
        sequences = []
        for game in self.db.list_games(game_type=game_type):
            tokens = game["move_sequence"].split()[:opening_length]
            if tokens:
                sequences.append(tokens)
        results = []
        _prefixspan((), [(seq, 0) for seq in sequences], min_support, max_length, results)
        results.sort(key=lambda item: (-item[1], len(item[0]), item[0]))
        return results

    @staticmethod
    def _parse_gomoku_token(token):
        text = token.upper()
        if len(text) < 2 or text[0] not in GOMOKU_COLUMN_LETTERS or not text[1:].isdigit():
            return None
        number = int(text[1:])
        if not 1 <= number <= GOMOKU_SIZE:
            return None
        return number - 1, GOMOKU_COLUMN_LETTERS.index(text[0])

    def generate_opening_heatmap(self, game_type="gomoku", opening_length=10):
        """ASCII heatmap of how often each point is used in the opening moves."""
        grid = [[0] * GOMOKU_SIZE for _ in range(GOMOKU_SIZE)]
        games = 0
        for game in self.db.list_games(game_type=game_type):
            tokens = game["move_sequence"].split()[:opening_length]
            if tokens:
                games += 1
            for token in tokens:
                cell = self._parse_gomoku_token(token)
                if cell is not None:
                    grid[cell[0]][cell[1]] += 1
        peak = max(max(row) for row in grid)
        lines = [
            "Opening Heatmap (first %d moves, %d games)" % (opening_length, games),
            "    " + "".join(ch + " " for ch in GOMOKU_COLUMN_LETTERS),
        ]
        for r in range(GOMOKU_SIZE):
            cells = []
            for c in range(GOMOKU_SIZE):
                value = grid[r][c]
                if value == 0 or peak == 0:
                    cells.append(". ")
                else:
                    index = max(1, round(value / peak * (len(HEAT_CHARS) - 1)))
                    cells.append(HEAT_CHARS[index] + " ")
            lines.append("%3d %s" % (r + 1, "".join(cells)))
        lines.append("Legend: '.' none, ' ' lowest ... '@' highest, peak=%d" % peak)
        return "\n".join(lines)

    # ----- export --------------------------------------------------------
    def export_csv(self, path, days=7, game_type=None):
        rows = []
        for name, count in self.get_activity_ranking(days):
            rows.append(("activity_ranking", name, count,
                         "Battles played within the last %d days" % days))
        for player in self.db.list_players():
            rate = self.get_win_rate(player["player_id"], game_type)
            rows.append(("win_rate", player["name"], "%.4f" % rate,
                         "Win rate (wins / finished battles, 0-1)"))
        for pattern, support in self.mine_frequent_patterns():
            rows.append(("opening_pattern", " ".join(pattern), support,
                         "Frequent opening move sequence (support = number of games)"))
        with open(path, "w", newline="", encoding="utf-8") as handle:
            handle.write("# Battle data analysis export\n")
            handle.write("# Field descriptions:\n")
            handle.write("# section: analysis category (activity_ranking / win_rate / opening_pattern)\n")
            handle.write("# key: player name or move pattern\n")
            handle.write("# value: battle count, win rate (0-1) or pattern support\n")
            handle.write("# description: meaning of this record\n")
            writer = csv.writer(handle)
            writer.writerow(["section", "key", "value", "description"])
            writer.writerows(rows)
        return len(rows)
