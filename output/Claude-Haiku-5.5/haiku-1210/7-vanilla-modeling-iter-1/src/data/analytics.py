"""Data analysis center: activity ranking, win rates, sequence mining, heatmaps and CSV export."""
import csv
import os
import time

from utils.formatting import format_timestamp
from utils.notation import (
    GOMOKU_COLUMNS,
    GOMOKU_SIZE,
    XQ_COLS,
    XQ_FILES,
    XQ_ROWS,
    gomoku_parse,
    xiangqi_parse,
)

SECONDS_PER_DAY = 86400
PERIOD_DAYS = {"weekly": 7, "monthly": 30}
HEAT_LEVELS = ":-=+*#%@"
OPENING_MOVES = 10
KEY_MOVE_COUNT = 12
UNKNOWN_PLAYER = "未知玩家"


def prefixspan(sequences, min_support=2, max_length=3):
    """Mine frequent sequential patterns with PrefixSpan.

    sequences: list of lists of hashable items.
    Returns a list of (tuple_pattern, support) sorted by support (desc), length (desc).
    """
    results = []
    initial = [(sid, 0) for sid in range(len(sequences))]
    _prefixspan_grow(sequences, initial, (), min_support, max_length, results)
    results.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
    return results


def _prefixspan_grow(sequences, projected, prefix, min_support, max_length, results):
    if len(prefix) >= max_length:
        return
    # Each projected entry is (sequence_index, next_position); the first occurrence of
    # every item after that position defines the new projected database.
    next_projection = {}
    for sid, pos in projected:
        seq = sequences[sid]
        seen = set()
        for idx in range(pos, len(seq)):
            item = seq[idx]
            if item in seen:
                continue
            seen.add(item)
            next_projection.setdefault(item, []).append((sid, idx + 1))
    for item in sorted(next_projection, key=str):
        entries = next_projection[item]
        support = len(entries)
        if support < min_support:
            continue
        pattern = prefix + (item,)
        results.append((pattern, support))
        _prefixspan_grow(sequences, entries, pattern, min_support, max_length, results)


def _tally(games, player_id, opponent_level=None):
    total = 0
    wins = 0
    for game in games:
        if player_id == game["player1_id"]:
            opp_level = game.get("player2_level")
        elif player_id == game["player2_id"]:
            opp_level = game.get("player1_level")
        else:
            continue
        if opponent_level is not None and opp_level != opponent_level:
            continue
        total += 1
        if game["winner_id"] == player_id:
            wins += 1
    return total, wins


def _name(value):
    return value if value else UNKNOWN_PLAYER


