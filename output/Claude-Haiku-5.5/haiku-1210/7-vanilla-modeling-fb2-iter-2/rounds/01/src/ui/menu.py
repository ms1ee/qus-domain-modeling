"""Command-line menus: lobby, battle launcher, history, analysis center and system configuration."""

import os
import time
from datetime import datetime

from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame
from utils.config import PROJECT_ROOT, VALID_DISPLAY_STYLES

MAIN_MENU_ITEMS = ["开始新对局", "继续对局", "查看历史数据", "数据分析中心", "退出系统"]
GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_CHOICES = {"1": "compact", "2": "standard", "3": "expanded"}
STYLE_LABELS = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
EXPORT_DIR = os.path.join(PROJECT_ROOT, "data", "exports")


def format_time(ts):
    if ts is None:
        return "-"
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")


class MainMenu:
    def __init__(self, db_manager, config_manager, player_manager, analytics_center,
                 input_func=input, output_func=print):
        self.db = db_manager
        self.config = config_manager
        self.pm = player_manager
        self.analytics = analytics_center
        self.inp = input_func
        self.out = output_func

    # ----- primitives --------------------------------------------------
    def say(self, message=""):
        self.out(message)

    def ask(self, prompt):
        return self.inp(prompt).strip()

    # ----- main lobby --------------------------------------------------
    def run(self):
        self._report_recovery_state()
        while True:
            self._print_main_menu()
            choice = self.ask("请输入功能编号（1-5，输入 c 进入系统设置）：").lower()
            if choice == "c":
                self.system_config_menu()
                continue
            if not choice.isdigit() or not 1 <= int(choice) <= len(MAIN_MENU_ITEMS):
                self.say("输入错误：请输入 1 到 5 之间的数字编号。")
                continue
            number = int(choice)
            if number == 1:
                self.start_new_battle()
            elif number == 2:
                self.continue_battle()
            elif number == 3:
                self.view_history()
            elif number == 4:
                self.analysis_center()
            elif number == 5:
                if self.exit_system():
                    return

    def _print_main_menu(self):
        self.say("")
        self.say("==============================")
        self.say("     棋类对战与数据统计系统")
        self.say("==============================")
        for i, item in enumerate(MAIN_MENU_ITEMS, 1):
            self.say(f"  {i}. {item}")
        self.say("==============================")

    def _report_recovery_state(self):
        state = self.db.get_system_state()
        if state["unfinished_battle_id"] is not None:
            self.say(f"检测到未完成对局 #{state['unfinished_battle_id']}，"
                     "可通过“继续对局”恢复（已恢复至最近一次缓存记录）。")

    # ----- battles -----------------------------------------------------
    def start_new_battle(self):
        game_type = self._choose_game_type()
        if game_type is None:
            return
        player1 = self._choose_player("请选择玩家一（先手）", exclude=None)
        if player1 is None:
            return
        player2 = self._choose_player("请选择玩家二", exclude=player1.player_id)
        if player2 is None:
            return
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        self._run_game(game)

    def _choose_game_type(self):
        while True:
            self.say("请选择对局类型： 1. 五子棋  2. 中国象棋  0. 返回")
            choice = self.ask("请输入选项：")
            if choice == "0":
                return None
            if choice == "1":
                return "gomoku"
            if choice == "2":
                return "xiangqi"
            self.say("输入错误，请输入 0、1 或 2。")

    def _choose_player(self, title, exclude=None):
        while True:
            players = self.pm.list_players()
            self.say(title)
            if not players:
                self.say("  （暂无玩家档案）")
            for i, player in enumerate(players, 1):
                if exclude is None or player.player_id != exclude:
                    self.say(f"  {i}. {player.name} [{player.player_id}]")
            self.say("  n. 新建玩家    0. 返回")
            choice = self.ask("请选择：").lower()
            if choice == "0":
                return None
            if choice == "n":
                self._create_player()
                continue
            if choice.isdigit() and 1 <= int(choice) <= len(players):
                player = players[int(choice) - 1]
                if exclude is not None and player.player_id == exclude:
                    self.say("两名玩家不能相同，请重新选择。")
                    continue
                return player
            self.say("输入错误，请重新选择。")

    def _create_player(self):
        name = self.ask("请输入新玩家名称（1-20 个字符，不可重名）：")
        player = self.pm.create_player(name)
        if player is None:
            self.say(f"创建失败：名称为空/过长、重名，或已达到玩家档案上限"
                     f"（{self.pm.max_profiles}）。")
            return None
        self.say(f"已创建玩家 {player.name}（编号 {player.player_id}）。")
        return player

    def _run_game(self, game):
        result = game.run(input_func=self.inp, output_func=self.out)
        if result == "suspended":
            self.say("对局已暂存，可通过“继续对局”恢复。")
        else:
            self.say("对局已结束，记录已保存。")

    def continue_battle(self):
        battles = self.db.get_unfinished_battles()
        if not battles:
            self.say("当前没有未完成的对局。")
            return
        self.say("未完成的对局：")
        for i, b in enumerate(battles, 1):
            self.say(f"  {i}. #{b['battle_id']} {GAME_LABELS.get(b['game_type'], b['game_type'])} "
                     f"开始于 {format_time(b['start_time'])}，已走 {b['total_moves']} 步")
        self.say("  0. 返回")
        choice = self.ask("请选择要恢复的对局：")
        if not choice.isdigit() or not 0 <= int(choice) <= len(battles):
            self.say("输入错误，已返回主菜单。")
            return
        if int(choice) == 0:
            return
        battle = battles[int(choice) - 1]
        player1 = self.pm.get_player(battle["player1_id"])
        player2 = self.pm.get_player(battle["player2_id"])
        if player1 is None or player2 is None:
            self.say("对局玩家档案已缺失，无法恢复该对局。")
            return
        game = GAME_CLASSES[battle["game_type"]](player1, player2, self.db, self.config)
        try:
            game.load_record(battle, self.db.load_moves(battle["battle_id"]))
        except ValueError as exc:
            self.say(f"恢复失败：{exc}")
            return
        self._run_game(game)

    # ----- history -----------------------------------------------------
    def view_history(self):
        battles = self.db.list_battles()
        if not battles:
            self.say("暂无历史对局记录。")
            self.ask("按回车返回主菜单...")
            return
        names = {p.player_id: p.name for p in self.pm.list_players()}

        def name_of(pid):
            return names.get(pid, pid)

        self.say(f"{'ID':>4} {'类型':<8} {'玩家一':<10} {'玩家二':<10} {'开始时间':<19} "
                 f"{'结束时间':<19} {'步数':>4} {'结果':<14} {'状态':<11} 关键走法")
        for b in battles:
            if b["status"] == "finished":
                if b["result"] == "draw":
                    result = "和棋"
                elif b["winner_id"]:
                    suffix = "(认输)" if b["result"] == "forfeit" else ""
                    result = f"{name_of(b['winner_id'])}胜{suffix}"
                else:
                    result = "-"
            else:
                result = "-"
            self.say(f"{b['battle_id']:>4} {GAME_LABELS.get(b['game_type'], b['game_type']):<8} "
                     f"{name_of(b['player1_id']):<10} {name_of(b['player2_id']):<10} "
                     f"{format_time(b['start_time']):<19} {format_time(b['end_time']):<19} "
                     f"{b['total_moves']:>4} {result:<14} {b['status']:<11} "
                     f"{b['key_move_sequence'] or ''}")
        self.ask("按回车返回主菜单...")

    # ----- analysis center ---------------------------------------------
    def analysis_center(self):
        while True:
            self.say("")
            self.say("========== 数据分析中心 ==========")
            self.say("  1. 七日对局活跃度排行")
            self.say("  2. 胜率统计")
            self.say("  3. 开局高频走法与热力图")
            self.say("  4. 导出分析结果为 CSV")
            self.say("  0. 返回主菜单")
            choice = self.ask("请输入选项：")
            if choice == "0":
                return
            if choice == "1":
                self._show_activity()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_opening()
            elif choice == "4":
                self._export_csv()
            else:
                self.say("输入错误，请输入 0-4 之间的数字。")

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            self.say("最近七日内暂无对局记录。")
            return
        self.say("最近七日对局频次排行：")
        for i, (name, count) in enumerate(ranking, 1):
            self.say(f"  {i}. {name}：{count} 局")

    def _show_win_rate(self):
        player = self._choose_player("请选择要统计的玩家", exclude=None)
        if player is None:
            return
        choice = self.ask("对局类型（0=全部，1=五子棋，2=中国象棋）：")
        if choice not in ("0", "1", "2"):
            self.say("输入错误。")
            return
        game_type = {"0": None, "1": "gomoku", "2": "xiangqi"}[choice]
        self.say(f"{player.name} 总胜率：{self.analytics.get_win_rate(player.player_id, game_type):.1%}")
        for period, label in (("weekly", "周"), ("monthly", "月")):
            self.say(f"-- 按{label}统计 --")
            rows = self.analytics.get_win_rate_by_period(player.player_id, period, game_type)
            if not rows:
                self.say("  暂无数据")
            for name, games, wins, rate in rows:
                self.say(f"  {name}：{wins}/{games} 胜，胜率 {rate:.1%}")
        self.say("-- 按对手水平统计 --")
        levels = self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type)
        for level, (games, wins, rate) in levels.items():
            self.say(f"  {level}：{wins}/{games} 胜，胜率 {rate:.1%}")

    def _show_opening(self):
        patterns = self.analytics.get_opening_patterns()
        self.say("五子棋开局高频走法序列：")
        if not patterns:
            self.say("  暂无足够数据。")
        for seq, support in patterns:
            self.say(f"  {seq}  （出现于 {support} 局）")
        grid = self.analytics.get_opening_heatmap()
        self.say(self.analytics.render_heatmap(grid))

    def _export_csv(self):
        self.say("请选择导出类型： 1. 七日活跃度  2. 玩家胜率  3. 开局高频走法")
        choice = self.ask("请输入选项：")
        os.makedirs(EXPORT_DIR, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        try:
            if choice == "1":
                path = os.path.join(EXPORT_DIR, f"activity_{stamp}.csv")
                self.analytics.export_activity_csv(path, days=7)
            elif choice == "2":
                path = os.path.join(EXPORT_DIR, f"win_rate_{stamp}.csv")
                self.analytics.export_win_rate_csv(path)
            elif choice == "3":
                path = os.path.join(EXPORT_DIR, f"opening_{stamp}.csv")
                self.analytics.export_opening_csv(path)
            else:
                self.say("输入错误。")
                return
        except OSError as exc:
            self.say(f"导出失败：{exc}")
            return
        self.say(f"导出完成：{path}")

    # ----- exit --------------------------------------------------------
    def exit_system(self):
        self.db.record_exit(time.time())
        self.say("感谢使用，再见！")
        return True

    # ----- system configuration ----------------------------------------
    def system_config_menu(self):
        while True:
            self.say("")
            self.say("========== 系统设置 ==========")
            self.say(f"  当前棋盘样式：{STYLE_LABELS.get(self.config.get_display_style(), '')}")
            self.say("  1. 玩家档案管理")
            self.say("  2. 棋盘显示样式切换")
            self.say("  3. 清空所有系统数据")
            self.say("  0. 返回主菜单")
            choice = self.ask("请输入选项：")
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._switch_style()
            elif choice == "3":
                self._clear_all()
            else:
                self.say("输入错误，请输入 0-3 之间的数字。")

    def _manage_players(self):
        while True:
            players = self.pm.list_players()
            self.say(f"玩家档案（{len(players)}/{self.pm.max_profiles}）：")
            for p in players:
                self.say(f"  {p.player_id}  {p.name}")
            self.say("  a. 新建玩家    d. 删除玩家    0. 返回")
            choice = self.ask("请输入选项：").lower()
            if choice == "0":
                return
            if choice == "a":
                self._create_player()
            elif choice == "d":
                pid = self.ask("请输入要删除的玩家编号：")
                if self.pm.delete_player(pid):
                    self.say("玩家档案已删除。")
                else:
                    self.say("未找到该玩家编号。")
            else:
                self.say("输入错误。")

    def _switch_style(self):
        self.say("请选择棋盘显示样式： 1. 紧凑  2. 标准  3. 扩展  0. 返回")
        choice = self.ask("请输入选项：")
        if choice == "0":
            return
        style = STYLE_CHOICES.get(choice)
        if style is None or style not in VALID_DISPLAY_STYLES:
            self.say("输入错误。")
            return
        self.config.set_display_style(style)
        self.say(f"棋盘样式已切换为：{STYLE_LABELS[style]}")

    def _clear_all(self):
        answer = self.ask("警告：将清空所有对局、玩家与日志数据并恢复默认配置。输入 YES 确认：")
        if answer != "YES":
            self.say("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        self.say("系统数据已清空，已恢复默认状态。")
