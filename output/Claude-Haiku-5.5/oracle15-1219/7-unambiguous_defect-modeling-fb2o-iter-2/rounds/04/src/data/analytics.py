"""Data analysis center: activity ranking, win rates, opening heatmap,
sequence pattern mining and CSV export."""

import csv
import datetime
import time
from collections import Counter

from game.gomoku import BOARD_SIZE, COLUMN_LETTERS, parse_gomoku_notation
from game.xiangqi import (
    COLUMN_LETTERS as XQ_LETTERS,
    COLUMNS as XQ_COLUMNS,
    ROWS as XQ_ROWS,
    parse_xiangqi_notation,
)

SECONDS_PER_DAY = 86400
OPENING_MOVES = 10
HEATMAP_ZERO = "."
HEATMAP_LEVELS = ":-=+*#%@"
OPPONENT_LEVELS = (("新手", 0, 5), ("中级", 5, 20), ("高手", 20, None))
GAME_TYPE_ALIASES = {
    "gomoku": "gomoku",
    "五子棋": "gomoku",
    "xiangqi": "xiangqi",
    "chinese chess": "xiangqi",
    "中国象棋": "xiangqi",
    "象棋": "xiangqi",
}


def _normalize_game_type(game_type):
    if game_type is None:
        return None
    raw = str(game_type).strip()
    return GAME_TYPE_ALIASES.get(raw.lower(), GAME_TYPE_ALIASES.get(raw, raw.lower()))


def _grid_shape(game_type):
    if game_type == "gomoku":
        return BOARD_SIZE, BOARD_SIZE
    if game_type == "xiangqi":
        return XQ_ROWS, XQ_COLUMNS
    raise ValueError("unsupported game type: %s" % game_type)


def _target_of(game_type, notation):
    """Return the (row, col) a move lands on, or None if unparsable."""
    if game_type == "gomoku":
        return parse_gomoku_notation(notation)
    parsed = parse_xiangqi_notation(notation)
    if parsed is None:
        return None
    return parsed[2], parsed[3]


def _opponent_level(finished_count):
    for label, low, high in OPPONENT_LEVELS:
        if finished_count >= low and (high is None or finished_count < high):
            return label
    return OPPONENT_LEVELS[-1][0]


