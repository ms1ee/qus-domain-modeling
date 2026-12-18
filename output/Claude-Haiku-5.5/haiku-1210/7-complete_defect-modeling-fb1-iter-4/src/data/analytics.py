"""Analytics center: activity ranking, win rates, opening heatmap, sequence mining and CSV export."""
import csv
import time
from collections import Counter, defaultdict, deque

SECONDS_PER_DAY = 86400
HEAT_SHADES = ".:-=+*#%@"
GOMOKU_SIZE = 15
XIANGQI_ROWS = 10
XIANGQI_COLS = 9
OPENING_MOVES = 5


def _level_of(battle_count):
    """Opponent level derived from the number of finished battles."""
    if battle_count < 5:
        return "novice"
    if battle_count < 15:
        return "intermediate"
    return "expert"


class AnalyticsCenter:
    def __init__(self, db_manager):
        self.db = db_manager

    # ----- helpers -----
    def _player_games(self, player_id, game_type=None):
        return [
            g for g in self.db.get_finished_games(game_type)
            if player_id in (g["player1_id"], g["player2_id"])
        ]

    @staticmethod
    def _parse_square(game_type, token):
        """Return (row, col) of a move token's starting square, or None."""
        token = token.strip()
        if len(token) < 2 or not token[0].isalpha():
            return None
        if game_type == "gomoku":
            letter = token[0].upper()
        else:
            letter = token[0].lower()
        digits = ""
        for ch in token[1:]:
            if ch.isdigit():
                digits += ch
            else:
                break
        if not digits:
            return None
        if game_type == "gomoku":
            col = ord(letter) - ord("A")
            row = int(digits) - 1
            if 0 <= row < GOMOKU_SIZE and 0 <= col < GOMOKU_SIZE:
                return (row, col)
            return None
        col = ord(letter) - ord("a")
        row = int(digits)
        if 0 <= row < XIANGQI_ROWS and 0 <= col < XIANGQI_COLS:
            return (row, col)
        return None

    # ----- activity -----
    def get_activity_ranking(self, days):
        """Sliding-window ranking of battle counts over the last `days` days.

        The window is anchored at the most recent battle start time in the data
        (or the current time when no battles exist), so historical data is handled
        consistently.
        """
        if days <= 0:
            return []
        names = {p["player_id"]: p["name"] for p in self.db.list_players()}
        games = sorted(self.db.list_games(), key=lambda g: g["start_time"])
        if not games:
            return []
        anchor = games[-1]["start_time"]
        window = days * SECONDS_PER_DAY
        windows = defaultdict(deque)
        for game in games:
            t = game["start_time"]
            if t > anchor:
                continue
            for pid in {game["player1_id"], game["player2_id"]}:
                windows[pid].append(t)
        cutoff = anchor - window
        ranking = []
        for pid, dq in windows.items():
            while dq and dq[0] < cutoff:
                dq.popleft()
            if dq:
                ranking.append((names.get(pid, pid), len(dq)))
        ranking.sort(key=lambda x: (-x[1], x[0]))
        return ranking

    # ----- win rates -----
    def get_win_rate(self, player_id, game_type=None):
        games = self._player_games(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, game_type=None, period="weekly"):
        """Returns list of (period label, win rate, battle count) sorted by period."""
        if period == "weekly":
            fmt = "%G-W%V"
        elif period == "monthly":
            fmt = "%Y-%m"
        else:
            raise ValueError("period must be 'weekly' or 'monthly'")
        buckets = {}
        for g in self._player_games(player_id, game_type):
            label = time.strftime(fmt, time.localtime(g["start_time"]))
            won = 1 if g["winner_id"] == player_id else 0
            wins, total = buckets.get(label, (0, 0))
            buckets[label] = (wins + won, total + 1)
        return [(label, w / t, t) for label, (w, t) in sorted(buckets.items())]

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Returns dict level -> (win rate, battle count) for novice/intermediate/expert opponents."""
        totals = Counter()
        for g in self.db.get_finished_games():
            totals[g["player1_id"]] += 1
            totals[g["player2_id"]] += 1
        stats = {"novice": [0, 0], "intermediate": [0, 0], "expert": [0, 0]}
        for g in self._player_games(player_id, game_type):
            opponent = g["player2_id"] if g["player1_id"] == player_id else g["player1_id"]
            level = _level_of(totals[opponent])
            stats[level][1] += 1
            if g["winner_id"] == player_id:
                stats[level][0] += 1
        return {
            level: ((wins / total) if total else 0.0, total)
            for level, (wins, total) in stats.items()
        }

    # ----- opening heatmap -----
    def get_opening_heatmap(self, game_type, opening_moves=OPENING_MOVES):
        """Returns an ASCII heatmap of starting squares of the first moves of finished battles."""
        counts = Counter()
        for g in self.db.get_finished_games(game_type):
            for token in g["move_sequence"].split()[:opening_moves]:
                pos = self._parse_square(game_type, token)
                if pos is not None:
                    counts[pos] += 1
        return self._render_heatmap(counts, game_type, opening_moves)

    def _render_heatmap(self, counts, game_type, opening_moves):
        if game_type == "gomoku":
            rows, cols = GOMOKU_SIZE, GOMOKU_SIZE
            col_labels = [chr(ord("A") + c) for c in range(cols)]
            row_labels = [str(r + 1) for r in range(rows)]
            title = "五子棋开局热力图"
        else:
            rows, cols = XIANGQI_ROWS, XIANGQI_COLS
            col_labels = list("abcdefghi")
            row_labels = [str(r) for r in range(rows)]
            title = "中国象棋开局热力图"
        max_value = max(counts.values()) if counts else 0
        lines = [
            title,
            f"统计范围: 每局前{opening_moves}步落子起点, 样本数={sum(counts.values())}",
            "    " + " ".join(col_labels),
        ]
        for r in range(rows):
            cells = []
            for c in range(cols):
                n = counts.get((r, c), 0)
                if n == 0 or max_value == 0:
                    cells.append(HEAT_SHADES[0])
                else:
                    cells.append(HEAT_SHADES[1 + (n * 7) // max_value])
            lines.append(f"{row_labels[r]:>3} " + " ".join(cells))
        lines.append("图例: '.'=0次, ':-=+*#%@' 频次由低到高")
        return "\n".join(lines)

    # ----- sequence pattern mining (PrefixSpan, SPMF-style) -----
    def mine_frequent_patterns(self, game_type, min_support=2, max_len=3, max_moves=10):
        """Mines frequent move subsequences. Returns list of (sequence, support)."""
        sequences = []
        for g in self.db.get_finished_games(game_type):
            tokens = g["move_sequence"].split()[:max_moves]
            if tokens:
                sequences.append(tokens)
        if not sequences:
            return []
        results = []

        def _mine(prefix, projected):
            if len(prefix) >= max_len:
                return
            counts = Counter()
            for idx, start in projected:
                counts.update(set(sequences[idx][start:]))
            for item in sorted(counts):
                support = counts[item]
                if support < min_support:
                    continue
                new_prefix = prefix + [item]
                results.append((" ".join(new_prefix), support))
                new_projected = []
                for idx, start in projected:
                    seq = sequences[idx]
                    for pos in range(start, len(seq)):
                        if seq[pos] == item:
                            new_projected.append((idx, pos + 1))
                            break
                _mine(new_prefix, new_projected)

        _mine([], [(i, 0) for i in range(len(sequences))])
        results.sort(key=lambda x: (-x[1], len(x[0].split()), x[0]))
        return results

    # ----- export -----
    def export_csv(self, file_path, days=7):
        """Exports ranking, win rates and opening patterns to CSV with a description header."""
        rows = []
        for name, count in self.get_activity_ranking(days):
            rows.append(["activity_ranking", name, "all", f"battles_last_{days}_days", count])
        for player in self.db.list_players():
            name = player["name"]
            pid = player["player_id"]
            rows.append(["win_rate", name, "all", "win_rate", round(self.get_win_rate(pid), 4)])
            for gt in ("gomoku", "xiangqi"):
                rows.append(["win_rate", name, gt, "win_rate", round(self.get_win_rate(pid, gt), 4)])
        for gt in ("gomoku", "xiangqi"):
            for seq, support in self.mine_frequent_patterns(gt):
                rows.append(["opening_pattern", "-", gt, seq, support])

        description = [
            "# Board game analysis export",
            f"# exported_at: {time.strftime('%Y-%m-%d %H:%M:%S')}",
            "# record_type: activity_ranking | win_rate | opening_pattern",
            "# player_name: display name of the player ('-' if not applicable)",
            "# game_type: gomoku | xiangqi | all",
            "# metric: metric name (battles_last_N_days, win_rate) or move sequence for patterns",
            "# value: battle count, win rate in [0,1], or pattern support count",
        ]
        with open(file_path, "w", newline="", encoding="utf-8") as fh:
            for line in description:
                fh.write(line + "\n")
            writer = csv.writer(fh)
            writer.writerow(["record_type", "player_name", "game_type", "metric", "value"])
            writer.writerows(rows)
        return file_path
