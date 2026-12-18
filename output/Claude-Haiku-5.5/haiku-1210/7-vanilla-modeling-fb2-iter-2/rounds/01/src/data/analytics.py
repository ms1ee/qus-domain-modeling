"""Data analysis: activity ranking, win rates, opening patterns, heatmap and CSV export."""

import csv
import os
import time
from collections import Counter, defaultdict, deque

from game.gomoku import BOARD_SIZE, parse_coordinate

DAY_SECONDS = 86400
OPENING_MOVES = 10
PERIOD_FORMATS = {"weekly": "%G-W%V", "monthly": "%Y-%m"}
OPPONENT_LEVELS = ("新手", "中级", "高手")
HEAT_SCALE = ".:-=*#%@"


def classify_opponent_level(total_finished_games):
    """Opponent level derived from the number of finished battles they have played."""
    if total_finished_games < 5:
        return "新手"
    if total_finished_games < 20:
        return "中级"
    return "高手"


class AnalyticsCenter:
    def __init__(self, db_manager):
        self.db = db_manager

    # ----- helpers -----------------------------------------------------
    def _name_map(self):
        return {row["player_id"]: row["name"] for row in self.db.list_players()}

    def _battles_of(self, player_id, game_type=None, finished_only=True):
        rows = self.db.query_battles(game_type=game_type, finished_only=finished_only)
        return [b for b in rows if player_id in (b["player1_id"], b["player2_id"])]

    # ----- activity ----------------------------------------------------
    def get_activity_ranking(self, days=7, now=None):
        """Sliding-window frequency ranking: list of (player name, battle count)."""
        now = time.time() if now is None else now
        window = days * DAY_SECONDS
        lower = now - window
        battles = self.db.query_battles(since=lower)
        names = self._name_map()
        per_player = defaultdict(deque)
        for battle in sorted(battles, key=lambda b: b["start_time"]):
            for pid in {battle["player1_id"], battle["player2_id"]}:
                per_player[pid].append(battle["start_time"])
        ranking = []
        for pid, times in per_player.items():
            while times and times[0] < lower:
                times.popleft()
            if times:
                ranking.append((names.get(pid, pid), len(times)))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates ---------------------------------------------------
    def get_win_rate(self, player_id, game_type=None):
        battles = self._battles_of(player_id, game_type)
        if not battles:
            return 0.0
        wins = sum(1 for b in battles if b["winner_id"] == player_id)
        return wins / len(battles)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Returns list of (period label, games, wins, win rate)."""
        if period not in PERIOD_FORMATS:
            raise ValueError(f"unsupported period: {period}")
        buckets = defaultdict(lambda: [0, 0])
        for battle in self._battles_of(player_id, game_type):
            label = time.strftime(PERIOD_FORMATS[period], time.localtime(battle["start_time"]))
            buckets[label][0] += 1
            if battle["winner_id"] == player_id:
                buckets[label][1] += 1
        return [
            (label, games, wins, wins / games)
            for label, (games, wins) in sorted(buckets.items())
        ]

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Returns dict level -> (games, wins, win rate)."""
        finished = self.db.query_battles(game_type=game_type, finished_only=True)
        totals = Counter()
        for battle in finished:
            totals[battle["player1_id"]] += 1
            totals[battle["player2_id"]] += 1
        stats = {level: [0, 0] for level in OPPONENT_LEVELS}
        for battle in finished:
            if player_id not in (battle["player1_id"], battle["player2_id"]):
                continue
            opponent = battle["player2_id"] if battle["player1_id"] == player_id else battle["player1_id"]
            level = classify_opponent_level(totals[opponent])
            stats[level][0] += 1
            if battle["winner_id"] == player_id:
                stats[level][1] += 1
        result = {}
        for level, (games, wins) in stats.items():
            result[level] = (games, wins, wins / games if games else 0.0)
        return result

    # ----- opening analysis --------------------------------------------
    def get_opening_patterns(self, opening_moves=OPENING_MOVES, length=3,
                             min_support=2, top_n=10):
        """Frequent contiguous move sub-sequences in the opening (Gomoku).

        Returns list of (sequence, support) where support = number of games containing it.
        """
        counter = Counter()
        for battle in self.db.query_battles(game_type="gomoku", finished_only=True):
            tokens = (battle["move_sequence"] or "").split()[:opening_moves]
            seen = set()
            for n in range(2, min(length, len(tokens)) + 1):
                for i in range(len(tokens) - n + 1):
                    seen.add(" ".join(tokens[i:i + n]))
            counter.update(seen)
        patterns = [(seq, sup) for seq, sup in counter.items() if sup >= min_support]
        patterns.sort(key=lambda item: (-item[1], -len(item[0].split()), item[0]))
        return patterns[:top_n]

    def get_opening_heatmap(self, opening_moves=OPENING_MOVES):
        grid = [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        for battle in self.db.query_battles(game_type="gomoku", finished_only=True):
            tokens = (battle["move_sequence"] or "").split()[:opening_moves]
            for token in tokens:
                pos = parse_coordinate(token, BOARD_SIZE)
                if pos is not None:
                    grid[pos[0]][pos[1]] += 1
        return grid

    @staticmethod
    def render_heatmap(grid):
        size = len(grid)
        max_value = max((max(row) for row in grid), default=0)
        lines = [
            f"开局热力图（前{OPENING_MOVES}手，'+'=无落子，'.'最低 → '@'最高）",
            "    " + " ".join(chr(ord("A") + c) for c in range(size)),
        ]
        for r in range(size):
            label = size - r
            cells = []
            for value in grid[r]:
                if value == 0:
                    cells.append("+")
                else:
                    idx = min(len(HEAT_SCALE) - 1, int(value / max_value * len(HEAT_SCALE)))
                    cells.append(HEAT_SCALE[idx])
            lines.append(f"{label:>3} " + " ".join(cells))
        return "\n".join(lines)

    # ----- CSV export --------------------------------------------------
    @staticmethod
    def _write_csv(path, description, header, rows):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", newline="", encoding="utf-8-sig") as fh:
            for line in description:
                fh.write("# " + line + "\n")
            writer = csv.writer(fh)
            writer.writerow(header)
            writer.writerows(rows)
        return path

    def export_activity_csv(self, path, days=7):
        ranking = self.get_activity_ranking(days)
        description = [
            "report_type: activity_ranking",
            f"window_days: sliding window of {days} days ending now",
            "rank: 排名",
            "player_name: 玩家名称",
            "battle_count: 窗口内参与对局次数",
        ]
        rows = [(i, name, count) for i, (name, count) in enumerate(ranking, 1)]
        return self._write_csv(path, description, ["rank", "player_name", "battle_count"], rows)

    def export_win_rate_csv(self, path, game_type=None):
        description = [
            "report_type: win_rate",
            f"game_type: {game_type or 'all'}",
            "player_id: 玩家编号",
            "player_name: 玩家名称",
            "games: 已完成对局数",
            "wins: 胜场",
            "win_rate_percent: 胜率(%)",
        ]
        rows = []
        for player in self.db.list_players():
            battles = self._battles_of(player["player_id"], game_type)
            wins = sum(1 for b in battles if b["winner_id"] == player["player_id"])
            rate = (wins / len(battles) * 100) if battles else 0.0
            rows.append((player["player_id"], player["name"], len(battles), wins, f"{rate:.2f}"))
        return self._write_csv(
            path, description,
            ["player_id", "player_name", "games", "wins", "win_rate_percent"], rows,
        )

    def export_opening_csv(self, path, opening_moves=OPENING_MOVES):
        patterns = self.get_opening_patterns(opening_moves=opening_moves, top_n=50)
        description = [
            "report_type: opening_sequence_patterns",
            f"opening_moves: first {opening_moves} moves per game",
            "rank: 排名",
            "sequence: 连续走法序列",
            "support: 包含该序列的对局数",
        ]
        rows = [(i, seq, sup) for i, (seq, sup) in enumerate(patterns, 1)]
        return self._write_csv(path, description, ["rank", "sequence", "support"], rows)
