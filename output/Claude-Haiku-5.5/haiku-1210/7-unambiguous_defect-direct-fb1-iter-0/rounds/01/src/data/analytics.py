"""Data analysis center: activity ranking, win rates, opening mining, heatmap and CSV export."""
import csv
import os
import re
import time
from collections import defaultdict, deque

DAY_SECONDS = 86400
COLUMNS = "ABCDEFGHIJKLMNO"
HEATMAP_RAMP = ":-=+*#%@"
OPPONENT_LEVELS = (("新手", 0, 4), ("进阶", 5, 19), ("高手", 20, None))
_CELL_RE = re.compile(r"^([A-Oa-o])(\d{1,2})$")


def render_heatmap(counts):
    """Render a 2D count matrix as an ASCII heatmap."""
    size = len(counts)
    maxc = max((max(row) for row in counts), default=0)
    lines = ["   " + " ".join(COLUMNS[:size])]
    for r, row in enumerate(counts):
        cells = []
        for c in row:
            if c <= 0 or maxc == 0:
                cells.append(".")
            else:
                idx = min(len(HEATMAP_RAMP) - 1, int((c - 1) * len(HEATMAP_RAMP) / maxc))
                cells.append(HEATMAP_RAMP[idx])
        lines.append(f"{r + 1:>2} " + " ".join(cells))
    lines.append(f"图例: '.'=0次, '{HEATMAP_RAMP[0]}'=低频 ... '{HEATMAP_RAMP[-1]}'=最高频 (峰值 {maxc} 次)")
    return "\n".join(lines)