class AnalyticsCenter:
    """Computes statistics from stored battle records and exports them."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    # ----- activity ------------------------------------------------------
    def get_activity_ranking(self, days=7, now=None):
        """Battle frequency ranking inside a sliding time window ending at now.

        Returns a list of (player name, battle count) sorted by count (desc), then name.
        """
        now = time.time() if now is None else now
        window_start = now - days * SECONDS_PER_DAY
        games = self.db_manager.query_games(since=window_start)
        counts = {}
        names = {}
        for player in self.db_manager.get_players():
            counts[player["player_id"]] = 0
            names[player["player_id"]] = player["name"]
        for game in games:
            for pid, name in ((game["player1_id"], game["player1_name"]),
                              (game["player2_id"], game["player2_name"])):
                counts[pid] = counts.get(pid, 0) + 1
                names.setdefault(pid, name)
        ranking = [(_name(names.get(pid)), count) for pid, count in counts.items()]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----------------------------------------------------
    def _finished_games(self, game_type=None, period=None, now=None):
        since = None
        if period is not None:
            if period not in PERIOD_DAYS:
                raise ValueError(f"unsupported period: {period}")
            now = time.time() if now is None else now
            since = now - PERIOD_DAYS[period] * SECONDS_PER_DAY
        return self.db_manager.query_games(status="finished", game_type=game_type, since=since)

    def get_win_rate(self, player_id, game_type=None, period=None, opponent_level=None, now=None):
        """Win rate of a player, optionally filtered by game type, period and opponent level."""
        games = self._finished_games(game_type, period, now)
        total, wins = _tally(games, player_id, opponent_level)
        return wins / total if total else 0.0

    def win_rate_statistics(self, now=None):
        """Rows of win statistics for every player, game type, period and opponent level."""
        now = time.time() if now is None else now
        players = self.db_manager.get_players()
        levels = sorted({p["level"] for p in players})
        rows = []
        for game_type in (None, "gomoku", "xiangqi"):
            for period in (None, "weekly", "monthly"):
                games = self._finished_games(game_type, period, now)
                for player in players:
                    for level in [None] + levels:
                        total, wins = _tally(games, player["player_id"], level)
                        if total == 0:
                            continue
                        rows.append({
                            "player_id": player["player_id"],
                            "player_name": player["name"],
                            "game_type": game_type or "all",
                            "period": period or "all",
                            "opponent_level": "all" if level is None else level,
                            "battle_count": total,
                            "win_rate": round(wins / total, 4),
                        })
        return rows

    # ----- sequence mining and heatmap -----------------------------------
    def get_frequent_sequences(self, game_type, min_support=2, max_length=3,
                               opening_moves=OPENING_MOVES):
        """High-frequency opening move sequences mined with PrefixSpan.

        Returns a list of (sequence text, support) for patterns of length >= 2.
        """
        games = self.db_manager.query_games(game_type=game_type)
        sequences = [game["move_sequence"].split()[:opening_moves]
                     for game in games if game["move_sequence"]]
        patterns = prefixspan(sequences, min_support, max_length)
        return [(" ".join(pattern), support) for pattern, support in patterns if len(pattern) >= 2]

    def _cells_of(self, game_type, token):
        if game_type == "gomoku":
            parsed = gomoku_parse(token)
            return [parsed] if parsed else []
        parsed = xiangqi_parse(token)
        if parsed:
            return [(parsed[2], parsed[3])]
        return []

    def render_opening_heatmap(self, game_type, opening_moves=OPENING_MOVES):
        """ASCII heatmap of destination frequencies in the opening phase of all battles."""
        if game_type == "gomoku":
            rows, cols = GOMOKU_SIZE, GOMOKU_SIZE
            col_labels = GOMOKU_COLUMNS[:cols]
            name = "五子棋"
        elif game_type == "xiangqi":
            rows, cols = XQ_ROWS, XQ_COLS
            col_labels = XQ_FILES[:cols]
            name = "中国象棋"
        else:
            raise ValueError(f"unsupported game type: {game_type}")
        counts = [[0] * cols for _ in range(rows)]
        for game in self.db_manager.query_games(game_type=game_type):
            for token in game["move_sequence"].split()[:opening_moves]:
                for row, col in self._cells_of(game_type, token):
                    counts[row][col] += 1
        max_count = max(max(line) for line in counts)
        lines = [f"开局热力图 - {name}（前 {opening_moves} 手落点频次）"]
        lines.append("    " + " ".join(col_labels))
        for r in range(rows):
            label = (GOMOKU_SIZE - r) if game_type == "gomoku" else r
            cells = []
            for c in range(cols):
                count = counts[r][c]
                if count == 0:
                    cells.append(".")
                else:
                    index = min(len(HEAT_LEVELS) - 1, count * len(HEAT_LEVELS) // (max_count + 1))
                    cells.append(HEAT_LEVELS[index])
            lines.append(f"{label:>3} " + " ".join(cells))
        lines.append(f"图例: . = 0次, {HEAT_LEVELS[0]} 低 -> {HEAT_LEVELS[-1]} 高, 最大值 = {max_count}")
        return "\n".join(lines)

    # ----- export --------------------------------------------------------
    @staticmethod
    def write_csv(path, description_lines, columns, rows):
        """Write a CSV file preceded by '#' description lines. Returns the file path."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            for line in description_lines:
                fh.write("# " + line + "\n")
            writer = csv.writer(fh)
            writer.writerow(columns)
            writer.writerows(rows)
        return path

    def export_activity_ranking(self, path, days=7):
        ranking = self.get_activity_ranking(days)
        columns = ["rank", "player_name", "battle_count"]
        rows = [[idx, name, count] for idx, (name, count) in enumerate(ranking, 1)]
        description = [
            "字段说明: rank=排名, player_name=玩家名称, battle_count=统计窗口内对局数",
            f"统计窗口: 最近 {days} 天, 导出时间: {format_timestamp(time.time())}",
        ]
        return self.write_csv(path, description, columns, rows)

    def export_win_rates(self, path):
        columns = ["player_name", "game_type", "period", "opponent_level", "battle_count", "win_rate"]
        rows = [[r["player_name"], r["game_type"], r["period"], r["opponent_level"],
                 r["battle_count"], r["win_rate"]] for r in self.win_rate_statistics()]
        description = [
            "字段说明: player_name=玩家, game_type=游戏类型(all/gomoku/xiangqi), "
            "period=统计周期(all/weekly/monthly), opponent_level=对手等级(all表示不限), "
            "battle_count=已完成对局数, win_rate=胜率(0-1)",
            f"导出时间: {format_timestamp(time.time())}",
        ]
        return self.write_csv(path, description, columns, rows)

    def export_sequence_patterns(self, path, game_type):
        columns = ["sequence", "support"]
        rows = [[seq, support] for seq, support in self.get_frequent_sequences(game_type)]
        description = [
            "字段说明: sequence=高频走法序列(按空格分隔的开局走法), support=包含该序列的对局数",
            f"游戏类型: {game_type}, 导出时间: {format_timestamp(time.time())}",
        ]
        return self.write_csv(path, description, columns, rows)

    def export_battle_records(self, path):
        columns = ["battle_id", "game_type", "player1", "player2", "start_time", "end_time",
                   "total_moves", "result", "winner", "status", "key_move_sequence"]
        rows = []
        for game in self.db_manager.query_games():
            winner = ""
            if game["winner_id"] is not None:
                winner = (game["player1_name"] if game["winner_id"] == game["player1_id"]
                          else game["player2_name"]) or UNKNOWN_PLAYER
            key_moves = " ".join((game["move_sequence"] or "").split()[:KEY_MOVE_COUNT])
            rows.append([
                game["game_id"],
                game["game_type"],
                _name(game["player1_name"]),
                _name(game["player2_name"]),
                format_timestamp(game["start_time"]),
                format_timestamp(game["end_time"]) if game["end_time"] else "",
                game["total_moves"],
                game["result"] or "",
                winner,
                game["status"],
                key_moves,
            ])
        description = [
            "字段说明: battle_id=对局编号, game_type=游戏类型, player1/player2=玩家(先手/红方或黑子), "
            "start_time/end_time=起止时间, total_moves=总手数, result=结果(win/draw), "
            "winner=胜者, status=状态(in_progress/finished), key_move_sequence=关键走法序列",
            f"导出时间: {format_timestamp(time.time())}",
        ]
        return self.write_csv(path, description, columns, rows)
