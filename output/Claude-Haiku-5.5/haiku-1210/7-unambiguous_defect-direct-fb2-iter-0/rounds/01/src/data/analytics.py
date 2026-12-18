"""Data analysis center: activity ranking, win rates, opening patterns, CSV export."""

import csv
import os
import time
from collections import Counter, defaultdict

DAY_SECONDS = 24 * 60 * 60
BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
HEAT_CHARS = " .:-=+*#%@"
OPENING_MOVES = 6
PERIODS = ("weekly", "monthly")


def parse_gomoku_token(token):
    """Convert a gomoku move token such as 'H8' into a (row, col) tuple."""
    text = token.strip().upper()
    if len(text) < 2 or text[0] not in COLUMN_LETTERS or not text[1:].isdigit():
        return None
    row_number = int(text[1:])
    if not 1 <= row_number <= BOARD_SIZE:
        return None
    return row_number - 1, COLUMN_LETTERS.index(text[0])


def is_subsequence(pattern, sequence):
    """Return True when pattern items appear in sequence in the same order."""
    iterator = iter(sequence)
    return all(item in iterator for item in pattern)


def _game_time(game):
    """Battle timestamp: start time, falling back to end time."""
    value = game.get("start_time")
    if value is None:
        value = game.get("end_time")
    return int(value) if value is not None else None


