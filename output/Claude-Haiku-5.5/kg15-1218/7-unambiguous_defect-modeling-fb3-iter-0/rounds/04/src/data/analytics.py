"""Data analysis center: activity ranking, win rates, opening heatmap, CSV export."""

import bisect
import csv
import os
import re
import time
from collections import Counter, defaultdict

SECONDS_PER_DAY = 86400
GOMOKU_SIZE = 15
HEAT_LEVELS = ":-=+*#%@"
COORD_PATTERN = re.compile(r"^([A-O])(\d{1,2})$")
LEVEL_STRONG = 0.6
LEVEL_MEDIUM = 0.4


def _player_id(value):
    """Accept a player ID string or a Player-like object and return the ID."""
    if value is None:
        return None
    if hasattr(value, "player_id"):
        return value.player_id
    return value


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ----- activity -----
    @staticmethod
    def sliding_window_count(sorted_times, window_start, window_end):
        """Number of timestamps inside [window_start, window_end] using binary search."""
        left = bisect.bisect_left(sorted_times, window_start)
        right = bisect.bisect_right(sorted_times, window_end)
        return right - left

    def get_activity_ranking(self, days=7):
        """Return [(player name, battle count)] for the sliding window of `days` days.

        Players are ordered by battle count (descending); ties keep creation order.
        """
        now = time.time()
        window_start = now - days * SECONDS_PER_DAY
        times = defaultdict(list)
        for game in self.db.list_games():
            for pid in (game["player1_id"], game["player2_id"]):
                times[pid].append(game["start_time"])
        for values in times.values():
            values.sort()
        ranking = []
        for player in self.db.list_players():
            count = self.sliding_window_count(
                times.get(player["player_id"], []), window_start, now
            )
            ranking.append((player["name"], count))
        ranking.sort(key=lambda item: -item[1])
        return ranking

    # ----- win rate -----
    def _games(self, game_type=None):
        """All battles (finished or not), optionally filtered by game type."""
        return [
            game
            for game in self.db.list_games()
            if game_type is None or game["game_type"] == game_type
        ]

    def get_win_rate(self, player_id, game_type=None):
        pid = _player_id(player_id)
        games = [
            game
            for game in self._games(game_type)
            if pid in (game["player1_id"], game["player2_id"])
        ]
        if not games:
            return 0.0
        wins = sum(1 for game in games if game["winner_id"] == pid)
        return wins / len(games)

    @staticmethod
    def _opponent_levels(games):
        """Classify every player by overall win rate: strong / medium / weak."""
        stats = defaultdict(lambda: [0, 0])
        for game in games:
            for pid in (game["player1_id"], game["player2_id"]):
                stats[pid][1] += 1
                if game["winner_id"] == pid:
                    stats[pid][0] += 1
        levels = {}
        for pid, (wins, total) in stats.items():
            rate = wins / total
            if rate >= LEVEL_STRONG:
                levels[pid] = "strong"
            elif rate >= LEVEL_MEDIUM:
                levels[pid] = "medium"
            else:
                levels[pid] = "weak"
        return levels

    def get_win_rate_statistics(self, player_id, period="monthly", game_type=None):
        """Win rate of one player grouped by game type, period and opponent level."""
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        pid = _player_id(player_id)
        time_format = "%Y-%m" if period == "monthly" else "%Y-W%W"
        games = self._games(game_type)
        levels = self._opponent_levels(games)
        buckets = defaultdict(lambda: [0, 0])
        for game in games:
            if pid not in (game["player1_id"], game["player2_id"]):
                continue
            opponent = game["player2_id"] if game["player1_id"] == pid else game["player1_id"]
            key = (
                game["game_type"],
                time.strftime(time_format, time.localtime(game["start_time"])),
                levels.get(opponent, "unrated"),
            )
            buckets[key][1] += 1
            if game["winner_id"] == pid:
                buckets[key][0] += 1
        stats = []
        for (gtype, period_key, level), (wins, total) in sorted(buckets.items()):
            stats.append(
                {
                    "gameType": gtype,
                    "period": period_key,
                    "opponentLevel": level,
                    "winRate": wins / total,
                    "battles": total,
                }
            )
        return stats

    # ----- behaviour analysis -----
    def mine_sequence_patterns(self, game_type="gomoku", window=10, min_support=2,
                               max_length=3, top_k=10):
        """Mine frequent move sequences inside the opening window.

        Support counts the number of distinct battles containing a pattern
        (SPMF-style support counting over contiguous subsequences).
        Returns [(pattern, support)] sorted by support.
        """
        support = Counter()
        for game in self.db.list_games():
            if game["game_type"] != game_type:
                continue
            tokens = [t.upper() for t in game["move_sequence"].split()[:window]]
            seen = set()
            for length in range(2, max_length + 1):
                for start in range(len(tokens) - length + 1):
                    seen.add(" ".join(tokens[start:start + length]))
            support.update(seen)
        patterns = [(p, s) for p, s in support.items() if s >= min_support]
        patterns.sort(key=lambda item: (-item[1], -len(item[0].split()), item[0]))
        return patterns[:top_k]

    def get_opening_heatmap(self, game_type="gomoku", opening_moves=10):
        """ASCII heatmap of how often each intersection is played in the opening."""
        if game_type != "gomoku":
            return "开局热力图目前仅支持五子棋。"
        counts = [[0] * GOMOKU_SIZE for _ in range(GOMOKU_SIZE)]
        games = [g for g in self.db.list_games() if g["game_type"] == game_type]
        for game in games:
            for token in game["move_sequence"].split()[:opening_moves]:
                match = COORD_PATTERN.match(token.upper())
                if not match:
                    continue
                row = int(match.group(2)) - 1
                col = ord(match.group(1)) - ord("A")
                if 0 <= row < GOMOKU_SIZE and 0 <= col < GOMOKU_SIZE:
                    counts[row][col] += 1
        peak = max(max(row) for row in counts)
        lines = [
            f"五子棋开局热力图 (前{opening_moves}手, 共{len(games)}局)",
            "图例: '.'=未出现, ':' 最低频 ... '@' 最高频",
            "   " + " ".join(chr(ord("A") + c) for c in range(GOMOKU_SIZE)),
        ]
        for r in range(GOMOKU_SIZE):
            cells = []
            for c in range(GOMOKU_SIZE):
                value = counts[r][c]
                if value == 0 or peak == 0:
                    cells.append(".")
                else:
                    index = min(len(HEAT_LEVELS) - 1, int((value / peak) * len(HEAT_LEVELS)))
                    cells.append(HEAT_LEVELS[index])
            lines.append(f"{r + 1:>2} " + " ".join(cells))
        return "\n".join(lines)

    # ----- export -----
    def export_csv(self, file_path, days=7, player_id=None, period="monthly"):
        """Export the activity ranking (and optionally a player's win-rate stats) to CSV."""
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        with open(file_path, "w", newline="", encoding="utf-8-sig") as handle:
            handle.write("# 数据段1: 活跃度排名 (player_activity_ranking)\n")
            handle.write(
                f"# 字段说明: rank=排名(1为最活跃); player_name=玩家名称; "
                f"battle_count=最近{days}天滑动窗口内发起的对局数\n"
            )
            writer = csv.writer(handle)
            writer.writerow(["rank", "player_name", "battle_count"])
            for rank, (name, count) in enumerate(self.get_activity_ranking(days), start=1):
                writer.writerow([rank, name, count])
            if player_id is not None:
                handle.write("\n")
                handle.write("# 数据段2: 胜率统计 (win_rate_statistics)\n")
                handle.write(
                    "# 字段说明: gameType=游戏类型; period=统计周期(YYYY-MM或YYYY-Www); "
                    "opponentLevel=对手等级(strong/medium/weak/unrated); "
                    "winRate=胜率(0-1); battles=对局数\n"
                )
                writer.writerow(["gameType", "period", "opponentLevel", "winRate", "battles"])
                for stat in self.get_win_rate_statistics(player_id, period):
                    writer.writerow([
                        stat["gameType"],
                        stat["period"],
                        stat["opponentLevel"],
                        f"{stat['winRate']:.4f}",
                        stat["battles"],
                    ])
        return file_path
