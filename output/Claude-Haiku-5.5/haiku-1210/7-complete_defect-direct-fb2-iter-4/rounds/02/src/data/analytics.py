"""Data analysis center: activity ranking, win rates, sequence mining and reports."""

import bisect
import csv
import math
import re
import time
from collections import Counter

SECONDS_PER_DAY = 86400
HEAT_LEVELS = ":-=+*#%@"
BOARD_SHAPES = {"gomoku": (15, 15), "xiangqi": (10, 9)}
_GOMOKU_TOKEN = re.compile(r"([A-Z])(\d{1,2})")
_XIANGQI_TOKEN = re.compile(r"([A-Z])(\d)")


class AnalyticsCenter:
    """Statistics and mining over the stored battle records."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ----- helpers -----
    def _finished_games(self, game_type=None):
        return self.db.get_games(game_type=game_type, status="finished")

    def _participated(self, player_id, game_type=None):
        return [
            g for g in self._finished_games(game_type)
            if player_id in (g["player1_id"], g["player2_id"])
        ]

    def _player_stats(self, game_type=None):
        """Return {player_id: [total_battles, wins]}."""
        stats = {}
        for g in self._finished_games(game_type):
            for pid in (g["player1_id"], g["player2_id"]):
                entry = stats.setdefault(pid, [0, 0])
                entry[0] += 1
                if g["winner_id"] == pid:
                    entry[1] += 1
        return stats

    @staticmethod
    def opponent_level(win_count):
        """Map an opponent's historical win count to a level (1 novice, 2 intermediate, 3 advanced)."""
        if win_count < 3:
            return 1
        if win_count < 10:
            return 2
        return 3

    # ----- activity -----
    def get_activity_ranking(self, days, now=None):
        """Sliding-window activity ranking: battles per player in the last `days` days.

        Returns a list of (player name, battle count) sorted by count descending.
        """
        if days <= 0:
            raise ValueError("days must be a positive integer")
        now = time.time() if now is None else float(now)
        window = days * SECONDS_PER_DAY
        games = sorted(self.db.get_games(), key=lambda g: g["start_time"])
        times = [g["start_time"] for g in games]
        # Two pointers delimit the window (now - window, now].
        left = bisect.bisect_left(times, now - window)
        right = bisect.bisect_right(times, now)
        counts = Counter()
        for g in games[left:right]:
            counts[g["player1_id"]] += 1
            counts[g["player2_id"]] += 1
        ranking = [(self.db.get_player_name(pid), count) for pid, count in counts.items()]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----
    def get_win_rate(self, player_id, game_type=None):
        games = self._participated(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Return {period_key: win_rate} for weekly ('%Y-W%W') or monthly ('%Y-%m') buckets."""
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        fmt = "%Y-W%W" if period == "weekly" else "%Y-%m"
        buckets = {}
        for g in self._participated(player_id, game_type):
            ts = g["end_time"] or g["start_time"]
            key = time.strftime(fmt, time.localtime(ts))
            total, wins = buckets.get(key, (0, 0))
            won = 1 if g["winner_id"] == player_id else 0
            buckets[key] = (total + 1, wins + won)
        return {key: wins / total for key, (total, wins) in sorted(buckets.items())}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return {opponent_level: win_rate} for the given player."""
        wins_by_player = Counter(
            g["winner_id"] for g in self._finished_games() if g["winner_id"] is not None
        )
        buckets = {}
        for g in self._participated(player_id, game_type):
            opponent = g["player2_id"] if g["player1_id"] == player_id else g["player1_id"]
            level = self.opponent_level(wins_by_player[opponent])
            total, wins = buckets.get(level, (0, 0))
            won = 1 if g["winner_id"] == player_id else 0
            buckets[level] = (total + 1, wins + won)
        return {level: wins / total for level, (total, wins) in sorted(buckets.items())}

    # ----- sequence mining -----
    def _token_sequences(self, game_type=None, max_moves=None):
        sequences = []
        for g in self.db.get_games(game_type=game_type):
            tokens = [t for t in (g["move_sequence"] or "").split(";") if t]
            if max_moves:
                tokens = tokens[:max_moves]
            if tokens:
                sequences.append(tokens)
        return sequences

    def get_frequent_sequences(self, game_type=None, min_support=2, max_length=3, max_moves=None):
        """Mine frequent move sequences with PrefixSpan.

        Returns a list of (tuple_of_moves, support) sorted by support descending.
        """
        if min_support < 1 or max_length < 1:
            raise ValueError("min_support and max_length must be positive")
        sequences = self._token_sequences(game_type, max_moves)
        results = []
        projected = [(i, 0) for i in range(len(sequences))]
        self._prefixspan(sequences, (), projected, min_support, max_length, results)
        results.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return results

    def _prefixspan(self, sequences, prefix, projected, min_support, max_length, out):
        if len(prefix) >= max_length:
            return
        counts = Counter()
        for idx, pos in projected:
            counts.update(set(sequences[idx][pos:]))
        for item in sorted(counts):
            support = counts[item]
            if support < min_support:
                continue
            new_prefix = prefix + (item,)
            new_projected = []
            for idx, pos in projected:
                seq = sequences[idx]
                for j in range(pos, len(seq)):
                    if seq[j] == item:
                        new_projected.append((idx, j + 1))
                        break
            out.append((new_prefix, support))
            self._prefixspan(sequences, new_prefix, new_projected, min_support, max_length, out)

    # ----- opening heatmap -----
    @staticmethod
    def _token_to_square(game_type, token):
        head = token.split("-")[0].strip().upper()
        if game_type == "gomoku":
            match = _GOMOKU_TOKEN.fullmatch(head)
            if not match:
                return None
            return (int(match.group(2)) - 1, ord(match.group(1)) - ord("A"))
        match = _XIANGQI_TOKEN.fullmatch(head)
        if not match:
            return None
        return (int(match.group(2)), ord(match.group(1)) - ord("A"))

    def get_opening_heatmap(self, game_type="gomoku", opening_moves=10):
        """Build an ASCII heatmap of where pieces are played in the opening phase."""
        if game_type not in BOARD_SHAPES:
            raise ValueError("unsupported game type")
        rows, cols = BOARD_SHAPES[game_type]
        grid = [[0] * cols for _ in range(rows)]
        game_count = 0
        for tokens in self._token_sequences(game_type, opening_moves):
            game_count += 1
            for token in tokens:
                square = self._token_to_square(game_type, token)
                if square is None:
                    continue
                r, c = square
                if 0 <= r < rows and 0 <= c < cols:
                    grid[r][c] += 1
        peak = max(max(row) for row in grid)
        levels = len(HEAT_LEVELS)
        lines = [f"开局热力图 ({game_type}, 前{opening_moves}手, 共{game_count}局)"]
        lines.append("   " + "".join(f"{chr(65 + c)} " for c in range(cols)).rstrip())
        for r in range(rows):
            label = r + 1 if game_type == "gomoku" else r
            cells = []
            for c in range(cols):
                value = grid[r][c]
                if value == 0 or peak == 0:
                    ch = "."
                else:
                    idx = max(0, min(levels - 1, math.ceil(value / peak * levels) - 1))
                    ch = HEAT_LEVELS[idx]
                cells.append(ch * 2)
            lines.append(f"{label:>2} " + "".join(cells).rstrip())
        lines.append(f"图例: '.'=0, '{HEAT_LEVELS[0]}'=低 ... '{HEAT_LEVELS[-1]}'=高 (峰值 {peak})")
        return "\n".join(lines)

    # ----- CSV export -----
    def export_report_csv(self, file_path, days=7, game_type=None):
        """Export activity ranking, win rates and frequent sequences with field descriptions."""
        ranking = self.get_activity_ranking(days)
        stats = self._player_stats(game_type)
        players = self.db.list_players()
        sequences = self.get_frequent_sequences(game_type, min_support=2, max_length=3)[:50]
        generated = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
        with open(file_path, "w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.writer(fh, lineterminator="\n")
            fh.write(f"# 报告生成时间: {generated}\n")
            fh.write(f"# 段落1: 近{days}天玩家活跃度排行（滑动窗口，类似RFM的Frequency指标）\n")
            fh.write("# 字段说明: rank=排名; player_name=玩家名称; battles_in_window=统计窗口内参与的对局数\n")
            writer.writerow(["rank", "player_name", "battles_in_window"])
            for index, (name, count) in enumerate(ranking, 1):
                writer.writerow([index, name, count])
            fh.write("\n")
            fh.write("# 段落2: 玩家胜率统计\n")
            fh.write("# 字段说明: player_name=玩家名称; total_battles=已结束对局数; wins=获胜次数; win_rate=胜率(0-1)\n")
            writer.writerow(["player_name", "total_battles", "wins", "win_rate"])
            for player in players:
                total, wins = stats.get(player["player_id"], [0, 0])
                rate = wins / total if total else 0.0
                writer.writerow([player["name"], total, wins, f"{rate:.4f}"])
            fh.write("\n")
            fh.write("# 段落3: 高频着法序列（PrefixSpan挖掘）\n")
            fh.write("# 字段说明: sequence=着法序列（以 -> 连接）; support=包含该序列的对局数\n")
            writer.writerow(["sequence", "support"])
            for pattern, support in sequences:
                writer.writerow([" -> ".join(pattern), support])
        return file_path
