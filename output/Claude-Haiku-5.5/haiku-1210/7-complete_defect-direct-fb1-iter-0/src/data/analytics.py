"""Data analysis center: activity ranking, win rates, sequence mining and CSV export."""

import csv
import os
import re
import time
from collections import Counter, deque

SECONDS_PER_DAY = 86400
BOARD_SIZE = 15
BOARD_LETTERS = "ABCDEFGHIJKLMNO"
HEAT_SCALE = ".:-=+*#%@"
PERIOD_FORMATS = {"weekly": "%Y-W%W", "monthly": "%Y-%m"}


def _opponent_level(finished_games):
    """Opponent level derived from the number of finished games the opponent has played."""
    if finished_games < 5:
        return "novice"
    if finished_games < 20:
        return "intermediate"
    return "advanced"


def parse_gomoku_token(token):
    """Convert a coordinate like 'H8' into 0-based (row, col); None when invalid."""
    match = re.fullmatch(r"([A-O])(\d{1,2})", str(token).strip().upper())
    if not match:
        return None
    col = BOARD_LETTERS.index(match.group(1))
    row = int(match.group(2)) - 1
    if 0 <= row < BOARD_SIZE:
        return row, col
    return None


def mine_sequential_patterns(sequences, min_support=2, max_length=3):
    """PrefixSpan-style sequential pattern mining.

    sequences: list of lists of hashable items.
    Returns dict {pattern tuple: support} where support is the number of
    sequences containing the pattern as a (not necessarily contiguous) subsequence.
    """
    results = {}

    def grow(prefix, projections):
        if len(prefix) >= max_length:
            return
        candidates = {}
        for seq_index, pos in projections:
            seq = sequences[seq_index]
            seen = set()
            for j in range(pos, len(seq)):
                item = seq[j]
                if item in seen:
                    continue
                seen.add(item)
                candidates.setdefault(item, []).append((seq_index, j + 1))
        for item in sorted(candidates, key=str):
            projected = candidates[item]
            support = len(projected)
            if support >= min_support:
                pattern = prefix + (item,)
                results[pattern] = support
                grow(pattern, projected)

    grow((), [(i, 0) for i in range(len(sequences))])
    return results


