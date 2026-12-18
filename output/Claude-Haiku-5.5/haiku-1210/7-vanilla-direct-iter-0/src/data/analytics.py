"""Data analysis center: activity ranking, win rates, move pattern mining and CSV export."""
import csv
import os
import re
import time
from collections import Counter, defaultdict

from data.database import STATUS_FINISHED, split_moves

BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
GOMOKU_TOKEN = re.compile(r"^([A-O])(\d{1,2})$")
HEAT_SYMBOLS = ".:-=+*#%@"
OPPONENT_LEVELS = (
    ("新手(对手胜率<40%)", 0.0, 0.4),
    ("中级(对手胜率40%-60%)", 0.4, 0.6),
    ("高手(对手胜率>=60%)", 0.6, 1.01),
)


def prefixspan(sequences, min_support, max_len):
    """Mine frequent sequential patterns with the PrefixSpan projection method.

    Returns a list of (pattern_tuple, support) where support is the number of
    distinct sequences containing the pattern as a subsequence.
    """
    results = []

    def mine(prefix, projected):
        if len(prefix) >= max_len:
            return
        support = Counter()
        first_positions = defaultdict(list)
        for seq_index, pos in projected:
            sequence = sequences[seq_index]
            seen = {}
            for idx in range(pos, len(sequence)):
                item = sequence[idx]
                if item not in seen:
                    seen[item] = idx
            for item, idx in seen.items():
                support[item] += 1
                first_positions[item].append((seq_index, idx + 1))
        for item, count in sorted(support.items(), key=lambda kv: (-kv[1], str(kv[0]))):
            if count < min_support:
                continue
            new_prefix = prefix + (item,)
            results.append((new_prefix, count))
            mine(new_prefix, first_positions[item])

    mine((), [(index, 0) for index in range(len(sequences))])
    return results


def _parse_gomoku_token(token):
    match = GOMOKU_TOKEN.match(token.strip().upper())
    if not match:
        return None
    col = COLUMN_LETTERS.index(match.group(1))
    num = int(match.group(2))
    if not 1 <= num <= BOARD_SIZE:
        return None
    return BOARD_SIZE - num, col


