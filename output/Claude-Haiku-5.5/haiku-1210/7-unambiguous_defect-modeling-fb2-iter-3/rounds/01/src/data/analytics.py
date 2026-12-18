"""Analytics center: activity ranking, win rates, opening heatmap, frequent sequences and CSV export."""

import csv
import re
import time
from collections import Counter, defaultdict, deque
from dataclasses import dataclass, field


GOMOKU_SIZE = 15
HEATMAP_RAMP = " .:-=+*#%@"
GOMOKU_TOKEN_PATTERN = re.compile(r"^([A-O])(\d{1,2})$")


@dataclass
class WinRateStatistic:
    game_type: str
    period: str
    opponent_level: str
    win_rate: float
    games: int


@dataclass
class SequencePattern:
    sequence: str
    support: int


@dataclass
class OpeningHeatmap:
    grid_data: list = field(default_factory=list)
    ascii_output: str = ""


def _parse_gomoku_token(token):
    match = GOMOKU_TOKEN_PATTERN.match(token.strip().upper())
    if not match:
        return None
    col = ord(match.group(1)) - ord("A")
    row = int(match.group(2)) - 1
    if 0 <= row < GOMOKU_SIZE and 0 <= col < GOMOKU_SIZE:
        return row, col
    return None


def _opponent_level(finished_count):
    if finished_count < 5:
        return "novice"
    if finished_count < 20:
        return "intermediate"
    return "advanced"


def _period_key(timestamp, period):
    local = time.localtime(timestamp)
    if period == "weekly":
        return time.strftime("%G-W%V", local)
    return time.strftime("%Y-%m", local)


def _pid(value):
    """Accept either a player id string or a Player-like object."""
    return getattr(value, "player_id", value)


