"""Game lobby: main menu, battle flow, history view, analysis center and system configuration."""
import time

from data.analytics import AnalyticsCenter, GAME_TYPE_NAMES
from game.gomoku import GomokuGame
from game.player import MAX_PLAYER_PROFILES, Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import DISPLAY_STYLES

MENU_OPTIONS = ("开始新对局", "继续对局", "查看历史数据", "数据分析中心", "退出系统")
GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
STATUS_NAMES = {"ongoing": "进行中", "finished": "已完成"}


def _fmt_time(timestamp):
    if not timestamp:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(timestamp))


class GameLobby:
    def __init__(self, db_manager, config_manager):
        self.db = db_manager
        self.config = config_manager
        self.player_manager = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)
        self.menu_options = list(MENU_OPTIONS)
        self.last_exit_state = ""

    # ---------- utilities ----------
    @staticmethod
    def _input(prompt, eof="0"):
        try:
            return input(prompt).strip()
        except EOFError:
            return eof

    def _print_menu(self):
        print("\n==================================")
        print("      棋类对战与数据统计系统")
        print("==================================")
        for index, option in enumerate(self.menu_options, 1):
            print("%d. %s" % (index, option))
        print("（输入 c 进入系统配置）")

    def _print_players(self, players):
        for index, player in enumerate(players, 1):
            print("[%d] %s (ID: %s)" % (index, player.name, player.player_id))

    def _load_player(self, player_id):
        player = self.player_manager.get_player(player_id)
        return player if player else Player(player_id, player_id)

    def _select_player(self, players, prompt, exclude=None):
        self._print_players(players)
        choice = self._input(prompt)
        if not choice.isdigit() or not 1 <= int(choice) <= len(players):
            print("输入错误：请输入有效的玩家编号。")
            return None
        player = players[int(choice) - 1]
        if exclude is not None and player.player_id == exclude.player_id:
            print("两名玩家不能相同。")
            return None
        return player

    def _show_resume_notice(self):
        unfinished = self.db.get_unfinished_game()
        self.last_exit_state = self.config.get_last_exit_state()
        if unfinished is not None:
            print("检测到未完成的对局 #%d（%s），可选择【继续对局】恢复。"
                  % (unfinished["game_id"], GAME_NAMES.get(unfinished["game_type"], "")))
        elif self.last_exit_state:
            self.config.clear_last_exit_state()

    def _run_game(self, game):
        winner = game.run()
        if game.finished:
            self.config.clear_last_exit_state()
            if winner is None:
                print("本局为和局。")
        else:
            self.config.set_last_exit_state("%s:%s" % (game.game_type, game.game_id))
        self.config.save()
        return winner

    # ---------- main loop ----------
    def run(self):
        self._show_resume_notice()
        while True:
            self._print_menu()
            choice = self._input("请输入功能编号: ", eof="5")
            if choice == "1":
                self.start_new_battle()
            elif choice == "2":
                self.continue_battle()
            elif choice == "3":
                self.view_history()
            elif choice == "4":
                self.analysis_center()
            elif choice == "5":
                self.exit_system()
                return
            elif choice.lower() == "c":
                self.system_config()
            else:
                print("输入错误：请输入 1-5 之间的数字编号。")

    def exit_system(self):
        self.config.save()
        print("系统已退出，未完成的对局已记录。")

    # ---------- battles ----------
    def start_new_battle(self):
        print("请选择对局类型: 1. 五子棋  2. 中国象棋  0. 返回")
        choice = self._input("请输入编号: ")
        if choice == "0":
            return
        if choice not in ("1", "2"):
            print("输入错误：请输入 0-2 之间的数字。")
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"
        players = self.player_manager.list_players()
        if len(players) < 2:
            print("玩家不足两人，请先在系统配置中创建玩家档案。")
            return
        player1 = self._select_player(players, "请选择第一位玩家编号(黑方/红方): ")
        if player1 is None:
            return
        player2 = self._select_player(players, "请选择第二位玩家编号(白方/黑方): ", exclude=player1)
        if player2 is None:
            return
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        self._run_game(game)

    def continue_battle(self):
        record = self.db.get_unfinished_game()
        if record is None:
            print("没有未完成的对局。")
            return
        player1 = self._load_player(record["player1_id"])
        player2 = self._load_player(record["player2_id"])
        game = GAME_CLASSES[record["game_type"]](player1, player2, self.db, self.config)
        tokens = record["key_move_sequence"].split()
        restored = game.resume(record["game_id"], tokens)
        print("已恢复对局 #%d，共恢复 %d 手。" % (record["game_id"], restored))
        self._run_game(game)

    # ---------- history ----------
    def view_history(self):
        games = list(reversed(self.db.list_games()))
        if not games:
            print("暂无历史对局记录。")
            return
        print("\n%-5s %-8s %-30s %-17s %-5s %-6s %s" % (
            "编号", "类型", "对阵", "开始时间", "手数", "状态", "胜者"))
        for game in games:
            p1 = self.db.get_player_name(game["player1_id"])
            p2 = self.db.get_player_name(game["player2_id"])
            winner = "-"
            if game["winner_id"]:
                winner = self.db.get_player_name(game["winner_id"])
            elif game["status"] == "finished":
                winner = "和局"
            print("%-5d %-8s %-30s %-17s %-5d %-6s %s" % (
                game["game_id"], GAME_NAMES.get(game["game_type"], game["game_type"]),
                "%s vs %s" % (p1, p2), _fmt_time(game["start_time"]), game["total_moves"],
                STATUS_NAMES.get(game["status"], game["status"]), winner))
            moves = game["key_move_sequence"]
            if moves:
                preview = moves if len(moves) <= 60 else moves[:60] + "..."
                print("      走法: %s" % preview)

    # ---------- analysis center ----------
    def analysis_center(self):
        while True:
            print("\n========== 数据分析中心 ==========")
            print("1. 近7日对局活跃度排名")
            print("2. 胜率统计")
            print("3. 开局热力图与高频走法")
            print("4. 导出分析结果 (CSV)")
            print("0. 返回主菜单")
            choice = self._input("请输入选项编号: ")
            if choice == "0":
                return
            if choice == "1":
                self._show_activity()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_heatmap()
            elif choice == "4":
                self._export_csv()
            else:
                print("输入错误：请输入 0-4 之间的数字。")

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近7日暂无对局记录。")
            return
        print("近7日对局频次排名（滑动窗口）:")
        for index, (name, count) in enumerate(ranking, 1):
            print("第%d名  %s  对局 %d 次" % (index, name, count))

    def _choose_game_type(self):
        print("对局类型: 0. 全部  1. 五子棋  2. 中国象棋")
        choice = self._input("请输入编号: ")
        if choice == "0":
            return None, True
        if choice == "1":
            return "gomoku", True
        if choice == "2":
            return "xiangqi", True
        print("输入错误。")
        return None, False

    def _show_win_rate(self):
        players = self.player_manager.list_players()
        if not players:
            print("暂无玩家档案。")
            return
        player = self._select_player(players, "请选择玩家编号: ")
        if player is None:
            return
        game_type, ok = self._choose_game_type()
        if not ok:
            return
        label = GAME_TYPE_NAMES.get(game_type, "全部")
        total, wins = self.analytics.get_games_summary(player.player_id, game_type)
        print("\n[%s] 胜率统计（%s）" % (player.name, label))
        print("总体胜率: %.2f%%  (%d 胜 / %d 局)" % (
            self.analytics.get_win_rate(player.player_id, game_type) * 100, wins, total))
        monthly = self.analytics.get_win_rate_by_period(player.player_id, "monthly", game_type)
        print("月度胜率:")
        for key, rate in monthly.items():
            print("  %s: %.2f%%" % (key, rate * 100))
        weekly = self.analytics.get_win_rate_by_period(player.player_id, "weekly", game_type)
        print("周度胜率:")
        for key, rate in weekly.items():
            print("  %s: %.2f%%" % (key, rate * 100))
        levels = self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type)
        print("按对手水平胜率:")
        for level, rate in levels.items():
            print("  %s对手: %.2f%%" % (level, rate * 100))

    def _show_heatmap(self):
        game_type, ok = self._choose_game_type()
        if not ok or game_type is None:
            if ok:
                print("请选择具体的对局类型以生成热力图。")
            return
        print(self.analytics.get_opening_heatmap(game_type))
        patterns = self.analytics.get_frequent_move_patterns(game_type)
        if not patterns:
            print("暂无足够的走法数据挖掘高频序列。")
            return
        print("高频开局走法模式（Top 10）:")
        for sequence, support in patterns[:10]:
            print("  [支持度 %d] %s" % (support, sequence))

    def _export_csv(self):
        path = self._input("请输入导出文件路径(默认 storage/analysis_export.csv): ")
        if not path:
            from utils.config import STORAGE_DIR
            import os
            path = os.path.join(STORAGE_DIR, "analysis_export.csv")
        try:
            self.analytics.export_analysis_csv(path)
            print("分析结果已导出至: %s" % path)
        except OSError as exc:
            print("导出失败: %s" % exc)

    # ---------- system configuration ----------
    def system_config(self):
        while True:
            style = self.config.get_display_style()
            print("\n========== 系统配置 ==========")
            print("1. 查看玩家档案")
            print("2. 创建玩家档案 (上限 %d 个)" % MAX_PLAYER_PROFILES)
            print("3. 删除玩家档案")
            print("4. 切换棋盘显示样式 (当前: %s)" % STYLE_NAMES.get(style, style))
            print("5. 清空所有系统数据")
            print("0. 返回主菜单")
            choice = self._input("请输入选项编号: ")
            if choice == "0":
                return
            if choice == "1":
                self._list_players()
            elif choice == "2":
                self._create_player()
            elif choice == "3":
                self._delete_player()
            elif choice == "4":
                self._switch_style()
            elif choice == "5":
                self._clear_all()
            else:
                print("输入错误：请输入 0-5 之间的数字。")

    def _list_players(self):
        players = self.player_manager.list_players()
        if not players:
            print("暂无玩家档案。")
            return
        self._print_players(players)

    def _create_player(self):
        name = self._input("请输入玩家名称: ")
        if not name:
            print("玩家名称不能为空。")
            return
        if self.db.count_players() >= MAX_PLAYER_PROFILES:
            print("玩家档案已达上限（%d 个）。" % MAX_PLAYER_PROFILES)
            return
        if self.db.player_name_exists(name):
            print("玩家名称已存在。")
            return
        player = self.player_manager.create_player(name)
        if player is None:
            print("创建玩家失败。")
        else:
            print("玩家创建成功: %s (ID: %s)" % (player.name, player.player_id))

    def _delete_player(self):
        players = self.player_manager.list_players()
        if not players:
            print("暂无玩家档案。")
            return
        player = self._select_player(players, "请选择要删除的玩家编号: ")
        if player is None:
            return
        if self.player_manager.delete_player(player.player_id):
            print("已删除玩家: %s" % player.name)
        else:
            print("删除失败。")

    def _switch_style(self):
        print("1. 紧凑(compact)  2. 标准(standard)  3. 扩展(expanded)")
        choice = self._input("请选择显示样式编号: ")
        mapping = {"1": "compact", "2": "standard", "3": "expanded"}
        if choice not in mapping or mapping[choice] not in DISPLAY_STYLES:
            print("输入错误。")
            return
        self.config.set_display_style(mapping[choice])
        self.config.save()
        print("棋盘显示样式已切换为: %s" % STYLE_NAMES[mapping[choice]])

    def _clear_all(self):
        confirm = self._input("此操作将清空所有对局与玩家数据，输入 YES 确认: ")
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset_to_defaults()
        self.config.save()
        self.last_exit_state = ""
        print("系统数据已清空，恢复为默认状态。")
