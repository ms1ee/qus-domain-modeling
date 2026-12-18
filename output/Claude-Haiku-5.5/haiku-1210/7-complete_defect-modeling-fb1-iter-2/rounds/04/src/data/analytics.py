"""Data analysis center: activity ranking, win rates, sequence mining, heatmaps and CSV export."""

import csv
import os
import re
import time
from collections import defaultdict, deque
from datetime import datetime

SECONDS_PER_DAY = 86400
GAME_TYPES = ("gomoku", "xiangqi")
GAME_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
GRID_SHAPES = {"gomoku": (15, 15), "xiangqi": (10, 9)}
COL_LETTERS = {"gomoku": "ABCDEFGHIJKLMNO", "xiangqi": "ABCDEFGHI"}
POSITION_PATTERN = re.compile(r"([A-Oa-o])(\d{1,2})")
HEAT_RAMP = " .:-=+*#%@"


def opponent_level_of(finished_count):
    """Opponent level derived from the number of finished battles a player has."""
    if finished_count < 5:
        return "novice"
    if finished_count < 20:
        return "intermediate"
    return "expert"


def prefixspan(sequences, min_support, max_length):
    """PrefixSpan sequential pattern mining. Returns list of (tuple_pattern, support)."""
    results = []

    def grow(prefix, projected):
        supports = defaultdict(int)
        first_positions = defaultdict(list)
        for seq_index, start in projected:
            seq = sequences[seq_index]
            seen = {}
            for j in range(start, len(seq)):
                if seq[j] not in seen:
                    seen[seq[j]] = j
            for item, j in seen.items():
                supports[item] += 1
                first_positions[item].append((seq_index, j + 1))
        for item in sorted(supports):
            support = supports[item]
            if support < min_support:
                continue
            new_prefix = prefix + [item]
            results.append((tuple(new_prefix), support))
            if len(new_prefix) < max_length:
                grow(new_prefix, first_positions[item])

    grow([], [(i, 0) for i in range(len(sequences))])
    return results