class AnalyticsCenter:
    """Computes statistics from stored battle records."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _player_names(self):
        return {row["player_id"]: row["name"] for row in self.db_manager.list_players()}

    def _concluded_games(self, game_type=None):
        """Games whose outcome is known: finished, or with a recorded winner."""
        games = self.db_manager.get_all_games(game_type=game_type)
        return [g for g in games if g["status"] == "finished" or g["winner_id"] is not None]

    def _finished_games_of(self, player_id, game_type=None):
        games = self._concluded_games(game_type)
        return [g for g in games if player_id in (g["player1_id"], g["player2_id"])]

    @staticmethod
    def _sliding_window_count(sorted_times, window_start, window_end):
        """Count timestamps inside [window_start, window_end] with a two-pointer window."""
        left = 0
        count = 0
        for right, timestamp in enumerate(sorted_times):
            if timestamp > window_end:
                break
            while left <= right and sorted_times[left] < window_start:
                left += 1
            count = right - left + 1
        return count

    @staticmethod
    def _period_key(timestamp, period):
        local = time.localtime(timestamp)
        if period == "weekly":
            return time.strftime("%Y-W%W", local)
        return time.strftime("%Y-%m", local)

    def _overall_win_rates(self, game_type=None):
        totals = defaultdict(int)
        wins = defaultdict(int)
        for game in self._concluded_games(game_type):
            for pid in (game["player1_id"], game["player2_id"]):
                totals[pid] += 1
            if game["winner_id"] is not None:
                wins[game["winner_id"]] += 1
        return {pid: wins[pid] / totals[pid] for pid in totals}

    @staticmethod
    def _opponent_level(rate):
        if rate >= 0.6:
            return "high"
        if rate >= 0.4:
            return "medium"
        return "low"

    # ------------------------------------------------------------------
    # Player activity (sliding window, RFM-style frequency)
    # ------------------------------------------------------------------
    def get_activity_ranking(self, days=7, now=None):
        """Return [(player name, battle count)] for battles in the last `days` days."""
        if days <= 0:
            return []
        now = time.time() if now is None else now
        window_start = now - days * DAY_SECONDS
        timeline = defaultdict(list)
        for game in self.db_manager.get_all_games():
            stamp = _game_time(game)
            if stamp is None:
                continue
            for pid in {game["player1_id"], game["player2_id"]}:
                timeline[pid].append(stamp)
        names = self._player_names()
        ranking = []
        for pid, times in timeline.items():
            times.sort()
            count = self._sliding_window_count(times, window_start, now)
            if count > 0:
                ranking.append((names.get(pid, f"未知玩家#{pid}"), count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ------------------------------------------------------------------
    # Win rates
    # ------------------------------------------------------------------
    def get_win_rate(self, player_id, game_type=None):
        """Return the win rate (0.0-1.0) of a player over concluded games."""
        games = self._finished_games_of(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Return {period_key: win_rate} grouped by week or month."""
        if period not in PERIODS:
            raise ValueError(f"unsupported period: {period}")
        buckets = defaultdict(lambda: [0, 0])
        for game in self._finished_games_of(player_id, game_type):
            stamp = _game_time(game)
            if stamp is None:
                continue
            key = self._period_key(stamp, period)
            buckets[key][0] += 1
            if game["winner_id"] == player_id:
                buckets[key][1] += 1
        return {key: wins / total for key, (total, wins) in sorted(buckets.items())}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return win rates against opponents grouped as high/medium/low level.

        Opponent level is derived from the opponent's overall win rate:
        high >= 0.6, medium >= 0.4, otherwise low.
        """
        overall = self._overall_win_rates(game_type)
        buckets = {"high": [0, 0], "medium": [0, 0], "low": [0, 0]}
        for game in self._finished_games_of(player_id, game_type):
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            level = self._opponent_level(overall.get(opponent, 0.0))
            buckets[level][0] += 1
            if game["winner_id"] == player_id:
                buckets[level][1] += 1
        return {
            level: (wins / total if total else 0.0)
            for level, (total, wins) in buckets.items()
        }

    # ------------------------------------------------------------------
    # Opening analysis
    # ------------------------------------------------------------------
    def get_opening_heatmap(self, opening_moves=OPENING_MOVES):
        """Count how often each gomoku cell is played within the opening moves."""
        counts = [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        for game in self.db_manager.get_all_games(game_type="gomoku"):
            for token in game["move_sequence"].split()[:opening_moves]:
                position = parse_gomoku_token(token)
                if position is not None:
                    row, col = position
                    counts[row][col] += 1
        return counts

    @staticmethod
    def render_heatmap(counts):
        """Render a count matrix as an ASCII heatmap string."""
        maximum = max((max(row) for row in counts), default=0)
        lines = ["   " + " ".join(COLUMN_LETTERS)]
        levels = len(HEAT_CHARS) - 1
        for index, row in enumerate(counts):
            cells = []
            for value in row:
                if maximum == 0:
                    level = 0
                else:
                    level = min(levels, round(value * levels / maximum))
                cells.append(HEAT_CHARS[level])
            lines.append(f"{index + 1:>2} " + " ".join(cells))
        lines.append(f"图例(由低到高): '{HEAT_CHARS}'")
        return "\n".join(lines)

    def mine_frequent_sequences(self, min_support=2, max_length=3, opening_moves=OPENING_MOVES):
        """Mine frequent move subsequences of gomoku openings (GSP-style level-wise search).

        Returns a list of (pattern tuple, support count) sorted by support.
        """
        sequences = [
            game["move_sequence"].split()[:opening_moves]
            for game in self.db_manager.get_all_games(game_type="gomoku")
        ]
        sequences = [seq for seq in sequences if seq]
        if not sequences:
            return []
        item_counter = Counter()
        for seq in sequences:
            item_counter.update(set(seq))
        frequent_items = sorted(item for item, count in item_counter.items() if count >= min_support)
        results = []
        level = []
        for item in frequent_items:
            level.append((item,))
            results.append(((item,), item_counter[item]))
        for _ in range(max_length - 1):
            next_level = []
            for pattern in level:
                for item in frequent_items:
                    candidate = pattern + (item,)
                    support = sum(1 for seq in sequences if is_subsequence(candidate, seq))
                    if support >= min_support:
                        next_level.append(candidate)
                        results.append((candidate, support))
            if not next_level:
                break
            level = next_level
        results.sort(key=lambda entry: (-entry[1], -len(entry[0]), entry[0]))
        return results

    # ------------------------------------------------------------------
    # Export
    # ------------------------------------------------------------------
    def export_csv(self, file_path, days=7):
        """Export activity ranking and win-rate statistics to a CSV file.

        Each section starts with '#' description lines that document the fields.
        """
        folder = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(folder, exist_ok=True)
        ranking = self.get_activity_ranking(days=days)
        with open(file_path, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)
            writer.writerow([f"# Section: activity_ranking (近{days}日对局频次排行)"])
            writer.writerow(["# field rank: 排名，从 1 开始"])
            writer.writerow(["# field player_name: 玩家名称"])
            writer.writerow(["# field battle_count: 统计窗口内参与的对局次数"])
            writer.writerow(["rank", "player_name", "battle_count"])
            for index, (name, count) in enumerate(ranking, start=1):
                writer.writerow([index, name, count])
            writer.writerow([])
            writer.writerow(["# Section: win_rate_statistics (玩家胜率统计，仅统计已结束对局)"])
            writer.writerow(["# field player_id: 玩家编号"])
            writer.writerow(["# field player_name: 玩家名称"])
            writer.writerow(["# field total_games: 已结束对局数"])
            writer.writerow(["# field wins: 获胜次数"])
            writer.writerow(["# field win_rate: 胜率，保留四位小数"])
            writer.writerow(["player_id", "player_name", "total_games", "wins", "win_rate"])
            for player in self.db_manager.list_players():
                pid = player["player_id"]
                games = self._finished_games_of(pid)
                wins = sum(1 for g in games if g["winner_id"] == pid)
                rate = self.get_win_rate(pid)
                writer.writerow([pid, player["name"], len(games), wins, f"{rate:.4f}"])
        return file_path
