"""Data analysis center: activity ranking, win rates, sequence mining and CSV export."""
import csv
import os
import time
from collections import Counter, deque

from game.gomoku import BOARD_SIZE, COLUMN_LETTERS, parse_coordinate

SECONDS_PER_DAY = 86400
HEAT_LEVELS = " .:-=+*#%@"
OPPONENT_LEVELS = ("新手", "进阶", "高手")


def _pid(player):
    """Accept either a player ID or a Player-like object."""
    return getattr(player, "player_id", player)


def opponent_level(finished_count):
    if finished_count < 5:
        return "新手"
    if finished_count < 20:
        return "进阶"
    return "高手"


class AnalyticsCenter:
    """Statistics and mining over the stored battle records."""

    def __init__(self, db_manager):
        self.db = db_manager

    def _player_names(self):
        return {p["player_id"]: p["name"] for p in self.db.list_players()}

    def _finished_games(self, player_id, game_type=None):
        pid = _pid(player_id)
        return [
            g for g in self.db.list_games(status="finished", game_type=game_type)
            if pid in (g["player1_id"], g["player2_id"])
        ]

    # ------------------------------------------------------- activity ranking
    def get_activity_ranking(self, days=7, now=None):
        """Battle count per player within the last `days` days using a sliding window
        over game start times (Frequency component of RFM).
        Returns a list of (player name, battle count) sorted by count descending."""
        if days <= 0:
            return []
        now = int(time.time()) if now is None else int(now)
        window_start = now - days * SECONDS_PER_DAY

        events = sorted(
            (g for g in self.db.list_games()
             if window_start <= g["start_time"] <= now),
            key=lambda g: g["start_time"],
        )

        window = deque()
        counts = Counter()
        for game in events:
            window.append(game)
            counts[game["player1_id"]] += 1
            counts[game["player2_id"]] += 1
            # slide: drop games that fell out of the window ending at this event
            while window and window[0]["start_time"] < game["start_time"] - days * SECONDS_PER_DAY:
                old = window.popleft()
                counts[old["player1_id"]] -= 1
                counts[old["player2_id"]] -= 1

        names = self._player_names()
        result = [(names.get(pid, str(pid)), cnt) for pid, cnt in counts.items() if cnt > 0]
        result.sort(key=lambda item: (-item[1], item[0]))
        return result

    # --------------------------------------------------------------- win rate
    def get_win_rate(self, player_id, game_type=None):
        pid = _pid(player_id)
        games = self._finished_games(pid, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == pid)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="week"):
        """Returns list of (period label, win rate, games) ordered by period."""
        pid = _pid(player_id)
        fmt = {"week": "%Y-W%W", "month": "%Y-%m"}.get(period)
        if fmt is None:
            raise ValueError("period must be 'week' or 'month'")
        stats = {}
        for g in self._finished_games(pid):
            label = time.strftime(fmt, time.localtime(g["start_time"]))
            total, wins = stats.get(label, (0, 0))
            stats[label] = (total + 1, wins + (1 if g["winner_id"] == pid else 0))
        return [(label, wins / total, total) for label, (total, wins) in sorted(stats.items())]

    def get_win_rate_by_opponent_level(self, player_id):
        """Returns {level: (win rate, games)} where the opponent level is based on
        the opponent's number of finished games."""
        pid = _pid(player_id)
        finished_counts = Counter()
        for g in self.db.list_games(status="finished"):
            finished_counts[g["player1_id"]] += 1
            finished_counts[g["player2_id"]] += 1
        stats = {level: [0, 0] for level in OPPONENT_LEVELS}
        for g in self._finished_games(pid):
            opponent = g["player2_id"] if g["player1_id"] == pid else g["player1_id"]
            level = opponent_level(finished_counts[opponent])
            stats[level][0] += 1
            if g["winner_id"] == pid:
                stats[level][1] += 1
        return {
            level: ((wins / total) if total else 0.0, total)
            for level, (total, wins) in stats.items()
        }

    # ------------------------------------------------ sequence pattern mining
    def _prefix_span(self, sequences, prefix, min_support, max_len, results):
        """PrefixSpan-style recursive projection for sequential pattern mining."""
        if len(prefix) >= max_len:
            return
        counter = Counter()
        for seq in sequences:
            counter.update(set(seq))
        for item, support in sorted(counter.items()):
            if support < min_support:
                continue
            new_prefix = prefix + (item,)
            results.append((new_prefix, support))
            projected = []
            for seq in sequences:
                if item in seq:
                    idx = seq.index(item)
                    projected.append(seq[idx + 1:])
            self._prefix_span(projected, new_prefix, min_support, max_len, results)

    def get_frequent_sequences(self, game_type="gomoku", min_support=2, max_len=3, first_n=10):
        """Frequent opening move sequences (length >= 2) as list of (pattern, support)."""
        sequences = []
        for g in self.db.list_games(status="finished", game_type=game_type):
            moves = tuple((g["move_sequence"] or "").split()[:first_n])
            if moves:
                sequences.append(moves)
        results = []
        self._prefix_span(sequences, (), min_support, max_len, results)
        results = [(p, s) for p, s in results if len(p) >= 2]
        results.sort(key=lambda x: (-x[1], -len(x[0]), x[0]))
        return results[:20]

    # ------------------------------------------------------- opening heatmap
    def get_opening_counts(self, game_type="gomoku", first_n=10):
        size = BOARD_SIZE
        counts = [[0] * size for _ in range(size)]
        if game_type != "gomoku":
            return counts
        for g in self.db.list_games(status="finished", game_type=game_type):
            for mv in (g["move_sequence"] or "").split()[:first_n]:
                pos = parse_coordinate(mv, size)
                if pos is not None:
                    counts[pos[0]][pos[1]] += 1
        return counts

    def get_opening_heatmap(self, game_type="gomoku", first_n=10):
        """ASCII heatmap of the first `first_n` moves of finished gomoku games."""
        counts = self.get_opening_counts(game_type, first_n)
        max_count = max(max(row) for row in counts)
        if max_count == 0:
            return "暂无开局数据，无法生成热力图。"
        levels = len(HEAT_LEVELS) - 1
        lines = [
            f"开局热力图（前{first_n}手，字符越密集表示落子越频繁）",
            f"图例: '{HEAT_LEVELS[0]}'=无  '{HEAT_LEVELS[-1]}'=最高",
            "    " + "".join(f"{letter} " for letter in COLUMN_LETTERS[:BOARD_SIZE]),
        ]
        for r in range(BOARD_SIZE):
            cells = []
            for c in range(BOARD_SIZE):
                cnt = counts[r][c]
                if cnt == 0:
                    ch = HEAT_LEVELS[0]
                else:
                    ch = HEAT_LEVELS[min(levels, 1 + int(cnt * levels / max_count))]
                cells.append(ch * 2)
            lines.append(f"{r + 1:>3} " + "".join(cells))
        return "\n".join(lines)

    # ------------------------------------------------------------ CSV export
    def export_csv(self, filepath, description_lines, header, rows):
        directory = os.path.dirname(os.path.abspath(filepath))
        os.makedirs(directory, exist_ok=True)
        with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
            for line in description_lines:
                f.write(f"# {line}\n")
            writer = csv.writer(f)
            writer.writerow(header)
            writer.writerows(rows)
        return filepath

    def export_ranking_csv(self, filepath, days=7, now=None):
        ranking = self.get_activity_ranking(days, now)
        rows = [(i, name, count) for i, (name, count) in enumerate(ranking, 1)]
        description = [
            f"近{days}日对局活跃度排名（滑动窗口算法）",
            "字段说明: rank=排名; player_name=玩家名称; battle_count=窗口内参与的对局数",
        ]
        return self.export_csv(filepath, description,
                               ["rank", "player_name", "battle_count"], rows)

    def export_win_rate_csv(self, filepath):
        rows = []
        for p in self.db.list_players():
            pid = p["player_id"]
            rows.append((
                pid,
                p["name"],
                round(self.get_win_rate(pid), 4),
                round(self.get_win_rate(pid, "gomoku"), 4),
                round(self.get_win_rate(pid, "xiangqi"), 4),
                len(self._finished_games(pid)),
            ))
        description = [
            "玩家胜率统计",
            "字段说明: player_id=玩家ID; player_name=玩家名称; overall_win_rate=总胜率; "
            "gomoku_win_rate=五子棋胜率; xiangqi_win_rate=象棋胜率; finished_games=已结束对局数",
        ]
        return self.export_csv(
            filepath, description,
            ["player_id", "player_name", "overall_win_rate", "gomoku_win_rate",
             "xiangqi_win_rate", "finished_games"],
            rows,
        )
