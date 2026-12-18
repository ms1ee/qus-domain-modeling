"""Analytics center: activity ranking, win rates, move heatmap, sequence mining, CSV export."""

import csv
import os
import re
import time
from collections import Counter, deque

SECONDS_PER_DAY = 86400
HEATMAP_LEVELS = ":-=+*#%@"
GOMOKU_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
POSITION_PATTERN = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")
OPPONENT_LEVELS = ("novice", "intermediate", "expert")


def split_moves(sequence):
    return [m for m in (sequence or "").split(";") if m.strip()]


def parse_gomoku_text(text, size=GOMOKU_SIZE):
    match = POSITION_PATTERN.match(text.strip())
    if not match:
        return None
    col = COLUMN_LETTERS.index(match.group(1).upper())
    row = int(match.group(2)) - 1
    if 0 <= row < size and 0 <= col < size:
        return row, col
    return None


class AnalyticsCenter:
    def __init__(self, db_manager):
        self.db_manager = db_manager

    # ----------------------------------------------------------- helpers
    def _finished_games(self, player_id=None, game_type=None, since=None):
        sql = "SELECT * FROM games WHERE status = 'finished'"
        params = []
        if player_id is not None:
            sql += " AND (player1_id = ? OR player2_id = ?)"
            params += [player_id, player_id]
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        if since is not None:
            sql += " AND start_time >= ?"
            params.append(since)
        sql += " ORDER BY start_time, id"
        return self.db_manager.query(sql, params)

    def _player_names(self):
        return {r["id"]: r["name"] for r in self.db_manager.query("SELECT id, name FROM players")}

    # --------------------------------------------------- activity ranking
    def get_activity_ranking(self, days, now=None):
        """Frequency ranking using a sliding time window of `days` days ending at `now`."""
        if days <= 0:
            raise ValueError("days must be positive")
        now = int(time.time()) if now is None else int(now)
        window = days * SECONDS_PER_DAY
        rows = self.db_manager.query(
            """SELECT player1_id, player2_id, start_time FROM games
               WHERE start_time <= ? ORDER BY start_time, id""", (now,))
        window_events = deque()
        counts = Counter()
        for row in rows:
            window_events.append(row)
            counts[row["player1_id"]] += 1
            counts[row["player2_id"]] += 1
            self._slide(window_events, counts, row["start_time"] - window)
        self._slide(window_events, counts, now - window)

        names = self._player_names()
        result = [(names.get(pid, f"Player#{pid}"), n) for pid, n in counts.items() if n > 0]
        result.sort(key=lambda item: (-item[1], item[0]))
        return result

    @staticmethod
    def _slide(events, counts, threshold):
        while events and events[0]["start_time"] < threshold:
            old = events.popleft()
            for pid in (old["player1_id"], old["player2_id"]):
                counts[pid] -= 1
                if counts[pid] <= 0:
                    del counts[pid]

    # ---------------------------------------------------------- win rates
    def get_win_rate(self, player_id, game_type=None):
        games = self._finished_games(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        if period == "weekly":
            fmt = "%G-W%V"
        elif period == "monthly":
            fmt = "%Y-%m"
        else:
            raise ValueError("period must be 'weekly' or 'monthly'")
        buckets = {}
        for g in self._finished_games(player_id, game_type):
            key = time.strftime(fmt, time.localtime(g["start_time"]))
            stat = buckets.setdefault(key, [0, 0])
            stat[1] += 1
            if g["winner_id"] == player_id:
                stat[0] += 1
        return {k: w / t for k, (w, t) in buckets.items()}

    def get_opponent_level(self, opponent_id):
        """Classify an opponent by overall win rate."""
        rate = self.get_win_rate(opponent_id)
        if rate < 0.4:
            return "novice"
        if rate < 0.6:
            return "intermediate"
        return "expert"

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        stats = {}
        for g in self._finished_games(player_id, game_type):
            opponent = g["player2_id"] if g["player1_id"] == player_id else g["player1_id"]
            level = self.get_opponent_level(opponent)
            stat = stats.setdefault(level, [0, 0])
            stat[1] += 1
            if g["winner_id"] == player_id:
                stat[0] += 1
        return {lvl: stats[lvl][0] / stats[lvl][1] for lvl in OPPONENT_LEVELS if lvl in stats}

    # ------------------------------------------------------ opening heatmap
    def get_opening_heatmap(self, game_type="gomoku", size=GOMOKU_SIZE):
        counts = [[0] * size for _ in range(size)]
        for g in self._finished_games(game_type=game_type):
            for text in split_moves(g["move_sequence"]):
                pos = parse_gomoku_text(text, size)
                if pos is not None:
                    counts[pos[0]][pos[1]] += 1
        return counts

    @staticmethod
    def render_heatmap(counts):
        if not counts:
            return "(无数据)"
        size = len(counts)
        peak = max(max(row) for row in counts)
        lines = ["    " + "".join(f"{COLUMN_LETTERS[c]:>2}" for c in range(size))]
        for r in range(size):
            cells = []
            for c in range(size):
                value = counts[r][c]
                if value == 0 or peak == 0:
                    ch = "."
                else:
                    idx = 1 + int((len(HEATMAP_LEVELS) - 1) * value / peak)
                    ch = HEATMAP_LEVELS[min(idx, len(HEATMAP_LEVELS)) - 1]
                cells.append(ch * 2)
            lines.append(f"{r + 1:>3} " + "".join(cells))
        lines.append(f"图例: '.'=0  最弱 {HEATMAP_LEVELS} 最强  (峰值 {peak})")
        return "\n".join(lines)

    # ------------------------------------------------- sequence mining
    def mine_frequent_sequences(self, game_type="gomoku", lengths=(2, 3),
                                min_support=2, top_k=10):
        """Mine frequent consecutive move patterns (sliding n-gram, SPMF-style support)."""
        support = Counter()
        for g in self._finished_games(game_type=game_type):
            moves = split_moves(g["move_sequence"])
            seen = set()
            for n in lengths:
                for i in range(len(moves) - n + 1):
                    seen.add(tuple(moves[i:i + n]))
            support.update(seen)
        patterns = [(p, c) for p, c in support.items() if c >= min_support]
        patterns.sort(key=lambda item: (-item[1], len(item[0]), item[0]))
        return [(" > ".join(p), c) for p, c in patterns[:top_k]]

    # ------------------------------------------------------------ export
    @staticmethod
    def export_csv(path, columns, rows, descriptions=None):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        descriptions = descriptions or {}
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(["# Field descriptions"])
            for col in columns:
                writer.writerow([f"# {col}", descriptions.get(col, "")])
            writer.writerow(columns)
            count = 0
            for row in rows:
                writer.writerow(row)
                count += 1
        return count

    def export_activity_ranking_csv(self, path, days, now=None):
        ranking = self.get_activity_ranking(days, now)
        rows = [(rank, name, count) for rank, (name, count) in enumerate(ranking, 1)]
        return self.export_csv(
            path, ["rank", "player_name", "battle_count"], rows,
            {"rank": "Ranking position (1 = most active)",
             "player_name": "Player name",
             "battle_count": f"Number of battles in the last {days} days"})

    def export_win_rate_csv(self, path, game_type=None):
        names = self._player_names()
        rows = []
        for pid, name in names.items():
            games = self._finished_games(pid, game_type)
            wins = sum(1 for g in games if g["winner_id"] == pid)
            rate = wins / len(games) if games else 0.0
            rows.append((pid, name, len(games), wins, f"{rate:.4f}"))
        return self.export_csv(
            path, ["player_id", "player_name", "games", "wins", "win_rate"], rows,
            {"player_id": "Unique player ID",
             "player_name": "Player name",
             "games": "Finished games played",
             "wins": "Games won",
             "win_rate": "Win rate between 0 and 1"})

    def export_heatmap_csv(self, path, game_type="gomoku", size=GOMOKU_SIZE):
        counts = self.get_opening_heatmap(game_type, size)
        rows = []
        for r in range(size):
            for c in range(size):
                if counts[r][c] > 0:
                    rows.append((f"{COLUMN_LETTERS[c]}{r + 1}", counts[r][c]))
        return self.export_csv(
            path, ["position", "move_count"], rows,
            {"position": "Board coordinate (column letter + row number)",
             "move_count": "Number of times a move was played at this position"})
