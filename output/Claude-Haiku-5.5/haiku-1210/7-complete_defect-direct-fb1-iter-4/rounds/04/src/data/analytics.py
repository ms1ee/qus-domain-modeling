"""Data analysis centre: activity ranking, win rates, opening pattern mining and CSV export."""

import bisect
import csv
import datetime
import math
import re
import time
from collections import Counter, defaultdict

SECONDS_PER_DAY = 86400
OPENING_MOVE_LIMIT = 10
GOMOKU_SIZE = 15
HEATMAP_LEVELS = " .:-=+*#%@"
GOMOKU_MOVE_PATTERN = re.compile(r"^([A-O])(\d{1,2})$")
PERIODS = ("weekly", "monthly")
OPPONENT_LEVELS = (
    ("新手(0-4场)", 0, 4),
    ("进阶(5-19场)", 5, 19),
    ("高手(20场及以上)", 20, None),
)


class AnalyticsCenter:
    """Computes statistics from the battle records stored in the database."""

    def __init__(self, db_manager):
        self.db = db_manager

    def _names(self):
        return {p["player_id"]: p["name"] for p in self.db.list_players()}

    def _games_of(self, player_id, game_type=None, finished_only=True):
        status = "finished" if finished_only else None
        games = self.db.list_games(status=status, game_type=game_type)
        return [g for g in games if player_id in (g["player1_id"], g["player2_id"])]

    # ----- player activity -----
    def get_activity_ranking(self, days=7, now=None):
        """Return [(player name, battle count)] sorted by battle count in the last `days` days.

        A sliding time window is applied to each player's sorted battle timestamps
        (similar to the Frequency dimension of RFM analysis). All registered players are
        included (zero counts too); unregistered IDs found in battle records are included
        with a fallback label.
        """
        now = time.time() if now is None else now
        window_start = now - days * SECONDS_PER_DAY
        names = self._names()
        timestamps = defaultdict(list)
        for game in self.db.list_games():
            for pid in {game["player1_id"], game["player2_id"]}:
                timestamps[pid].append(game["start_time"])
        all_ids = set(names) | set(timestamps)
        ranking = []
        for pid in all_ids:
            name = names.get(pid, "player_%s" % pid)
            stamps = sorted(timestamps.get(pid, []))
            count = bisect.bisect_right(stamps, now) - bisect.bisect_left(stamps, window_start)
            ranking.append((name, count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----
    def get_win_rate(self, player_id, game_type=None):
        games = self._games_of(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Return [(period label, total games, wins, win rate)] sorted by period."""
        if period not in PERIODS:
            raise ValueError("period must be 'weekly' or 'monthly'")
        buckets = defaultdict(lambda: [0, 0])
        for game in self._games_of(player_id, game_type):
            moment = game["end_time"] or game["start_time"]
            when = datetime.datetime.fromtimestamp(int(moment))
            label = when.strftime("%G-W%V") if period == "weekly" else when.strftime("%Y-%m")
            buckets[label][0] += 1
            if game["winner_id"] == player_id:
                buckets[label][1] += 1
        result = []
        for label, (total, wins) in sorted(buckets.items()):
            result.append((label, total, wins, wins / total if total else 0.0))
        return result

    @staticmethod
    def _level_label(battle_count):
        for label, low, high in OPPONENT_LEVELS:
            if battle_count >= low and (high is None or battle_count <= high):
                return label
        return OPPONENT_LEVELS[-1][0]

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return [(opponent level label, total games, wins, win rate)].

        Opponent level is derived from the opponent's total number of battles.
        """
        counts = Counter()
        for game in self.db.list_games():
            counts[game["player1_id"]] += 1
            counts[game["player2_id"]] += 1
        stats = {label: [0, 0] for label, _, _ in OPPONENT_LEVELS}
        for game in self._games_of(player_id, game_type):
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            label = self._level_label(counts[opponent])
            stats[label][0] += 1
            if game["winner_id"] == player_id:
                stats[label][1] += 1
        result = []
        for label, (total, wins) in stats.items():
            result.append((label, total, wins, wins / total if total else 0.0))
        return result

    # ----- behaviour analysis -----
    def _opening_sequences(self, game_type="gomoku"):
        sequences = []
        for game in self.db.list_games(game_type=game_type):
            tokens = [t for t in game["move_sequence"].split(",") if t]
            if tokens:
                sequences.append(tokens[:OPENING_MOVE_LIMIT])
        return sequences

    @staticmethod
    def _mine_patterns(sequences, min_support, max_length):
        """PrefixSpan-style sequential pattern mining over the opening move sequences."""
        results = {}

        def mine(prefix, projected):
            if len(prefix) >= max_length:
                return
            next_projection = defaultdict(list)
            for seq_index, pos in projected:
                sequence = sequences[seq_index]
                first_seen = {}
                for j in range(pos, len(sequence)):
                    item = sequence[j]
                    if item not in first_seen:
                        first_seen[item] = j
                for item, j in first_seen.items():
                    next_projection[item].append((seq_index, j + 1))
            for item, projection in next_projection.items():
                support = len(projection)
                if support >= min_support:
                    new_prefix = prefix + (item,)
                    results[new_prefix] = support
                    mine(new_prefix, projection)

        mine((), [(i, 0) for i in range(len(sequences))])
        return results

    def get_opening_patterns(self, game_type="gomoku", min_support=2, max_length=3, top_n=10):
        """Return [(pattern tuple, support)] of high-frequency opening move sequences."""
        sequences = self._opening_sequences(game_type)
        if not sequences:
            return []
        mined = self._mine_patterns(sequences, min_support, max_length)
        ranked = sorted(mined.items(), key=lambda item: (-len(item[0]), -item[1], item[0]))
        multi = [item for item in ranked if len(item[0]) >= 2]
        return multi[:top_n] if multi else ranked[:top_n]

    def get_opening_heatmap(self, game_type="gomoku"):
        """Return a 15x15 grid of how often each intersection was played in the opening."""
        grid = [[0] * GOMOKU_SIZE for _ in range(GOMOKU_SIZE)]
        for tokens in self._opening_sequences(game_type):
            for token in tokens:
                match = GOMOKU_MOVE_PATTERN.match(token)
                if not match:
                    continue
                col = ord(match.group(1)) - ord("A")
                row = int(match.group(2)) - 1
                if 0 <= row < GOMOKU_SIZE and 0 <= col < GOMOKU_SIZE:
                    grid[row][col] += 1
        return grid

    @staticmethod
    def _heat_char(value, peak):
        if value <= 0 or peak <= 0:
            return " "
        levels = len(HEATMAP_LEVELS) - 1
        index = max(1, min(levels, math.ceil(value * levels / peak)))
        return HEATMAP_LEVELS[index]

    def render_opening_heatmap(self, game_type="gomoku"):
        """Return an ASCII heatmap of the opening move distribution."""
        grid = self.get_opening_heatmap(game_type)
        peak = max((v for row in grid for v in row), default=0)
        lines = [
            "开局热力图（前%d手落子频次）" % OPENING_MOVE_LIMIT,
            "图例: ' '=未出现  '.'(低) ... '@'(高)  峰值=%d" % peak,
            "   " + " ".join(chr(ord("A") + c) for c in range(GOMOKU_SIZE)),
        ]
        for r, row in enumerate(grid):
            cells = " ".join(self._heat_char(v, peak) for v in row)
            lines.append("%2d %s" % (r + 1, cells))
        return "\n".join(lines)

    # ----- CSV export -----
    def export_csv(self, path, title, descriptions, columns, rows):
        """Write a CSV file with a field description header followed by data rows."""
        with open(path, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)
            writer.writerow(["# " + title])
            for field, text in descriptions:
                writer.writerow(["# 字段说明", field, text])
            writer.writerow(columns)
            writer.writerows(rows)
        return len(rows)

    def export_activity_csv(self, path, days=7):
        ranking = self.get_activity_ranking(days=days)
        rows = [(idx, name, count) for idx, (name, count) in enumerate(ranking, 1)]
        return self.export_csv(
            path,
            "近%d日对战频次排行" % days,
            [("rank", "排名"), ("player_name", "玩家名称"), ("battle_count", "对战场次")],
            ["rank", "player_name", "battle_count"],
            rows,
        )

    def export_win_rate_csv(self, path, game_type=None):
        rows = []
        for player in self.db.list_players():
            pid = player["player_id"]
            games = self._games_of(pid, game_type)
            wins = sum(1 for g in games if g["winner_id"] == pid)
            rate = wins / len(games) if games else 0.0
            rows.append((pid, player["name"], game_type or "all", len(games), wins, "%.4f" % rate))
        return self.export_csv(
            path,
            "玩家胜率统计",
            [
                ("player_id", "玩家编号"),
                ("player_name", "玩家名称"),
                ("game_type", "游戏类型(all为全部)"),
                ("finished_games", "已结束对局数"),
                ("wins", "胜场"),
                ("win_rate", "胜率(0-1)"),
            ],
            ["player_id", "player_name", "game_type", "finished_games", "wins", "win_rate"],
            rows,
        )

    def export_opening_csv(self, path, game_type="gomoku", min_support=2):
        patterns = self.get_opening_patterns(game_type, min_support=min_support)
        rows = [(" -> ".join(pattern), len(pattern), support) for pattern, support in patterns]
        return self.export_csv(
            path,
            "开局高频移动序列（%s）" % game_type,
            [
                ("pattern", "移动序列"),
                ("length", "序列长度"),
                ("support", "出现的对局数（支持度）"),
            ],
            ["pattern", "length", "support"],
            rows,
        )