class AnalyticsCenter:
    def __init__(self, db_manager):
        self.db = db_manager

    # ----- helpers -----
    def _player_names(self):
        return {p["player_id"]: p["name"] for p in self.db.list_players()}

    def _finished_battles(self, game_type=None):
        result = []
        for battle in self.db.list_battles():
            if battle["status"] != "finished":
                continue
            if game_type and battle["game_type"] != game_type:
                continue
            result.append(battle)
        return result

    def _finished_battles_of(self, player_id, game_type=None):
        return [b for b in self._finished_battles(game_type)
                if player_id in (b["player1_id"], b["player2_id"])]

    def _finished_count_per_player(self):
        counts = defaultdict(int)
        for battle in self._finished_battles():
            counts[battle["player1_id"]] += 1
            counts[battle["player2_id"]] += 1
        return counts

    # ----- 7-day frequency ranking (sliding window) -----
    def get_activity_ranking(self, days=7, now=None):
        """Return list of (player name, battle count) inside the sliding window ending at now.

        Every registered player is included; players without battles in the window get 0.
        """
        now = time.time() if now is None else now
        window = days * SECONDS_PER_DAY
        names = self._player_names()
        events = []
        for battle in self.db.list_battles():
            if battle["start_time"] > now:
                continue
            events.append((battle["start_time"], battle["player1_id"]))
            events.append((battle["start_time"], battle["player2_id"]))
        events.sort()

        window_events = deque()
        counts = defaultdict(int)
        for player_id in names:
            counts[player_id] = 0
        for timestamp, player_id in events:
            window_events.append((timestamp, player_id))
            counts[player_id] += 1
            while window_events and window_events[0][0] < now - window:
                _, old_id = window_events.popleft()
                counts[old_id] -= 1
        while window_events and window_events[0][0] < now - window:
            _, old_id = window_events.popleft()
            counts[old_id] -= 1

        ranking = [(names.get(pid, pid), count) for pid, count in counts.items()]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----
    def get_win_rate(self, player_id, game_type=None):
        battles = self._finished_battles_of(player_id, game_type)
        if not battles:
            return 0.0
        wins = sum(1 for b in battles if b["winner_id"] == player_id)
        return wins / len(battles)

    def get_battle_count(self, player_id, game_type=None):
        return len(self._finished_battles_of(player_id, game_type))

    def get_win_rate_by_period(self, player_id, game_type=None, period_type="weekly"):
        formats = {"weekly": "%Y-W%W", "monthly": "%Y-%m"}
        if period_type not in formats:
            raise ValueError("period_type must be 'weekly' or 'monthly'")
        buckets = defaultdict(lambda: [0, 0])
        for battle in self._finished_battles_of(player_id, game_type):
            key = time.strftime(formats[period_type], time.localtime(battle["start_time"]))
            buckets[key][0] += 1
            if battle["winner_id"] == player_id:
                buckets[key][1] += 1
        return {key: wins / total for key, (total, wins) in sorted(buckets.items())}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        finished = self._finished_count_per_player()
        buckets = defaultdict(lambda: [0, 0])
        for battle in self._finished_battles_of(player_id, game_type):
            opponent = battle["player2_id"] if battle["player1_id"] == player_id else battle["player1_id"]
            level = opponent_level_of(finished[opponent])
            buckets[level][0] += 1
            if battle["winner_id"] == player_id:
                buckets[level][1] += 1
        order = ("novice", "intermediate", "expert")
        return {level: buckets[level][1] / buckets[level][0] for level in order if level in buckets}

    # ----- sequence mining and heatmap -----
    def get_opening_sequences(self, game_type, opening_length=8):
        sequences = []
        for battle in self._finished_battles(game_type):
            moves = [m["coordinate"] for m in self.db.get_active_moves(battle["battle_id"])]
            moves = moves[:opening_length]
            if moves:
                sequences.append(moves)
        return sequences

    def mine_opening_patterns(self, game_type, min_support=2, max_length=3, opening_length=8):
        """Return list of (move sequence string, support) mined with PrefixSpan."""
        sequences = self.get_opening_sequences(game_type, opening_length)
        if not sequences:
            return []
        patterns = prefixspan(sequences, min_support, max_length)
        result = [(" -> ".join(pattern), support) for pattern, support in patterns]
        result.sort(key=lambda item: (-item[1], item[0]))
        return result

    def _parse_destination(self, game_type, coordinate):
        part = coordinate.split("-")[-1].strip()
        match = POSITION_PATTERN.fullmatch(part)
        if not match:
            return None
        col = COL_LETTERS[game_type].find(match.group(1).upper())
        if col < 0:
            return None
        number = int(match.group(2))
        row = number - 1 if game_type == "gomoku" else number
        rows, cols = GRID_SHAPES[game_type]
        if not (0 <= row < rows and 0 <= col < cols):
            return None
        return row, col

    @staticmethod
    def _heat_char(count, peak):
        if count == 0 or peak == 0:
            return HEAT_RAMP[0]
        index = max(1, round(count / peak * (len(HEAT_RAMP) - 1)))
        return HEAT_RAMP[index]

    def build_opening_heatmap(self, game_type, opening_length=8):
        """Return an ASCII heatmap of opening move destinations."""
        if game_type not in GRID_SHAPES:
            raise ValueError("unsupported game type")
        rows, cols = GRID_SHAPES[game_type]
        counts = [[0] * cols for _ in range(rows)]
        sequences = self.get_opening_sequences(game_type, opening_length)
        for sequence in sequences:
            for coordinate in sequence:
                pos = self._parse_destination(game_type, coordinate)
                if pos is not None:
                    counts[pos[0]][pos[1]] += 1
        peak = max((max(row) for row in counts), default=0)
        letters = COL_LETTERS[game_type]

        lines = [
            "开局热力图 - %s" % GAME_LABELS[game_type],
            "生成时间: %s" % datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "样本对局数: %d  统计前 %d 步落点  峰值: %d" % (len(sequences), opening_length, peak),
            "",
            "    " + "".join(letter + " " for letter in letters),
        ]
        for r in range(rows):
            label = r + 1 if game_type == "gomoku" else r
            cells = "".join(self._heat_char(counts[r][c], peak) + " " for c in range(cols))
            lines.append("%2d  %s" % (label, cells.rstrip()))
        lines.append("")
        lines.append("图例: '%s' 无落点 ... '%s' 峰值" % (HEAT_RAMP[0], HEAT_RAMP[-1]))

        patterns = self.mine_opening_patterns(game_type, opening_length=opening_length)[:5]
        lines.append("")
        lines.append("高频开局序列 (Top 5):")
        if not patterns:
            lines.append("  暂无足够的数据")
        for pattern, support in patterns:
            lines.append("  %s  (支持度 %d)" % (pattern, support))
        return "\n".join(lines)

    # ----- export -----
    def export_csv(self, file_path, days=7):
        rows = []
        for name, count in self.get_activity_ranking(days):
            rows.append(["activity_ranking", name, "battles_in_window_%dd" % days, count,
                         "Number of battles joined inside the sliding window"])
        names = self._player_names()
        for player_id in sorted(names, key=lambda pid: names[pid]):
            for game_type in GAME_TYPES:
                total = self.get_battle_count(player_id, game_type)
                if total == 0:
                    continue
                rate = self.get_win_rate(player_id, game_type)
                rows.append(["win_rate", names[player_id], "%s_win_rate" % game_type,
                             "%.4f" % rate, "Wins divided by finished battles of this game type"])
        for game_type in GAME_TYPES:
            for pattern, support in self.mine_opening_patterns(game_type)[:50]:
                rows.append(["opening_pattern", pattern, "%s_support" % game_type, support,
                             "Support of the move sequence among opening moves (PrefixSpan)"])

        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        with open(file_path, "w", newline="", encoding="utf-8-sig") as fh:
            fh.write("# Field descriptions:\n")
            fh.write("# category: type of analysis result (activity_ranking / win_rate / opening_pattern)\n")
            fh.write("# subject: player name or move sequence pattern\n")
            fh.write("# metric: measured quantity name\n")
            fh.write("# value: numeric result of the metric\n")
            fh.write("# description: explanation of how the value was computed\n")
            writer = csv.writer(fh)
            writer.writerow(["category", "subject", "metric", "value", "description"])
            writer.writerows(rows)
        return file_path
