"""Analytics center: activity ranking, win rates, opening mining and exports."""

import csv
import time
from collections import defaultdict, deque

SECONDS_PER_DAY = 86400
OPPONENT_LEVELS = ("新手(<5场)", "进阶(5-19场)", "高手(>=20场)")
HEATMAP_LEVELS = ":-=+*#@"
BOARD_DIMENSIONS = {
    "gomoku": (15, 15, "ABCDEFGHIJKLMNO"),
    "xiangqi": (10, 9, "ABCDEFGHI"),
}
GAME_TYPE_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}


def mine_frequent_sequences(sequences, min_support, max_length):
    """PrefixSpan-style sequential pattern mining.

    sequences: iterable of token sequences (e.g. move strings).
    Returns a list of (pattern_tuple, support) sorted by support then length.
    Support counts the number of sequences that contain the pattern as a
    subsequence.
    """
    sequences = [tuple(seq) for seq in sequences]
    results = []

    def grow(prefix, projections):
        if len(prefix) >= max_length:
            return
        buckets = defaultdict(list)
        for seq_idx, pos in projections:
            seq = sequences[seq_idx]
            seen = set()
            for idx in range(pos, len(seq)):
                item = seq[idx]
                if item not in seen:
                    seen.add(item)
                    buckets[item].append((seq_idx, idx + 1))
        for item in sorted(buckets):
            projs = buckets[item]
            if len(projs) >= min_support:
                new_prefix = prefix + (item,)
                results.append((new_prefix, len(projs)))
                grow(new_prefix, projs)

    grow((), [(i, 0) for i in range(len(sequences))])
    results.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
    return results


def split_moves(sequence_text):
    return sequence_text.split() if sequence_text else []


def parse_move_destination(game_type, text):
    """Return the destination (row, col) of a move text, or None."""
    token = text.strip().upper().replace("-", "")
    if game_type == "gomoku":
        labels = BOARD_DIMENSIONS["gomoku"][2]
        if len(token) < 2 or token[0] not in labels or not token[1:].isdigit():
            return None
        return int(token[1:]) - 1, labels.index(token[0])
    if game_type == "xiangqi":
        labels = BOARD_DIMENSIONS["xiangqi"][2]
        if len(token) != 4:
            return None
        if token[0] not in labels or token[2] not in labels:
            return None
        if not token[1].isdigit() or not token[3].isdigit():
            return None
        return int(token[3]), labels.index(token[2])
    return None


