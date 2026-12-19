"""Data analysis center: activity ranking, win rates, opening heatmap, sequence mining, CSV export."""

import csv
import datetime
import os
import re
import time
from collections import Counter, defaultdict, deque

DAY_SECONDS = 86400
GOMOKU_SIZE = 15
XIANGQI_ROWS = 10
XIANGQI_COLS = 9
GOMOKU_MOVE_RE = re.compile(r"^([A-Oa-o])(\d{1,2})$")
XIANGQI_MOVE_RE = re.compile(r"^([a-i])(\d)([a-i])(\d)$", re.IGNORECASE)
SHADES = ".:-=+*#%@"


class AnalyticsCenter:
    def __init__(self, db_manager):
        self.db = db_manager

    def _player_names(self):
        return {row["player_id"]: row["name"] for row in self.db.list_players()}

    # ------------------------------------------------------ activity ranking
    def get_activity_ranking(self, days=7, now=None):
        """Return [(player name, battle count)] for the last `days` days.

        Uses a sliding window over battles ordered by start time: a deque holds the
        battles inside the window, and battles that slide out are subtracted from
        the per-player counters (similar to the RFM Frequency metric).
        """
        if days <= 0:
            raise ValueError("days must be positive")
        now = time.time() if now is None else now
        window_start = now - days * DAY_SECONDS
        names = self._player_names()
        events = sorted(
            (row["start_time"], row["player1_id"], row["player2_id"])
            for row in self.db.fetch_games()
        )
        window = deque()
        counts = Counter()
        for timestamp, p1, p2 in events:
            if timestamp > now:
                break
            window.append((timestamp, p1, p2))
            counts[p1] += 1
            counts[p2] += 1
            while window and window[0][0] < window_start:
                _, old1, old2 = window.popleft()
                counts[old1] -= 1
                counts[old2] -= 1
        ranking = [
            (names.get(pid, f"玩家{pid}"), count)
            for pid, count in counts.items()
            if count > 0
        ]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ------------------------------------------------------------- win rates
    def get_win_rate(self, player_id, game_type=None):
        """Win rate of a player over finished battles (0.0 when no finished battles)."""
        total = 0
        wins = 0
        for row in self.db.fetch_games(status="finished", game_type=game_type):
            if player_id not in (row["player1_id"], row["player2_id"]):
                continue
            total += 1
            if row["winner_id"] == player_id:
                wins += 1
        return wins / total if total else 0.0

    @staticmethod
    def _period_label(timestamp, period):
        moment = datetime.datetime.fromtimestamp(int(timestamp))
        if period == "weekly":
            iso = moment.isocalendar()
            return f"{iso[0]}-W{iso[1]:02d}"
        if period == "monthly":
            return f"{moment.year}-{moment.month:02d}"
        raise ValueError("period must be 'weekly' or 'monthly'")

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Return {period label: win rate} ordered chronologically."""
        stats = defaultdict(lambda: [0, 0])
        for row in self.db.fetch_games(status="finished", game_type=game_type):
            if player_id not in (row["player1_id"], row["player2_id"]):
                continue
            label = self._period_label(row["start_time"], period)
            stats[label][0] += 1
            if row["winner_id"] == player_id:
                stats[label][1] += 1
        return {label: wins / total for label, (total, wins) in sorted(stats.items())}

    @staticmethod
    def _opponent_level(wins):
        if wins >= 6:
            return "高级"
        if wins >= 3:
            return "中级"
        return "初级"

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return {opponent level: win rate}. Levels are based on each opponent's total wins."""
        finished = self.db.fetch_games(status="finished", game_type=game_type)
        opponent_wins = Counter(row["winner_id"] for row in finished if row["winner_id"] is not None)
        stats = defaultdict(lambda: [0, 0])
        for row in finished:
            if player_id not in (row["player1_id"], row["player2_id"]):
                continue
            opponent = row["player2_id"] if row["player1_id"] == player_id else row["player1_id"]
            level = self._opponent_level(opponent_wins.get(opponent, 0))
            stats[level][0] += 1
            if row["winner_id"] == player_id:
                stats[level][1] += 1
        order = ("高级", "中级", "初级")
        return {level: stats[level][1] / stats[level][0] for level in order if level in stats}

    # --------------------------------------------------------------- heatmap
    def get_opening_heatmap(self, game_type="gomoku", limit=None):
        """Count every move played in all battles of a game type.

        Gomoku: each placed stone is counted on its cell (15x15).
        Xiangqi: both the origin and destination squares are counted (10x9).
        `limit` restricts counting to the first N moves of every game (opening).
        """
        if game_type == "gomoku":
            counts = [[0] * GOMOKU_SIZE for _ in range(GOMOKU_SIZE)]
        elif game_type == "xiangqi":
            counts = [[0] * XIANGQI_COLS for _ in range(XIANGQI_ROWS)]
        else:
            raise ValueError("unknown game type")
        for row in self.db.fetch_games(game_type=game_type):
            tokens = row["move_sequence"].split()
            if limit is not None:
                tokens = tokens[:limit]
            for token in tokens:
                for r, c in self._parse_cells(game_type, token):
                    counts[r][c] += 1
        return counts

    @staticmethod
    def _parse_cells(game_type, token):
        if game_type == "gomoku":
            match = GOMOKU_MOVE_RE.match(token)
            if not match:
                return []
            col = "ABCDEFGHIJKLMNO".index(match.group(1).upper())
            row = int(match.group(2)) - 1
            if 0 <= row < GOMOKU_SIZE:
                return [(row, col)]
            return []
        match = XIANGQI_MOVE_RE.match(token)
        if not match:
            return []
        cells = []
        for col_ch, row_ch in ((match.group(1), match.group(2)), (match.group(3), match.group(4))):
            col = "abcdefghi".index(col_ch.lower())
            row = int(row_ch)
            if 0 <= row < XIANGQI_ROWS:
                cells.append((row, col))
        return cells

    @staticmethod
    def render_heatmap(counts, game_type="gomoku"):
        """Render counts as an ASCII heatmap."""
        if not counts or not counts[0]:
            return "(无数据)"
        peak = max(max(row) for row in counts)
        cols = len(counts[0])
        if game_type == "gomoku":
            labels = "ABCDEFGHIJKLMNO"[:cols]
            row_label = lambda r: f"{r + 1:>2}"
        else:
            labels = "abcdefghi"[:cols]
            row_label = lambda r: f"{r:>2}"
        lines = ["    " + "".join(f"{ch} " for ch in labels)]
        for r, row in enumerate(counts):
            cells = []
            for value in row:
                if value <= 0:
                    cells.append(" ")
                else:
                    index = min(len(SHADES) - 1, int(value * len(SHADES) / (peak + 1)))
                    cells.append(SHADES[index])
                cells.append(" ")
            lines.append(f"{row_label(r)}  " + "".join(cells).rstrip())
        lines.append(f"图例: 空白=0次, 字符由 '{SHADES[0]}' 到 '{SHADES[-1]}' 次数递增, 最大值={peak}")
        return "\n".join(lines)

    # ------------------------------------------------------ sequence mining
    def get_frequent_sequences(self, game_type="gomoku", length=2, min_support=2,
                               opening_moves=10, top_k=10):
        """Mine frequent contiguous move sequences within openings.

        A pure-Python equivalent of sequential pattern mining (SPMF-style) restricted to
        contiguous subsequences of the opening. Support counts the number of battles in
        which the sequence appears. Returns [(tuple of moves, support)].
        """
        if length < 1:
            raise ValueError("length must be >= 1")
        support = Counter()
        for row in self.db.fetch_games(game_type=game_type):
            tokens = row["move_sequence"].split()[:opening_moves]
            seen = set()
            for i in range(len(tokens) - length + 1):
                seen.add(tuple(tokens[i:i + length]))
            for seq in seen:
                support[seq] += 1
        result = [(seq, count) for seq, count in support.items() if count >= min_support]
        result.sort(key=lambda item: (-item[1], item[0]))
        return result[:top_k]

    # ----------------------------------------------------------------- export
    @staticmethod
    def _write_csv(path, description, header, rows):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.writer(fh)
            for line in description:
                writer.writerow([f"# {line}"])
            writer.writerow(header)
            for row in rows:
                writer.writerow(row)
        return path

    def export_activity_ranking(self, path, days=7, now=None):
        ranking = self.get_activity_ranking(days, now)
        rows = [(rank, name, count) for rank, (name, count) in enumerate(ranking, start=1)]
        description = [
            f"Activity ranking for the last {days} days (sliding window over battle start times)",
            "rank: position in descending order of battle count",
            "player_name: player display name",
            "battle_count: number of battles the player took part in within the window",
        ]
        return self._write_csv(path, description, ["rank", "player_name", "battle_count"], rows)

    def export_win_rates(self, path, player_id, game_type=None):
        rows = [("overall", "all", round(self.get_win_rate(player_id, game_type), 4))]
        for period in ("weekly", "monthly"):
            for label, rate in self.get_win_rate_by_period(player_id, period, game_type).items():
                rows.append((period, label, round(rate, 4)))
        for level, rate in self.get_win_rate_by_opponent_level(player_id, game_type).items():
            rows.append(("opponent_level", level, round(rate, 4)))
        description = [
            "Win rate statistics for one player over finished battles",
            "category: overall | weekly | monthly | opponent_level",
            "label: period label (e.g. 2024-W10, 2024-03) or opponent level",
            "win_rate: wins divided by finished battles (0-1)",
        ]
        return self._write_csv(path, description, ["category", "label", "win_rate"], rows)

    def export_heatmap(self, path, game_type="gomoku"):
        counts = self.get_opening_heatmap(game_type)
        rows = []
        for r, row in enumerate(counts):
            for c, value in enumerate(row):
                if value:
                    label_row = r + 1 if game_type == "gomoku" else r
                    rows.append((label_row, "ABCDEFGHIJKLMNO"[c] if game_type == "gomoku" else "abcdefghi"[c], value))
        description = [
            f"Opening heatmap for {game_type}: counts of every move played across all battles",
            "row: board row label (gomoku 1-15 from top; xiangqi 0-9 from top)",
            "col: board column label",
            "move_count: number of times the cell was played",
        ]
        return self._write_csv(path, description, ["row", "col", "move_count"], rows)

    def export_sequences(self, path, game_type="gomoku", length=2, min_support=2):
        sequences = self.get_frequent_sequences(game_type, length, min_support)
        rows = [(" ".join(seq), support) for seq, support in sequences]
        description = [
            f"Frequent contiguous move sequences in openings for {game_type}",
            "sequence: moves in order, separated by spaces",
            "support: number of battles containing the sequence",
        ]
        return self._write_csv(path, description, ["sequence", "support"], rows)