class AnalyticsCenter:
    """Computes statistics from stored battle records."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ---------------------------------------------------------------- helpers
    def _player_names(self):
        return {row["player_id"]: row["name"] for row in self.db.get_players()}

    def _games(self, game_type=None, finished_only=False, player_id=None):
        status = STATUS_FINISHED if finished_only else None
        rows = self.db.get_games(game_type=game_type, status=status)
        if player_id is not None:
            rows = [g for g in rows if player_id in (g["player1_id"], g["player2_id"])]
        return rows

    # --------------------------------------------------------- activity ranking
    def get_activity_ranking(self, days):
        """Sliding-window battle frequency ranking for the last `days` days."""
        window_start = time.time() - int(days) * 86400
        counter = Counter()
        for game in self.db.get_games():
            if game["start_time"] >= window_start:
                counter[game["player1_id"]] += 1
                counter[game["player2_id"]] += 1
        names = self._player_names()
        ranking = [
            (names.get(pid, f"已删除选手#{pid}"), count) for pid, count in counter.items()
        ]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ---------------------------------------------------------------- win rates
    def get_win_rate(self, player_id, game_type=None):
        games = self._games(game_type, finished_only=True, player_id=player_id)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Return {period_key: win_rate}; period is 'weekly' or 'monthly'."""
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        pattern = "%Y-W%W" if period == "weekly" else "%Y-%m"
        buckets = defaultdict(lambda: [0, 0])
        for game in self._games(game_type, finished_only=True, player_id=player_id):
            stamp = game["end_time"] or game["start_time"]
            key = time.strftime(pattern, time.localtime(stamp))
            buckets[key][0] += 1
            if game["winner_id"] == player_id:
                buckets[key][1] += 1
        return {key: wins / total for key, (total, wins) in sorted(buckets.items())}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return {level_label: {"games": n, "wins": w, "win_rate": r}}.

        The level of an opponent is derived from that opponent's overall win rate.
        """
        rate_cache = {}

        def opponent_rate(pid):
            if pid not in rate_cache:
                rate_cache[pid] = self.get_win_rate(pid)
            return rate_cache[pid]

        result = {label: {"games": 0, "wins": 0, "win_rate": 0.0} for label, _, _ in OPPONENT_LEVELS}
        for game in self._games(game_type, finished_only=True, player_id=player_id):
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            label = self._level_label(opponent_rate(opponent))
            result[label]["games"] += 1
            if game["winner_id"] == player_id:
                result[label]["wins"] += 1
        for entry in result.values():
            if entry["games"]:
                entry["win_rate"] = entry["wins"] / entry["games"]
        return result

    @staticmethod
    def _level_label(rate):
        for label, low, high in OPPONENT_LEVELS:
            if low <= rate < high:
                return label
        return OPPONENT_LEVELS[-1][0]

    # ------------------------------------------------------- behaviour analysis
    def mine_move_patterns(self, game_type=None, max_len=4, min_support=2, opening_moves=None):
        """Mine frequent move subsequences; returns [(pattern_tuple, support)]."""
        sequences = []
        for game in self._games(game_type):
            tokens = split_moves(game["move_sequence"])
            if opening_moves:
                tokens = tokens[:opening_moves]
            if tokens:
                sequences.append(tokens)
        patterns = prefixspan(sequences, min_support, max_len)
        patterns.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return patterns

    def get_opening_heatmap(self, opening_moves=10):
        """Count how often each gomoku intersection is used within the first moves."""
        matrix = [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        for game in self._games("gomoku"):
            for token in split_moves(game["move_sequence"])[:opening_moves]:
                pos = _parse_gomoku_token(token)
                if pos is not None:
                    matrix[pos[0]][pos[1]] += 1
        return matrix

    def render_opening_heatmap(self, opening_moves=10):
        """Return an ASCII heatmap of gomoku opening moves."""
        matrix = self.get_opening_heatmap(opening_moves)
        max_value = max(max(row) for row in matrix)
        if max_value == 0:
            return "暂无五子棋开局数据，无法生成热力图。"
        lines = [f"开局热力图（每局前 {opening_moves} 手的落点频次）"]
        lines.append("    " + "".join(f"{ch} " for ch in COLUMN_LETTERS))
        levels = len(HEAT_SYMBOLS)
        for row in range(BOARD_SIZE):
            cells = []
            for col in range(BOARD_SIZE):
                value = matrix[row][col]
                if value == 0:
                    cells.append("  ")
                    continue
                index = min(levels - 1, int(value * levels / (max_value + 1)))
                cells.append(HEAT_SYMBOLS[index] + " ")
            lines.append(f"{BOARD_SIZE - row:>3} " + "".join(cells))
        lines.append(f"图例: 空白=未用  {HEAT_SYMBOLS} 由浅到深（最大频次 {max_value}）")
        return "\n".join(lines)

    # ------------------------------------------------------------------ export
    @staticmethod
    def _write_csv(path, title, field_descriptions, header, rows):
        folder = os.path.dirname(os.path.abspath(path))
        os.makedirs(folder, exist_ok=True)
        with open(path, "w", newline="", encoding="utf-8-sig") as handle:
            handle.write(f"# {title}\n")
            handle.write("# 字段说明:\n")
            for name, description in field_descriptions:
                handle.write(f"# {name}: {description}\n")
            writer = csv.writer(handle)
            writer.writerow(header)
            writer.writerows(rows)
        return path

    def export_activity_ranking(self, path, days=7):
        ranking = self.get_activity_ranking(days)
        rows = [(rank, name, count) for rank, (name, count) in enumerate(ranking, 1)]
        return self._write_csv(
            path,
            f"近{days}日对局频率排行",
            [("rank", "排名"), ("player_name", "选手名称"), ("battle_count", "对局场次")],
            ["rank", "player_name", "battle_count"],
            rows,
        )

    def export_win_rates(self, path, game_type=None):
        names = self._player_names()
        rows = []
        for pid, name in names.items():
            games = self._games(game_type, finished_only=True, player_id=pid)
            wins = sum(1 for g in games if g["winner_id"] == pid)
            rate = wins / len(games) if games else 0.0
            rows.append((pid, name, len(games), wins, f"{rate:.4f}"))
        scope = game_type or "all"
        return self._write_csv(
            path,
            f"选手胜率统计（棋种: {scope}）",
            [
                ("player_id", "选手编号"),
                ("player_name", "选手名称"),
                ("finished_games", "已完成对局数"),
                ("wins", "胜场数"),
                ("win_rate", "胜率(0-1)"),
            ],
            ["player_id", "player_name", "finished_games", "wins", "win_rate"],
            rows,
        )

    def export_move_patterns(self, path, game_type="gomoku", max_len=3, min_support=2):
        patterns = self.mine_move_patterns(game_type, max_len=max_len, min_support=min_support)
        rows = [(" ".join(seq), len(seq), support) for seq, support in patterns]
        return self._write_csv(
            path,
            f"高频走法序列（棋种: {game_type}）",
            [
                ("pattern", "走法序列(按顺序的子序列)"),
                ("length", "序列长度"),
                ("support", "支持度(包含该序列的对局数)"),
            ],
            ["pattern", "length", "support"],
            rows,
        )
