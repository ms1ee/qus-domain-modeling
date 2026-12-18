"""Data analysis center: activity ranking, win rates, sequence mining and heatmaps."""
import re
import time
from collections import Counter


DENSITY = " .:-=+*#%@"
GOMOKU_SIZE = 15
GOMOKU_COLUMNS = "ABCDEFGHIJKLMNO"
XIANGQI_ROWS = 10
XIANGQI_COLS = 9
XIANGQI_FILES = "abcdefghi"
DAY_SECONDS = 86400

GOMOKU_TOKEN_RE = re.compile(r"^([A-O])(\d{1,2})$")
XIANGQI_TOKEN_RE = re.compile(r"^([a-i])(\d)([a-i])(\d)$")


def opponent_level(finished_battles):
    """Classify an opponent by the number of finished battles they have played."""
    if finished_battles < 5:
        return "novice"
    if finished_battles < 20:
        return "intermediate"
    return "expert"


def prefixspan(sequences, min_support, max_len):
    """PrefixSpan sequential pattern mining (subsequence semantics).

    Returns a dict mapping pattern tuples to their support (number of sequences
    containing the pattern as a subsequence).
    """
    results = {}

    def grow(prefix, projected):
        candidates = {}
        for sid, start in projected:
            seen = set()
            seq = sequences[sid]
            for j in range(start, len(seq)):
                item = seq[j]
                if item in seen:
                    continue
                seen.add(item)
                candidates.setdefault(item, []).append((sid, j + 1))
        for item, entries in candidates.items():
            support = len({sid for sid, _ in entries})
            if support < min_support:
                continue
            pattern = prefix + (item,)
            results[pattern] = support
            if len(pattern) < max_len:
                grow(pattern, entries)

    if sequences:
        grow((), [(i, 0) for i in range(len(sequences))])
    return results


def parse_token(game_type, token):
    """Return the (row, col) square referenced by a move token, or None."""
    if game_type == "gomoku":
        match = GOMOKU_TOKEN_RE.match(token.upper())
        if not match:
            return None
        col = GOMOKU_COLUMNS.index(match.group(1))
        row = int(match.group(2)) - 1
        if 0 <= row < GOMOKU_SIZE:
            return (row, col)
        return None
    match = XIANGQI_TOKEN_RE.match(token)
    if not match:
        return None
    col = XIANGQI_FILES.index(match.group(3))
    row = int(match.group(4))
    if 0 <= row < XIANGQI_ROWS:
        return (row, col)
    return None


def render_heatmap(counts, rows, cols, col_labels, row_labels):
    """Render a density map of square counts as ASCII art."""
    peak = max(counts.values()) if counts else 0
    lines = ["   " + " ".join(col_labels)]
    for r in range(rows):
        cells = []
        for c in range(cols):
            n = counts.get((r, c), 0)
            if n == 0 or peak == 0:
                index = 0
            else:
                index = 1 + int(n / peak * (len(DENSITY) - 2))
            cells.append(DENSITY[index])
        lines.append(f"{row_labels[r]:>2} " + " ".join(cells))
    if not counts:
        lines.append("(暂无开局数据)")
    lines.append("图例: ' '=0次, '.'至'@'为出现频次由低到高（'@'为最高频）")
    return "\n".join(lines)