class AnalyticsCenter:
    """Computes statistics over stored battle records."""

    def __init__(self, db_manager):
        self.db = db_manager

    def _player_names(self):
        return {row["player_id"]: row["name"] for row in self.db.list_players()}

    def _resolve_player_id(self, player_ref):
        """Accept a player id, a Player-like object, or a unique player name."""
        if hasattr(player_ref, "player_id"):
            return player_ref.player_id
        if self.db.get_player(player_ref) is not None:
            return player_ref
        matches = [row["player_id"] for row in self.db.list_players()
                   if row["name"] == player_ref]
        if len(matches) == 1:
            return matches[0]
        return player_ref

    def _finished_games_for(self, player_id, game_type=None):
        game_type = _normalize_game_type(game_type)
        return [
            game for game in self.db.list_finished_games(game_type)
            if player_id in (game["player1_id"], game["player2_id"])
        ]

    # ----- activity -----

    def get_activity_ranking(self, days=7, now=None):
        """Sliding-window battle frequency ranking.

        The window ends at the most recent battle recorded (falling back to
        the current time when no battles exist). Returns a list of
        (player name, battle count) for every registered player, sorted by
        count descending (ties by name).
        """
        games = self.db.list_games()
        if now is None:
            if games:
                now = max(game["start_time"] for game in games)
            else:
                now = time.time()
        window_start = now - days * SECONDS_PER_DAY
        counts = Counter()
        for game in games:
            if game["start_time"] >= window_start and game["start_time"] <= now:
                counts[game["player1_id"]] += 1
                counts[game["player2_id"]] += 1
        names = self._player_names()
        all_ids = set(names.keys()) | set(counts.keys())
        ordered = sorted(
            all_ids,
            key=lambda pid: (-counts[pid], names.get(pid, pid)),
        )
        return [(names.get(pid, pid), counts[pid]) for pid in ordered]

    # ----- win rates -----

    def get_win_rate(self, player_id, game_type=None):
        player_id = self._resolve_player_id(player_id)
        games = self._finished_games_for(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for game in games if game["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period_type="weekly", game_type=None):
        """Return a list of (period start ISO date, game count, win rate)."""
        player_id = self._resolve_player_id(player_id)
        if period_type in ("monthly", "month"):
            monthly = True
        elif period_type in ("weekly", "week"):
            monthly = False
        else:
            raise ValueError("period_type must be weekly or monthly")
        buckets = {}
        for game in self._finished_games_for(player_id, game_type):
            when = game["end_time"] or game["start_time"]
            day = datetime.date.fromtimestamp(when)
            if monthly:
                start = day.replace(day=1)
            else:
                start = day - datetime.timedelta(days=day.weekday())
            entry = buckets.setdefault(start, [0, 0])
            entry[0] += 1
            if game["winner_id"] == player_id:
                entry[1] += 1
        return [
            (start.isoformat(), total, wins / total)
            for start, (total, wins) in sorted(buckets.items())
        ]

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return {level label: win rate} where level depends on opponent experience."""
        player_id = self._resolve_player_id(player_id)
        experience = Counter()
        for game in self.db.list_finished_games():
            experience[game["player1_id"]] += 1
            experience[game["player2_id"]] += 1
        stats = {label: [0, 0] for label, _, _ in OPPONENT_LEVELS}
        for game in self._finished_games_for(player_id, game_type):
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            entry = stats[_opponent_level(experience[opponent])]
            entry[0] += 1
            if game["winner_id"] == player_id:
                entry[1] += 1
        return {
            label: (wins / total if total else 0.0)
            for label, (total, wins) in stats.items()
        }

    def get_player_win_stats(self):
        """Return a list of (player_id, name, finished games, win rate)."""
        games_count = Counter()
        wins_count = Counter()
        for game in self.db.list_finished_games():
            for pid in (game["player1_id"], game["player2_id"]):
                games_count[pid] += 1
            if game["winner_id"]:
                wins_count[game["winner_id"]] += 1
        result = []
        for row in self.db.list_players():
            pid = row["player_id"]
            total = games_count[pid]
            rate = wins_count[pid] / total if total else 0.0
            result.append((pid, row["name"], total, rate))
        return result

    # ----- opening heatmap -----

    def build_opening_heatmap_grid(self, game_type, opening_moves=OPENING_MOVES):
        game_type = _normalize_game_type(game_type)
        rows, cols = _grid_shape(game_type)
        grid = [[0] * cols for _ in range(rows)]
        for game in self.db.list_games(game_type):
            for notation in (game["move_sequence"] or "").split()[:opening_moves]:
                target = _target_of(game_type, notation)
                if target is None:
                    continue
                row, col = target
                if 0 <= row < rows and 0 <= col < cols:
                    grid[row][col] += 1
        return grid

    def build_opening_heatmap(self, game_type, opening_moves=OPENING_MOVES):
        """Return an ASCII visual heatmap of opening placements."""
        game_type = _normalize_game_type(game_type)
        grid = self.build_opening_heatmap_grid(game_type, opening_moves)
        return self.render_heatmap(grid, game_type, opening_moves)

    @staticmethod
    def render_heatmap(grid, game_type, opening_moves=OPENING_MOVES):
        game_type = _normalize_game_type(game_type)
        rows, cols = _grid_shape(game_type)
        letters = COLUMN_LETTERS if game_type == "gomoku" else XQ_LETTERS
        label_name = "五子棋" if game_type == "gomoku" else "中国象棋"
        maximum = max((max(row) for row in grid), default=0)
        lines = [
            "开局热力图 (%s) - 前%d步落点分布" % (label_name, opening_moves),
            "图例: '.'=0次  ':'低频 -> '@'高频",
            "   " + "".join(letter + " " for letter in letters[:cols]),
        ]
        for row in range(rows):
            label = row + 1 if game_type == "gomoku" else row
            cells = []
            for value in grid[row]:
                if value == 0 or maximum == 0:
                    cells.append(HEATMAP_ZERO + " ")
                else:
                    index = min(int(value / maximum * (len(HEATMAP_LEVELS) - 1)),
                                len(HEATMAP_LEVELS) - 1)
                    cells.append(HEATMAP_LEVELS[index] + " ")
            lines.append("%2d " % label + "".join(cells).rstrip())
        return "\n".join(lines)

    # ----- sequence mining -----

    def mine_frequent_sequences(self, game_type=None, min_support=2, max_length=3,
                                opening_moves=OPENING_MOVES):
        """Mine frequent move sequences (length >= 2) from opening moves.

        Returns a list of (sequence string, support) sorted by support descending.
        """
        game_type = _normalize_game_type(game_type)
        sequences = []
        for game in self.db.list_games(game_type):
            moves = (game["move_sequence"] or "").split()[:opening_moves]
            if moves:
                sequences.append(moves)
        return self._prefix_span(sequences, min_support, max_length)

    @staticmethod
    def _prefix_span(sequences, min_support, max_length):
        """PrefixSpan-style sequential pattern mining (subsequence semantics)."""
        results = []

        def mine(prefix, projected):
            if len(prefix) >= max_length:
                return
            occurrences = {}
            for seq_index, start in projected:
                sequence = sequences[seq_index]
                seen = set()
                for pos in range(start, len(sequence)):
                    item = sequence[pos]
                    if item in seen:
                        continue
                    seen.add(item)
                    occurrences.setdefault(item, []).append((seq_index, pos + 1))
            for item in sorted(occurrences):
                projection = occurrences[item]
                support = len(projection)
                if support < min_support:
                    continue
                new_prefix = prefix + [item]
                if len(new_prefix) >= 2:
                    results.append((tuple(new_prefix), support))
                mine(new_prefix, projection)

        mine([], [(index, 0) for index in range(len(sequences))])
        results.sort(key=lambda entry: (-entry[1], -len(entry[0]), entry[0]))
        return [(" ".join(seq), support) for seq, support in results]

    # ----- export -----

    def export_analysis_csv(self, file_path, days=7):
        """Export frequency ranking and win-rate results to CSV with field descriptions."""
        now = time.time()
        generated = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now))
        ranking = self.get_activity_ranking(days)
        names = self._player_names()
        with open(file_path, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)
            handle.write("# ExportFile format=CSV exportedAt=%s\n" % generated)
            handle.write("# Section 1: FrequencyRanking (sliding window)\n")
            handle.write("# windowDays=%d\n" % days)
            handle.write("# rank: 排名(整数，从1开始)\n")
            handle.write("# player_name: 玩家名称\n")
            handle.write("# battle_count: 窗口期内参与的对局次数\n")
            writer.writerow(["rank", "player_name", "battle_count"])
            for position, (name, count) in enumerate(ranking, start=1):
                writer.writerow([position, name, count])
            handle.write("\n")
            handle.write("# Section 2: WinRateStatistic\n")
            handle.write("# player_id: 玩家ID\n")
            handle.write("# player_name: 玩家名称\n")
            handle.write("# finished_games: 已完成对局数\n")
            handle.write("# win_rate: 胜率(0-1，保留4位小数)\n")
            writer.writerow(["player_id", "player_name", "finished_games", "win_rate"])
            for pid, name, total, rate in self.get_player_win_stats():
                writer.writerow([pid, names.get(pid, name), total, "%.4f" % rate])
        return file_path
