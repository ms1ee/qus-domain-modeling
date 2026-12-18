"""Data analysis center: activity ranking, win rates, sequence mining, heatmap and CSV export."""
import csv
import re
import time
from collections import Counter, defaultdict
from itertools import combinations

DAY_SECONDS = 86400
COLS = "ABCDEFGHIJKLMNO"
FILES = "abcdefghi"
HEAT_CHARS = " .:-=+*#%@"


def opponent_level(total_finished_games):
    if total_finished_games < 5:
        return "新手(<5局)"
    if total_finished_games < 20:
        return "中级(5-19局)"
    return "高手(>=20局)"


class AnalyticsCenter:
    """Computes statistics over the stored battle records."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ----- activity -----
    def get_activity_ranking(self, days, now=None):
        """Sliding-window frequency ranking: battles started within the last `days` days.

        Returns a list of (player name, battle count) sorted by count descending.
        """
        now = time.time() if now is None else now
        since = int(now - days * DAY_SECONDS)
        counter = Counter()
        for game in self.db.fetch_games(since=since):
            counter[game["player1_id"]] += 1
            counter[game["player2_id"]] += 1
        ranking = sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))
        return [(self.db.get_player_name(pid), count) for pid, count in ranking]

    # ----- win rates -----
    def _finished_games(self, player_id=None, game_type=None):
        games = self.db.fetch_games(game_type=game_type, status="finished")
        if player_id is None:
            return games
        return [g for g in games if player_id in (g["player1_id"], g["player2_id"])]

    def get_win_rate(self, player_id, game_type=None):
        games = self._finished_games(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_finished_count(self, player_id, game_type=None):
        return len(self._finished_games(player_id, game_type))

    def win_rate_by_game_type(self, player_id):
        return {gt: self.get_win_rate(player_id, gt) for gt in ("gomoku", "xiangqi")}

    def win_rate_by_period(self, player_id, period="week", game_type=None):
        if period == "week":
            fmt = "%Y-W%W"
        elif period == "month":
            fmt = "%Y-%m"
        else:
            raise ValueError("period 必须为 week 或 month")
        buckets = defaultdict(lambda: [0, 0])
        for g in self._finished_games(player_id, game_type):
            ts = g["end_time"] or g["start_time"]
            label = time.strftime(fmt, time.localtime(ts))
            buckets[label][1] += 1
            if g["winner_id"] == player_id:
                buckets[label][0] += 1
        return {label: wins / total for label, (wins, total) in sorted(buckets.items())}

    def win_rate_by_opponent_level(self, player_id, game_type=None):
        finished_all = self.db.fetch_games(status="finished")
        totals = Counter()
        for g in finished_all:
            totals[g["player1_id"]] += 1
            totals[g["player2_id"]] += 1
        buckets = defaultdict(lambda: [0, 0])
        for g in self._finished_games(player_id, game_type):
            opp = g["player2_id"] if g["player1_id"] == player_id else g["player1_id"]
            level = opponent_level(totals[opp])
            buckets[level][1] += 1
            if g["winner_id"] == player_id:
                buckets[level][0] += 1
        return {lvl: wins / total for lvl, (wins, total) in buckets.items()}

    # ----- behaviour analysis -----
    def opening_sequences(self, game_type, prefix_len=6):
        sequences = []
        for g in self.db.fetch_games(game_type=game_type):
            tokens = [t for t in g["move_sequence"].split(";") if t]
            if tokens:
                sequences.append(tokens[:prefix_len])
        return sequences

    def mine_frequent_patterns(self, game_type, prefix_len=6, min_support=2, max_len=3):
        """SPMF-style sequential pattern mining over opening prefixes.

        Enumerates ordered (gap-allowed) subsequences of length 2..max_len in each
        game's opening; support is the number of games containing the pattern.
        Returns list of (pattern list, support) sorted by support descending.
        """
        support = Counter()
        for seq in self.opening_sequences(game_type, prefix_len):
            found = set()
            for k in range(2, max_len + 1):
                for idx in combinations(range(len(seq)), k):
                    found.add(tuple(seq[i] for i in idx))
            support.update(found)
        result = [(list(p), n) for p, n in support.items() if n >= min_support]
        result.sort(key=lambda item: (-item[1], len(item[0]), item[0]))
        return result

    def _token_to_cell(self, game_type, token):
        if game_type == "gomoku":
            m = re.fullmatch(r"([A-O])(\d{1,2})", token.upper())
            if not m:
                return None
            num = int(m.group(2))
            if not 1 <= num <= 15:
                return None
            return num - 1, COLS.index(m.group(1))
        m = re.fullmatch(r"([a-i])(\d)([a-i])(\d)", token.lower())
        if not m:
            return None
        return int(m.group(4)), FILES.index(m.group(3))

    def opening_heatmap(self, game_type="gomoku", prefix_len=10):
        shape = (15, 15) if game_type == "gomoku" else (10, 9)
        counts = [[0] * shape[1] for _ in range(shape[0])]
        for g in self.db.fetch_games(game_type=game_type):
            tokens = [t for t in g["move_sequence"].split(";") if t][:prefix_len]
            for token in tokens:
                cell = self._token_to_cell(game_type, token)
                if cell is not None:
                    r, c = cell
                    counts[r][c] += 1
        return counts

    def render_heatmap(self, counts):
        if not counts or not counts[0]:
            return "(无数据)"
        rows, cols = len(counts), len(counts[0])
        letters = COLS[:cols] if cols == 15 else FILES[:cols]
        max_v = max(max(row) for row in counts)
        lines = ["Opening Heatmap (ASCII)", "   " + "".join(f"{ch:<2}" for ch in letters)]
        for i, row in enumerate(counts):
            cells = []
            for v in row:
                if v == 0 or max_v == 0:
                    ch = HEAT_CHARS[0]
                else:
                    ch = HEAT_CHARS[max(1, round(v / max_v * (len(HEAT_CHARS) - 1)))]
                cells.append(ch * 2)
            label = i + 1 if rows == 15 else i
            lines.append(f"{label:>2} " + "".join(cells))
        lines.append(f"图例：' '=0  '.'低频 ... '@'最高频（最大值 {max_v}）")
        return "\n".join(lines)

    # ----- export -----
    @staticmethod
    def _write_block(writer, title, description, headers, rows):
        writer.writerow([f"# {title}", description])
        writer.writerow(headers)
        for row in rows:
            writer.writerow(row)
        writer.writerow([])

    def export_csv(self, file_path, days=7, now=None):
        """Export analysis results to CSV. Each block starts with a field description row."""
        now = time.time() if now is None else now
        with open(file_path, "w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.writer(fh)
            writer.writerow(["# 说明", "本文件包含活跃度、胜率、开局模式和热力图四个分析板块"])
            writer.writerow([])

            ranking = self.get_activity_ranking(days, now=now)
            self._write_block(
                writer, "ACTIVITY_RANKING",
                f"近{days}天滑动窗口对战频率: rank=排名, player_name=玩家名称, battle_count=参与对局次数",
                ["rank", "player_name", "battle_count"],
                [(i + 1, name, count) for i, (name, count) in enumerate(ranking)],
            )

            win_rows = []
            for player in self.db.list_players():
                pid = player["id"]
                for gt in (None, "gomoku", "xiangqi"):
                    total = self.get_finished_count(pid, gt)
                    if total == 0:
                        continue
                    win_rows.append((pid, player["name"], gt or "all",
                                     f"{self.get_win_rate(pid, gt):.4f}", total))
            self._write_block(
                writer, "WIN_RATE",
                "胜率统计: player_id=玩家编号, player_name=玩家名称, game_type=游戏类型(all为全部), "
                "win_rate=胜率(0-1), total_finished_games=已完成对局数",
                ["player_id", "player_name", "game_type", "win_rate", "total_finished_games"],
                win_rows,
            )

            patterns = self.mine_frequent_patterns("gomoku")
            self._write_block(
                writer, "OPENING_PATTERNS",
                "五子棋高频开局序列: pattern=有序落子序列(以分号分隔), support=包含该模式的对局数",
                ["pattern", "support"],
                [(";".join(p), s) for p, s in patterns],
            )

            heat = self.opening_heatmap("gomoku")
            heat_rows = [(r + 1, COLS[c], v) for r, row in enumerate(heat)
                         for c, v in enumerate(row) if v > 0]
            self._write_block(
                writer, "OPENING_HEATMAP",
                "五子棋开局热力图数据: row=行号(1-15), column=列字母, count=前10手落子次数",
                ["row", "column", "count"],
                heat_rows,
            )
        return file_path
