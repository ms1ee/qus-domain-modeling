"""Data analysis center: activity ranking, win rates, opening patterns, CSV export."""

import csv
import time
from collections import Counter, defaultdict, deque

from game.gomoku import BOARD_SIZE, COL_LETTERS, parse_gomoku_position

SECONDS_PER_DAY = 86400
HEAT_SCALE = ".:-=*#%@"
EMPTY_HEAT_CHAR = "+"


def opponent_level(battle_count):
    """Maps an opponent's experience (finished battles) to a level label."""
    if battle_count < 5:
        return "novice"
    if battle_count < 20:
        return "intermediate"
    return "expert"


def _pid(value):
    """Accepts a raw player id or a Player-like object."""
    return getattr(value, "player_id", value)


class AnalyticsCenter:
    """Computes statistics from the stored battle records."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ----- helpers --------------------------------------------------------
    def _all_games(self, status=None):
        return [dict(row) for row in self.db.get_all_games(status)]

    def _decided_games(self, game_type=None):
        """Games with a recorded outcome: status finished, or a winner / draw result stored."""
        games = []
        for game in self._all_games():
            decided = game["status"] == "finished" or game["result"] in ("win", "draw")
            if not decided:
                continue
            if game_type is not None and game["game_type"] != game_type:
                continue
            games.append(game)
        return games

    def _player_names(self):
        return {row["player_id"]: row["name"] for row in self.db.get_players()}

    @staticmethod
    def _involves(game, player_id):
        return player_id in (game["player1_id"], game["player2_id"])

    @staticmethod
    def _opponent_of(game, player_id):
        return game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]

    # ----- activity ranking (sliding window, RFM-style frequency) ----------
    def get_activity_ranking(self, days=7, now=None):
        """Returns [(player name, battle count)] for battles inside the last `days` days.

        A sliding window over chronologically sorted battles: each player keeps a
        deque of battle start times; entries older than the window's left edge
        (now - days) are evicted from the front, so the deque length is the
        battle frequency inside the window.
        """
        if days <= 0:
            raise ValueError("days must be positive")
        now = time.time() if now is None else now
        lower = now - days * SECONDS_PER_DAY
        windows = defaultdict(deque)
        for game in sorted(self._all_games(), key=lambda g: g["start_time"]):
            start = game["start_time"]
            if start > now or start < lower:
                continue
            for pid in {game["player1_id"], game["player2_id"]}:
                windows[pid].append(start)
            for dq in windows.values():
                while dq and dq[0] < lower:
                    dq.popleft()
        names = self._player_names()
        ranking = []
        for pid, dq in windows.items():
            count = len(dq)
            if count > 0:
                ranking.append((names.get(pid, "未知玩家"), count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -------------------------------------------------------
    def get_win_rate(self, player_id, game_type=None):
        pid = _pid(player_id)
        games = [g for g in self._decided_games(game_type) if self._involves(g, pid)]
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == pid)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly"):
        """Returns {period label: win rate}; weekly='%Y-W%W', monthly='%Y-%m'."""
        pid = _pid(player_id)
        if period == "weekly":
            fmt = "%Y-W%W"
        elif period == "monthly":
            fmt = "%Y-%m"
        else:
            raise ValueError("period must be 'weekly' or 'monthly'")
        buckets = defaultdict(lambda: [0, 0])  # label -> [wins, games]
        for game in self._decided_games():
            if not self._involves(game, pid):
                continue
            ts = game["end_time"] or game["start_time"]
            label = time.strftime(fmt, time.localtime(ts))
            buckets[label][1] += 1
            if game["winner_id"] == pid:
                buckets[label][0] += 1
        return {label: wins / total for label, (wins, total) in sorted(buckets.items())}

    def get_win_rate_by_opponent_level(self, player_id):
        """Returns {level: win rate} where level is derived from opponent experience."""
        pid = _pid(player_id)
        decided = self._decided_games()
        experience = Counter()
        for game in decided:
            experience[game["player1_id"]] += 1
            experience[game["player2_id"]] += 1
        buckets = defaultdict(lambda: [0, 0])
        for game in decided:
            if not self._involves(game, pid):
                continue
            opponent = self._opponent_of(game, pid)
            level = opponent_level(experience[opponent] - 1)
            buckets[level][1] += 1
            if game["winner_id"] == pid:
                buckets[level][0] += 1
        return {level: wins / total for level, (wins, total) in buckets.items()}

    # ----- sequence pattern mining (PrefixSpan-style, SPMF-like) -----------
    @staticmethod
    def _prefixspan(sequences, min_support, max_len):
        results = []

        def mine(prefix, projected):
            if len(prefix) >= max_len:
                return
            occurrences = {}
            for seq_idx, pos in projected:
                seq = sequences[seq_idx]
                seen = set()
                for j in range(pos, len(seq)):
                    item = seq[j]
                    if item in seen:
                        continue
                    seen.add(item)
                    occurrences.setdefault(item, []).append((seq_idx, j + 1))
            for item, proj in occurrences.items():
                if len(proj) < min_support:
                    continue
                new_prefix = prefix + (item,)
                results.append((new_prefix, len(proj)))
                mine(new_prefix, proj)

        mine((), [(i, 0) for i in range(len(sequences))])
        return results

    def get_opening_sequences(self, min_support=2, max_len=4, first_n=10, game_type="gomoku"):
        """Returns [(move pattern tuple, support)] mined from the opening moves."""
        sequences = []
        for game in self._decided_games(game_type):
            tokens = game["move_sequence"].split()[:first_n]
            if tokens:
                sequences.append(tokens)
        patterns = self._prefixspan(sequences, min_support, max_len)
        patterns.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return patterns

    def get_opening_heatmap(self, first_n=10):
        """Counts how often each intersection is played within the first N moves (gomoku)."""
        matrix = [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        for game in self._decided_games("gomoku"):
            for token in game["move_sequence"].split()[:first_n]:
                pos = parse_gomoku_position(token)
                if pos is not None:
                    matrix[pos[0]][pos[1]] += 1
        return matrix

    @staticmethod
    def render_heatmap(matrix, title="Opening Heatmap (gomoku, first 10 moves)"):
        maximum = max((max(row) for row in matrix), default=0)
        lines = [title, "legend: '+' unplayed, '.' rare ... '@' most frequent", ""]
        lines.append("   " + " ".join(COL_LETTERS))
        for r, row in enumerate(matrix):
            cells = []
            for value in row:
                if value == 0 or maximum == 0:
                    cells.append(EMPTY_HEAT_CHAR)
                else:
                    index = min(len(HEAT_SCALE) - 1, int(value / maximum * len(HEAT_SCALE)))
                    cells.append(HEAT_SCALE[index])
            lines.append(f"{r + 1:>2} " + " ".join(cells))
        return "\n".join(lines)

    # ----- CSV export ------------------------------------------------------
    def export_csv(self, path, days=7):
        with open(path, "w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)

            writer.writerow([f"# SECTION 1: player activity ranking (last {days} days, sliding window)"])
            writer.writerow(["# field description: rank=ranking position; player_name=player name; "
                             "battle_count=battles inside window"])
            writer.writerow(["rank", "player_name", "battle_count"])
            for index, (name, count) in enumerate(self.get_activity_ranking(days), 1):
                writer.writerow([index, name, count])
            writer.writerow([])

            writer.writerow(["# SECTION 2: win rate statistics"])
            writer.writerow(["# field description: player_name=player name; game_type=all/gomoku/xiangqi; "
                             "wins=won battles; games=decided battles; win_rate=wins/games (0-1)"])
            writer.writerow(["player_name", "game_type", "wins", "games", "win_rate"])
            for row in self.db.get_players():
                pid = row["player_id"]
                for game_type in (None, "gomoku", "xiangqi"):
                    games = [g for g in self._decided_games(game_type) if self._involves(g, pid)]
                    wins = sum(1 for g in games if g["winner_id"] == pid)
                    rate = wins / len(games) if games else 0.0
                    writer.writerow([row["name"], game_type or "all", wins, len(games), f"{rate:.4f}"])
            writer.writerow([])

            writer.writerow(["# SECTION 3: high-frequency opening move patterns"])
            writer.writerow(["# field description: pattern=move sequence (space separated); "
                             "support=number of battles containing the pattern; length=pattern length"])
            writer.writerow(["pattern", "support", "length"])
            for pattern, support in self.get_opening_sequences():
                writer.writerow([" ".join(pattern), support, len(pattern)])
        return path
