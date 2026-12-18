"""Data analysis center: activity ranking, win rates, opening analysis, CSV export."""
import csv
import re
import time
from collections import Counter
from datetime import datetime

SECONDS_PER_DAY = 86400
COLUMNS = "ABCDEFGHIJKLMNO"
FILES = "abcdefghi"
GAME_SHAPES = {"gomoku": (15, 15), "xiangqi": (10, 9)}
GAME_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
RAMP = ":-=+*#%@"
PERIOD_TYPES = ("weekly", "monthly")


def classify_opponent_level(finished_game_count):
    """Opponent skill level derived from the number of finished battles."""
    if finished_game_count < 5:
        return "novice"
    if finished_game_count < 20:
        return "intermediate"
    return "expert"


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager, now_func=None):
        self.db = db_manager
        self._now = now_func or time.time

    def _player_names(self):
        return {row["player_id"]: row["name"] for row in self.db.fetch_players()}

    # ----- activity -----
    def get_activity_ranking(self, days=7):
        """Sliding-window frequency ranking: battles per player in the last `days` days.

        Returns a list of (player name, battle count) sorted by count descending.
        """
        cutoff = self._now() - days * SECONDS_PER_DAY
        names = self._player_names()
        counts = Counter()
        for game in self.db.fetch_games(since=cutoff):
            counts[game["player1_id"]] += 1
            counts[game["player2_id"]] += 1
        ordered = sorted(
            counts.items(),
            key=lambda item: (-item[1], names.get(item[0], item[0])),
        )
        return [(names.get(pid, pid), cnt) for pid, cnt in ordered]

    # ----- win rate -----
    def get_win_rate(self, player_id, game_type=None):
        """Win rate of a player over finished battles (0.0 when no battles)."""
        total = 0
        wins = 0
        for game in self.db.fetch_games(game_type=game_type, finished_only=True):
            if player_id in (game["player1_id"], game["player2_id"]):
                total += 1
                if game["winner_id"] == player_id:
                    wins += 1
        return wins / total if total else 0.0

    @staticmethod
    def _period_key(timestamp, period_type):
        dt = datetime.fromtimestamp(timestamp)
        if period_type == "weekly":
            year, week, _ = dt.isocalendar()
            return f"{year}-W{week:02d}"
        return dt.strftime("%Y-%m")

    def get_win_rate_statistics(self, player_id=None, game_type=None, period_type="monthly"):
        """Win rates grouped by game type, time period and opponent level.

        When player_id is None, statistics are computed from every participant's perspective.
        """
        if period_type not in PERIOD_TYPES:
            raise ValueError(f"unknown period type: {period_type}")
        games = self.db.fetch_games(game_type=game_type, finished_only=True)
        totals = Counter()
        for game in self.db.fetch_games(finished_only=True):
            totals[game["player1_id"]] += 1
            totals[game["player2_id"]] += 1

        groups = {}
        for game in games:
            period = self._period_key(game["start_time"], period_type)
            sides = ((game["player1_id"], game["player2_id"]),
                     (game["player2_id"], game["player1_id"]))
            for side, opponent in sides:
                if player_id is not None and side != player_id:
                    continue
                level = classify_opponent_level(totals[opponent])
                key = (game["game_type"], period, level)
                stats = groups.setdefault(key, [0, 0])
                stats[1] += 1
                if game["winner_id"] == side:
                    stats[0] += 1

        result = []
        for key in sorted(groups):
            wins, n_games = groups[key]
            result.append({
                "game_type": key[0],
                "period": key[1],
                "opponent_level": key[2],
                "games": n_games,
                "wins": wins,
                "win_rate": wins / n_games if n_games else 0.0,
            })
        return result

    # ----- opening / sequence analysis -----
    def get_frequent_sequences(self, game_type, min_support=2, min_length=2,
                               max_length=4, opening_moves=10, top_n=10):
        """Frequent contiguous move sequences in openings (SPMF-style pattern mining).

        Returns a list of (sequence string, support) where support is the number
        of battles containing the sequence within the first `opening_moves` moves.
        """
        support = Counter()
        for game in self.db.fetch_games(game_type=game_type, finished_only=True):
            tokens = (game["move_sequence"] or "").split()[:opening_moves]
            seen = set()
            for length in range(min_length, max_length + 1):
                for i in range(len(tokens) - length + 1):
                    seen.add(tuple(tokens[i:i + length]))
            support.update(seen)
        patterns = [(" ".join(seq), cnt) for seq, cnt in support.items() if cnt >= min_support]
        patterns.sort(key=lambda item: (-item[1], -len(item[0].split()), item[0]))
        return patterns[:top_n]

    @staticmethod
    def _destination_cell(game_type, token):
        if game_type == "gomoku":
            match = re.fullmatch(r"([A-O])(\d{1,2})", token)
            if not match:
                return None
            return int(match.group(2)) - 1, COLUMNS.index(match.group(1))
        if game_type == "xiangqi":
            if len(token) != 4 or token[2] not in FILES or not token[3].isdigit():
                return None
            return int(token[3]), FILES.index(token[2])
        return None

    def get_opening_heatmap_counts(self, game_type, opening_moves=10):
        if game_type not in GAME_SHAPES:
            raise ValueError(f"unknown game type: {game_type}")
        rows, cols = GAME_SHAPES[game_type]
        grid = [[0] * cols for _ in range(rows)]
        games = self.db.fetch_games(game_type=game_type, finished_only=True)
        for game in games:
            for token in (game["move_sequence"] or "").split()[:opening_moves]:
                cell = self._destination_cell(game_type, token)
                if cell is None:
                    continue
                r, c = cell
                if 0 <= r < rows and 0 <= c < cols:
                    grid[r][c] += 1
        return grid, len(games)

    @staticmethod
    def _heat_char(value, max_value):
        if value <= 0 or max_value <= 0:
            return "."
        idx = min(len(RAMP) - 1, (value - 1) * len(RAMP) // max_value)
        return RAMP[idx]

    def render_opening_heatmap(self, game_type, opening_moves=10):
        """ASCII opening heatmap of destination squares in the first moves."""
        grid, total = self.get_opening_heatmap_counts(game_type, opening_moves)
        max_value = max(max(row) for row in grid)
        if game_type == "gomoku":
            col_labels = COLUMNS
            row_label = lambda r: str(r + 1)  # noqa: E731
        else:
            col_labels = FILES
            row_label = lambda r: str(r)  # noqa: E731
        lines = [
            f"开局热力图 [{GAME_LABELS[game_type]}] 前{opening_moves}手落点分布, 已分析 {total} 局",
            "    " + " ".join(col_labels),
        ]
        for r, row in enumerate(grid):
            cells = [self._heat_char(v, max_value) for v in row]
            lines.append(f"{row_label(r):>3} " + " ".join(cells))
        lines.append("图例: '.' 无落点, ':' 低频 ... '@' 高频")
        return "\n".join(lines)

    # ----- export -----
    @staticmethod
    def _write_csv(path, title, headers, descriptions, rows):
        with open(path, "w", newline="", encoding="utf-8") as fh:
            fh.write(f"# {title}\n")
            for header, desc in zip(headers, descriptions):
                fh.write(f"# 字段 {header}: {desc}\n")
            writer = csv.writer(fh)
            writer.writerow(headers)
            writer.writerows(rows)
        return path

    def export_activity_csv(self, path, days=7):
        ranking = self.get_activity_ranking(days)
        rows = [(i, name, count) for i, (name, count) in enumerate(ranking, 1)]
        return self._write_csv(
            path, f"近{days}日活跃度排行",
            ["rank", "player_name", "battle_count"],
            ["排名", "玩家名称", "滑动窗口内对局数"],
            rows,
        )

    def export_win_rate_csv(self, path, player_id=None, game_type=None, period_type="monthly"):
        stats = self.get_win_rate_statistics(player_id, game_type, period_type)
        rows = [
            (s["game_type"], s["period"], s["opponent_level"], s["games"], s["wins"],
             f"{s['win_rate']:.4f}")
            for s in stats
        ]
        return self._write_csv(
            path, "胜率统计",
            ["game_type", "period", "opponent_level", "games", "wins", "win_rate"],
            ["游戏类型", "统计周期", "对手水平", "对局数", "胜场数", "胜率(0-1)"],
            rows,
        )

    def export_sequence_csv(self, path, game_type, min_support=2):
        patterns = self.get_frequent_sequences(game_type, min_support=min_support, top_n=50)
        return self._write_csv(
            path, f"开局高频走法序列 [{GAME_LABELS.get(game_type, game_type)}]",
            ["sequence", "support"],
            ["走法序列(空格分隔)", "出现的对局数"],
            patterns,
        )