class AnalyticsCenter:
    WINDOW_SECONDS = 86400

    def __init__(self, db_manager):
        self.db = db_manager

    # ------------------------------------------------ activity (sliding window)
    def get_activity_ranking(self, days=7, now=None):
        """Return [(player name, battle count)] for the sliding window of `days`.

        The window ends at `now` (default: the current time, or the latest recorded
        battle if that is later, so historical data is still analysed correctly).
        """
        games = self.db.list_games(ascending=True)
        if now is None:
            now = time.time()
            if games:
                now = max(now, max(g["start_time"] for g in games))
        span = days * self.WINDOW_SECONDS
        names = {row["player_id"]: row["name"] for row in self.db.list_player_rows()}

        window = deque()
        counts = Counter()

        def slide(threshold):
            while window and window[0][0] < threshold:
                _, p1, p2 = window.popleft()
                counts[p1] -= 1
                counts[p2] -= 1

        for game in games:
            start = game["start_time"]
            if start > now:
                continue
            window.append((start, game["player1_id"], game["player2_id"]))
            counts[game["player1_id"]] += 1
            counts[game["player2_id"]] += 1
            slide(start - span)
        slide(now - span)

        ranking = [
            (names.get(pid, pid), count) for pid, count in counts.items() if count > 0
        ]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ------------------------------------------------------------- win rates
    def _finished_games(self, game_type=None):
        rows = self.db.list_games(game_type=game_type, ascending=True)
        return [
            g for g in rows
            if g["status"] == "finished" or g.get("end_time") is not None
        ]

    def get_win_rate(self, player_id, game_type=None):
        pid = _pid(player_id)
        games = [
            g
            for g in self._finished_games(game_type)
            if pid in (g["player1_id"], g["player2_id"])
        ]
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == pid)
        return wins / len(games)

    def get_win_rate_statistics(self, game_type=None, period="weekly"):
        if period not in ("weekly", "monthly"):
            raise ValueError("period 必须为 weekly 或 monthly")
        games = self._finished_games(game_type)
        played = Counter()
        for game in self._finished_games():
            played[game["player1_id"]] += 1
            played[game["player2_id"]] += 1

        buckets = defaultdict(lambda: [0, 0])  # key -> [wins, participations]
        for game in games:
            key_period = _period_key(game["start_time"], period)
            for player, opponent in (
                (game["player1_id"], game["player2_id"]),
                (game["player2_id"], game["player1_id"]),
            ):
                level = _opponent_level(played[opponent])
                key = (game["game_type"], key_period, level)
                buckets[key][1] += 1
                if game["winner_id"] == player:
                    buckets[key][0] += 1

        results = []
        for key in sorted(buckets):
            wins, total = buckets[key]
            results.append(
                WinRateStatistic(
                    game_type=key[0],
                    period=key[1],
                    opponent_level=key[2],
                    win_rate=wins / total if total else 0.0,
                    games=total,
                )
            )
        return results

    # ------------------------------------------------------- opening heatmap
    def get_opening_heatmap(self, game_type="gomoku", opening_length=10):
        grid = [[0] * GOMOKU_SIZE for _ in range(GOMOKU_SIZE)]
        for game in self.db.list_games(game_type=game_type):
            for token in game["move_sequence"].split()[:opening_length]:
                pos = _parse_gomoku_token(token)
                if pos is not None:
                    grid[pos[0]][pos[1]] += 1

        max_value = max(max(row) for row in grid)
        lines = ["   " + "".join(f"{chr(ord('A') + c):<2}" for c in range(GOMOKU_SIZE))]
        for r in range(GOMOKU_SIZE):
            cells = []
            for c in range(GOMOKU_SIZE):
                value = grid[r][c]
                if value == 0 or max_value == 0:
                    char = HEATMAP_RAMP[0]
                else:
                    index = max(1, round(value / max_value * (len(HEATMAP_RAMP) - 1)))
                    char = HEATMAP_RAMP[index]
                cells.append(char * 2)
            lines.append(f"{r + 1:>2} " + "".join(cells))
        lines.append(f"图例：' '=0次 ... '@'=最高 {max_value} 次（前{opening_length}手）")
        return OpeningHeatmap(grid_data=grid, ascii_output="\n".join(lines))

    # ------------------------------------------- frequent sequence mining
    def get_frequent_sequences(self, game_type="gomoku", opening_length=6,
                               min_support=2, max_length=3):
        """PrefixSpan-style sequential pattern mining over opening move sequences."""
        sequences = []
        for game in self.db.list_games(game_type=game_type):
            tokens = game["move_sequence"].split()[:opening_length]
            if tokens:
                sequences.append(tokens)
        if not sequences:
            return []

        results = []
        projected = [(index, 0) for index in range(len(sequences))]
        self._prefixspan(sequences, projected, [], min_support, max_length, results)
        patterns = [p for p in results if len(p.sequence.split()) >= 2]
        patterns.sort(key=lambda p: (-p.support, p.sequence))
        return patterns

    def _prefixspan(self, sequences, projected, prefix, min_support, max_length, results):
        counts = Counter()
        for seq_index, start in projected:
            counts.update(set(sequences[seq_index][start:]))

        for item in sorted(counts):
            support = counts[item]
            if support < min_support:
                continue
            new_prefix = prefix + [item]
            results.append(SequencePattern(sequence=" ".join(new_prefix), support=support))
            if len(new_prefix) >= max_length:
                continue
            new_projected = []
            for seq_index, start in projected:
                seq = sequences[seq_index]
                for i in range(start, len(seq)):
                    if seq[i] == item:
                        new_projected.append((seq_index, i + 1))
                        break
            self._prefixspan(sequences, new_projected, new_prefix,
                             min_support, max_length, results)

    # ------------------------------------------------------------- CSV export
    def export_csv(self, file_path):
        ranking = self.get_activity_ranking(7)
        names = self.db.list_player_rows()
        patterns = self.get_frequent_sequences()
        stats = self.get_win_rate_statistics(period="weekly")
        heatmap = self.get_opening_heatmap()

        with open(file_path, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)

            handle.write("# [activity_ranking] 近7日玩家对局频次排行（滑动窗口统计）\n")
            handle.write("# fields: rank=排名, player=玩家名称, battle_count=近7日对局数\n")
            writer.writerow(["rank", "player", "battle_count"])
            for index, (name, count) in enumerate(ranking, start=1):
                writer.writerow([index, name, count])
            handle.write("\n")

            handle.write("# [win_rate_player] 玩家胜率（全部对局）\n")
            handle.write("# fields: player_id=玩家ID, player_name=玩家名称, win_rate=胜率(0-1)\n")
            writer.writerow(["player_id", "player_name", "win_rate"])
            for row in names:
                writer.writerow([
                    row["player_id"], row["name"],
                    f"{self.get_win_rate(row['player_id']):.4f}",
                ])
            handle.write("\n")

            handle.write("# [win_rate_stats] 分组胜率（按周）\n")
            handle.write("# fields: game_type=游戏类型, period=周期(ISO周), "
                         "opponent_level=对手等级, win_rate=胜率(0-1), games=参与次数\n")
            writer.writerow(["game_type", "period", "opponent_level", "win_rate", "games"])
            for item in stats:
                writer.writerow([item.game_type, item.period, item.opponent_level,
                                 f"{item.win_rate:.4f}", item.games])
            handle.write("\n")

            handle.write("# [sequence_patterns] 高频开局走法序列（前6手，最小支持度2）\n")
            handle.write("# fields: sequence=走法序列, support=支持度(对局数)\n")
            writer.writerow(["sequence", "support"])
            for pattern in patterns:
                writer.writerow([pattern.sequence, pattern.support])
            handle.write("\n")

            handle.write("# [opening_heatmap] 五子棋开局热力图（前10手落子次数矩阵）\n")
            handle.write("# fields: row=行号, columns=A-O列落子次数\n")
            writer.writerow(["row"] + [chr(ord("A") + c) for c in range(GOMOKU_SIZE)])
            for r, values in enumerate(heatmap.grid_data, start=1):
                writer.writerow([r] + values)

        return file_path
