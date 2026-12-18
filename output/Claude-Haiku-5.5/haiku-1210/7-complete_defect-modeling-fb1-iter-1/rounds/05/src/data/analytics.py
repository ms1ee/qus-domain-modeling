"""Data analysis center: activity ranking, win rates, sequence mining, heatmaps and CSV export."""
import csv
import math
import re
import time
from collections import defaultdict, deque

DAY_SECONDS = 24 * 60 * 60
HEATMAP_LEVELS = ":-=+*#%@"
BOARD_SHAPES = {"gomoku": (15, 15), "xiangqi": (10, 9)}


def opponent_level(total_games):
    """Classify an opponent by the number of battles they have played."""
    if total_games < 5:
        return "novice"
    if total_games < 20:
        return "intermediate"
    return "advanced"


class AnalyticsCenter:
    """Computes statistics from the battle records stored in the database."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    # ------------------------------------------------------------------
    # Activity analysis (sliding window, RFM-style frequency)
    # ------------------------------------------------------------------
    @staticmethod
    def _sliding_window_counts(events, window_seconds, end_time):
        """Count events per key inside the window [end_time - window_seconds, end_time]."""
        counts = defaultdict(int)
        window = deque()

        def evict(limit):
            while window and window[0][0] < limit:
                _, key = window.popleft()
                counts[key] -= 1

        for timestamp, key in sorted(events):
            if timestamp > end_time:
                break
            window.append((timestamp, key))
            counts[key] += 1
            evict(timestamp - window_seconds)
        evict(end_time - window_seconds)
        return {key: value for key, value in counts.items() if value > 0}

    def get_activity_ranking(self, days=7):
        """Return [(player name, battle count)] for the last `days` days.

        The window is anchored at the most recent battle's start time (or the current
        time when no battles exist), so the ranking is consistent with the recorded data.
        """
        if days <= 0:
            raise ValueError("days must be positive")
        names = {player["player_id"]: player["name"] for player in self.db_manager.list_players()}
        games = self.db_manager.list_games()
        events = []
        for game in games:
            events.append((game["start_time"], game["player1_id"]))
            events.append((game["start_time"], game["player2_id"]))
        if games:
            anchor = max(game["start_time"] for game in games)
        else:
            anchor = time.time()
        counts = self._sliding_window_counts(events, days * DAY_SECONDS, anchor)
        ids = set(names) | set(counts)
        ranking = [(names.get(pid, pid), counts.get(pid, 0)) for pid in ids]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ------------------------------------------------------------------
    # Win rate statistics
    # ------------------------------------------------------------------
    def _finished_games(self, game_type=None):
        return self.db_manager.get_finished_games(game_type)

    def get_win_rate(self, player_id, game_type=None):
        games = [
            game for game in self._finished_games(game_type)
            if player_id in (game["player1_id"], game["player2_id"])
        ]
        if not games:
            return 0.0
        wins = sum(1 for game in games if game["winner_id"] == player_id)
        return wins / len(games)

    @staticmethod
    def _period_label(timestamp, period):
        local = time.localtime(timestamp)
        if period == "weekly":
            return time.strftime("%G-W%V", local)
        return time.strftime("%Y-%m", local)

    def get_win_rate_statistics(self, game_type=None, period="monthly"):
        """Win rates grouped by game type, period (weekly/monthly) and opponent level."""
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        totals = defaultdict(int)
        for game in self.db_manager.list_games():
            totals[game["player1_id"]] += 1
            totals[game["player2_id"]] += 1

        groups = {}
        for game in self._finished_games(game_type):
            label = self._period_label(game["start_time"], period)
            participants = ((game["player1_id"], game["player2_id"]),
                            (game["player2_id"], game["player1_id"]))
            for me, opponent in participants:
                level = opponent_level(totals[opponent])
                key = (game["game_type"], label, level)
                entry = groups.setdefault(key, [0, 0])
                entry[0] += 1
                if game["winner_id"] == me:
                    entry[1] += 1

        rows = []
        for (gtype, label, level), (games, wins) in sorted(groups.items()):
            rows.append({
                "game_type": gtype,
                "period": label,
                "opponent_level": level,
                "games": games,
                "wins": wins,
                "win_rate": round(wins / games, 4),
            })
        return rows

    # ------------------------------------------------------------------
    # Sequence pattern mining (PrefixSpan-style, SPMF-like frequent sequences)
    # ------------------------------------------------------------------
    def _opening_sequences(self, game_type=None, opening_moves=6):
        sequences = []
        for game in self.db_manager.list_games():
            if game_type is not None and game["game_type"] != game_type:
                continue
            tokens = (game["move_sequence"] or "").split()[:opening_moves]
            if tokens:
                sequences.append(tokens)
        return sequences

    def _mine(self, sequences, projections, prefix, min_support, max_length, output):
        if prefix:
            output.append((list(prefix), len({idx for idx, _ in projections})))
        if len(prefix) >= max_length:
            return
        candidates = {}
        for idx, start in projections:
            seq = sequences[idx]
            seen = set()
            for pos in range(start, len(seq)):
                item = seq[pos]
                if item in seen:
                    continue
                seen.add(item)
                candidates.setdefault(item, []).append((idx, pos + 1))
        for item in sorted(candidates):
            projected = candidates[item]
            support = len({idx for idx, _ in projected})
            if support >= min_support:
                self._mine(sequences, projected, prefix + [item], min_support, max_length, output)

    def get_frequent_sequences(self, game_type=None, min_support=2, max_length=3, opening_moves=6):
        """Return [(sequence string, support)] for frequent move sequences in the openings."""
        sequences = self._opening_sequences(game_type, opening_moves)
        output = []
        if sequences:
            projections = [(idx, 0) for idx in range(len(sequences))]
            self._mine(sequences, projections, [], min_support, max_length, output)
        output.sort(key=lambda item: (-item[1], -len(item[0]), "->".join(item[0])))
        return [("->".join(tokens), support) for tokens, support in output]

    # ------------------------------------------------------------------
    # Opening heatmap
    # ------------------------------------------------------------------
    @staticmethod
    def _token_destination(game_type, token):
        if game_type == "gomoku":
            match = re.fullmatch(r"([A-Oa-o])(\d{1,2})", token)
            if not match:
                return None
            return int(match.group(2)) - 1, ord(match.group(1).upper()) - ord("A")
        match = re.fullmatch(r"([a-iA-I])(\d)([a-iA-I])(\d)", token)
        if not match:
            return None
        return int(match.group(4)), ord(match.group(3).lower()) - ord("a")

    def get_opening_heatmap(self, game_type, opening_moves=6):
        """Return an ASCII heatmap of destination squares used in the opening moves."""
        if game_type not in BOARD_SHAPES:
            raise ValueError("unsupported game type: %s" % game_type)
        rows, cols = BOARD_SHAPES[game_type]
        grid = [[0] * cols for _ in range(rows)]
        for tokens in self._opening_sequences(game_type, opening_moves):
            for token in tokens:
                position = self._token_destination(game_type, token)
                if position is None:
                    continue
                row, col = position
                if 0 <= row < rows and 0 <= col < cols:
                    grid[row][col] += 1
        return self.render_heatmap(grid, game_type)

    @staticmethod
    def render_heatmap(grid, game_type):
        total = sum(sum(row) for row in grid)
        if total == 0:
            return "（暂无开局数据）"
        peak = max(max(row) for row in grid)
        rows, cols = len(grid), len(grid[0])
        if game_type == "gomoku":
            letters = [chr(ord("A") + i) for i in range(cols)]
            labels = [f"{i + 1:>2}" for i in range(rows)]
        else:
            letters = [chr(ord("a") + i) for i in range(cols)]
            labels = [f"{i:>2}" for i in range(rows)]
        lines = [f"开局热力图 ({game_type})  图例: . 无落子 " + " ".join(HEATMAP_LEVELS) + " (少→多)"]
        lines.append("   " + "".join(f"{letter:>2}" for letter in letters))
        for row_index in range(rows):
            cells = []
            for col_index in range(cols):
                count = grid[row_index][col_index]
                if count == 0:
                    symbol = "."
                else:
                    level = min(len(HEATMAP_LEVELS) - 1,
                                math.ceil(count * len(HEATMAP_LEVELS) / peak) - 1)
                    symbol = HEATMAP_LEVELS[max(0, level)]
                cells.append(f"{symbol:>2}")
            lines.append(f"{labels[row_index]} " + "".join(cells))
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # CSV export
    # ------------------------------------------------------------------
    def export_statistics_csv(self, file_path, game_type=None, period="monthly", ranking_days=7):
        """Export win rate statistics and activity ranking to CSV with description headers."""
        rows = self.get_win_rate_statistics(game_type, period)
        with open(file_path, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)
            writer.writerow(["# 字段说明: game_type 为游戏类型 (gomoku=五子棋, xiangqi=中国象棋)"])
            writer.writerow(["# 字段说明: period 为统计周期 (YYYY-MM 月度, YYYY-Wnn 周度)"])
            writer.writerow(["# 字段说明: opponent_level 为对手等级 (novice 少于5局, intermediate 5-19局, advanced 20局及以上)"])
            writer.writerow(["# 字段说明: games 为对局数, wins 为胜场数, win_rate 为胜率 (0-1)"])
            writer.writerow(["game_type", "period", "opponent_level", "games", "wins", "win_rate"])
            for row in rows:
                writer.writerow([row["game_type"], row["period"], row["opponent_level"],
                                 row["games"], row["wins"], row["win_rate"]])
            writer.writerow([])
            writer.writerow([f"# 字段说明: player_name 为玩家名称, battle_count 为最近{ranking_days}天对局次数"])
            writer.writerow(["player_name", "battle_count"])
            for name, count in self.get_activity_ranking(ranking_days):
                writer.writerow([name, count])
        return file_path