class AnalyticsCenter:
    """Computes statistics from the battle records stored in the database."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ---------- activity ----------
    def get_activity_ranking(self, days=7):
        """Sliding-window frequency ranking: list of (player name, battle count).

        Every registered player is listed; players without a stored profile
        are reported under their player ID.
        """
        cutoff = time.time() - days * DAY_SECONDS
        rows = self.db.fetch_all(
            "SELECT player1_id, player2_id FROM battle_records WHERE start_time >= ?",
            (cutoff,),
        )
        players = self.db.list_players()
        names = {player["player_id"]: player["name"] for player in players}
        counts = {player["player_id"]: 0 for player in players}
        for row in rows:
            counts[row["player1_id"]] = counts.get(row["player1_id"], 0) + 1
            if row["player2_id"] != row["player1_id"]:
                counts[row["player2_id"]] = counts.get(row["player2_id"], 0) + 1
        ranking = [(names.get(pid, pid), count) for pid, count in counts.items()]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ---------- win rates ----------
    def _participation(self, player_id, game_type=None):
        sql = (
            "SELECT battle_id, game_type, player1_id, player2_id, start_time, winner_id "
            "FROM battle_records WHERE status = 'finished' AND (player1_id = ? OR player2_id = ?)"
        )
        params = [player_id, player_id]
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        sql += " ORDER BY start_time"
        rows = self.db.fetch_all(sql, params)
        for row in rows:
            row["opponent_id"] = row["player2_id"] if row["player1_id"] == player_id else row["player1_id"]
        return rows

    def finished_count(self, player_id):
        rows = self.db.fetch_all(
            "SELECT COUNT(*) AS n FROM battle_records WHERE status = 'finished' AND (player1_id = ? OR player2_id = ?)",
            (player_id, player_id),
        )
        return rows[0]["n"] if rows else 0

    def get_win_rate(self, player_id, game_type=None):
        rows = self._participation(player_id, game_type)
        if not rows:
            return 0.0
        wins = sum(1 for row in rows if row["winner_id"] == player_id)
        return wins / len(rows)

    def get_win_rate_by_period(self, player_id, game_type=None, period_type="monthly"):
        """Win rate per week (YYYY-Www) or month (YYYY-MM)."""
        if period_type not in ("weekly", "monthly"):
            raise ValueError("period_type must be 'weekly' or 'monthly'")
        fmt = "%Y-W%W" if period_type == "weekly" else "%Y-%m"
        buckets = {}
        for row in self._participation(player_id, game_type):
            period = time.strftime(fmt, time.localtime(row["start_time"]))
            bucket = buckets.setdefault(period, [0, 0])
            bucket[1] += 1
            if row["winner_id"] == player_id:
                bucket[0] += 1
        return [
            {
                "gameType": game_type or "all",
                "periodType": period_type,
                "period": period,
                "opponentLevel": "all",
                "winRate": wins / total,
                "games": total,
            }
            for period, (wins, total) in sorted(buckets.items())
        ]

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        level_order = {"novice": 0, "intermediate": 1, "expert": 2}
        level_cache = {}
        buckets = {}
        for row in self._participation(player_id, game_type):
            opponent = row["opponent_id"]
            if opponent not in level_cache:
                level_cache[opponent] = opponent_level(self.finished_count(opponent))
            level = level_cache[opponent]
            bucket = buckets.setdefault(level, [0, 0])
            bucket[1] += 1
            if row["winner_id"] == player_id:
                bucket[0] += 1
        return [
            {
                "gameType": game_type or "all",
                "periodType": "all",
                "period": "all",
                "opponentLevel": level,
                "winRate": wins / total,
                "games": total,
            }
            for level, (wins, total) in sorted(buckets.items(), key=lambda item: level_order[item[0]])
        ]

    # ---------- game behaviour ----------
    def _finished_sequences(self, game_type):
        rows = self.db.fetch_all(
            "SELECT key_move_sequence FROM battle_records WHERE status = 'finished' AND game_type = ?",
            (game_type,),
        )
        return [row["key_move_sequence"].split() for row in rows if row["key_move_sequence"].strip()]

    def mine_opening_sequences(self, game_type="gomoku", min_support=2, max_len=3, opening_moves=10):
        """Frequent move subsequences (length >= 2) within the opening of each battle."""
        sequences = [seq[:opening_moves] for seq in self._finished_sequences(game_type)]
        if not sequences:
            return []
        found = prefixspan(sequences, min_support, max_len)
        results = []
        for pattern, support in found.items():
            if len(pattern) < 2:
                continue
            results.append({
                "sequence": " -> ".join(pattern),
                "support": support,
                "frequency": round(support / len(sequences), 4),
            })
        results.sort(key=lambda item: (-item["support"], item["sequence"]))
        return results

    def build_opening_heatmap(self, game_type="gomoku", opening_moves=6):
        counts = Counter()
        for sequence in self._finished_sequences(game_type):
            for token in sequence[:opening_moves]:
                position = parse_token(game_type, token)
                if position is not None:
                    counts[position] += 1
        if game_type == "gomoku":
            rendering = render_heatmap(
                counts, GOMOKU_SIZE, GOMOKU_SIZE,
                list(GOMOKU_COLUMNS),
                [str(i) for i in range(1, GOMOKU_SIZE + 1)],
            )
        else:
            rendering = render_heatmap(
                counts, XIANGQI_ROWS, XIANGQI_COLS,
                list(XIANGQI_FILES),
                [str(i) for i in range(XIANGQI_ROWS)],
            )
        return {
            "gameType": game_type,
            "asciiRendering": rendering,
            "generatedAt": time.time(),
        }
