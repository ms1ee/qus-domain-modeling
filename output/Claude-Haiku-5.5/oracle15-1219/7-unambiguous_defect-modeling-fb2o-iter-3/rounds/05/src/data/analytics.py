"""Data analysis center: activity ranking, win rates, opening heatmap, sequence mining, CSV export."""

import bisect
import csv
import os
import re
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime

SECONDS_PER_DAY = 86400
PERIOD_TYPES = ("weekly", "monthly")
HEATMAP_SHADES = " .:-=+*#%@"
_GOMOKU_TOKEN = re.compile(r"^([A-Oa-o])(\d{1,2})$")


@dataclass
class SequencePattern:
    sequence: str
    support: int


@dataclass
class OpeningHeatmap:
    game_type: str
    ascii_output: str
    patterns: list


@dataclass
class CSVExport:
    file_path: str
    exported_at: float
    header_description: str


def _key(value):
    """Normalize a player identifier to the string form stored in the database."""
    if value is None:
        return None
    if hasattr(value, "player_id"):
        return str(value.player_id)
    return str(value)


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager):
        self.db = db_manager
        self.last_refreshed = None

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    def _player_names(self):
        """Map player_id -> name. Unregistered IDs fall back to the ID itself."""
        return {str(row["player_id"]): row["name"] for row in self.db.get_players()}

    def _name_of(self, names, player_id):
        return names.get(player_id, player_id)

    def _player_levels(self):
        return {str(row["player_id"]): row["level"] for row in self.db.get_players()}

    @staticmethod
    def _is_decided(battle):
        return battle["status"] == "finished" or battle["winner_id"] is not None

    # ------------------------------------------------------------------
    # activity ranking (sliding window over battle start times)
    # ------------------------------------------------------------------
    def get_activity_ranking(self, days=7, now=None):
        """Return [(player name, battle count)] for battles inside the last ``days`` days.

        The window is anchored to ``now`` when given, otherwise to the most recent
        battle start time recorded in the database (falling back to the wall clock
        when there are no battles).
        """
        battles = self.db.list_battles()
        if now is None:
            if battles:
                now = max(battle["start_time"] for battle in battles)
            else:
                now = time.time()
        window_start = now - days * SECONDS_PER_DAY
        names = self._player_names()
        timeline = defaultdict(list)
        for battle in battles:
            for pid in (str(battle["player1_id"]), str(battle["player2_id"])):
                timeline[pid].append(battle["start_time"])
        ranking = []
        for pid, times in timeline.items():
            times.sort()
            left = bisect.bisect_left(times, window_start)
            right = bisect.bisect_right(times, now)
            count = right - left
            if count > 0:
                ranking.append((self._name_of(names, pid), count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        self.last_refreshed = now
        return ranking

    # ------------------------------------------------------------------
    # win rates
    # ------------------------------------------------------------------
    def get_win_rate(self, player_id, game_type=None):
        target = _key(player_id)
        battles = self.db.list_battles()
        if game_type is not None:
            battles = [b for b in battles if b["game_type"] == game_type]
        played = [
            battle
            for battle in battles
            if self._is_decided(battle)
            and target in (str(battle["player1_id"]), str(battle["player2_id"]))
        ]
        if not played:
            return 0.0
        wins = sum(1 for battle in played if str(battle["winner_id"]) == target)
        return wins / len(played)

    def get_win_rate_report(self, game_type=None, period_type="weekly", opponent_level=None):
        """Win rates grouped by player, game type, period (weekly/monthly) and opponent level."""
        if period_type not in PERIOD_TYPES:
            raise ValueError("周期类型必须为 weekly 或 monthly。")
        names = self._player_names()
        levels = self._player_levels()
        time_format = "%G-W%V" if period_type == "weekly" else "%Y-%m"
        groups = defaultdict(lambda: [0, 0])
        for battle in self.db.get_finished_battles(game_type):
            period = datetime.fromtimestamp(battle["start_time"]).strftime(time_format)
            p1 = str(battle["player1_id"])
            p2 = str(battle["player2_id"])
            pairs = ((p1, p2), (p2, p1))
            for me, opponent in pairs:
                opp_level = levels.get(opponent, 1)
                if opponent_level is not None and opp_level != opponent_level:
                    continue
                key = (battle["game_type"], me, period, opp_level)
                groups[key][0] += 1
                if str(battle["winner_id"]) == me:
                    groups[key][1] += 1
        rows = []
        for key in sorted(groups, key=lambda k: (k[2], self._name_of(names, k[1]), k[3])):
            game, me, period, opp_level = key
            total, wins = groups[key]
            rows.append({
                "player_name": self._name_of(names, me),
                "game_type": game,
                "period": period,
                "opponent_level": opp_level,
                "battles": total,
                "wins": wins,
                "win_rate": round(wins / total, 4) if total else 0.0,
            })
        return rows

    # ------------------------------------------------------------------
    # opening heatmap and sequence pattern mining
    # ------------------------------------------------------------------
    @staticmethod
    def _token_to_cell(game_type, token):
        """Map a move notation token to a (row, col) cell used by the heatmap."""
        if game_type == "gomoku":
            match = _GOMOKU_TOKEN.match(token)
            if not match:
                return None
            col = ord(match.group(1).upper()) - ord("A")
            row = int(match.group(2)) - 1
            return (row, col) if 0 <= row < 15 and 0 <= col < 15 else None
        if len(token) == 4 and token[0].isalpha() and token[1].isdigit() \
                and token[2].isalpha() and token[3].isdigit():
            col = ord(token[2].lower()) - ord("a")
            row = int(token[3])
            return (row, col) if 0 <= row < 10 and 0 <= col < 9 else None
        return None

    def build_opening_heatmap(self, game_type="gomoku", opening_plies=6, min_support=2):
        """Build an ASCII heatmap of opening landing points plus frequent move sequences."""
        if game_type not in ("gomoku", "xiangqi"):
            raise ValueError("不支持的游戏类型。")
        sequences = []
        counts = Counter()
        for battle in self.db.get_finished_battles(game_type):
            tokens = battle["move_sequence"].split()[:opening_plies]
            if not tokens:
                continue
            sequences.append(tokens)
            for token in tokens:
                cell = self._token_to_cell(game_type, token)
                if cell is not None:
                    counts[cell] += 1
        ascii_output = self._render_heatmap(game_type, counts, opening_plies)
        patterns = self.mine_sequence_patterns(sequences, min_support=min_support)
        return OpeningHeatmap(game_type=game_type, ascii_output=ascii_output, patterns=patterns)

    @staticmethod
    def _render_heatmap(game_type, counts, opening_plies):
        if game_type == "gomoku":
            rows, cols = 15, 15
            letters = "ABCDEFGHIJKLMNO"
            label = lambda r: f"{r + 1:>2} "
            title = "五子棋"
        else:
            rows, cols = 10, 9
            letters = "abcdefghi"
            label = lambda r: f"{r:>2} "
            title = "中国象棋"
        header = "   " + "".join(f"{letter} " for letter in letters[:cols])
        max_count = max(counts.values(), default=0)
        lines = [f"开局热力图（{title}，前{opening_plies}手落点分布）", header]
        for r in range(rows):
            cells = []
            for c in range(cols):
                count = counts.get((r, c), 0)
                if count == 0 or max_count == 0:
                    glyph = HEATMAP_SHADES[0]
                else:
                    level = 1 + int((count / max_count) * (len(HEATMAP_SHADES) - 2))
                    glyph = HEATMAP_SHADES[min(level, len(HEATMAP_SHADES) - 1)]
                cells.append(f"{glyph} ")
            lines.append(label(r) + "".join(cells))
        lines.append(f"图例: ' '=0次  '@'=最高频（最大值 {max_count} 次）")
        return "\n".join(lines)

    def mine_sequence_patterns(self, sequences, min_support=2, max_length=3, top_k=20):
        """PrefixSpan-style sequential pattern mining over move token sequences."""
        results = []

        def _mine(prefix, projections):
            if len(prefix) >= max_length:
                return
            counts = Counter()
            for seq_idx, pos in projections:
                counts.update(set(sequences[seq_idx][pos:]))
            for item in sorted(counts):
                support = counts[item]
                if support < min_support:
                    continue
                new_prefix = prefix + (item,)
                new_projections = []
                for seq_idx, pos in projections:
                    seq = sequences[seq_idx]
                    for j in range(pos, len(seq)):
                        if seq[j] == item:
                            new_projections.append((seq_idx, j + 1))
                            break
                if len(new_prefix) >= 2:
                    results.append(SequencePattern(" -> ".join(new_prefix), support))
                _mine(new_prefix, new_projections)

        _mine((), [(idx, 0) for idx in range(len(sequences))])
        results.sort(key=lambda p: (-p.support, -len(p.sequence), p.sequence))
        return results[:top_k]

    # ------------------------------------------------------------------
    # CSV export
    # ------------------------------------------------------------------
    def _write_csv(self, file_path, descriptions, fieldnames, rows):
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        exported_at = time.time()
        header_description = "; ".join(f"{key}: {text}" for key, text in descriptions)
        with open(file_path, "w", newline="", encoding="utf-8") as handle:
            handle.write("# 字段说明\n")
            for key, text in descriptions:
                handle.write(f"# {key}: {text}\n")
            handle.write(f"# 导出时间: {datetime.fromtimestamp(exported_at).strftime('%Y-%m-%d %H:%M:%S')}\n")
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        return CSVExport(file_path=file_path, exported_at=exported_at,
                         header_description=header_description)

    def export_activity_ranking_csv(self, file_path, days=7):
        ranking = self.get_activity_ranking(days)
        rows = [
            {"rank": index, "player_name": name, "battle_count": count}
            for index, (name, count) in enumerate(ranking, 1)
        ]
        descriptions = [
            ("rank", "排名（按窗口内对局数降序，从1开始）"),
            ("player_name", "玩家名称"),
            ("battle_count", f"最近{days}天参与的对局数"),
        ]
        return self._write_csv(file_path, descriptions,
                               ["rank", "player_name", "battle_count"], rows)

    def export_win_rate_csv(self, file_path, game_type=None, period_type="weekly",
                            opponent_level=None):
        rows = self.get_win_rate_report(game_type, period_type, opponent_level)
        descriptions = [
            ("player_name", "玩家名称"),
            ("game_type", "游戏类型（gomoku/xiangqi）"),
            ("period", f"统计周期（{period_type}）"),
            ("opponent_level", "对手等级"),
            ("battles", "对局数"),
            ("wins", "胜场数"),
            ("win_rate", "胜率（0-1）"),
        ]
        fieldnames = ["player_name", "game_type", "period", "opponent_level",
                      "battles", "wins", "win_rate"]
        return self._write_csv(file_path, descriptions, fieldnames, rows)
