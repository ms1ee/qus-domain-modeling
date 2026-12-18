"""Command-line menus connecting game modules, storage and analytics."""

import os
import time

from data.analytics import AnalyticsCenter, GAME_TYPE_NAMES, OPPONENT_LEVELS
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES
from utils.console import read_input

MAIN_MENU = """
============ 棋类对战与数据统计系统 ============
  1. 开始新对局
  2. 继续对局
  3. 查看历史数据
  4. 数据分析中心
  5. 退出系统
  (输入 c 进入系统配置)
================================================"""

GAME_TYPE_CHOICES = {"1": "gomoku", "2": "xiangqi"}
STYLE_CHOICES = {"1": "compact", "2": "standard", "3": "expanded"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


def _fmt_time(ts):
    if not ts:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


class MainMenu:
    def __init__(self, db_manager, config_manager):
        self.db = db_manager
        self.config = config_manager
        self.players = PlayerManager(db_manager, config_manager.get_max_players())
        self.analytics = AnalyticsCenter(db_manager)

    # ------------------------------------------------------------ main loop
    def run(self):
        print("欢迎进入棋类对战与数据统计系统。")
        self._check_recovery()
        while True:
            print(MAIN_MENU)
            choice = read_input("请输入功能编号: ")
            if choice is None:
                break
            if choice == "1":
                self.start_new_battle()
            elif choice == "2":
                self.continue_battle()
            elif choice == "3":
                self.view_history()
            elif choice == "4":
                self.analysis_center()
            elif choice == "5":
                break
            elif choice.lower() == "c":
                self.system_config()
            else:
                print("输入无效，请输入 1-5 之间的数字。")
        print("感谢使用，再见！")

    def _check_recovery(self):
        unfinished = self.db.get_unfinished_games()
        if unfinished:
            print("检测到 %d 局未完成的对局，可通过“继续对局”恢复。" % len(unfinished))

    def _choose_index(self, prompt, count):
        """Ask for a number in 0..count. Returns 0 for cancel, None on EOF."""
        while True:
            raw = read_input(prompt)
            if raw is None:
                return None
            if raw.isdigit() and 0 <= int(raw) <= count:
                return int(raw)
            print("输入无效，请输入 0-%d 之间的数字。" % count)

    def _select_player(self, title, exclude=None):
        while True:
            players = self.players.list_players()
            if not players:
                print("当前没有玩家，请先创建玩家。")
                player = self._create_player_interactive()
                if player is None:
                    return None
                if player.player_id != exclude:
                    return player
                continue
            print("%s" % title)
            for player in players:
                print("  ID %d: %s" % (player.player_id, player.name))
            raw = read_input("输入玩家ID选择，输入 n 新建玩家，直接回车取消: ")
            if raw is None or raw == "":
                return None
            if raw.lower() == "n":
                player = self._create_player_interactive()
                if player is None:
                    continue
                if player.player_id == exclude:
                    print("同一玩家不能同时作为双方。")
                    continue
                return player
            if not raw.isdigit():
                print("输入无效，请输入玩家ID数字。")
                continue
            player = self.players.get_player(int(raw))
            if player is None:
                print("未找到该玩家ID。")
            elif player.player_id == exclude:
                print("同一玩家不能同时作为双方。")
            else:
                return player

    def _create_player_interactive(self):
        name = read_input("请输入新玩家名称(1-12个字符): ")
        if not name:
            print("玩家名称不能为空。")
            return None
        player = self.players.create_player(name)
        if player is None:
            print("创建失败：名称重复、长度不合法或玩家数量已达上限。")
            return None
        print("玩家创建成功，ID为 %d。" % player.player_id)
        return player

    def _create_game(self, game_type, player1, player2):
        if game_type == "gomoku":
            return GomokuGame(player1, player2, self.db, self.config)
        return XiangqiGame(player1, player2, self.db, self.config)

    def _run_game(self, game):
        game.play()
        if game.finished:
            if game.winner:
                print("本局胜者：%s" % game.winner.name)
            else:
                print("本局为和棋。")
        else:
            print("对局未结束，已保存进度。")

    # ------------------------------------------------------ start / continue
    def start_new_battle(self):
        print("请选择游戏类型: 1. 五子棋  2. 中国象棋  0. 返回")
        choice = self._choose_index("请输入选择: ", 2)
        if not choice:
            return
        game_type = GAME_TYPE_CHOICES[str(choice)]
        player1 = self._select_player("请选择玩家一（黑方/红方）")
        if player1 is None:
            return
        player2 = self._select_player("请选择玩家二（白方/黑方）", exclude=player1.player_id)
        if player2 is None:
            return
        game = self._create_game(game_type, player1, player2)
        self._run_game(game)

    def continue_battle(self):
        rows = self.db.get_unfinished_games()
        if not rows:
            print("没有未完成的对局。")
            return
        names = self.db.player_names()
        print("未完成的对局:")
        for idx, row in enumerate(rows, 1):
            print("  %d. [对局ID %d] %s  %s vs %s  已走 %d 步  开始于 %s" % (
                idx, row["game_id"], GAME_TYPE_NAMES.get(row["game_type"], row["game_type"]),
                names.get(row["player1_id"], "未知"), names.get(row["player2_id"], "未知"),
                row["total_moves"], _fmt_time(row["start_time"])))
        index = self._choose_index("请选择要继续的对局编号(0 返回): ", len(rows))
        if not index:
            return
        row = rows[index - 1]
        action = read_input("1. 继续对局  2. 放弃该对局  (其他键返回): ")
        if action == "2":
            self.db.abandon_game(row["game_id"])
            print("该对局已放弃。")
            return
        if action != "1":
            return
        player1 = self.players.get_player(row["player1_id"])
        player2 = self.players.get_player(row["player2_id"])
        if player1 is None or player2 is None:
            print("玩家数据缺失，无法恢复对局。")
            return
        game = self._create_game(row["game_type"], player1, player2)
        game.restore(row["game_id"], self.db.get_game_moves(row["game_id"]))
        print("对局已恢复。")
        self._run_game(game)

    # -------------------------------------------------------------- history
    def view_history(self):
        rows = self.db.list_games()
        if not rows:
            print("暂无历史对局记录。")
            return
        names = self.db.player_names()
        for row in rows:
            p1 = names.get(row["player1_id"], "未知")
            p2 = names.get(row["player2_id"], "未知")
            if row["winner_id"] is not None:
                winner = names.get(row["winner_id"], "未知")
            elif row["result"] == "draw":
                winner = "和棋"
            else:
                winner = "-"
            moves = row["move_sequence"].split()
            key_moves = " ".join(moves[:10]) + (" ..." if len(moves) > 10 else "")
            print("-" * 60)
            print("对局ID: %d    状态: %s" % (row["game_id"], row["status"]))
            print("游戏类型: %s" % GAME_TYPE_NAMES.get(row["game_type"], row["game_type"]))
            print("玩家: %s vs %s" % (p1, p2))
            print("开始时间: %s    结束时间: %s" % (_fmt_time(row["start_time"]),
                                                _fmt_time(row["end_time"])))
            print("总步数: %d    胜者: %s    结果: %s" % (
                row["total_moves"], winner, row["result"] or "-"))
            print("关键走法: %s" % (key_moves or "-"))
        print("-" * 60)
        read_input("按回车返回主菜单...")

    # ------------------------------------------------------------ analysis
    def analysis_center(self):
        while True:
            print("""
------------ 数据分析中心 ------------
  1. 近7天玩家活跃度排名
  2. 胜率统计
  3. 开局序列挖掘与热力图
  4. 导出分析结果(CSV)
  0. 返回""")
            choice = read_input("请输入选择: ")
            if choice is None or choice == "0":
                return
            if choice == "1":
                self._show_activity()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_openings()
            elif choice == "4":
                self._export_results()
            else:
                print("输入无效，请输入 0-4 之间的数字。")

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近7天没有对局记录。")
            return
        print("近7天对局频次排名:")
        for rank, (name, count) in enumerate(ranking, 1):
            print("  第%d名  %s  %d 场" % (rank, name, count))

    def _select_game_type_filter(self):
        print("游戏类型: 1. 全部  2. 五子棋  3. 中国象棋")
        choice = self._choose_index("请输入选择: ", 3)
        if choice is None:
            return "CANCEL"
        if choice == 0:
            return "CANCEL"
        return {1: None, 2: "gomoku", 3: "xiangqi"}[choice]

    def _show_win_rate(self):
        player = self._select_player("请选择要统计的玩家")
        if player is None:
            return
        game_type = self._select_game_type_filter()
        if game_type == "CANCEL":
            return
        overall = self.analytics.get_win_rate(player.player_id, game_type)
        print("%s 总胜率: %.2f%%" % (player.name, overall * 100))
        print("按周统计:")
        for key, rate in self.analytics.get_win_rate_by_period(
                player.player_id, "weekly", game_type).items():
            print("  %s  %.2f%%" % (key, rate * 100))
        print("按月统计:")
        for key, rate in self.analytics.get_win_rate_by_period(
                player.player_id, "monthly", game_type).items():
            print("  %s  %.2f%%" % (key, rate * 100))
        print("按对手等级统计:")
        for level in OPPONENT_LEVELS:
            rates = self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type)
            print("  %s  %.2f%%" % (level, rates[level] * 100))

    def _show_openings(self):
        print("游戏类型: 1. 五子棋  2. 中国象棋  0. 返回")
        choice = self._choose_index("请输入选择: ", 2)
        if not choice:
            return
        game_type = GAME_TYPE_CHOICES[str(choice)]
        patterns = self.analytics.get_frequent_openings(game_type, min_support=2,
                                                        max_length=3, first_n=10)
        if patterns:
            print("高频开局走法序列（前10步内，支持度>=2）:")
            for pattern, support in patterns[:10]:
                print("  %s  (出现 %d 次)" % (" -> ".join(pattern), support))
        else:
            print("暂无足够的开局数据挖掘高频序列。")
        print(self.analytics.build_opening_heatmap(game_type, first_n=10))

    def _export_results(self):
        default_dir = os.getcwd()
        print("导出内容: 1. 近7天活跃度排名  2. 玩家胜率汇总")
        choice = self._choose_index("请输入选择: ", 2)
        if not choice:
            return
        default_name = "activity_ranking.csv" if choice == 1 else "player_summary.csv"
        path = read_input("请输入导出文件路径(回车默认 %s): " % os.path.join(default_dir, default_name))
        if path is None:
            return
        if not path:
            path = os.path.join(default_dir, default_name)
        try:
            if choice == 1:
                self.analytics.export_activity_ranking(path, days=7)
            else:
                self.analytics.export_player_summary(path)
            print("导出成功: %s" % path)
        except OSError as exc:
            print("导出失败: %s" % exc)

    # -------------------------------------------------------- system config
    def system_config(self):
        while True:
            print("""
------------ 系统配置 ------------
  1. 玩家管理
  2. 棋盘显示样式（当前: %s）
  3. 清空所有数据
  0. 返回""" % STYLE_NAMES.get(self.config.get_board_style(), "标准"))
            choice = read_input("请输入选择: ")
            if choice is None or choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._set_board_style()
            elif choice == "3":
                self._clear_all_data()
            else:
                print("输入无效，请输入 0-3 之间的数字。")

    def _manage_players(self):
        while True:
            players = self.players.list_players()
            print("当前玩家（%d/%d）:" % (len(players), self.players.max_players))
            for player in players:
                print("  ID %d: %s" % (player.player_id, player.name))
            print("操作: n 新建玩家 | d <ID> 删除玩家 | 回车返回")
            raw = read_input("请输入操作: ")
            if raw is None or raw == "":
                return
            if raw.lower() == "n":
                self._create_player_interactive()
            elif raw.lower().startswith("d"):
                parts = raw.split()
                if len(parts) == 2 and parts[1].isdigit():
                    if self.players.delete_player(int(parts[1])):
                        print("玩家已删除。")
                    else:
                        print("未找到该玩家ID。")
                else:
                    print("格式错误，请输入 d 玩家ID，例如 d 3。")
            else:
                print("输入无效。")

    def _set_board_style(self):
        print("棋盘样式: 1. 紧凑  2. 标准  3. 扩展  0. 返回")
        choice = self._choose_index("请输入选择: ", 3)
        if not choice:
            return
        style = STYLE_CHOICES[str(choice)]
        if self.config.set_board_style(style) and self.config.save():
            print("棋盘样式已切换为：%s" % STYLE_NAMES[style])
        else:
            print("样式设置失败。")

    def _clear_all_data(self):
        print("警告：此操作将删除所有玩家、对局记录和配置，恢复为默认状态。")
        confirm = read_input("请输入 YES 确认清空: ")
        if confirm != "YES":
            print("已取消。")
            return
        self.db.clear_all()
        self.config.reset()
        print("所有数据已清空，系统已恢复默认状态。")
