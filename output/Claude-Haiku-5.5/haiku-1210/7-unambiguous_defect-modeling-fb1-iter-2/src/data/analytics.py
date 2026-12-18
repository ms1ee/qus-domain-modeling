"""Analytics center: activity ranking, win rates, opening heatmap, sequence mining and CSV export."""
import csv
import datetime
import os
import re
import time
from collections import Counter, defaultdict

SECONDS_PER_DAY = 86400
BOARD_SIZE = 15
HEAT_SHADES = " .:-=+*#%@"
GOMOKU_MOVE_RE = re.compile(r"^([A-Oa-o])(\d{1,2})$")


def opponent_level(games_played):
    """Map an opponent's number of finished games to a skill level label."""
    if games_played < 5:
        return "novice"
    if games_played < 15:
        return "intermediate"
    return "expert"


def _other_player(game, player_id):
    return game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]


def _parse_gomoku_move(text):
    match = GOMOKU_MOVE_RE.match(text)
    if not match:
        return None
    col = ord(match.group(1).upper()) - ord("A")
    row = int(match.group(2)) - 1
    if 0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE:
        return row, col
    return None


class AnalyticsCenter:
    """Computes statistics from stored battle data."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ----- activity -----
    def get_activity_ranking(self, days=7, now=None):
        """Battle frequency ranking within a sliding window of the last `days` days.

        Returns a list of (player name, battle count) sorted by count descending.
        """
        now = time.time() if now is None else now
        since = now - days * SECONDS_PER_DAY
        counts = Counter()
        for game in self.db.list_games(since=since):
            counts[game["player1_id"]] += 1
            counts[game["player2_id"]] += 1
        ordered = sorted(
            counts.items(),
            key=lambda item: (-item[1], self.db.get_player_name(item[0])),
        )
        return [(self.db.get_player_name(pid), count) for pid, count in ordered]

    # ----- win rates -----
    def get_win_rate(self, player_id, game_type=None):
        games = self.db.list_finished_games(game_type=game_type, player_id=player_id)
        if not games:
            return 0.0
        wins = sum(1 for game in games if game["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period_type="weekly", game_type=None):
        """Win rate grouped by ISO week ('weekly') or calendar month ('monthly')."""
        if period_type not in ("weekly", "monthly"):
            raise ValueError("period_type must be 'weekly' or 'monthly'")
        buckets = defaultdict(lambda: [0, 0, None])
        for game in self.db.list_finished_games(game_type=game_type, player_id=player_id):
            moment = datetime.datetime.fromtimestamp(game["start_time"])
            if period_type == "weekly":
                key = moment.strftime("%G-W%V")
                start = (moment - datetime.timedelta(days=moment.weekday())).date()
            else:
                key = moment.strftime("%Y-%m")
                start = moment.replace(day=1).date()
            bucket = buckets[key]
            bucket[0] += 1
            if game["winner_id"] == player_id:
                bucket[1] += 1
            bucket[2] = start
        results = []
        for key in sorted(buckets):
            total, wins, start = buckets[key]
            results.append({
                "period": key,
                "period_start": start.isoformat(),
                "total_games": total,
                "win_count": wins,
                "win_rate": round(wins / total, 4) if total else 0.0,
            })
        return results

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Win statistics split by the opponent's skill level (derived from activity)."""
        all_games = self.db.list_finished_games(game_type=game_type)
        appearances = Counter()
        for game in all_games:
            appearances[game["player1_id"]] += 1
            appearances[game["player2_id"]] += 1
        stats = {"novice": [0, 0], "intermediate": [0, 0], "expert": [0, 0]}
        for game in all_games:
            if player_id not in (game["player1_id"], game["player2_id"]):
                continue
            level = opponent_level(appearances[_other_player(game, player_id)])
            stats[level][0] += 1
            if game["winner_id"] == player_id:
                stats[level][1] += 1
        result = {}
        for level, (total, wins) in stats.items():
            result[level] = {
                "total_games": total,
                "win_count": wins,
                "win_rate": round(wins / total, 4) if total else 0.0,
            }
        return result

    # ----- behaviour analysis -----
    def get_opening_heatmap(self, game_type="gomoku", opening_moves=5):
        """Count how often each board cell is used within the first `opening_moves` moves.

        Returns (counts grid, ASCII heatmap string).
        """
        counts = [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        for game in self.db.list_games(game_type=game_type):
            for notation in game["move_sequence"].split()[:opening_moves]:
                pos = _parse_gomoku_move(notation)
                if pos is not None:
                    counts[pos[0]][pos[1]] += 1
        return counts, self.render_heatmap(counts)

    @staticmethod
    def render_heatmap(counts):
        """Render a count grid as an ASCII heatmap."""
        max_value = max((max(row) for row in counts), default=0)
        levels = len(HEAT_SHADES)
        lines = ["Opening Heatmap (first moves frequency, gomoku)"]
        lines.append("   " + " ".join(chr(ord("A") + c) for c in range(BOARD_SIZE)))
        for r, row in enumerate(counts):
            chars = []
            for value in row:
                if max_value == 0 or value == 0:
                    index = 0
                else:
                    index = 1 + int(value / max_value * (levels - 2))
                chars.append(HEAT_SHADES[min(index, levels - 1)])
            lines.append(f"{r + 1:>2} " + " ".join(chars))
        lines.append(f"Legend: ' ' = unused, '@' = most frequent (max count = {max_value})")
        return "\n".join(lines)

    def mine_sequence_patterns(self, game_type="gomoku", opening_moves=10, min_support=2,
                               max_length=3):
        """Mine frequent contiguous move sequences (SPMF-style, pure Python).

        Returns a list of (sequence, support) where support is the number of
        battles containing the sequence, sorted by support descending.
        """
        support = Counter()
        for game in self.db.list_games(game_type=game_type):
            moves = game["move_sequence"].split()[:opening_moves]
            seen = set()
            for length in range(2, max_length + 1):
                for start in range(len(moves) - length + 1):
                    seen.add(" ".join(moves[start:start + length]))
            support.update(seen)
        patterns = [(seq, count) for seq, count in support.items() if count >= min_support]
        patterns.sort(key=lambda item: (-item[1], -len(item[0].split()), item[0]))
        return patterns

    # ----- export -----
    def export_csv(self, report_type, file_path, days=7, game_type="gomoku", period_type="weekly"):
        """Export an analysis report to CSV with a field description header.

        report_type: 'activity_ranking' | 'win_rate' | 'win_rate_by_period' | 'opening_patterns'
        """
        if report_type == "activity_ranking":
            description = [
                "rank: 排名（按窗口内对局数降序）",
                "player_name: 玩家名称",
                f"battle_count: 最近 {days} 天内参与的对局数",
            ]
            header = ["rank", "player_name", "battle_count"]
            rows = [(rank, name, count)
                    for rank, (name, count) in enumerate(self.get_activity_ranking(days), 1)]
        elif report_type == "win_rate":
            description = [
                "player_id: 玩家编号",
                "player_name: 玩家名称",
                "game_type: 棋种（all 表示全部）",
                "total_games: 已完成对局数",
                "win_count: 胜场数",
                "win_rate: 胜率（0-1）",
            ]
            header = ["player_id", "player_name", "game_type", "total_games", "win_count", "win_rate"]
            rows = []
            for player in self.db.list_players():
                for gtype in (None, "gomoku", "xiangqi"):
                    games = self.db.list_finished_games(game_type=gtype, player_id=player["player_id"])
                    wins = sum(1 for g in games if g["winner_id"] == player["player_id"])
                    rate = round(wins / len(games), 4) if games else 0.0
                    rows.append((player["player_id"], player["name"], gtype or "all",
                                 len(games), wins, rate))
        elif report_type == "win_rate_by_period":
            description = [
                "player_name: 玩家名称",
                "period_type: 统计周期（weekly 周 / monthly 月）",
                "period: 周期标识",
                "period_start: 周期起始日期",
                "total_games: 周期内已完成对局数",
                "win_count: 周期内胜场数",
                "win_rate: 周期胜率（0-1）",
            ]
            header = ["player_name", "period_type", "period", "period_start",
                      "total_games", "win_count", "win_rate"]
            rows = []
            for player in self.db.list_players():
                for item in self.get_win_rate_by_period(player["player_id"], period_type, game_type):
                    rows.append((player["name"], period_type, item["period"], item["period_start"],
                                 item["total_games"], item["win_count"], item["win_rate"]))
        elif report_type == "opening_patterns":
            description = [
                "sequence: 连续走法序列（坐标以空格分隔）",
                "support: 包含该序列的对局数",
                "length: 序列步数",
            ]
            header = ["sequence", "support", "length"]
            rows = [(seq, support, len(seq.split()))
                    for seq, support in self.mine_sequence_patterns(game_type)]
        else:
            raise ValueError(f"unknown report type: {report_type}")

        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        with open(file_path, "w", newline="", encoding="utf-8-sig") as handle:
            for line in description:
                handle.write(f"# {line}\n")
            writer = csv.writer(handle)
            writer.writerow(header)
            writer.writerows(rows)
        return file_path
