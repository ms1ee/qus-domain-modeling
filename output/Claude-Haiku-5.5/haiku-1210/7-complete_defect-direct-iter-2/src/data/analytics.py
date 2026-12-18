"""Data analysis center: activity ranking, win rates, opening pattern mining and export."""

import bisect
import csv
import re
import time
from collections import Counter, defaultdict
from datetime import datetime

SECONDS_PER_DAY = 86400
GOMOKU_COLUMNS = "ABCDEFGHIJKLMNO"
GOMOKU_SIZE = 15
HEAT_SHADES = " .:-=+*#%@"
MOVE_POSITION_RE = re.compile(r"([A-O])(\d{1,2})")


def opponent_level(finished_count):
    """Classify an opponent by how many finished battles they have played."""
    if finished_count < 5:
        return "新手"
    if finished_count < 20:
        return "中级"
    return "高手"


class AnalyticsCenter:
    """Computes statistics over the stored battle records."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ------------------------------------------------------------ helpers
    def _player_names(self):
        return {row["player_id"]: row["name"] for row in self.db.query("SELECT * FROM players")}

    def _finished_games_for(self, player_id, game_type=None):
        games = self.db.get_finished_games(game_type)
        return [g for g in games if player_id in (g["player1_id"], g["player2_id"])]

    # ------------------------------------------------- activity ranking
    def get_activity_ranking(self, days=7, now=None):
        """Battle frequency ranking within a sliding time window of `days` days.

        Timestamps of battles per player are kept sorted; for each player the
        window start is located by binary search and the number of battles
        inside the window is the sliding-window count (Frequency in RFM).
        Returns a list of (player name, battle count) sorted by count desc.
        """
        if now is None:
            now = int(time.time())
        window_start = now - int(days) * SECONDS_PER_DAY
        names = self._player_names()

        timestamps = defaultdict(list)
        rows = self.db.query(
            "SELECT player1_id, player2_id, start_time FROM games ORDER BY start_time ASC"
        )
        for row in rows:
            timestamps[row["player1_id"]].append(row["start_time"])
            timestamps[row["player2_id"]].append(row["start_time"])

        ranking = []
        for player_id, name in names.items():
            stamps = timestamps.get(player_id, [])
            start_index = bisect.bisect_left(stamps, window_start)
            count = len(stamps) - start_index
            ranking.append((name, count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ------------------------------------------------------------ win rate
    def get_win_rate(self, player_id, game_type=None):
        games = self._finished_games_for(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="week", game_type=None):
        """Win rate grouped by ISO week ('week') or calendar month ('month')."""
        if period not in ("week", "month"):
            raise ValueError("period must be 'week' or 'month'")
        buckets = defaultdict(lambda: [0, 0])  # key -> [wins, total]
        for game in self._finished_games_for(player_id, game_type):
            ts = game["end_time"] or game["start_time"]
            moment = datetime.fromtimestamp(ts)
            if period == "week":
                year, week, _ = moment.isocalendar()
                key = f"{year}-W{week:02d}"
            else:
                key = moment.strftime("%Y-%m")
            buckets[key][1] += 1
            if game["winner_id"] == player_id:
                buckets[key][0] += 1
        return {k: wins / total for k, (wins, total) in sorted(buckets.items())}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Win rate grouped by opponent level (新手 / 中级 / 高手)."""
        all_finished = self.db.get_finished_games()
        counts = Counter()
        for game in all_finished:
            counts[game["player1_id"]] += 1
            counts[game["player2_id"]] += 1

        buckets = defaultdict(lambda: [0, 0])
        for game in self._finished_games_for(player_id, game_type):
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            level = opponent_level(counts[opponent])
            buckets[level][1] += 1
            if game["winner_id"] == player_id:
                buckets[level][0] += 1
        return {k: wins / total for k, (wins, total) in buckets.items()}

    # ------------------------------------------------- sequence patterns
    @staticmethod
    def _mine_sequential_patterns(sequences, min_support, max_length):
        """PrefixSpan-style sequential pattern mining.

        sequences: list of token lists. Returns list of (pattern tuple, support)
        where support is the number of sequences containing the pattern as a
        subsequence.
        """
        results = []

        def mine(prefix, projected):
            counts = Counter()
            for seq_index, pos in projected:
                seq = sequences[seq_index]
                for item in set(seq[pos:]):
                    counts[item] += 1
            for item, support in counts.items():
                if support < min_support:
                    continue
                pattern = prefix + (item,)
                results.append((pattern, support))
                if len(pattern) < max_length:
                    new_projected = []
                    for seq_index, pos in projected:
                        seq = sequences[seq_index]
                        for j in range(pos, len(seq)):
                            if seq[j] == item:
                                new_projected.append((seq_index, j + 1))
                                break
                    mine(pattern, new_projected)

        mine((), [(i, 0) for i in range(len(sequences))])
        return results

    def get_opening_heatmap(self, game_type="gomoku", opening_moves=6,
                            min_support=2, top_k=10):
        """Mine frequent opening move sequences and build an ASCII heatmap.

        Returns (patterns, heatmap_text):
          patterns: list of (list of move strings, support count), up to top_k.
          heatmap_text: ASCII heatmap of how often each board point is played
                        within the opening moves (Gomoku only).
        """
        rows = self.db.query(
            "SELECT move_sequence FROM games WHERE game_type = ? AND move_sequence <> ''",
            (game_type,),
        )
        sequences = [row["move_sequence"].split()[:opening_moves] for row in rows]
        sequences = [seq for seq in sequences if seq]

        mined = self._mine_sequential_patterns(sequences, min_support, max_length=3)
        mined = [(p, s) for p, s in mined if len(p) >= 2]
        mined.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        patterns = [(list(p), s) for p, s in mined[:top_k]]

        if game_type != "gomoku":
            return patterns, "该游戏类型暂不支持热力图。"
        heatmap = self._render_gomoku_heatmap(sequences)
        return patterns, heatmap

    @staticmethod
    def _render_gomoku_heatmap(sequences):
        counts = [[0] * GOMOKU_SIZE for _ in range(GOMOKU_SIZE)]
        for seq in sequences:
            for move in seq:
                match = MOVE_POSITION_RE.fullmatch(move.upper())
                if not match:
                    continue
                col = GOMOKU_COLUMNS.index(match.group(1))
                row = int(match.group(2)) - 1
                if 0 <= row < GOMOKU_SIZE:
                    counts[row][col] += 1

        max_value = max(max(row) for row in counts) or 1
        levels = len(HEAT_SHADES) - 1
        lines = ["开局热力图（颜色越深表示该点在开局中出现越频繁）"]
        lines.append("    " + " ".join(GOMOKU_COLUMNS))
        for row in range(GOMOKU_SIZE - 1, -1, -1):
            cells = []
            for col in range(GOMOKU_SIZE):
                value = counts[row][col]
                if value == 0:
                    cells.append(HEAT_SHADES[0])
                else:
                    index = 1 + int((value / max_value) * (levels - 1))
                    cells.append(HEAT_SHADES[min(index, levels)])
            lines.append(f"{row + 1:>3} " + " ".join(cells))
        lines.append("图例: " + " ".join(f"{s!r}" for s in HEAT_SHADES[1:]) + "  (低 -> 高)")
        return "\n".join(lines)

    # ------------------------------------------------------------- export
    def export_csv(self, file_path, days=7):
        """Export activity ranking and win rates to CSV with description headers."""
        ranking = self.get_activity_ranking(days)
        names = self._player_names()

        with open(file_path, "w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.writer(fh)
            writer.writerow([f"# Section 1: {days}-day battle frequency ranking (sliding window)"])
            writer.writerow(["# Fields: rank=ordinal position, player_name=player name, "
                             "battle_count=battles inside the window"])
            writer.writerow(["rank", "player_name", "battle_count"])
            for index, (name, count) in enumerate(ranking, start=1):
                writer.writerow([index, name, count])
            writer.writerow([])

            writer.writerow(["# Section 2: win rate statistics per player and game type"])
            writer.writerow(["# Fields: player_name=player name, game_type=all/gomoku/xiangqi, "
                             "finished_games=completed battles, wins=battles won, "
                             "win_rate=wins/finished_games in [0,1]"])
            writer.writerow(["player_name", "game_type", "finished_games", "wins", "win_rate"])
            for player_id, name in names.items():
                for game_type in (None, "gomoku", "xiangqi"):
                    games = self._finished_games_for(player_id, game_type)
                    wins = sum(1 for g in games if g["winner_id"] == player_id)
                    rate = (wins / len(games)) if games else 0.0
                    writer.writerow([name, game_type or "all", len(games), wins, f"{rate:.4f}"])
            writer.writerow([])

            writer.writerow(["# Section 3: weekly win rate per player"])
            writer.writerow(["# Fields: player_name=player name, week=ISO year-week, "
                             "win_rate=wins/total in that week"])
            writer.writerow(["player_name", "week", "win_rate"])
            for player_id, name in names.items():
                for week, rate in self.get_win_rate_by_period(player_id, "week").items():
                    writer.writerow([name, week, f"{rate:.4f}"])
        return file_path
