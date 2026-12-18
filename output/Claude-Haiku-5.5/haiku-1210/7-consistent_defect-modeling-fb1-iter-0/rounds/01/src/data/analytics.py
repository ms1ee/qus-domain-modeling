"""Analytics: activity ranking, win rates, opening heatmap, sequence mining and CSV export."""
import csv
import os
import re
import time
from collections import defaultdict

SECONDS_PER_DAY = 86400
BOARD_SHAPES = {"gomoku": (15, 15), "xiangqi": (10, 9)}
GOMOKU_LETTERS = "ABCDEFGHIJKLMNO"
XIANGQI_LETTERS = "abcdefghi"
HEAT_LEVELS = "123456789"


def _same_id(a, b):
    return a is not None and b is not None and str(a) == str(b)


def _sliding_window_count(sorted_times, window_start, window_end):
    """Two-pointer sliding window: count timestamps within [window_start, window_end]."""
    n = len(sorted_times)
    left = 0
    while left < n and sorted_times[left] < window_start:
        left += 1
    right = left
    while right < n and sorted_times[right] <= window_end:
        right += 1
    return right - left


def parse_cell(game_type, coordinate):
    """Return the (row, col) of the destination cell of a stored move coordinate, or None."""
    text = str(coordinate).strip()
    if game_type == "gomoku":
        m = re.fullmatch(r"([A-Oa-o])(\d{1,2})", text)
        if not m:
            return None
        return (int(m.group(2)) - 1, ord(m.group(1).upper()) - ord("A"))
    if game_type == "xiangqi":
        m = re.fullmatch(r"([a-iA-I])(\d)([a-iA-I])(\d)", text)
        if not m:
            return None
        return (int(m.group(4)), ord(m.group(3).lower()) - ord("a"))
    return None


def _heat_char(count, max_count):
    if count <= 0:
        return "."
    if max_count <= 1:
        return HEAT_LEVELS[-1]
    level = int(8 * (count - 1) / (max_count - 1))
    return HEAT_LEVELS[min(level, 8)]


def prefixspan(sequences, min_support, max_length=3):
    """PrefixSpan sequential pattern mining.

    sequences: list of item lists. Returns list of (tuple_pattern, support).
    Support counts the number of sequences containing the pattern as a subsequence.
    """
    results = []

    def grow(prefix, projections):
        if len(prefix) >= max_length:
            return
        counter = defaultdict(int)
        for seq_index, pos in projections:
            for item in set(sequences[seq_index][pos:]):
                counter[item] += 1
        for item in sorted(counter, key=str):
            support = counter[item]
            if support < min_support:
                continue
            new_prefix = prefix + [item]
            results.append((tuple(new_prefix), support))
            new_projections = []
            for seq_index, pos in projections:
                seq = sequences[seq_index]
                for j in range(pos, len(seq)):
                    if seq[j] == item:
                        new_projections.append((seq_index, j + 1))
                        break
            grow(new_prefix, new_projections)

    grow([], [(i, 0) for i in range(len(sequences))])
    return results


