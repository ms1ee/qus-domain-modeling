"""Analytics: activity ranking, win rates, sequence mining, heatmap and CSV export."""
import bisect
import csv
import os
import re
import time
from collections import Counter, defaultdict
from datetime import datetime

DAY_SECONDS = 86400
HEATMAP_LEVELS = ".:-=*#%@"
LEVEL_ORDER = ("beginner", "intermediate", "expert")
_GOMOKU_NOTATION = re.compile(r"([A-O])(\d{1,2})")
_PERIOD_FORMATS = {"weekly": "%G-W%V", "monthly": "%Y-%m"}


def opponent_level(finished_count):
    """Classify an opponent by the number of finished battles they have played."""
    if finished_count < 5:
        return "beginner"
    if finished_count < 20:
        return "intermediate"
    return "expert"


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager):
        self.db = db_manager
        self.generated_at = time.time()

    # ------------------------------------------------------------ helpers
    def _player_names(self):
        return {player["id"]: player["name"] for player in self.db.list_players()}

    @staticmethod
    def _name_of(pid, names):
        return names.get(pid, f"未知玩家({pid})")

    def _finished_games(self, game_type=None):
        return [
            game for game in self.db.list_games()
            if game["status"] == "finished" and (game_type is None or game["game_type"] == game_type)
        ]

    def _player_records(self, player_id, game_type=None):
        pid = str(player_id)
        return [
            game for game in self._finished_games(game_type)
            if pid in (game["player1_id"], game["player2_id"])
        ]

    # ------------------------------------------------------------ activity
    def get_activity_ranking(self, days=7, now=None):
        """Return [(player name, battle count)] for battles started in the last `days` days.

        Uses a sliding time window over each player's sorted battle start times.
        """
        now = time.time() if now is None else now
        window_start = now - days * DAY_SECONDS
        names = self._player_names()
        starts = defaultdict(list)
        for pid in names:
            starts[pid] = []
        for game in self.db.list_games():
            for pid in {game["player1_id"], game["player2_id"]}:
                starts[pid].append(game["start_time"])
        ranking = []
        for pid, times in starts.items():
            times.sort()
            count = bisect.bisect_right(times, now) - bisect.bisect_left(times, window_start)
            ranking.append((self._name_of(pid, names), count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ------------------------------------------------------------ win rates
    def get_win_rate(self, player_id, game_type=None):
        records = self._player_records(player_id, game_type)
        if not records:
            return 0.0
        wins = sum(1 for game in records if game["winner_id"] == str(player_id))
        return wins / len(records)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Return [(period label, win rate, battles)] grouped by week or month."""
        fmt = _PERIOD_FORMATS.get(period)
        if fmt is None:
            raise ValueError(f"unsupported period: {period}")
        pid = str(player_id)
        buckets = defaultdict(lambda: [0, 0])
        for game in self._player_records(pid, game_type):
            label = datetime.fromtimestamp(game["start_time"]).strftime(fmt)
            buckets[label][1] += 1
            if game["winner_id"] == pid:
                buckets[label][0] += 1
        return [
            (label, wins / total, total)
            for label, (wins, total) in sorted(buckets.items())
        ]

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return [(level, win rate, battles)] grouped by opponent level."""
        pid = str(player_id)
        counts = Counter()
        for game in self._finished_games():
            counts[game["player1_id"]] += 1
            counts[game["player2_id"]] += 1
        buckets = {level: [0, 0] for level in LEVEL_ORDER}
        for game in self._player_records(pid, game_type):
            opponent = game["player2_id"] if game["player1_id"] == pid else game["player1_id"]
            level = opponent_level(counts[opponent])
            buckets[level][1] += 1
            if game["winner_id"] == pid:
                buckets[level][0] += 1
        return [
            (level, (wins / total) if total else 0.0, total)
            for level, (wins, total) in buckets.items()
        ]

    def get_win_rate_table(self, game_type=None):
        """Return [(player name, win rate, battles)] for all players, best first."""
        table = []
        for pid, name in self._player_names().items():
            records = self._player_records(pid, game_type)
            wins = sum(1 for game in records if game["winner_id"] == pid)
            rate = wins / len(records) if records else 0.0
            table.append((name, round(rate, 4), len(records)))
        table.sort(key=lambda row: (-row[1], -row[2], row[0]))
        return table

    # ------------------------------------------------------------ sequence mining
    def mine_frequent_sequences(self, max_length=3, min_support=2, opening_moves=10,
                                game_type=None, top_n=20):
        """Mine frequent contiguous move sequences in opening phases.

        Returns [(sequence, support)] where support is the number of battles
        containing the sequence within their first `opening_moves` moves.
        """
        support = Counter()
        for game in self.db.list_games():
            if game_type is not None and game["game_type"] != game_type:
                continue
            moves = game["move_sequence"].split()[:opening_moves]
            found = set()
            for length in range(2, max_length + 1):
                for start in range(len(moves) - length + 1):
                    found.add(" ".join(moves[start:start + length]))
            support.update(found)
        results = [(seq, count) for seq, count in support.items() if count >= min_support]
        results.sort(key=lambda item: (-item[1], -len(item[0].split()), item[0]))
        return results[:top_n]

    # ------------------------------------------------------------ heatmap
    def build_opening_heatmap(self, opening_moves=10, game_type="gomoku"):
        """Build an ASCII heatmap of opening stone placements on the Gomoku board."""
        size = 15
        counts = [[0] * size for _ in range(size)]
        total = 0
        for game in self.db.list_games():
            if game_type is not None and game["game_type"] != game_type:
                continue
            for notation in game["move_sequence"].split()[:opening_moves]:
                match = _GOMOKU_NOTATION.fullmatch(notation.upper())
                if match is None:
                    continue
                col = ord(match.group(1)) - ord("A")
                row = int(match.group(2)) - 1
                if 0 <= row < size and 0 <= col < size:
                    counts[row][col] += 1
                    total += 1
        if total == 0:
            return "暂无开局数据，无法生成热力图。"
        peak = max(max(line) for line in counts)
        levels = HEATMAP_LEVELS
        lines = [
            f"开局热力图（每局前 {opening_moves} 手）",
            "列: A-O  行: 1-15  图例: + 无落子, " + levels + " 由低到高",
            "   " + " ".join(chr(ord("A") + c) for c in range(size)),
        ]
        for row in range(size):
            cells = []
            for col in range(size):
                value = counts[row][col]
                if value == 0:
                    cells.append("+")
                else:
                    index = min(len(levels) - 1, int(value * len(levels) / peak))
                    cells.append(levels[index])
            lines.append(f"{row + 1:>2} " + " ".join(cells))
        return "\n".join(lines)

    # ------------------------------------------------------------ export
    def export_csv(self, file_path, description_lines, columns, rows):
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        with open(file_path, "w", newline="", encoding="utf-8-sig") as handle:
            for line in description_lines:
                handle.write(f"# {line}\n")
            writer = csv.writer(handle)
            writer.writerow(columns)
            writer.writerows(rows)
        return file_path

    def export_activity_csv(self, file_path, days=7):
        ranking = self.get_activity_ranking(days)
        rows = [(rank, name, count) for rank, (name, count) in enumerate(ranking, start=1)]
        description = [
            "Field descriptions:",
            "rank: position by battle count (1 = most active)",
            "player_name: registered player name",
            f"battle_count: number of battles started within the last {days} days (sliding window)",
        ]
        return self.export_csv(file_path, description, ["rank", "player_name", "battle_count"], rows)

    def export_win_rate_csv(self, file_path, game_type=None):
        table = self.get_win_rate_table(game_type)
        rows = [(name, rate, games) for name, rate, games in table]
        description = [
            "Field descriptions:",
            "player_name: registered player name",
            "win_rate: wins divided by finished battles (0-1)",
            "finished_games: number of finished battles counted",
            f"game_type: {game_type or 'all'}",
        ]
        return self.export_csv(file_path, description,
                               ["player_name", "win_rate", "finished_games"], rows)

    def export_pattern_csv(self, file_path):
        patterns = self.mine_frequent_sequences()
        rows = [(rank, seq, support) for rank, (seq, support) in enumerate(patterns, start=1)]
        description = [
            "Field descriptions:",
            "rank: position by support (1 = most frequent)",
            "move_sequence: contiguous move sequence within opening moves",
            "support: number of battles containing the sequence",
        ]
        return self.export_csv(file_path, description, ["rank", "move_sequence", "support"], rows)
