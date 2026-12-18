"""Data analysis center: activity ranking, win rates, sequence mining and CSV export."""

import bisect
import csv
import re
import time
from collections import defaultdict

SECONDS_PER_DAY = 86400
HEAT_LEVELS = ":-=+*#%@"
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
GOMOKU_ROWS = 15
GOMOKU_COLS = 15
XIANGQI_ROWS = 10
XIANGQI_COLS = 9
GOMOKU_TOKEN = re.compile(r"^([A-O])(\d{1,2})$")
XIANGQI_TOKEN = re.compile(r"^([a-i])(\d)-([a-i])(\d)$")
STRONG_THRESHOLD = 0.6
MEDIUM_THRESHOLD = 0.4


class AnalyticsCenter:
    """Computes player statistics and game behaviour analytics from stored battles."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    # ------------------------------------------------------------------
    # Player activity (RFM-style frequency)
    # ------------------------------------------------------------------
    def get_activity_ranking(self, days=7, now=None):
        """Rank players by battles started within the last `days` days.

        Uses a sliding time window [now - days, now] evaluated over each
        player's sorted battle timestamps. Every registered player is
        included (zero battles allowed). Returns list of (name, count)
        sorted by count descending.
        """
        if now is None:
            now = int(time.time())
        window_start = now - int(days) * SECONDS_PER_DAY
        timeline = defaultdict(list)
        for game in self.db_manager.list_games():
            ts = game["start_time"]
            if ts > now:
                continue
            timeline[game["player1_id"]].append(ts)
            timeline[game["player2_id"]].append(ts)
        names = self.db_manager.get_player_names()
        all_ids = set(names.keys()) | set(timeline.keys())
        ranking = []
        for pid in all_ids:
            count = self._window_count(sorted(timeline.get(pid, [])), window_start, now)
            name = names.get(pid, f"玩家#{pid}")
            ranking.append((name, count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    @staticmethod
    def _window_count(sorted_times, window_start, window_end):
        """Count timestamps inside the sliding window using index boundaries."""
        left = bisect.bisect_left(sorted_times, window_start)
        right = bisect.bisect_right(sorted_times, window_end)
        return right - left

    # ------------------------------------------------------------------
    # Win rate statistics
    # ------------------------------------------------------------------
    def _participant_games(self, player_id, game_type=None):
        return [
            g for g in self.db_manager.list_games(status="finished", game_type=game_type)
            if player_id in (g["player1_id"], g["player2_id"])
        ]

    def get_win_rate_details(self, player_id, game_type=None):
        games = self._participant_games(player_id, game_type)
        total = len(games)
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return {"total": total, "wins": wins, "win_rate": (wins / total) if total else 0.0}

    def get_win_rate(self, player_id, game_type=None):
        """Win rate of a player (0.0-1.0), optionally restricted to a game type."""
        return self.get_win_rate_details(player_id, game_type)["win_rate"]

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Return list of (period label, total, wins, win_rate) sorted by period."""
        formats = {"weekly": "%G-W%V", "monthly": "%Y-%m"}
        if period not in formats:
            raise ValueError("period must be 'weekly' or 'monthly'")
        buckets = defaultdict(lambda: [0, 0])
        for game in self._participant_games(player_id, game_type):
            label = time.strftime(formats[period], time.localtime(game["start_time"]))
            buckets[label][0] += 1
            if game["winner_id"] == player_id:
                buckets[label][1] += 1
        return [
            (label, total, wins, wins / total)
            for label, (total, wins) in sorted(buckets.items())
        ]

    def _overall_records(self):
        records = defaultdict(lambda: [0, 0])
        for game in self.db_manager.list_games(status="finished"):
            records[game["player1_id"]][0] += 1
            records[game["player2_id"]][0] += 1
            if game["winner_id"] is not None:
                records[game["winner_id"]][1] += 1
        return records

    @staticmethod
    def _level_of(rate):
        if rate >= STRONG_THRESHOLD:
            return "strong"
        if rate >= MEDIUM_THRESHOLD:
            return "medium"
        return "weak"

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Win rate grouped by opponent level (strong/medium/weak).

        Opponent level is derived from the opponent's overall win rate.
        Returns dict level -> (total, wins, win_rate) for levels with games.
        """
        records = self._overall_records()
        buckets = {"strong": [0, 0], "medium": [0, 0], "weak": [0, 0]}
        for game in self._participant_games(player_id, game_type):
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            total, wins = records.get(opponent, [0, 0])
            level = self._level_of(wins / total if total else 0.0)
            buckets[level][0] += 1
            if game["winner_id"] == player_id:
                buckets[level][1] += 1
        return {
            level: (total, wins, wins / total)
            for level, (total, wins) in buckets.items() if total > 0
        }

    # ------------------------------------------------------------------
    # Behaviour analysis: opening heatmap and sequence mining
    # ------------------------------------------------------------------
    @staticmethod
    def _parse_destination(game_type, token):
        """Return (row, col) of the destination square encoded by a move token."""
        if game_type == "gomoku":
            match = GOMOKU_TOKEN.match(token)
            if not match:
                return None
            return (int(match.group(2)) - 1, COLUMN_LETTERS.index(match.group(1)))
        match = XIANGQI_TOKEN.match(token)
        if not match:
            return None
        return (int(match.group(4)), ord(match.group(3)) - ord("a"))

    def build_opening_heatmap(self, game_type, opening_moves=10):
        """Count how often each square is used in the opening moves.

        Returns (matrix, row_labels, col_labels).
        """
        if game_type == "gomoku":
            rows, cols = GOMOKU_ROWS, GOMOKU_COLS
            row_labels = [str(i + 1) for i in range(rows)]
            col_labels = list(COLUMN_LETTERS)
        elif game_type == "xiangqi":
            rows, cols = XIANGQI_ROWS, XIANGQI_COLS
            row_labels = [str(i) for i in range(rows)]
            col_labels = list("abcdefghi")
        else:
            raise ValueError("game_type must be 'gomoku' or 'xiangqi'")
        matrix = [[0] * cols for _ in range(rows)]
        for game in self.db_manager.list_games(status="finished", game_type=game_type):
            for token in game["move_sequence"].split()[:opening_moves]:
                pos = self._parse_destination(game_type, token)
                if pos and 0 <= pos[0] < rows and 0 <= pos[1] < cols:
                    matrix[pos[0]][pos[1]] += 1
        return matrix, row_labels, col_labels

    @staticmethod
    def _heat_char(value, max_value):
        if value <= 0 or max_value <= 0:
            return "."
        index = min(len(HEAT_LEVELS) - 1, value * len(HEAT_LEVELS) // (max_value + 1))
        return HEAT_LEVELS[index]

    @classmethod
    def render_heatmap(cls, matrix, row_labels, col_labels):
        """Render a matrix as an ASCII heatmap string."""
        max_value = max((max(row) for row in matrix), default=0)
        lines = ["    " + " ".join(col_labels)]
        for label, row in zip(row_labels, matrix):
            cells = [cls._heat_char(v, max_value) for v in row]
            lines.append(f"{label:>3} " + " ".join(cells))
        lines.append(f"Legend: '.'=0  '{HEAT_LEVELS}' = increasing frequency (max={max_value})")
        return "\n".join(lines)

    @staticmethod
    def _prefixspan(sequences, min_support, max_length):
        """PrefixSpan-style sequential pattern mining with projected databases."""
        results = []

        def grow(prefix, projected):
            if len(prefix) >= max_length:
                return
            candidates = defaultdict(list)
            for seq_index, pos in projected:
                seq = sequences[seq_index]
                seen = set()
                for j in range(pos, len(seq)):
                    item = seq[j]
                    if item in seen:
                        continue
                    seen.add(item)
                    candidates[item].append((seq_index, j + 1))
            for item in sorted(candidates):
                proj = candidates[item]
                support = len({seq_index for seq_index, _ in proj})
                if support < min_support:
                    continue
                new_prefix = prefix + (item,)
                results.append((new_prefix, support))
                grow(new_prefix, proj)

        grow((), [(i, 0) for i in range(len(sequences))])
        return results

    def mine_frequent_sequences(self, game_type, min_support=2, max_length=4, opening_moves=10):
        """Mine high-frequency move sequences from the openings of finished battles.

        Returns list of (tuple_of_moves, support_count) sorted by support.
        """
        sequences = []
        for game in self.db_manager.list_games(status="finished", game_type=game_type):
            tokens = game["move_sequence"].split()[:opening_moves]
            if tokens:
                sequences.append(tokens)
        results = self._prefixspan(sequences, min_support, max_length)
        results.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return results

    # ------------------------------------------------------------------
    # CSV export
    # ------------------------------------------------------------------
    def export_analysis_csv(self, path, days=7):
        """Export ranking, win rates and opening sequences to a CSV report."""
        names = self.db_manager.get_player_names()
        ranking = self.get_activity_ranking(days)
        with open(path, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)
            writer.writerow(["# Board Game Battle Analysis Report"])
            writer.writerow(["# generated_at", time.strftime("%Y-%m-%d %H:%M:%S")])
            writer.writerow([])

            writer.writerow([f"# section: activity_ranking (last {days} days)"])
            writer.writerow(["# fields: rank=排名; player_name=玩家名称; battle_count=统计窗口内参与对局数"])
            writer.writerow(["rank", "player_name", "battle_count"])
            for index, (name, count) in enumerate(ranking, 1):
                writer.writerow([index, name, count])
            writer.writerow([])

            writer.writerow(["# section: win_rate"])
            writer.writerow(["# fields: player_id=玩家编号; player_name=玩家名称; game_type=游戏类型(all为全部); "
                             "total_games=已完成对局数; wins=胜场; win_rate=胜率(0-1)"])
            writer.writerow(["player_id", "player_name", "game_type", "total_games", "wins", "win_rate"])
            for pid, name in names.items():
                for game_type in (None, "gomoku", "xiangqi"):
                    detail = self.get_win_rate_details(pid, game_type)
                    writer.writerow([pid, name, game_type or "all", detail["total"],
                                     detail["wins"], f"{detail['win_rate']:.4f}"])
            writer.writerow([])

            writer.writerow(["# section: opening_sequences"])
            writer.writerow(["# fields: game_type=游戏类型; sequence=开局高频走法序列; "
                             "length=序列长度; support=出现的对局数"])
            writer.writerow(["game_type", "sequence", "length", "support"])
            for game_type in ("gomoku", "xiangqi"):
                for sequence, support in self.mine_frequent_sequences(game_type):
                    if len(sequence) < 2:
                        continue
                    writer.writerow([game_type, " ".join(sequence), len(sequence), support])
        return path
