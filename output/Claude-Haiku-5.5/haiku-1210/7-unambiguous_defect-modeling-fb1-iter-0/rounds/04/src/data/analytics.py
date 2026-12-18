"""Analysis center: activity ranking, win rates, sequence mining, heatmaps and CSV export."""
import datetime
import time
from collections import Counter
from dataclasses import dataclass

from game.gomoku import BOARD_SIZE, COLUMN_LETTERS, parse_gomoku_position
from game.xiangqi import COLS as XQ_COLS
from game.xiangqi import COLUMN_LETTERS as XQ_COLUMN_LETTERS
from game.xiangqi import ROWS as XQ_ROWS
from game.xiangqi import parse_xiangqi_move
from utils.csv_export import export_csv
from utils.display import render_heatmap

SECONDS_PER_DAY = 86400
DEFAULT_ACTIVITY_DAYS = 7


@dataclass
class MovePattern:
    sequence: str
    support: int


@dataclass
class OpeningHeatmap:
    game_type: str
    ascii_output: str


def opponent_level(battle_count):
    """Classify an opponent by how many battles they have played."""
    if battle_count < 5:
        return "novice"
    if battle_count < 20:
        return "intermediate"
    return "expert"


def _period_value(timestamp, period_type):
    moment = datetime.datetime.fromtimestamp(timestamp)
    if period_type == "weekly":
        year, week, _ = moment.isocalendar()
        return f"{year}-W{week:02d}"
    return moment.strftime("%Y-%m")


def _is_subsequence(pattern, sequence):
    iterator = iter(sequence)
    return all(item in iterator for item in pattern)


def _xiangqi_destination(text):
    parsed = parse_xiangqi_move(text)
    if parsed is None:
        return None
    return (parsed[2], parsed[3])