class AnalyticsCenter:
    """Statistical analysis over the battle records stored in the database."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ------------------------------------------------------------------ helpers
    def _player_names(self):
        return {pid: name for pid, name in self.db.query("SELECT player_id, name FROM players")}

    def _finished_games(self, player_id=None, game_type=None):
        """Rows: (game_id, game_type, player1_id, player2_id, winner_id, start_time)."""
        sql = (
            "SELECT game_id, game_type, player1_id, player2_id, winner_id, start_time "
            "FROM games WHERE status = 'finished'"
        )
        params = []
        if player_id is not None:
            sql += " AND (player1_id = ? OR player2_id = ?)"
            params.extend([player_id, player_id])
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        sql += " ORDER BY start_time, game_id"
        return self.db.query(sql, tuple(params))

    def _finished_sequences(self, game_type):
        rows = self.db.query(
            "SELECT move_sequence FROM games WHERE status = 'finished' AND game_type = ? ORDER BY game_id",
            (game_type,),
        )
        return [row[0].split() for row in rows if row[0]]

    # ------------------------------------------------------------------ activity
    def get_activity_ranking(self, days, now=None):
        """7-day (or N-day) battle frequency ranking using a sliding time window.

        Returns list of (player name, battle count) sorted by count descending.
        Every registered player appears in the ranking; players without battles
        in the window have a count of 0. The window is inclusive of battles that
        started exactly `days` days ago.
        """
        if days <= 0:
            return []
        now = int(time.time()) if now is None else int(now)
        window_seconds = days * SECONDS_PER_DAY
        rows = self.db.query(
            "SELECT player1_id, player2_id, start_time FROM games "
            "WHERE start_time <= ? ORDER BY start_time, game_id",
            (now,),
        )
        window = deque()
        counts = Counter()

        def expire(cutoff):
            # Remove battles strictly older than the window start.
            while window and window[0][0] < cutoff:
                _, p1, p2 = window.popleft()
                counts[p1] -= 1
                counts[p2] -= 1

        for p1, p2, ts in rows:
            window.append((ts, p1, p2))
            counts[p1] += 1
            counts[p2] += 1
            expire(ts - window_seconds)
        expire(now - window_seconds)

        names = self._player_names()
        ranking = [
            (name, counts.get(pid, 0))
            for pid, name in names.items()
        ]
        for pid, count in counts.items():
            if pid not in names and count > 0:
                ranking.append((f"未知玩家{pid}", count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ------------------------------------------------------------------ win rates
    def _win_stats(self, player_id, game_type=None):
        games = self._finished_games(player_id, game_type)
        wins = sum(1 for g in games if g[4] == player_id)
        return wins, len(games)

    def get_win_rate(self, player_id, game_type=None):
        wins, total = self._win_stats(player_id, game_type)
        return wins / total if total else 0.0

    def get_win_rate_by_period(self, player_id, period="monthly", game_type=None):
        """Returns list of (period label, win rate, games) ordered by period."""
        if period not in PERIOD_FORMATS:
            raise ValueError("period must be 'weekly' or 'monthly'")
        fmt = PERIOD_FORMATS[period]
        buckets = {}
        for g in self._finished_games(player_id, game_type):
            label = time.strftime(fmt, time.localtime(g[5]))
            wins, total = buckets.get(label, (0, 0))
            buckets[label] = (wins + (1 if g[4] == player_id else 0), total + 1)
        result = []
        for label in sorted(buckets):
            wins, total = buckets[label]
            result.append((label, wins / total, total))
        return result

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Returns dict {level: (win rate, games)} for levels novice/intermediate/advanced."""
        experience = Counter()
        for g in self._finished_games():
            experience[g[2]] += 1
            experience[g[3]] += 1
        buckets = {"novice": [0, 0], "intermediate": [0, 0], "advanced": [0, 0]}
        for g in self._finished_games(player_id, game_type):
            opponent = g[3] if g[2] == player_id else g[2]
            level = _opponent_level(experience[opponent])
            buckets[level][1] += 1
            if g[4] == player_id:
                buckets[level][0] += 1
        return {
            level: ((wins / total) if total else 0.0, total)
            for level, (wins, total) in buckets.items()
        }

    # ------------------------------------------------------------------ behaviour analysis
    def get_opening_heatmap(self, game_type="gomoku", first_n=10):
        """Counts of stones placed on each intersection within the first N moves."""
        grid = [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        for tokens in self._finished_sequences(game_type):
            for token in tokens[:first_n]:
                pos = parse_gomoku_token(token)
                if pos is not None:
                    grid[pos[0]][pos[1]] += 1
        return grid

    @staticmethod
    def format_heatmap(grid):
        """ASCII visual heatmap of an opening grid."""
        peak = max((max(row) for row in grid), default=0)
        lines = ["    " + "".join(f"{letter} " for letter in BOARD_LETTERS[:len(grid[0])])]
        for r, row in enumerate(grid):
            cells = []
            for count in row:
                if count <= 0 or peak <= 0:
                    ch = HEAT_SCALE[0]
                else:
                    idx = 1 + int(count / peak * (len(HEAT_SCALE) - 2))
                    ch = HEAT_SCALE[min(idx, len(HEAT_SCALE) - 1)]
                cells.append(ch * 2)
            lines.append(f"{r + 1:>3} " + "".join(cells))
        lines.append(f"图例: '{HEAT_SCALE[0]}' 无落子, '{HEAT_SCALE[-1]}' 最高频 (峰值 {peak} 次)")
        return "\n".join(lines)

    def get_frequent_sequences(self, game_type="gomoku", first_n=6, min_support=2, max_length=3):
        """Frequent move subsequences in openings. Returns list of (pattern tuple, support)."""
        sequences = [tokens[:first_n] for tokens in self._finished_sequences(game_type)]
        if not sequences:
            return []
        patterns = mine_sequential_patterns(sequences, min_support=min_support, max_length=max_length)
        ordered = sorted(patterns.items(), key=lambda kv: (-kv[1], -len(kv[0]), kv[0]))
        return ordered

    # ------------------------------------------------------------------ export
    @staticmethod
    def _write_csv(path, title, description, header, rows):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", newline="", encoding="utf-8") as fh:
            fh.write(f"# {title}\n")
            fh.write(f"# 字段说明: {description}\n")
            writer = csv.writer(fh)
            writer.writerow(header)
            writer.writerows(rows)

    def export_ranking_csv(self, path, days=7):
        ranking = self.get_activity_ranking(days)
        rows = [(i, name, count) for i, (name, count) in enumerate(ranking, start=1)]
        self._write_csv(
            path,
            f"{days}日对局频次排行",
            "rank=排名; name=玩家名称; battle_count=滑动窗口内对局次数",
            ["rank", "name", "battle_count"],
            rows,
        )

    def export_win_rate_csv(self, path):
        rows = []
        for pid, name in self.db.query("SELECT player_id, name FROM players ORDER BY player_id"):
            wins, total = self._win_stats(pid)
            rate = wins / total if total else 0.0
            rows.append((pid, name, total, wins, f"{rate:.4f}"))
        self._write_csv(
            path,
            "玩家胜率统计",
            "player_id=玩家ID; name=玩家名称; total_games=已完成对局数; wins=胜场; win_rate=胜率(0-1)",
            ["player_id", "name", "total_games", "wins", "win_rate"],
            rows,
        )

    def export_sequences_csv(self, path, game_type="gomoku", first_n=6, min_support=2, max_length=3):
        patterns = self.get_frequent_sequences(game_type, first_n, min_support, max_length)
        rows = [(" ".join(pattern), support, len(pattern)) for pattern, support in patterns]
        self._write_csv(
            path,
            f"{game_type} 高频开局走法序列",
            "pattern=走法序列(坐标以空格分隔); support=支持度(包含该序列的对局数); length=序列长度",
            ["pattern", "support", "length"],
            rows,
        )
