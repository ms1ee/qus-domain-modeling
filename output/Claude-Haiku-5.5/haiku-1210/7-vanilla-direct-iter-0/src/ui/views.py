"""Console views: battle history, data analysis center and system configuration."""
import os
import time

from data.database import split_moves
from ui.common import choose_player, confirm, format_time, read_input
from utils.config import BOARD_STYLES

GAME_TYPE_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}

ANALYSIS_MENU = """
---------- 数据分析中心 ----------
  1. 近7日对局频率排行
  2. 胜率统计
  3. 五子棋开局热力图
  4. 高频走法序列挖掘
  5. 导出分析结果(CSV)
  0. 返回上级菜单
---------------------------------"""

SYSTEM_MENU = """
---------- 系统配置 ----------
  1. 查看选手
  2. 创建选手
  3. 删除选手
  4. 切换棋盘显示样式
  5. 清空所有数据（恢复默认）
  0. 返回主菜单
------------------------------"""


# ------------------------------------------------------------------ history
def show_history(app):
    games = app.db.get_games()
    if not games:
        print("暂无历史对局记录。")
        return
    names = {p.player_id: p.name for p in app.players.list_players()}

    def player_name(pid):
        return names.get(pid, f"#{pid}(已删除)")

    header = (f"{'编号':<6}{'棋种':<10}{'黑/红方':<14}{'白/黑方':<14}"
              f"{'开始时间':<22}{'结束时间':<22}{'步数':<6}{'胜者':<14}{'状态'}")
    print(header)
    print("-" * len(header))
    for game in games:
        if game["status"] == "finished":
            winner = player_name(game["winner_id"]) if game["winner_id"] else "和棋"
            status = "已结束"
        else:
            winner = "-"
            status = "未完成"
        print(f"{game['game_id']:<6}{GAME_TYPE_NAMES.get(game['game_type'], game['game_type']):<10}"
              f"{player_name(game['player1_id']):<14}{player_name(game['player2_id']):<14}"
              f"{format_time(game['start_time']):<22}{format_time(game['end_time']):<22}"
              f"{game['total_moves']:<6}{winner:<14}{status}")

    choice = read_input("输入对局编号查看完整走法（回车返回）: ")
    if choice.isdigit():
        game = app.db.get_game(int(choice))
        if game is None:
            print("未找到该对局。")
            return
        tokens = split_moves(game["move_sequence"])
        print(f"对局 #{game['game_id']} 共 {len(tokens)} 步")
        print("关键走法(前10手): " + " ".join(tokens[:10]))
        print("完整走法: " + (" ".join(tokens) if tokens else "无"))


# ---------------------------------------------------------- analysis center
def analysis_center(app):
    while True:
        print(ANALYSIS_MENU)
        choice = read_input("请输入功能编号: ")
        if choice == "1":
            _show_activity(app)
        elif choice == "2":
            _show_win_rates(app)
        elif choice == "3":
            print(app.analytics.render_opening_heatmap(opening_moves=10))
        elif choice == "4":
            _show_patterns(app)
        elif choice == "5":
            _export_menu(app)
        elif choice == "0":
            return
        else:
            print("输入无效，请输入菜单中的数字编号。")


def _show_activity(app):
    ranking = app.analytics.get_activity_ranking(7)
    if not ranking:
        print("近7日暂无对局记录。")
        return
    print("近7日对局频率排行（滑动窗口统计）：")
    for rank, (name, count) in enumerate(ranking, 1):
        print(f"  第{rank}名  {name:<14} {count} 场")


def _show_win_rates(app):
    player = choose_player(app, "请选择要统计的选手")
    if player is None:
        return
    print(f"\n[{player.name}] 胜率统计")
    scopes = (("全部棋种", None), ("五子棋", "gomoku"), ("中国象棋", "xiangqi"))
    for label, game_type in scopes:
        print(f"  {label}: {app.analytics.get_win_rate(player.player_id, game_type):.1%}")
    for period, label in (("weekly", "按周"), ("monthly", "按月")):
        rates = app.analytics.get_win_rate_by_period(player.player_id, period)
        print(f"  {label}胜率:")
        if not rates:
            print("    暂无已完成对局")
        for key, rate in rates.items():
            print(f"    {key}: {rate:.1%}")
    print("  按对手水平胜率:")
    levels = app.analytics.get_win_rate_by_opponent_level(player.player_id)
    for label, entry in levels.items():
        print(f"    {label}: {entry['games']} 局，胜率 {entry['win_rate']:.1%}")