def _opponent_level(finished_count):
    if finished_count < 5:
        return OPPONENT_LEVELS[0]
    if finished_count < 20:
        return OPPONENT_LEVELS[1]
    return OPPONENT_LEVELS[2]


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ------------------------------------------------------- player activity
    def get_activity_ranking(self, days, now=None):
        """Battle counts per player within the last `days` days.

        Uses a sliding time window: games are scanned in chronological order,
        and only games whose start time lies inside [now - days, now] are kept
        in the window deque and counted. Returns [(name, count)] sorted by
        count descending, then name.
        """
        if now is None:
            now = time.time()
        window_start = now - days * SECONDS_PER_DAY
        names = self.db.player_names()
        games = sorted(
            (g for g in self.db.fetch_games() if g["start_time"] <= now),
            key=lambda g: g["start_time"],
        )
        window = deque()
        counts = defaultdict(int)
        for game in games:
            if game["start_time"] < window_start:
                continue
            window.append(game)
            counts[game["player1_id"]] += 1
            counts[game["player2_id"]] += 1
        while window and window[0]["start_time"] < window_start:
            window.popleft()
        result = []
        for pid, count in counts.items():
            if count > 0:
                result.append((names.get(pid, "未知玩家"), count))
        result.sort(key=lambda item: (-item[1], item[0]))
        return result

    # ----------------------------------------------------------- win rates
    def get_win_rate(self, player_id, game_type=None):
        games = self._player_finished_games(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Win rate per week ('%G-W%V') or month ('%Y-%m'). Returns dict."""
        buckets = defaultdict(lambda: [0, 0])
        for game in self._player_finished_games(player_id, game_type):
            when = time.localtime(game["start_time"])
            if period == "monthly":
                key = time.strftime("%Y-%m", when)
            else:
                key = time.strftime("%G-W%V", when)
            buckets[key][1] += 1
            if game["winner_id"] == player_id:
                buckets[key][0] += 1
        return {
            key: (wins / total if total else 0.0)
            for key, (wins, total) in sorted(buckets.items())
        }

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Win rate grouped by opponent level (based on opponent experience)."""
        all_finished = self.db.fetch_games(finished_only=True)
        experience = defaultdict(int)
        for game in all_finished:
            experience[game["player1_id"]] += 1
            experience[game["player2_id"]] += 1
        stats = {level: [0, 0] for level in OPPONENT_LEVELS}
        for game in self._player_finished_games(player_id, game_type):
            opponent = (game["player2_id"] if game["player1_id"] == player_id
                        else game["player1_id"])
            level = _opponent_level(experience[opponent])
            stats[level][1] += 1
            if game["winner_id"] == player_id:
                stats[level][0] += 1
        return {
            level: (wins / total if total else 0.0)
            for level, (wins, total) in stats.items()
        }

    def _player_finished_games(self, player_id, game_type=None):
        return [
            g for g in self.db.fetch_games(game_type=game_type, finished_only=True)
            if player_id in (g["player1_id"], g["player2_id"])
        ]

    def get_player_summaries(self, game_type=None):
        """Rows of (player_id, name, games, wins, win_rate) for all players."""
        rows = []
        for player in self.db.list_players():
            pid = player["player_id"]
            games = self._player_finished_games(pid, game_type)
            wins = sum(1 for g in games if g["winner_id"] == pid)
            rate = wins / len(games) if games else 0.0
            rows.append((pid, player["name"], len(games), wins, rate))
        return rows

    # ----------------------------------------------------- opening analysis
    def get_frequent_openings(self, game_type, min_support=2, max_length=3,
                              first_n=10):
        """Frequent move subsequences in the first `first_n` moves of games."""
        sequences = []
        for game in self.db.fetch_games(game_type=game_type):
            moves = split_moves(game["move_sequence"])[:first_n]
            if moves:
                sequences.append(moves)
        if not sequences:
            return []
        return mine_frequent_sequences(sequences, min_support, max_length)

    def build_opening_heatmap(self, game_type, first_n=10):
        """ASCII heatmap of destination frequencies within the opening moves."""
        if game_type not in BOARD_DIMENSIONS:
            return "不支持的游戏类型。"
        rows, cols, labels = BOARD_DIMENSIONS[game_type]
        counts = [[0] * cols for _ in range(rows)]
        for game in self.db.fetch_games(game_type=game_type):
            for move in split_moves(game["move_sequence"])[:first_n]:
                pos = parse_move_destination(game_type, move)
                if pos is not None and 0 <= pos[0] < rows and 0 <= pos[1] < cols:
                    counts[pos[0]][pos[1]] += 1
        max_count = max(max(row) for row in counts)
        title = "开局热力图（%s，前%d步落点频次）" % (
            GAME_TYPE_NAMES.get(game_type, game_type), first_n)
        lines = [title]
        lines.append("    " + "".join(label + " " for label in labels[:cols]).rstrip())
        for r in range(rows):
            label = "%2d" % (r + 1) if game_type == "gomoku" else "%2d" % r
            cells = []
            for c in range(cols):
                count = counts[r][c]
                if count == 0 or max_count == 0:
                    cells.append(". ")
                else:
                    idx = min(len(HEATMAP_LEVELS) - 1,
                              (count * len(HEATMAP_LEVELS)) // (max_count + 1))
                    cells.append(HEATMAP_LEVELS[idx] + " ")
            lines.append("%s  %s" % (label, "".join(cells).rstrip()))
        lines.append("图例: . 无落点  %s 频次由低到高（@ 最高）" % HEATMAP_LEVELS[:-1])
        if max_count == 0:
            lines.append("暂无可用的开局数据。")
        return "\n".join(lines)

    # ------------------------------------------------------------- exports
    def export_csv(self, path, columns, rows, descriptions):
        """Write CSV with a field description header block.

        descriptions: list of (field_name, description) pairs.
        """
        with open(path, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)
            writer.writerow(["# 字段说明"])
            for name, desc in descriptions:
                writer.writerow(["# " + name, desc])
            writer.writerow(columns)
            writer.writerows(rows)
        return path

    def export_activity_ranking(self, path, days=7, now=None):
        ranking = self.get_activity_ranking(days, now=now)
        rows = [(rank, name, count) for rank, (name, count) in enumerate(ranking, 1)]
        return self.export_csv(
            path,
            ["rank", "player_name", "battle_count"],
            rows,
            [
                ("rank", "排名（按最近%d天对局场次降序）" % days),
                ("player_name", "玩家名称"),
                ("battle_count", "最近%d天参与对局场次" % days),
            ],
        )

    def export_player_summary(self, path, game_type=None):
        summaries = self.get_player_summaries(game_type)
        rows = [
            (pid, name, games, wins, "%.4f" % rate)
            for pid, name, games, wins, rate in summaries
        ]
        return self.export_csv(
            path,
            ["player_id", "player_name", "finished_games", "wins", "win_rate"],
            rows,
            [
                ("player_id", "玩家唯一编号"),
                ("player_name", "玩家名称"),
                ("finished_games", "已完成对局场次"),
                ("wins", "获胜场次"),
                ("win_rate", "胜率（0-1之间的小数）"),
            ],
        )