class AnalyticsCenter:
    def __init__(self, db_manager):
        self.db = db_manager

    # ---- activity ----
    def get_activity_ranking(self, days=7, now=None):
        """Battle frequency per player within the last `days` days (sliding window).

        Returns list of (player name, battle count) for players with at least one
        battle in the window, sorted by count descending.
        """
        now = time.time() if now is None else float(now)
        window_start = now - days * SECONDS_PER_DAY
        players = self.db.list_players()
        times = defaultdict(list)
        for row in self.db.query(
                "SELECT player1_id, player2_id, start_time FROM games WHERE start_time <= ?", (now,)):
            times[str(row["player1_id"])].append(row["start_time"])
            times[str(row["player2_id"])].append(row["start_time"])
        ranking = []
        for p in players:
            pid = str(p["player_id"])
            count = _sliding_window_count(sorted(times.get(pid, [])), window_start, now)
            if count > 0:
                ranking.append((p["name"], count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ---- win rates ----
    def _finished_games_of(self, player_id, game_type=None):
        sql = "SELECT * FROM games WHERE status = 'finished' AND (player1_id = ? OR player2_id = ?)"
        params = [player_id, player_id]
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        sql += " ORDER BY start_time"
        return self.db.query(sql, params)

    def _win_counts(self, player_id, game_type=None):
        rows = self._finished_games_of(player_id, game_type)
        wins = sum(1 for r in rows if _same_id(r["winner_id"], player_id))
        return wins, len(rows)

    def get_win_rate(self, player_id, game_type=None):
        wins, total = self._win_counts(player_id, game_type)
        return wins / total if total else 0.0

    def get_period_win_rates(self, player_id, period_type, game_type=None):
        """Returns list of (period label, win rate, games) for 'weekly' or 'monthly' periods."""
        fmt = {"weekly": "%Y-W%W", "monthly": "%Y-%m"}.get(period_type)
        if fmt is None:
            raise ValueError("period_type must be 'weekly' or 'monthly'")
        buckets = defaultdict(lambda: [0, 0])
        for r in self._finished_games_of(player_id, game_type):
            label = time.strftime(fmt, time.localtime(r["start_time"]))
            buckets[label][1] += 1
            if _same_id(r["winner_id"], player_id):
                buckets[label][0] += 1
        return [(label, wins / total, total) for label, (wins, total) in sorted(buckets.items())]

    def get_opponent_level_win_rates(self, player_id, game_type=None):
        """Returns dict {opponent level: win rate}."""
        levels = {str(p["player_id"]): p["level"] for p in self.db.list_players()}
        buckets = defaultdict(lambda: [0, 0])
        for r in self._finished_games_of(player_id, game_type):
            if _same_id(r["player1_id"], player_id):
                opponent = r["player2_id"]
            else:
                opponent = r["player1_id"]
            level = levels.get(str(opponent), 1)
            buckets[level][1] += 1
            if _same_id(r["winner_id"], player_id):
                buckets[level][0] += 1
        return {level: wins / total for level, (wins, total) in sorted(buckets.items())}

    # ---- opening heatmap ----
    def build_opening_heatmap(self, game_type):
        """Counts every move played in all games of the given type, per destination cell."""
        if game_type not in BOARD_SHAPES:
            raise ValueError("unsupported game type")
        counts = defaultdict(int)
        rows = self.db.query(
            "SELECT m.coordinate FROM moves m JOIN games g ON g.game_id = m.game_id "
            "WHERE g.game_type = ?", (game_type,))
        for r in rows:
            cell = parse_cell(game_type, r["coordinate"])
            if cell is not None:
                counts[cell] += 1
        return dict(counts)

    def render_heatmap(self, game_type):
        if game_type not in BOARD_SHAPES:
            raise ValueError("unsupported game type")
        rows_n, cols_n = BOARD_SHAPES[game_type]
        is_gomoku = game_type == "gomoku"
        letters = (GOMOKU_LETTERS if is_gomoku else XIANGQI_LETTERS)[:cols_n]
        counts = self.build_opening_heatmap(game_type)
        max_count = max(counts.values(), default=0)
        total = sum(counts.values())
        lines = [f"开局热力图 ({game_type})  总落子数: {total}",
                 "图例: '.' = 无落子, '1'(少) ~ '9'(多)",
                 "   " + " ".join(letters)]
        row_order = range(rows_n - 1, -1, -1) if is_gomoku else range(rows_n)
        for r in row_order:
            label = r + 1 if is_gomoku else r
            cells = " ".join(_heat_char(counts.get((r, c), 0), max_count) for c in range(cols_n))
            lines.append(f"{label:>2} {cells}")
        lines.append("最高频落点:")
        top = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
        for (r, c), n in top:
            label = f"{letters[c]}{r + 1}" if is_gomoku else f"{letters[c]}{r}"
            lines.append(f"  {label}: {n} 次")
        return "\n".join(lines)

    # ---- sequence pattern mining ----
    def get_move_sequences(self, game_type):
        rows = self.db.query(
            "SELECT m.game_id, m.sequence_number, m.coordinate FROM moves m "
            "JOIN games g ON g.game_id = m.game_id WHERE g.game_type = ? "
            "ORDER BY m.game_id, m.sequence_number", (game_type,))
        sequences = []
        current = None
        for r in rows:
            if r["game_id"] != current:
                sequences.append([])
                current = r["game_id"]
            sequences[-1].append(r["coordinate"])
        return sequences

    def mine_move_patterns(self, game_type, min_support=2, max_length=3):
        """Returns list of (pattern string, support) for multi-move sequences."""
        sequences = self.get_move_sequences(game_type)
        patterns = prefixspan(sequences, min_support, max_length)
        result = [(" -> ".join(p), s) for p, s in patterns if len(p) >= 2]
        result.sort(key=lambda x: (-x[1], -len(x[0]), x[0]))
        return result

    # ---- export ----
    def _write_csv(self, file_path, descriptions, header, rows):
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        with open(file_path, "w", newline="", encoding="utf-8") as fh:
            for line in descriptions:
                fh.write(f"# {line}\n")
            writer = csv.writer(fh)
            writer.writerow(header)
            writer.writerows(rows)
        return file_path

    def export_activity_csv(self, file_path, days=7):
        ranking = self.get_activity_ranking(days)
        rows = [(i, name, count) for i, (name, count) in enumerate(ranking, 1)]
        return self._write_csv(
            file_path,
            [f"Activity ranking over the last {days} days (sliding window frequency)",
             "rank: ranking position",
             "player_name: player display name",
             "battle_frequency: number of battles within the window"],
            ["rank", "player_name", "battle_frequency"], rows)

    def export_win_rate_csv(self, file_path):
        rows = []
        players = self.db.list_players()
        for p in players:
            for gt in (None, "gomoku", "xiangqi"):
                wins, total = self._win_counts(p["player_id"], gt)
                rate = wins / total if total else 0.0
                rows.append((p["player_id"], p["name"], gt or "all", f"{rate:.4f}", total))
        return self._write_csv(
            file_path,
            ["player_id: player identifier",
             "player_name: player display name",
             "game_type: gomoku, xiangqi or all",
             "win_rate: wins divided by finished games",
             "finished_games: number of finished games"],
            ["player_id", "player_name", "game_type", "win_rate", "finished_games"], rows)

    def export_heatmap_csv(self, file_path, game_type):
        rows_n, cols_n = BOARD_SHAPES[game_type]
        is_gomoku = game_type == "gomoku"
        letters = GOMOKU_LETTERS if is_gomoku else XIANGQI_LETTERS
        counts = self.build_opening_heatmap(game_type)
        rows = []
        for r in range(rows_n):
            for c in range(cols_n):
                label = f"{letters[c]}{r + 1}" if is_gomoku else f"{letters[c]}{r}"
                rows.append((label, r, c, counts.get((r, c), 0)))
        return self._write_csv(
            file_path,
            [f"Opening heatmap for {game_type}: count of moves per destination cell",
             "cell: board coordinate",
             "row: 0-based row index",
             "col: 0-based column index",
             "move_count: number of moves played on this cell"],
            ["cell", "row", "col", "move_count"], rows)

    def export_pattern_csv(self, file_path, game_type, min_support=2):
        patterns = self.mine_move_patterns(game_type, min_support)
        return self._write_csv(
            file_path,
            [f"Frequent move sequence patterns for {game_type} (PrefixSpan)",
             "sequence: moves in order, separated by ->",
             "support: number of games containing the sequence"],
            ["sequence", "support"], patterns)