def _show_patterns(app):
    for label, game_type in (("五子棋", "gomoku"), ("中国象棋", "xiangqi")):
        patterns = app.analytics.mine_move_patterns(game_type, max_len=3, min_support=2)
        print(f"{label} 高频走法序列（前10）:")
        if not patterns:
            print("  暂无满足最小支持度的序列")
        for seq, support in patterns[:10]:
            print(f"  {' -> '.join(seq)}   (支持度 {support})")


def _export_menu(app):
    print("请选择导出内容: 1. 活跃度排行  2. 胜率统计  3. 高频走法序列  0. 返回")
    choice = read_input("请输入编号: ")
    if choice == "0":
        return
    stamp = time.strftime("%Y%m%d_%H%M%S")
    export_dir = app.config.get_export_dir()
    try:
        if choice == "1":
            path = app.analytics.export_activity_ranking(
                os.path.join(export_dir, f"activity_{stamp}.csv"), days=7)
        elif choice == "2":
            path = app.analytics.export_win_rates(
                os.path.join(export_dir, f"win_rates_{stamp}.csv"))
        elif choice == "3":
            path = app.analytics.export_move_patterns(
                os.path.join(export_dir, f"move_patterns_{stamp}.csv"))
        else:
            print("输入无效，请输入 0-3。")
            return
    except OSError as exc:
        print(f"导出失败: {exc}")
        return
    print(f"分析结果已导出至: {path}")


# ----------------------------------------------------------- system config
def system_config(app):
    while True:
        print(SYSTEM_MENU)
        style = STYLE_NAMES.get(app.config.get_board_style(), "标准")
        print(f"当前棋盘样式: {style}")
        choice = read_input("请输入功能编号: ")
        if choice == "1":
            _list_players(app)
        elif choice == "2":
            _create_player(app)
        elif choice == "3":
            _delete_player(app)
        elif choice == "4":
            _switch_style(app)
        elif choice == "5":
            _clear_all(app)
        elif choice == "0":
            return
        else:
            print("输入无效，请输入菜单中的数字编号。")


def _list_players(app):
    players = app.players.list_players()
    if not players:
        print("暂无选手。")
        return
    for player in players:
        print(f"  [{player.player_id}] {player.name}")


def _create_player(app):
    name = read_input("请输入选手名称（1-12 个字符）: ")
    player = app.players.create_player(name)
    if player is None:
        print("创建失败：名称为空或过长、名称已存在，或已达到 10 名选手上限。")
    else:
        print(f"选手创建成功，编号 {player.player_id}。")


def _delete_player(app):
    player = choose_player(app, "请选择要删除的选手")
    if player is None:
        return
    if confirm(f"确认删除选手 {player.name}？(y/n): "):
        app.players.delete_player(player.player_id)
        print("选手已删除（其历史对局记录保留）。")


def _switch_style(app):
    print("请选择棋盘样式: 1. 紧凑  2. 标准  3. 扩展  0. 返回")
    choice = read_input("请输入编号: ")
    mapping = {"1": "compact", "2": "standard", "3": "expanded"}
    if choice in mapping and mapping[choice] in BOARD_STYLES:
        app.config.set_board_style(mapping[choice])
        print(f"棋盘样式已切换为：{STYLE_NAMES[mapping[choice]]}")
    elif choice != "0":
        print("输入无效。")


def _clear_all(app):
    print("警告：此操作将删除所有选手和对局数据，并恢复默认配置。")
    if read_input("请输入 YES 确认清空: ") == "YES":
        app.db.clear_all()
        app.config.reset_to_defaults()
        print("系统数据已清空，已恢复默认状态。")
    else:
        print("已取消清空操作。")
