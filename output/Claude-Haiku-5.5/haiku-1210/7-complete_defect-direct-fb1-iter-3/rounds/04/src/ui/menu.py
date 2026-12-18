"""Command line menus: main lobby, battle flow, history, analytics and system settings."""
import os
import time

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_OPTIONS = {"1": "compact", "2": "standard", "3": "expanded"}
STYLE_NAMES = {"compact": "紧凑模式", "standard": "标准模式", "expanded": "扩展模式"}
MAIN_OPTIONS = ("开始新对局", "继续对局", "查看历史数据", "数据分析中心", "退出系统")


class ExitSystem(Exception):
    """Raised internally when input is exhausted or the user exits."""


class MainMenu:
    def __init__(self, db_manager, config_manager, export_dir=None,
                 input_func=None, output_func=None):
        self.db = db_manager
        self.config = config_manager
        self.players = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)
        self.export_dir = export_dir or os.getcwd()
        self._input = input_func or input
        self._output = output_func or print

    # ---- io helpers --------------------------------------------------------
    def _say(self, text=""):
        self._output(text)

    def _ask(self, prompt=""):
        try:
            return self._input(prompt).strip()
        except EOFError:
            raise ExitSystem()

    @staticmethod
    def _format_time(ts):
        if not ts:
            return "-"
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))

    # ---- lobby -------------------------------------------------------------
    def run(self):
        self._say("===== 棋类对战与数据统计系统 =====")
        self._report_unfinished()
        try:
            while True:
                self._show_main_menu()
                choice = self._ask("请输入功能编号: ").lower()
                if choice == "1":
                    self.start_new_battle()
                elif choice == "2":
                    self.continue_battle()
                elif choice == "3":
                    self.view_history()
                elif choice == "4":
                    self.analytics_menu()
                elif choice == "5":
                    break
                elif choice == "s":
                    self.system_settings()
                else:
                    self._say("输入无效，请输入 1-5 之间的数字。")
        except ExitSystem:
            pass
        self._say("感谢使用，再见！")

    def _show_main_menu(self):
        self._say("\n【主菜单】")
        for index, option in enumerate(MAIN_OPTIONS, 1):
            self._say(f"{index}. {option}")
        self._say("s. 系统设置")

    def _report_unfinished(self):
        state = self.config.get_unfinished_battle()
        if state:
            name = GAME_NAMES.get(state.get("game_type"), "未知棋种")
            self._say(f"检测到未完成的{name}对局（已走 {len(state.get('moves', []))} 手），"
                      "可选择\"继续对局\"恢复。")

    def _select_player(self, label, exclude_id=None):
        while True:
            self._say(f"\n当前玩家列表:")
            players = self.players.list_players()
            if not players:
                self._say("  (暂无玩家)")
            for player in players:
                self._say(f"  {player.player_id}: {player.name}")
            answer = self._ask(f"请输入{label}的ID，输入 n 新建玩家，输入 b 返回: ").lower()
            if answer == "b":
                return None
            if answer == "n":
                name = self._ask("请输入新玩家名称: ")
                player = self.players.create_player(name)
                if player is None:
                    self._say("创建失败：名称为空、超过20个字符或已存在。")
                    continue
                self._say(f"已创建玩家 {player.name} (ID {player.player_id})")
                return player
            if answer.isdigit():
                pid = int(answer)
                if exclude_id is not None and pid == exclude_id:
                    self._say("不能与自己对战，请选择其他玩家。")
                    continue
                player = self.players.get_player(pid)
                if player is not None:
                    return player
                self._say("玩家ID不存在，请重新输入。")
                continue
            self._say("输入无效，请输入玩家ID、n 或 b。")

    # ---- battles -----------------------------------------------------------
    def start_new_battle(self):
        self._say("\n请选择棋种:")
        self._say("1. 五子棋")
        self._say("2. 中国象棋")
        self._say("0. 返回")
        choice = self._ask("请选择: ")
        if choice == "0":
            return
        if choice == "1":
            game_type = "gomoku"
        elif choice == "2":
            game_type = "xiangqi"
        else:
            self._say("输入无效，请输入 0-2 之间的数字。")
            return
        player1 = self._select_player("玩家1(先手)")
        if player1 is None:
            return
        player2 = self._select_player("玩家2(后手)", exclude_id=player1.player_id)
        if player2 is None:
            return
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        result = game.run()
        if result == "suspended":
            self._say("对局已挂起，可稍后继续。")

    def continue_battle(self):
        state = self.config.get_unfinished_battle()
        if not state:
            self._say("没有未完成的对局。")
            return
        game_type = state.get("game_type")
        if game_type not in GAME_CLASSES:
            self.config.clear_unfinished_battle()
            self._say("未完成对局的数据无效，已清除。")
            return
        player1 = self.players.get_player(state.get("player1_id"))
        player2 = self.players.get_player(state.get("player2_id"))
        if player1 is None or player2 is None:
            self.config.clear_unfinished_battle()
            self._say("对局中的玩家数据已缺失，无法恢复，已清除未完成记录。")
            return
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        game.start(game_id=state.get("game_id"), start_time=state.get("start_time"))
        ok, msg = game.replay(state.get("moves", []))
        self._say(msg)
        if not ok:
            self.config.clear_unfinished_battle()
            return
        result = game.run()
        if result == "suspended":
            self._say("对局已挂起，可稍后继续。")

    # ---- history -----------------------------------------------------------
    def _winner_name(self, record):
        if record["winner_id"] is None:
            return "-"
        if record["winner_id"] == record["player1_id"]:
            return record["player1_name"] or "(已删除)"
        return record["player2_name"] or "(已删除)"

    def view_history(self):
        records = self.db.list_game_details()
        if not records:
            self._say("暂无历史对局记录。")
            return
        self._say(f"{'ID':>4} {'棋种':<8} {'玩家1':<10} {'玩家2':<10} {'开始时间':<17} "
                  f"{'结束时间':<17} {'手数':>4} {'胜者':<10} {'状态':<8}")
        for r in records:
            self._say(
                f"{r['game_id']:>4} {GAME_NAMES.get(r['game_type'], r['game_type']):<8} "
                f"{(r['player1_name'] or '(已删除)'):<10} {(r['player2_name'] or '(已删除)'):<10} "
                f"{self._format_time(r['start_time']):<17} {self._format_time(r['end_time']):<17} "
                f"{r['total_moves']:>4} {self._winner_name(r):<10} "
                f"{'已结束' if r['status'] == 'finished' else '未完成':<8}")
        answer = self._ask("输入对局ID查看走法详情，直接回车返回: ")
        if not answer:
            return
        if not answer.isdigit():
            self._say("对局ID无效。")
            return
        detail = self.db.get_game(int(answer))
        if detail is None:
            self._say("未找到该对局。")
            return
        self._say(f"对局 {detail['game_id']} 走法序列: {detail['move_sequence'] or '(无)'}")
        for log in self.db.get_game_logs(detail["game_id"]):
            self._say(f"  第{log['move_no']}手 玩家ID {log['player_id']}: {log['move_text']}")

    # ---- analytics ---------------------------------------------------------
    def _choose_game_type(self, allow_all=True):
        self._say("棋种: 1. 五子棋  2. 中国象棋" + ("  0. 全部" if allow_all else ""))
        choice = self._ask("请选择: ")
        if choice == "1":
            return True, "gomoku"
        if choice == "2":
            return True, "xiangqi"
        if choice == "0" and allow_all:
            return True, None
        self._say("输入无效。")
        return False, None

    def _choose_existing_player(self):
        players = self.players.list_players()
        if not players:
            self._say("暂无玩家。")
            return None
        for player in players:
            self._say(f"  {player.player_id}: {player.name}")
        answer = self._ask("请输入玩家ID: ")
        if not answer.isdigit():
            self._say("输入无效。")
            return None
        player = self.players.get_player(int(answer))
        if player is None:
            self._say("玩家不存在。")
        return player

    def analytics_menu(self):
        while True:
            self._say("\n【数据分析中心】")
            self._say("1. 近7日活跃度排行(滑动窗口)")
            self._say("2. 胜率统计")
            self._say("3. 开局高频走法序列挖掘")
            self._say("4. 开局热力图")
            self._say("5. 导出CSV")
            self._say("0. 返回主菜单")
            choice = self._ask("请选择: ")
            if choice == "0":
                return
            if choice == "1":
                self._show_activity()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_sequences()
            elif choice == "4":
                self._show_heatmap()
            elif choice == "5":
                self._export_csv()
            else:
                self._say("输入无效，请输入 0-5 之间的数字。")

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            self._say("近7日暂无对局数据。")
            return
        self._say(f"{'排名':>4}  {'玩家':<16} {'对局数':>6}")
        for index, (name, count) in enumerate(ranking, 1):
            self._say(f"{index:>4}  {name:<16} {count:>6}")

    def _show_win_rate(self):
        player = self._choose_existing_player()
        if player is None:
            return
        ok, game_type = self._choose_game_type(allow_all=True)
        if not ok:
            return
        rate = self.analytics.get_win_rate(player.player_id, game_type)
        self._say(f"{player.name} 总胜率: {rate:.2%}")
        self._say("按周统计:")
        for label, value, total in self.analytics.get_win_rate_by_period(
                player.player_id, "weekly", game_type):
            self._say(f"  {label}: {value:.2%} ({total}局)")
        self._say("按月统计:")
        for label, value, total in self.analytics.get_win_rate_by_period(
                player.player_id, "monthly", game_type):
            self._say(f"  {label}: {value:.2%} ({total}局)")
        self._say("按对手水平统计:")
        levels = self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type)
        for level, stats in levels.items():
            self._say(f"  {level}: {stats['win_rate']:.2%} ({stats['games']}局)")

    def _show_sequences(self):
        ok, game_type = self._choose_game_type(allow_all=True)
        if not ok:
            return
        patterns = self.analytics.mine_sequence_patterns(game_type)
        if not patterns:
            self._say("暂无足够的开局数据进行序列挖掘。")
            return
        self._say("高频开局走法序列 (序列 -> 支持度):")
        for pattern, support in patterns:
            self._say(f"  {' -> '.join(pattern)}  (支持度 {support})")

    def _show_heatmap(self):
        ok, game_type = self._choose_game_type(allow_all=False)
        if not ok:
            return
        self._say(self.analytics.generate_opening_heatmap(game_type))

    def _export_csv(self):
        self._say("导出内容: 1. 活跃度排行  2. 胜率统计  3. 开局序列")
        choice = self._ask("请选择: ")
        stamp = time.strftime("%Y%m%d_%H%M%S")
        if choice == "1":
            default = os.path.join(self.export_dir, f"activity_{stamp}.csv")
        elif choice == "2":
            default = os.path.join(self.export_dir, f"winrate_{stamp}.csv")
        elif choice == "3":
            default = os.path.join(self.export_dir, f"opening_{stamp}.csv")
        else:
            self._say("输入无效。")
            return
        path = self._ask(f"导出文件路径(回车使用 {default}): ") or default
        try:
            if choice == "1":
                self.analytics.export_activity_csv(path)
            elif choice == "2":
                self.analytics.export_win_rate_csv(path)
            else:
                self.analytics.export_opening_csv(path)
        except OSError as exc:
            self._say(f"导出失败: {exc}")
            return
        self._say(f"已导出到: {path}")

    # ---- system settings ---------------------------------------------------
    def system_settings(self):
        while True:
            self._say("\n【系统设置】")
            self._say("1. 玩家管理")
            self._say("2. 棋盘显示样式")
            self._say("3. 清空所有数据")
            self._say("0. 返回主菜单")
            choice = self._ask("请选择: ")
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._set_board_style()
            elif choice == "3":
                self._clear_all_data()
            else:
                self._say("输入无效，请输入 0-3 之间的数字。")

    def _manage_players(self):
        while True:
            self._say("\n【玩家管理】1. 查看玩家  2. 新建玩家  3. 删除玩家  0. 返回")
            choice = self._ask("请选择: ")
            if choice == "0":
                return
            if choice == "1":
                players = self.players.list_players()
                if not players:
                    self._say("暂无玩家。")
                for player in players:
                    self._say(f"  {player.player_id}: {player.name}")
            elif choice == "2":
                name = self._ask("请输入玩家名称: ")
                player = self.players.create_player(name)
                if player is None:
                    self._say("创建失败：名称为空、超过20个字符或已存在。")
                else:
                    self._say(f"已创建玩家 {player.name} (ID {player.player_id})")
            elif choice == "3":
                answer = self._ask("请输入要删除的玩家ID: ")
                if answer.isdigit() and self.players.delete_player(int(answer)):
                    self._say("玩家已删除。")
                else:
                    self._say("删除失败：玩家ID不存在。")
            else:
                self._say("输入无效。")

    def _set_board_style(self):
        self._say(f"当前样式: {STYLE_NAMES.get(self.config.board_style, self.config.board_style)}")
        self._say("1. 紧凑模式  2. 标准模式  3. 扩展模式  0. 返回")
        choice = self._ask("请选择: ")
        if choice == "0":
            return
        style = STYLE_OPTIONS.get(choice)
        if style is None:
            self._say("输入无效，请输入 0-3 之间的数字。")
            return
        self.config.set_board_style(style)
        self._say(f"棋盘样式已切换为: {STYLE_NAMES[style]}")

    def _clear_all_data(self):
        confirm = self._ask("此操作将清空全部对局与玩家数据并恢复默认设置，输入 YES 确认: ")
        if confirm != "YES":
            self._say("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset()
        self._say("所有数据已清空，系统已恢复默认状态。")
