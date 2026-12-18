"""CSV export of analysis results with a field-description header."""
import csv
import os
import time

from utils.config import EXPORT_DIR


def write_csv(path, description_lines, header, rows):
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as handle:
        for line in description_lines:
            handle.write(f"# {line}\n")
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)
    return os.path.abspath(path)


def _default_path(name):
    stamp = time.strftime("%Y%m%d_%H%M%S")
    return os.path.join(EXPORT_DIR, f"{name}_{stamp}.csv")


def export_activity_ranking(analytics, db, days=7, path=None):
    ranking = analytics.get_activity_ranking(days)
    rows = [(rank, name, count) for rank, (name, count) in enumerate(ranking, 1)]
    description = [
        f"activity_ranking: 最近{days}天对局频次排名（滑动窗口统计）",
        "rank: 排名",
        "player_name: 玩家名称",
        "battle_count: 窗口内参与的对局次数",
    ]
    path = path or _default_path(f"activity_ranking_{days}d")
    saved = write_csv(path, description, ["rank", "player_name", "battle_count"], rows)
    db.record_export(saved, "csv", time.time())
    return saved


def export_win_rate_statistics(analytics, db, player_id, player_name, path=None):
    stats = analytics.get_win_rate_statistics(player_id)
    rows = [(s["statisticId"], s["gameType"], s["periodType"], s["periodLabel"],
             s["opponentLevel"], s["wins"], s["total"], f"{s['winRate']:.4f}")
            for s in stats]
    description = [
        f"win_rate_statistics: 玩家 {player_name} 的胜率统计",
        "statistic_id: 统计编号",
        "game_type: 游戏类型 (all/gomoku/xiangqi)",
        "period_type: 统计周期类型 (weekly/monthly/all)",
        "period_label: 统计周期标签",
        "opponent_level: 对手水平 (high/medium/low/all)",
        "wins: 胜场数",
        "total: 总场数",
        "win_rate: 胜率 (0-1)",
    ]
    path = path or _default_path(f"win_rate_{player_id}")
    saved = write_csv(path, description,
                      ["statistic_id", "game_type", "period_type", "period_label",
                       "opponent_level", "wins", "total", "win_rate"], rows)
    db.record_export(saved, "csv", time.time())
    return saved


def export_opening_patterns(analytics, db, game_type, path=None):
    patterns = analytics.mine_move_sequences(game_type)
    rows = [(rank, " ".join(pattern), len(pattern), support)
            for rank, (pattern, support) in enumerate(patterns, 1)]
    description = [
        f"opening_patterns: {game_type} 高频开局走法序列（PrefixSpan 序列模式挖掘）",
        "rank: 排名",
        "sequence: 走法序列（空格分隔的落子坐标）",
        "length: 序列长度",
        "support: 支持度（包含该序列的对局数）",
    ]
    path = path or _default_path(f"opening_patterns_{game_type}")
    saved = write_csv(path, description, ["rank", "sequence", "length", "support"], rows)
    db.record_export(saved, "csv", time.time())
    return saved