class AnalyticsCenter:
    """Statistics computed over the battle records stored in the database."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    # ------------------------------------------------------------ helpers
    def _all_games(self, game_type=None):
        games = self.db_manager.get_all_games()
        if game_type:
            games = [g for g in games if g["game_type"] == game_type]
        return games

    def _finished_games(self, game_type=None):
        return [g for g in self._all_games(game_type) if g["status"] == "finished"]

    def _player_names(self):
        return {row["player_id"]: row["name"] for row in self.db_manager.list_players()}

    @staticmethod
    def _participates(game, player_id):
        return game["player1_id"] == player_id or game["player2_id"] == player_id

    @staticmethod
    def _opponent_of(game, player_id):
        return game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]

    def _window_counts(self, days, now):
        """Sliding-window counter: battles started within the last `days` days before `now`."""
        window = days * DAY_SECONDS
        events = sorted(
            (g["start_time"], g["player1_id"], g["player2_id"])
            for g in self._all_games()
            if g["start_time"] is not None and g["start_time"] <= now
        )
        counts = defaultdict(int)
        window_events = deque()
        for ts, p1, p2 in events:
            window_events.append((ts, p1, p2))
            counts[p1] += 1
            counts[p2] += 1
            # Slide the left edge of the window forward to (now - window).
            while window_events and window_events[0][0] < now - window:
                _, old1, old2 = window_events.popleft()
                counts[old1] -= 1
                counts[old2] -= 1
        return {pid: cnt for pid, cnt in counts.items() if cnt > 0}

    # ------------------------------------------------------------ activity
    def get_activity_ranking(self, days=7, now=None):
        """Return [(player name, battle count)] sorted by frequency in the sliding window."""
        if days <= 0:
            raise ValueError("days 必须为正整数")
        now = time.time() if now is None else now
        counts = self._window_counts(days, now)
        names = self._player_names()
        ranking = [(names.get(pid, f"玩家#{pid}"), cnt) for pid, cnt in counts.items()]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ------------------------------------------------------------ win rates
    def get_win_rate(self, player_id, game_type=None):
        games = [g for g in self._finished_games(game_type) if self._participates(g, player_id)]
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Return [(period label, wins, total, win_rate)] ordered by period."""
        if period == "weekly":
            fmt = "%Y-W%W"
        elif period == "monthly":
            fmt = "%Y-%m"
        else:
            raise ValueError("period 必须为 'weekly' 或 'monthly'")
        buckets = defaultdict(lambda: [0, 0])
        for g in self._finished_games(game_type):
            if not self._participates(g, player_id) or g["end_time"] is None:
                continue
            label = time.strftime(fmt, time.localtime(g["end_time"]))
            buckets[label][1] += 1
            if g["winner_id"] == player_id:
                buckets[label][0] += 1
        result = []
        for label in sorted(buckets):
            wins, total = buckets[label]
            result.append((label, wins, total, wins / total if total else 0.0))
        return result

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return {level: (wins, total, win_rate)} where level is derived from opponent experience."""
        battle_counts = defaultdict(int)
        for g in self._all_games():
            battle_counts[g["player1_id"]] += 1
            battle_counts[g["player2_id"]] += 1

        def level_of(count):
            for name, low, high in OPPONENT_LEVELS:
                if count >= low and (high is None or count <= high):
                    return name
            return OPPONENT_LEVELS[0][0]

        stats = {name: [0, 0] for name, _, _ in OPPONENT_LEVELS}
        for g in self._finished_games(game_type):
            if not self._participates(g, player_id):
                continue
            opponent = self._opponent_of(g, player_id)
            level = level_of(battle_counts[opponent])
            stats[level][1] += 1
            if g["winner_id"] == player_id:
                stats[level][0] += 1
        return {
            name: (wins, total, wins / total if total else 0.0)
            for name, (wins, total) in stats.items()
        }

    # ------------------------------------------------------------ opening analysis
    def get_move_sequences(self, game_type="gomoku"):
        return [g["move_sequence"].split() for g in self._all_games(game_type) if g["move_sequence"]]

    def mine_frequent_sequences(self, sequences, min_support=2, max_length=4):
        """PrefixSpan-style sequential pattern mining.

        Returns [(pattern tuple, support)] where support is the number of sequences containing the pattern.
        """
        seqs = [list(s) for s in sequences]
        results = []
        initial = [(idx, 0) for idx in range(len(seqs))]
        self._prefixspan((), initial, seqs, min_support, max_length, results)
        results.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return results

    def _prefixspan(self, prefix, projections, seqs, min_support, max_length, results):
        candidates = {}
        for seq_idx, pos in projections:
            seq = seqs[seq_idx]
            seen = set()
            for j in range(pos, len(seq)):
                item = seq[j]
                if item in seen:
                    continue
                seen.add(item)
                candidates.setdefault(item, []).append((seq_idx, j + 1))
        for item in sorted(candidates):
            projs = candidates[item]
            support = len({idx for idx, _ in projs})
            if support < min_support:
                continue
            new_prefix = prefix + (item,)
            results.append((new_prefix, support))
            if len(new_prefix) < max_length:
                self._prefixspan(new_prefix, projs, seqs, min_support, max_length, results)

    def build_opening_heatmap(self, game_type="gomoku", depth=6, size=15):
        counts = [[0] * size for _ in range(size)]
        for seq in self.get_move_sequences(game_type):
            for token in seq[:depth]:
                match = _CELL_RE.match(token)
                if not match:
                    continue
                col = ord(match.group(1).upper()) - ord("A")
                row = int(match.group(2)) - 1
                if 0 <= row < size and 0 <= col < size:
                    counts[row][col] += 1
        return counts

    def get_opening_report(self, game_type="gomoku", depth=6, min_support=2):
        sequences = [seq[:depth] for seq in self.get_move_sequences(game_type)]
        return {
            "game_count": len(sequences),
            "heatmap": self.build_opening_heatmap(game_type, depth),
            "patterns": self.mine_frequent_sequences(sequences, min_support=min_support, max_length=4),
        }

    # ------------------------------------------------------------ export
    def export_csv(self, path, days=7, now=None):
        now = time.time() if now is None else now
        names = self._player_names()
        recent = self._window_counts(days, now)
        totals = defaultdict(int)
        finished = defaultdict(int)
        wins = defaultdict(int)
        for g in self._all_games():
            for pid in (g["player1_id"], g["player2_id"]):
                totals[pid] += 1
            if g["status"] == "finished":
                for pid in (g["player1_id"], g["player2_id"]):
                    finished[pid] += 1
                if g["winner_id"] is not None:
                    wins[g["winner_id"]] += 1

        description = [
            "# 字段说明 (Field Description):",
            "# player_id: 玩家编号",
            "# player_name: 玩家名称",
            "# battles_total: 历史对局总数",
            f"# battles_recent_{days}d: 最近{days}天内开始的对局数（滑动窗口频次）",
            "# finished_battles: 已结束对局数",
            "# wins: 获胜局数",
            "# win_rate: 胜率 = wins / finished_battles (0-1)",
        ]
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        player_ids = sorted(set(totals) | set(names))
        with open(path, "w", newline="", encoding="utf-8-sig") as handle:
            for line in description:
                handle.write(line + "\n")
            writer = csv.writer(handle)
            writer.writerow(["player_id", "player_name", "battles_total",
                             f"battles_recent_{days}d", "finished_battles", "wins", "win_rate"])
            for pid in player_ids:
                fin = finished[pid]
                rate = wins[pid] / fin if fin else 0.0
                writer.writerow([pid, names.get(pid, f"玩家#{pid}"), totals[pid],
                                 recent.get(pid, 0), fin, wins[pid], f"{rate:.4f}"])
        return path
