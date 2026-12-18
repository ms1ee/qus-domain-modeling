"""Data analysis center: activity ranking, win rates, opening mining and CSV export."""
import csv
import os
import re
import time
from collections import Counter, deque

SECONDS_PER_DAY = 86400
GOMOKU_SIZE = 15
HEAT_SHADES = " .:-=+*#%@"
INTERMEDIATE_THRESHOLD = 5
EXPERT_THRESHOLD = 20

EXPORT_SPECS = {
    "activity": [
        ("rank", "Ranking position, 1 is the most active player"),
        ("player_name", "Player name"),
        ("battle_count", "Number of battles in the sliding window (recent N days)"),
    ],
    "win_rate": [
        ("player_id", "Unique player identifier"),
        ("player_name", "Player name"),
        ("game_type", "Game type filter: gomoku, xiangqi or all"),
        ("finished_games", "Number of finished battles"),
        ("wins", "Number of battles won"),
        ("win_rate", "Wins divided by finished battles"),
    ],
    "opening": [
        ("sequence", "Frequent move sequence in the opening, moves separated by ->"),
        ("support", "Number of games containing this sequence"),
        ("length", "Number of moves in the sequence"),
    ],
}


class AnalyticsCenter:
    """Computes statistics over the stored battle records."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ----- identifier normalization -----
    def _resolve_player_id(self, player):
        """Accept a player id (int), a Player-like object, or a player name."""
        if hasattr(player, "player_id"):
            return player.player_id
        if isinstance(player, int):
            return player
        if isinstance(player, str):
            text = player.strip()
            if text.isdigit():
                return int(text)
            row = self.db.get_player_by_name(text)
            return row["player_id"] if row else None
        return None

    # ----- activity -----
    def get_activity_ranking(self, days=7, now=None):
        """Return [(player name, battle count)] for players active in the last `days` days.

        Uses a sliding window over time-ordered battle start times: each player
        keeps a deque of timestamps; timestamps falling out of the window are
        evicted from the left. Players with no battles in the window are omitted.
        """
        if days <= 0:
            raise ValueError("days must be a positive integer")
        now = int(time.time()) if now is None else int(now)
        window_start = now - days * SECONDS_PER_DAY
        names = {p["player_id"]: p["name"] for p in self.db.list_players()}
        queues = {pid: deque() for pid in names}
        games = sorted(self.db.list_games(), key=lambda g: g["start_time"])
        for game in games:
            t = game["start_time"]
            if t > now:
                continue
            for pid in (game["player1_id"], game["player2_id"]):
                q = queues.get(pid)
                if q is None:
                    continue
                q.append(t)
                while q and q[0] < window_start:
                    q.popleft()
        for q in queues.values():
            while q and q[0] < window_start:
                q.popleft()
        ranking = [(names[pid], len(q)) for pid, q in queues.items() if len(q) > 0]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----
    def _stats(self, player_id, game_type=None):
        pid = self._resolve_player_id(player_id)
        if pid is None:
            return 0, 0
        games = [
            g for g in self.db.get_finished_games(game_type)
            if pid in (g["player1_id"], g["player2_id"])
        ]
        wins = sum(1 for g in games if g["winner_id"] == pid)
        return wins, len(games)

    def get_win_rate(self, player_id, game_type=None):
        wins, total = self._stats(player_id, game_type)
        return wins / total if total else 0.0

    def get_win_rate_by_period(self, player_id, period="monthly", game_type=None):
        """Return {period_key: win_rate}; period is 'weekly' or 'monthly'."""
        formats = {"weekly": "%G-W%V", "monthly": "%Y-%m"}
        if period not in formats:
            raise ValueError("period must be 'weekly' or 'monthly'")
        fmt = formats[period]
        pid = self._resolve_player_id(player_id)
        buckets = {}
        if pid is None:
            return {}
        for g in self.db.get_finished_games(game_type):
            if pid not in (g["player1_id"], g["player2_id"]):
                continue
            key = time.strftime(fmt, time.localtime(g["start_time"]))
            entry = buckets.setdefault(key, [0, 0])
            entry[1] += 1
            if g["winner_id"] == pid:
                entry[0] += 1
        return {k: buckets[k][0] / buckets[k][1] for k in sorted(buckets)}

    @staticmethod
    def _level_of(total_battles):
        if total_battles >= EXPERT_THRESHOLD:
            return "expert"
        if total_battles >= INTERMEDIATE_THRESHOLD:
            return "intermediate"
        return "novice"

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Win rate grouped by opponent level.

        Opponent level is derived from the opponent's total number of finished
        battles: novice (<5), intermediate (5-19), expert (>=20).
        Returns {level: win_rate} only for levels with at least one game.
        """
        pid = self._resolve_player_id(player_id)
        if pid is None:
            return {}
        all_finished = self.db.get_finished_games()
        counts = Counter()
        for g in all_finished:
            counts[g["player1_id"]] += 1
            counts[g["player2_id"]] += 1
        buckets = {}
        for g in self.db.get_finished_games(game_type):
            if pid not in (g["player1_id"], g["player2_id"]):
                continue
            opponent = g["player2_id"] if g["player1_id"] == pid else g["player1_id"]
            level = self._level_of(counts.get(opponent, 0))
            entry = buckets.setdefault(level, [0, 0])
            entry[1] += 1
            if g["winner_id"] == pid:
                entry[0] += 1
        return {level: wins / total for level, (wins, total) in buckets.items()}

    # ----- opening analysis -----
    @staticmethod
    def _gomoku_cell(token):
        match = re.fullmatch(r"([A-Oa-o])(\d{1,2})", token.strip())
        if not match:
            return None
        row = int(match.group(2)) - 1
        col = ord(match.group(1).upper()) - ord("A")
        if not (0 <= row < GOMOKU_SIZE and 0 <= col < GOMOKU_SIZE):
            return None
        return row, col

    @staticmethod
    def _opening_tokens(game, opening_moves):
        seq = [t for t in (game.get("move_sequence") or "").split(";") if t]
        return seq[:opening_moves]

    def get_opening_heatmap(self, opening_moves=10, game_type="gomoku"):
        """Count how often each cell is played within the first `opening_moves` moves."""
        counts = [[0] * GOMOKU_SIZE for _ in range(GOMOKU_SIZE)]
        for game in self.db.list_games():
            if game["game_type"] != game_type:
                continue
            for token in self._opening_tokens(game, opening_moves):
                cell = self._gomoku_cell(token)
                if cell is not None:
                    counts[cell[0]][cell[1]] += 1
        return counts

    def render_heatmap_ascii(self, counts):
        size = len(counts)
        peak = max((max(row) for row in counts), default=0)
        lines = ["   " + "".join(chr(65 + c).ljust(2) for c in range(size))]
        for r in range(size):
            cells = []
            for c in range(size):
                v = counts[r][c]
                if v == 0 or peak == 0:
                    idx = 0
                else:
                    idx = 1 + min(len(HEAT_SHADES) - 2, int((v / peak) * (len(HEAT_SHADES) - 2)))
                cells.append(HEAT_SHADES[idx] * 2)
            lines.append(f"{r + 1:>2} " + "".join(cells))
        lines.append(f"图例(强度递增): {HEAT_SHADES[1:]}  空白=0次  峰值={peak}")
        return "\n".join(lines)

    @staticmethod
    def _prefixspan(sequences, projected, prefix, min_support, max_length, results):
        """Recursive PrefixSpan with pseudo-projection."""
        counts = {}
        for seq_idx, pos in projected:
            seen = set()
            for item in sequences[seq_idx][pos:]:
                if item not in seen:
                    seen.add(item)
                    counts[item] = counts.get(item, 0) + 1
        for item in sorted(counts):
            support = counts[item]
            if support < min_support:
                continue
            new_prefix = prefix + (item,)
            results.append((new_prefix, support))
            if len(new_prefix) >= max_length:
                continue
            new_projected = []
            for seq_idx, pos in projected:
                seq = sequences[seq_idx]
                for j in range(pos, len(seq)):
                    if seq[j] == item:
                        new_projected.append((seq_idx, j + 1))
                        break
            AnalyticsCenter._prefixspan(
                sequences, new_projected, new_prefix, min_support, max_length, results
            )

    def mine_opening_sequences(self, game_type="gomoku", opening_moves=10,
                               min_support=2, max_length=3):
        """Mine frequent (not necessarily contiguous) opening move sequences.

        Returns a list of (tuple_of_moves, support) sorted by support descending.
        """
        sequences = []
        for game in self.db.list_games():
            if game["game_type"] != game_type:
                continue
            tokens = self._opening_tokens(game, opening_moves)
            if tokens:
                sequences.append(tokens)
        if not sequences:
            return []
        results = []
        projected = [(i, 0) for i in range(len(sequences))]
        self._prefixspan(sequences, projected, (), min_support, max_length, results)
        results.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return results

    # ----- export -----
    @staticmethod
    def _write_csv(file_path, description, header, rows):
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        with open(file_path, "w", newline="", encoding="utf-8-sig") as fh:
            fh.write("# Field description\n")
            for field, desc in description:
                fh.write(f"# {field}: {desc}\n")
            writer = csv.writer(fh)
            writer.writerow(header)
            writer.writerows(rows)

    def export_report_csv(self, file_path, report_type, days=7, game_type=None):
        """Export an analysis report to CSV. report_type: activity | win_rate | opening."""
        if report_type not in EXPORT_SPECS:
            raise ValueError("report_type must be activity, win_rate or opening")
        description = EXPORT_SPECS[report_type]
        header = [field for field, _ in description]
        rows = []
        if report_type == "activity":
            for rank, (name, count) in enumerate(self.get_activity_ranking(days), 1):
                rows.append((rank, name, count))
        elif report_type == "win_rate":
            label = game_type or "all"
            for player in self.db.list_players():
                wins, total = self._stats(player["player_id"], game_type)
                rate = wins / total if total else 0.0
                rows.append((player["player_id"], player["name"], label,
                             total, wins, f"{rate:.4f}"))
        else:
            for seq, support in self.mine_opening_sequences(game_type or "gomoku"):
                rows.append((" -> ".join(seq), support, len(seq)))
        self._write_csv(file_path, description, header, rows)
        return len(rows)
