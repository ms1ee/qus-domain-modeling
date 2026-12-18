"""Main lobby: menus, battle setup, history viewing, analysis and system settings."""
import os
import time

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from ui.battle import run_gomoku, run_xiangqi
from utils.config import BOARD_STYLES

GAME_TYPE_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


def read_choice(prompt, valid):
    """Read input until it is one of the valid option strings."""
    while True:
        text = input(prompt).strip()
        if text in valid:
            return text
        print("输入无效，请输入以下选项之一：%s" % " / ".join(valid))


def format_time(ts):
    if not ts:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


class Lobby:
    def __init__(self, db_manager, config_manager):
        self.db = db_manager
        self.config = config_manager
        self.players = PlayerManager(db_manager, config_manager.max_players)
        self.analytics = AnalyticsCenter(db_manager)

    # ----- main loop ---------------------------------------------------------
    def run(self):
        try:
            self._report_recovery()
            while True:
                self._print_main_menu()
                choice = read_choice("请输入功能编号: ", ["1", "2", "3", "4", "5"])
                if choice == "1":
                    self.start_new_battle()
                elif choice == "2":
                    self.continue_battle()
                elif choice == "3":
                    self.view_history()
                elif choice == "4":
                    self.analysis_center()
                else:
                    print("感谢使用，系统已退出。")
                    break
        finally:
            self._save_state()

    def _print_main_menu(self):
        print("\n==== 棋类对战与数据统计系统 ====")
        print("1. 开始新对局 (Start New Battle)")
        print("2. 继续对局 (Continue Battle)")
        print("3. 查看历史数据 (View Historical Data)")
        print("4. 数据分析中心 (Data Analysis Center)")
        print("5. 退出系统 (Exit System)")

    def _report_recovery(self):
        unfinished = self.db.recover_unfinished_games()
        if unfinished:
            print("检测到 %d 场未完成的对局（可能因异常退出），可通过『继续对局』恢复。"
                  % len(unfinished))

    def _save_state(self):
        ongoing = self.db.get_ongoing_games()
        self.config.set_unfinished_game(ongoing[0]["game_id"] if ongoing else None)

    def _player_name(self, player_id):
        player = self.players.get_player(player_id)
        return player.name if player else "玩家#%s" % player_id

    # ----- battles -----------------------------------------------------------
    def start_new_battle(self):
        print("\n-- 开始新对局 --")
        print("1. 五子棋")
        print("2. 中国象棋")
        print("3. 系统配置")
        print("0. 返回主菜单")
        choice = read_choice("请选择: ", ["0", "1", "2", "3"])
        if choice == "0":
            return
        if choice == "3":
            self.system_settings()
            return
        if len(self.players.list_players()) < 2:
            print("至少需要两名玩家，请先在『系统配置 - 玩家管理』中创建玩家。")
            return
        player1 = self.select_player("玩家1")
        if player1 is None:
            return
        player2 = self.select_player("玩家2", exclude_id=player1.player_id)
        if player2 is None:
            return
        if choice == "1":
            game = GomokuGame(player1, player2, self.db, self.config)
            runner = run_gomoku
        else:
            game = XiangqiGame(player1, player2, self.db, self.config)
            runner = run_xiangqi
        game.start()
        print("对局已创建（编号 %d）。" % game.game_id)
        runner(game)

    def select_player(self, label, exclude_id=None):
        print("\n可选玩家：")
        for player in self.players.list_players():
            print("  ID %d : %s" % (player.player_id, player.name))
        while True:
            text = input("请输入%s的ID（0 取消）: " % label).strip()
            if text == "0":
                return None
            if not text.isdigit():
                print("输入无效，请输入玩家ID数字。")
                continue
            player = self.players.get_player(int(text))
            if player is None:
                print("玩家不存在，请重新输入。")
                continue
            if exclude_id is not None and player.player_id == exclude_id:
                print("两名玩家不能相同，请重新选择。")
                continue
            return player

    def continue_battle(self):
        records = self.db.get_ongoing_games()
        if not records:
            print("当前没有未完成的对局。")
            return
        print("\n-- 未完成对局 --")
        for idx, rec in enumerate(records, 1):
            print("%d. 编号%d [%s] %s vs %s 已走%d步 开始于 %s" % (
                idx, rec["game_id"], GAME_TYPE_NAMES.get(rec["game_type"], rec["game_type"]),
                self._player_name(rec["player1_id"]), self._player_name(rec["player2_id"]),
                rec["total_moves"], format_time(rec["start_time"])))
        print("0. 返回主菜单")
        valid = [str(i) for i in range(0, len(records) + 1)]
        choice = read_choice("请选择要恢复的对局: ", valid)
        if choice == "0":
            return
        rec = records[int(choice) - 1]
        player1 = self.players.get_player(rec["player1_id"])
        player2 = self.players.get_player(rec["player2_id"])
        if player1 is None or player2 is None:
            print("对局玩家数据已缺失，无法恢复。")
            return
        if rec["game_type"] == "gomoku":
            game = GomokuGame(player1, player2, self.db, self.config)
            runner = run_gomoku
        else:
            game = XiangqiGame(player1, player2, self.db, self.config)
            runner = run_xiangqi
        if not game.resume(rec["game_id"], rec["start_time"], rec["move_sequence"]):
            print("对局数据恢复失败，走法记录不完整。")
            return
        print("已恢复对局 %d，共 %d 步。" % (rec["game_id"], len(game.moves)))
        runner(game)

    # ----- history -----------------------------------------------------------
    def view_history(self):
        games = self.db.get_games()
        if not games:
            print("暂无历史对局记录。")
            return
        print("\n%-6s %-8s %-10s %-10s %-20s %-20s %-6s %-10s %-9s %s" % (
            "ID", "类型", "玩家1", "玩家2", "开始时间", "结束时间", "步数", "胜者", "状态", "关键走法(前10步)"))
        for g in games:
            winner = self._player_name(g["winner_id"]) if g["winner_id"] else "-"
            key_moves = " ".join(g["move_sequence"].split()[:10]) or "-"
            print("%-6d %-8s %-10s %-10s %-20s %-20s %-6d %-10s %-9s %s" % (
                g["game_id"], GAME_TYPE_NAMES.get(g["game_type"], g["game_type"]),
                self._player_name(g["player1_id"]), self._player_name(g["player2_id"]),
                format_time(g["start_time"]), format_time(g["end_time"]),
                g["total_moves"], winner, g["status"], key_moves))
        text = input("输入对局编号查看完整走法（回车返回）: ").strip()
        if text.isdigit():
            game = self.db.get_game(int(text))
            if game is None:
                print("未找到该对局。")
            else:
                print("完整走法：%s" % (game["move_sequence"] or "（无）"))

    # ----- analysis ----------------------------------------------------------
    def analysis_center(self):
        while True:
            print("\n-- 数据分析中心 --")
            print("1. 7日对战频次排行")
            print("2. 胜率统计")
            print("3. 开局序列挖掘与热力图（五子棋）")
            print("4. 导出分析结果 (CSV)")
            print("0. 返回主菜单")
            choice = read_choice("请选择: ", ["0", "1", "2", "3", "4"])
            if choice == "0":
                return
            if choice == "1":
                self._show_activity()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_opening()
            else:
                self._export()

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("最近7天没有对战记录。")
            return
        print("最近7天对战频次排行：")
        for idx, (name, cnt) in enumerate(ranking, 1):
            print("  %d. %s  %d 场" % (idx, name, cnt))

    def _show_win_rate(self):
        players = self.players.list_players()
        if not players:
            print("暂无玩家。")
            return
        player = self.select_player("要统计的玩家")
        if player is None:
            return
        print("游戏类型：1. 全部  2. 五子棋  3. 中国象棋  0. 取消")
        choice = read_choice("请选择: ", ["0", "1", "2", "3"])
        if choice == "0":
            return
        game_type = {"1": None, "2": "gomoku", "3": "xiangqi"}[choice]
        print("%s 胜率：%.2f%%" % (player.name,
                                 self.analytics.get_win_rate(player.player_id, game_type) * 100))
        print("按周统计：")
        for key, rate in self.analytics.get_win_rate_by_period(
                player.player_id, "weekly", game_type).items():
            print("  %s  %.2f%%" % (key, rate * 100))
        print("按月统计：")
        for key, rate in self.analytics.get_win_rate_by_period(
                player.player_id, "monthly", game_type).items():
            print("  %s  %.2f%%" % (key, rate * 100))
        print("按对手水平统计：")
        labels = {"strong": "强", "medium": "中", "weak": "弱"}
        for level, info in self.analytics.get_win_rate_by_opponent_level(
                player.player_id, game_type).items():
            print("  对手%s：%d 场，胜率 %.2f%%" % (labels[level], info["games"],
                                                 info["win_rate"] * 100))

    def _show_opening(self):
        patterns = self.analytics.get_opening_sequences("gomoku", opening_moves=10,
                                                        min_support=2, max_len=3)
        if not patterns:
            print("五子棋开局数据不足，无法挖掘高频序列。")
        else:
            print("高频开局序列（前10条）：")
            for pattern, support in patterns[:10]:
                print("  %s  支持度 %d" % (" -> ".join(pattern), support))
        print(self.analytics.get_opening_heatmap("gomoku", opening_moves=5))

    def _export(self):
        default = os.path.join(self.config.data_dir, "analysis_export.csv")
        path = input("导出路径（回车默认 %s）: " % default).strip() or default
        try:
            self.analytics.export_csv(path, days=7)
        except OSError as exc:
            print("导出失败：%s" % exc)
            return
        print("分析结果已导出至：%s" % path)

    # ----- system settings ---------------------------------------------------
    def system_settings(self):
        while True:
            style = self.config.board_style
            print("\n-- 系统配置 --")
            print("1. 切换棋盘显示样式（当前：%s）" % STYLE_NAMES.get(style, style))
            print("2. 玩家管理")
            print("3. 清空所有数据")
            print("0. 返回")
            choice = read_choice("请选择: ", ["0", "1", "2", "3"])
            if choice == "0":
                return
            if choice == "1":
                self._switch_style()
            elif choice == "2":
                self.manage_players()
            else:
                self.clear_all_data()

    def _switch_style(self):
        print("1. 紧凑 (compact)")
        print("2. 标准 (standard)")
        print("3. 扩展 (expanded)")
        print("0. 取消")
        choice = read_choice("请选择: ", ["0", "1", "2", "3"])
        if choice == "0":
            return
        style = BOARD_STYLES[int(choice) - 1]
        if self.config.set_board_style(style):
            print("棋盘样式已切换为：%s" % STYLE_NAMES[style])
        else:
            print("切换失败。")

    def manage_players(self):
        while True:
            print("\n-- 玩家管理 --")
            for player in self.players.list_players():
                print("  ID %d : %s" % (player.player_id, player.name))
            print("1. 创建玩家")
            print("2. 删除玩家")
            print("0. 返回")
            choice = read_choice("请选择: ", ["0", "1", "2"])
            if choice == "0":
                return
            if choice == "1":
                name = input("请输入玩家名称（1-12个字符，不含空格）: ").strip()
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称非法、已存在或玩家数量已达上限。")
                else:
                    print("创建成功，玩家ID为 %d。" % player.player_id)
            else:
                text = input("请输入要删除的玩家ID: ").strip()
                if text.isdigit() and self.players.delete_player(int(text)):
                    print("玩家已删除。")
                else:
                    print("删除失败：玩家不存在。")

    def clear_all_data(self):
        confirm = input("该操作将清空所有玩家与对局数据并恢复默认配置，输入 YES 确认: ").strip()
        if confirm != "YES":
            print("已取消。")
            return
        self.db.clear_all()
        self.config.reset_to_defaults()
        print("已清空所有数据并恢复默认状态。")