class AnalyticsCenter:
    def __init__(self, db_manager):
        self.db = db_manager
        self.analysis_date = None

    def _touch(self):
        self.analysis_date = datetime.datetime.now()

    def _names(self):
        return {p["player_id"]: p["name"] for p in self.db.list_players()}

    def _finished_battles(self, game_type=None):
        return self.db.list_battles(game_type=game_type, status="finished")

    # ----- activity -----
    def get_activity_ranking(self, days=DEFAULT_ACTIVITY_DAYS, now=None):
        """Sliding window ranking of players by number of battles started within the last `days` days.

        Every registered player appears in the ranking; players without battles in the
        window have a count of zero.
        """
        current = time.time() if now is None else now
        since = current - days * SECONDS_PER_DAY
        counts = Counter()
        for battle in self.db.list_battles(since=since):
            counts[battle["player1_id"]] += 1
            counts[battle["player2_id"]] += 1
        names = self._names()
        for player_id in names:
            counts.setdefault(player_id, 0)
        ranking = [(names.get(pid, pid), count) for pid, count in counts.items()]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        self._touch()
        return ranking

    # ----- win rates -----
    def get_win_rate(self, player_id, game_type=None):
        relevant = [
            b for b in self._finished_battles(game_type)
            if player_id in (b["player1_id"], b["player2_id"])
        ]
        if not relevant:
            return 0.0
        wins = sum(1 for b in relevant if b["winner_id"] == player_id)
        return wins / len(relevant)

    def get_win_rate_statistics(self, period_type="monthly", game_type=None):
        if period_type not in ("weekly", "monthly"):
            raise ValueError("period_type 必须为 weekly 或 monthly")
        battle_counts = Counter()
        for battle in self.db.list_battles():
            battle_counts[battle["player1_id"]] += 1
            battle_counts[battle["player2_id"]] += 1
        totals = Counter()
        wins = Counter()
        for battle in self._finished_battles(game_type):
            period = _period_value(battle["start_time"], period_type)
            sides = ((battle["player1_id"], battle["player2_id"]),
                     (battle["player2_id"], battle["player1_id"]))
            for me, opponent in sides:
                key = (battle["game_type"], period, opponent_level(battle_counts[opponent]))
                totals[key] += 1
                if battle["winner_id"] == me:
                    wins[key] += 1
        results = []
        for key in sorted(totals):
            game, period, level = key
            results.append({
                "gameType": game,
                "periodType": period_type,
                "periodValue": period,
                "opponentLevel": level,
                "winRate": round(wins[key] / totals[key], 4),
            })
        self._touch()
        return results

    # ----- sequence mining (GSP-style frequent sequential pattern mining) -----
    def mine_move_patterns(self, game_type, min_support=2, max_length=4, max_moves=12):
        """Mine frequent (not necessarily contiguous) move sequences across games.

        Uses a level-wise candidate generation and support counting algorithm
        (GSP / SPMF-style) over the first `max_moves` moves of each game.
        """
        sequences = []
        for battle in self.db.list_battles(game_type=game_type):
            moves = [m for m in battle["move_sequence"].split(",") if m][:max_moves]
            if moves:
                sequences.append(moves)
        if not sequences:
            return []

        item_support = Counter()
        for seq in sequences:
            item_support.update(set(seq))
        level = {(item,): cnt for item, cnt in item_support.items() if cnt >= min_support}
        patterns = dict(level)
        frequent_items = sorted(item for (item,) in level)

        for _ in range(2, max_length + 1):
            if not level:
                break
            candidates = {prefix + (item,) for prefix in level for item in frequent_items}
            next_level = {}
            for candidate in candidates:
                count = sum(1 for seq in sequences if _is_subsequence(candidate, seq))
                if count >= min_support:
                    next_level[candidate] = count
            patterns.update(next_level)
            level = next_level

        result = [MovePattern(",".join(p), cnt) for p, cnt in patterns.items()]
        result.sort(key=lambda m: (-m.support, -len(m.sequence.split(",")), m.sequence))
        self._touch()
        return result

    # ----- opening heatmap -----
    def build_opening_heatmap(self, game_type, opening_moves=6):
        if game_type == "gomoku":
            rows, cols = BOARD_SIZE, BOARD_SIZE
            row_labels = [str(r + 1) for r in range(rows)]
            col_labels = list(COLUMN_LETTERS)
            parse = parse_gomoku_position
        elif game_type == "xiangqi":
            rows, cols = XQ_ROWS, XQ_COLS
            row_labels = [str(r) for r in range(rows)]
            col_labels = list(XQ_COLUMN_LETTERS)
            parse = _xiangqi_destination
        else:
            raise ValueError(f"未知的游戏类型: {game_type}")

        counts = [[0] * cols for _ in range(rows)]
        for battle in self.db.list_battles(game_type=game_type):
            moves = [m for m in battle["move_sequence"].split(",") if m][:opening_moves]
            for text in moves:
                position = parse(text)
                if position is None:
                    continue
                r, c = position
                if 0 <= r < rows and 0 <= c < cols:
                    counts[r][c] += 1
        title = f"开局热力图（{game_type}，前 {opening_moves} 步落点分布）"
        ascii_output = title + "\n" + render_heatmap(counts, col_labels, row_labels)
        self._touch()
        return OpeningHeatmap(game_type, ascii_output)

    # ----- CSV export -----
    def export_activity_csv(self, file_path, days=DEFAULT_ACTIVITY_DAYS):
        ranking = self.get_activity_ranking(days)
        rows = [(index, name, count) for index, (name, count) in enumerate(ranking, 1)]
        description = [
            f"Field descriptions - {days}-day battle frequency ranking (sliding window)",
            "rank: position of the player in the ranking, starting at 1",
            "player_name: display name of the player",
            "battle_count: number of battles the player took part in during the window",
        ]
        path = export_csv(file_path, description, ["rank", "player_name", "battle_count"], rows)
        self._touch()
        return path

    def export_win_rate_csv(self, file_path, period_type="monthly", game_type=None):
        stats = self.get_win_rate_statistics(period_type, game_type)
        rows = [(s["gameType"], s["periodType"], s["periodValue"], s["opponentLevel"], s["winRate"])
                for s in stats]
        description = [
            "Field descriptions - win rate statistics",
            "gameType: game type (gomoku / xiangqi)",
            "periodType: aggregation period (weekly / monthly)",
            "periodValue: period label, e.g. 2024-03 or 2024-W10",
            "opponentLevel: opponent experience level (novice / intermediate / expert)",
            "winRate: wins divided by finished games in the group, 0 to 1",
        ]
        path = export_csv(file_path, description,
                          ["gameType", "periodType", "periodValue", "opponentLevel", "winRate"], rows)
        self._touch()
        return path

    def export_pattern_csv(self, file_path, game_type, min_support=2, max_length=4):
        patterns = self.mine_move_patterns(game_type, min_support=min_support, max_length=max_length)
        rows = [(p.sequence, p.support, len(p.sequence.split(","))) for p in patterns]
        description = [
            "Field descriptions - frequent move sequence patterns",
            "sequence: comma separated moves in order (not necessarily contiguous)",
            "support: number of games containing the sequence",
            "length: number of moves in the sequence",
        ]
        path = export_csv(file_path, description, ["sequence", "support", "length"], rows)
        self._touch()
        return path
