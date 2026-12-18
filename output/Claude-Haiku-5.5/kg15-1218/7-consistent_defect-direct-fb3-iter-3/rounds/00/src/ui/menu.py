"""Main menu and sub-menus for the command line application."""

import time

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES

RESULT_NAMES = {"win": "胜负已分", "draw": "平局", "forfeit": "认输", "unfinished": "未完成"}
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}


class MainMenu:
    """Top-level menu controller."""

    def __init__(self, db_manager, config_manager):
        self.db = db_manager
        self.config = config_manager
        self.player_manager = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)

    # ------------------------------------------------------------------
    # entry
    # ------------------------------------------------------------------
    def run(self):
        try:
            unfinished = self.db.get_unfinished_games()
            if unfinished:
                print("检测到 %d 局未完成的对局，可通过【继续对局】恢复。" % len(unfinished))
            while True:
                self._print_main_menu()
                choice = input("请选择功能 (1-5): ").strip()
                if choice == "1":
                    self.start_new_battle()
                elif choice == "2":
                    self.continue_battle()
                elif choice == "3":
                    self.view_history()
                elif choice == "4":
                    self.analysis_center()
                elif choice == "5":
                    print("感谢使用，再见！")
                    break
                else:
                    print("输入错误：请输入 1 到 5 之间的数字。")
        except (EOFError, KeyboardInterrupt):
            print("\n程序已退出。")
        finally:
            self.db.close()

    @staticmethod
    def _print_main_menu():
        print("\n========== 棋类对战与数据统计系统 ==========")
        print("1. 开始新对局")
        print("2. 继续对局")
        print("3. 查看历史数据")
        print("4. 数据分析中心")
        print("5. 退出系统")
        print("=============================================")

    def _player_names(self):
        return {pid: name for pid, name in self.db.list_players()}

    def _load_player(self, player_id):
        player = self.player_manager.get_player(player_id)
        return player if player is not None else Player(player_id, "玩家%s" % player_id)

    # ------------------------------------------------------------------
    # 1. start new battle
    # ------------------------------------------------------------------
    def start_new_battle(self):
        print("\n--- 开始新对局 ---")
        print("1. 五子棋")
        print("2. 中国象棋")
        print("3. 系统配置")
        print("0. 返回")
        choice = input("请选择: ").strip()
        if choice == "3":
            self.system_config()
            return
        if choice not in ("1", "2"):
            if choice != "0":
                print("输入错误，请选择 0-3。")
            return
        players = self._select_two_players()
        if players is None:
            return
        player1, player2 = players
        game_class = GomokuGame if choice == "1" else XiangqiGame
        game = game_class(player1, player2, self.db, self.config)
        game.play()

    def _select_two_players(self):
        first = self._select_player("请选择玩家1（五子棋为黑方 / 象棋为红方）")
        if first is None:
            return None
        second = self._select_player("请选择玩家2", exclude_id=first.player_id)
        if second is None:
            return None
        return first, second

    def _select_player(self, title, exclude_id=None):
        while True:
            print("\n%s" % title)
            players = self.player_manager.list_players()
            if not players:
                print("暂无玩家档案。")
            for player in players:
                print("  %s" % player)
            text = input("输入玩家ID选择，n 新建玩家，0 返回: ").strip().lower()
            if text == "0":
                return None
            if text == "n":
                player = self._create_player_interactive()
                if player is None:
                    continue
                if exclude_id is not None and player.player_id == exclude_id:
                    print("两名玩家不能相同，请重新选择。")
                    continue
                return player
            if not text.isdigit():
                print("输入错误：请输入玩家ID数字。")
                continue
            player = self.player_manager.get_player(int(text))
            if player is None:
                print("未找到该玩家ID。")
                continue
            if exclude_id is not None and player.player_id == exclude_id:
                print("两名玩家不能相同，请重新选择。")
                continue
            return player

    def _create_player_interactive(self):
        name = input("请输入新玩家名称: ").strip()
        player = self.player_manager.create_player(name)
        if player is None:
            print("创建失败：名称为空、名称已存在，或玩家档案已达到上限(10个)。")
        else:
            print("玩家创建成功：%s" % player)
        return player

    # ------------------------------------------------------------------
    # 2. continue battle
    # ------------------------------------------------------------------
    def continue_battle(self):
        games = self.db.get_unfinished_games()
        if not games:
            print("没有未完成的对局。")
            return
        names = self._player_names()
        print("\n--- 未完成的对局 ---")
        for index, game in enumerate(games, start=1):
            print("%d. [%s] %s vs %s  开始于 %s  步数 %d" % (
                index,
                GAME_NAMES.get(game["game_type"], game["game_type"]),
                names.get(game["player1_id"], "?"),
                names.get(game["player2_id"], "?"),
                time.strftime("%Y-%m-%d %H:%M", time.localtime(game["start_time"])),
                len(self.db.get_moves(game["game_id"])),
            ))
        text = input("选择要继续的对局编号 (0 返回): ").strip()
        if text == "0" or not text:
            return
        if not text.isdigit() or not (1 <= int(text) <= len(games)):
            print("输入错误：编号无效。")
            return
        record = games[int(text) - 1]
        player1 = self._load_player(record["player1_id"])
        player2 = self._load_player(record["player2_id"])
        game_class = GomokuGame if record["game_type"] == "gomoku" else XiangqiGame
        game = game_class(player1, player2, self.db, self.config, game_id=record["game_id"])
        game.replay(self.db.get_moves(record["game_id"]))
        game.play()

    # ------------------------------------------------------------------
    # 3. history
    # ------------------------------------------------------------------
    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = self._player_names()
        print("\n%-4s %-8s %-10s %-10s %-17s %-5s %-8s %-10s" % (
            "ID", "类型", "玩家1", "玩家2", "开始时间", "步数", "结果", "胜者"))
        for game in games:
            winner = names.get(game["winner_id"], "-") if game["winner_id"] is not None else "-"
            print("%-4d %-8s %-10s %-10s %-17s %-5d %-8s %-10s" % (
                game["game_id"],
                GAME_NAMES.get(game["game_type"], game["game_type"]),
                names.get(game["player1_id"], "?"),
                names.get(game["player2_id"], "?"),
                time.strftime("%Y-%m-%d %H:%M", time.localtime(game["start_time"])),
                game["total_moves"],
                RESULT_NAMES.get(game["result"], game["result"]),
                winner,
            ))
            print("     战局ID: %s" % game["battle_id"])
            moves = game["move_sequence"].split()
            if moves:
                print("     关键走法: %s" % " ".join(moves[:10]))

    # ------------------------------------------------------------------
    # 4. analysis center
    # ------------------------------------------------------------------
    def analysis_center(self):
        while True:
            print("\n--- 数据分析中心 ---")
            print("1. 近7天对战频率排名")
            print("2. 胜率统计（按游戏类型）")
            print("3. 胜率统计（按周/月）")
            print("4. 胜率统计（按对手水平）")
            print("5. 开局热力图（五子棋）")
            print("6. 高频走法序列挖掘（五子棋）")
            print("7. 导出分析结果为CSV")
            print("0. 返回主菜单")
            choice = input("请选择: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._show_activity_ranking()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_period_win_rate()
            elif choice == "4":
                self._show_opponent_level()
            elif choice == "5":
                counts = self.analytics.get_opening_heatmap("gomoku")
                print(AnalyticsCenter.render_heatmap(counts))
            elif choice == "6":
                self._show_sequences()
            elif choice == "7":
                self._export_csv()
            else:
                print("输入错误，请选择 0-7。")

    def _select_stats_player(self):
        players = self.player_manager.list_players()
        if not players:
            print("暂无玩家档案。")
            return None
        for player in players:
            print("  %s" % player)
        text = input("请输入玩家ID: ").strip()
        if not text.isdigit():
            print("输入错误。")
            return None
        player = self.player_manager.get_player(int(text))
        if player is None:
            print("未找到该玩家。")
        return player

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近7天没有对战记录。")
            return
        print("近7天对战频率排名：")
        for rank, (name, count) in enumerate(ranking, start=1):
            print("  第%d名  %s  %d 局" % (rank, name, count))

    def _show_win_rate(self):
        player = self._select_stats_player()
        if player is None:
            return
        print("%s 的胜率：" % player.name)
        print("  总体: %.2f%%" % (self.analytics.get_win_rate(player.player_id) * 100))
        print("  五子棋: %.2f%%" % (self.analytics.get_win_rate(player.player_id, "gomoku") * 100))
        print("  中国象棋: %.2f%%" % (self.analytics.get_win_rate(player.player_id, "xiangqi") * 100))

    def _show_period_win_rate(self):
        player = self._select_stats_player()
        if player is None:
            return
        for period, label in (("weekly", "按周"), ("monthly", "按月")):
            rates = self.analytics.get_win_rate_by_period(player.player_id, period)
            print("%s胜率：" % label)
            if not rates:
                print("  暂无数据")
            for key, rate in rates.items():
                print("  %s: %.2f%%" % (key, rate * 100))

    def _show_opponent_level(self):
        player = self._select_stats_player()
        if player is None:
            return
        rates = self.analytics.get_win_rate_by_opponent_level(player.player_id)
        print("按对手水平胜率：")
        for level, rate in rates.items():
            print("  %s: %.2f%%" % (level, rate * 100))

    def _show_sequences(self):
        patterns = self.analytics.get_frequent_sequences("gomoku", min_support=2, max_length=3)
        if not patterns:
            print("没有满足支持度的高频走法序列。")
            return
        print("高频走法序列（前20条）：")
        for pattern, support in patterns:
            print("  %s  (出现于 %d 局)" % (" -> ".join(pattern), support))

    def _export_csv(self):
        path = input("请输入导出文件路径 (默认 analysis_report.csv): ").strip()
        if not path:
            path = "analysis_report.csv"
        try:
            self.analytics.export_csv(path)
            print("分析结果已导出至: %s" % path)
        except OSError as error:
            print("导出失败: %s" % error)

    # ------------------------------------------------------------------
    # 2.2 system configuration
    # ------------------------------------------------------------------
    def system_config(self):
        while True:
            print("\n--- 系统配置 ---")
            print("1. 玩家档案管理")
            print("2. 棋盘显示样式（当前: %s）" % self.config.get_board_style())
            print("3. 清空所有系统数据")
            print("0. 返回")
            choice = input("请选择: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._switch_style()
            elif choice == "3":
                self._clear_all_data()
            else:
                print("输入错误，请选择 0-3。")

    def _manage_players(self):
        while True:
            players = self.player_manager.list_players()
            print("\n--- 玩家档案（%d/%d）---" % (len(players), PlayerManager.MAX_PROFILES))
            for player in players:
                print("  %s" % player)
            print("1. 新建玩家  2. 删除玩家  0. 返回")
            choice = input("请选择: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._create_player_interactive()
            elif choice == "2":
                text = input("请输入要删除的玩家ID: ").strip()
                if not text.isdigit():
                    print("输入错误。")
                elif self.player_manager.delete_player(int(text)):
                    print("玩家已删除。")
                else:
                    print("未找到该玩家。")
            else:
                print("输入错误。")

    def _switch_style(self):
        print("1. compact（紧凑）  2. standard（标准）  3. expanded（扩展）")
        choice = input("请选择样式: ").strip()
        mapping = {"1": BOARD_STYLES[0], "2": BOARD_STYLES[1], "3": BOARD_STYLES[2]}
        if choice not in mapping:
            print("输入错误。")
            return
        self.config.set_board_style(mapping[choice])
        print("棋盘样式已切换为: %s" % mapping[choice])

    def _clear_all_data(self):
        confirm = input("此操作将清空所有对局数据与玩家档案并恢复默认设置，输入 YES 确认: ").strip()
        if confirm != "YES":
            print("已取消。")
            return
        self.db.clear_all()
        self.config.reset_to_defaults()
        print("系统数据已清空，已恢复默认状态。")
