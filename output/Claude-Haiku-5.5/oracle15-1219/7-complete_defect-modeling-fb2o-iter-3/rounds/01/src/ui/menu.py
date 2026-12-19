"""Lobby menus: battles, history, analysis centre and system configuration."""

import time
from datetime import datetime

from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame
from ui.battle import run_battle
from utils.config import DISPLAY_STYLES

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
DISPLAY_STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


class MainMenu:
    MENU_OPTIONS = ("开始新对局", "继续对局", "查看历史数据", "数据分析中心", "退出系统")

    def __init__(self, db_manager, config_manager, player_manager, analytics_center,
                 input_func=input, output_func=print):
        self.db = db_manager
        self.config = config_manager
        self.player_manager = player_manager
        self.analytics = analytics_center
        self._input = input_func
        self._output = output_func

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _say(self, text=""):
        self._output(text)

    def _ask(self, prompt):
        try:
            return self._input(prompt)
        except (EOFError, KeyboardInterrupt):
            return "0"

    def _read_number(self, prompt, low, high):
        raw = self._ask(prompt).strip()
        if not raw.isdigit():
            self._say("输入无效，请输入数字。")
            return None
        value = int(raw)
        if value < low or value > high:
            self._say(f"输入无效，请输入 {low} 至 {high} 之间的数字。")
            return None
        return value

    @staticmethod
    def _format_time(timestamp):
        if not timestamp:
            return "-"
        return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")

    def _select_player(self, exclude_id=None):
        candidates = [p for p in self.player_manager.list_players() if p.player_id != exclude_id]
        if not candidates:
            self._say("没有可选择的玩家，请先在【系统配置 -> 玩家管理】中创建玩家。")
            return None
        for index, player in enumerate(candidates, start=1):
            self._say(f"  {index}. {player.name} (ID {player.player_id})")
        choice = self._read_number("请选择玩家编号 (0 返回): ", 0, len(candidates))
        if choice in (None, 0):
            return None
        return candidates[choice - 1]

    def _select_game_type(self):
        self._say("  1. 五子棋")
        self._say("  2. 中国象棋")
        self._say("  0. 返回")
        choice = self._read_number("请选择棋类: ", 0, 2)
        if choice in (None, 0):
            return None
        return ("gomoku", "xiangqi")[choice - 1]

    # ------------------------------------------------------------------
    # Startup and main loop
    # ------------------------------------------------------------------
    def _show_recovery_notice(self):
        unfinished = self.db.list_unfinished_games()
        if unfinished:
            self._say(f"检测到 {len(unfinished)} 场未完成的对局，可通过【继续对局】恢复。")
        last_exit = self.db.get_state("last_exit_time")
        if last_exit:
            self._say(f"上次退出时间：{self._format_time(float(last_exit))}")

    def _print_menu(self):
        self._say("")
        self._say("=============== 棋类对战与数据统计系统 ===============")
        for index, option in enumerate(self.MENU_OPTIONS, start=1):
            self._say(f"  {index}. {option}")
        self._say("======================================================")

    def run(self):
        self._say("欢迎使用棋类对战与数据统计系统")
        self._show_recovery_notice()
        while True:
            self._print_menu()
            choice = self._read_number("请输入功能编号: ", 1, len(self.MENU_OPTIONS))
            if choice is None:
                continue
            if choice == 1:
                self.start_new_battle()
            elif choice == 2:
                self.continue_battle()
            elif choice == 3:
                self.view_history()
            elif choice == 4:
                self.analysis_center()
            else:
                self._exit()
                return

    def _exit(self):
        unfinished = len(self.db.list_unfinished_games())
        self.db.set_state("has_unfinished_battle", "1" if unfinished else "0")
        self.db.set_state("last_exit_time", str(time.time()))
        self._say("感谢使用，再见！")

    # ------------------------------------------------------------------
    # Battles
    # ------------------------------------------------------------------
    def start_new_battle(self):
        self._say("请选择棋类：")
        game_type = self._select_game_type()
        if game_type is None:
            return
        if len(self.player_manager.list_players()) < 2:
            self._say("玩家数量不足两名，请先在【系统配置 -> 玩家管理】中创建玩家。")
            return
        self._say("请选择【玩家一】：")
        player1 = self._select_player()
        if player1 is None:
            return
        self._say("请选择【玩家二】：")
        player2 = self._select_player(exclude_id=player1.player_id)
        if player2 is None:
            return
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        game.start()
        run_battle(game, self._input, self._output)

    def continue_battle(self):
        unfinished = self.db.list_unfinished_games()
        if not unfinished:
            self._say("当前没有未完成的对局。")
            return
        for index, record in enumerate(unfinished, start=1):
            self._say(
                f"  {index}. [{GAME_NAMES.get(record['game_type'], record['game_type'])}] "
                f"#{record['game_id']} {record['player1_name']} vs {record['player2_name']} "
                f"开始于 {self._format_time(record['start_time'])} 已走 {record['total_moves']} 步"
            )
        choice = self._read_number("请选择要继续的对局编号 (0 返回): ", 0, len(unfinished))
        if choice in (None, 0):
            return
        record = unfinished[choice - 1]
        player1 = self.player_manager.get_player(record["player1_id"])
        player2 = self.player_manager.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            self._say("对局玩家已被删除，无法恢复该对局。")
            return
        game = GAME_CLASSES[record["game_type"]](player1, player2, self.db, self.config)
        game.attach_record(record["game_id"], record["start_time"])
        tokens = record["move_sequence"].split()
        if not game.restore(tokens):
            self._say("对局数据无法完整回放，恢复失败。")
            return
        self._say("对局已恢复。")
        run_battle(game, self._input, self._output)

    def view_history(self):
        records = self.db.list_games()
        if not records:
            self._say("暂无历史对局数据。")
            return
        for record in records:
            result = self._result_text(record)
            self._say(
                f"#{record['game_id']} [{GAME_NAMES.get(record['game_type'], '')}] "
                f"{record['player1_name']} vs {record['player2_name']} | "
                f"开始 {self._format_time(record['start_time'])} | "
                f"结束 {self._format_time(record['end_time'])} | "
                f"步数 {record['total_moves']} | 结果 {result} | "
                f"关键走法 {record['key_move_sequence'] or '-'}"
            )

    @staticmethod
    def _result_text(record):
        if record["status"] == "ongoing":
            return "进行中"
        result = record["victory_result"]
        if result == "player1_win":
            return f"{record['player1_name']} 胜"
        if result == "player2_win":
            return f"{record['player2_name']} 胜"
        if result == "draw":
            return "和棋"
        return "未知"

    # ------------------------------------------------------------------
    # Analysis centre
    # ------------------------------------------------------------------
    def analysis_center(self):
        while True:
            self._say("")
            self._say("---------------- 数据分析中心 ----------------")
            self._say("  1. 七日对战频率排名")
            self._say("  2. 胜率统计")
            self._say("  3. 开局高频走法模式挖掘")
            self._say("  4. 开局热力图")
            self._say("  5. 导出分析结果为 CSV")
            self._say("  0. 返回主菜单")
            choice = self._read_number("请选择: ", 0, 5)
            if choice is None:
                continue
            if choice == 0:
                return
            if choice == 1:
                self._show_ranking()
            elif choice == 2:
                self._show_win_rates()
            elif choice == 3:
                self._show_patterns()
            elif choice == 4:
                self._show_heatmap()
            else:
                self._export_csv()

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            self._say("近 7 日内没有对战记录。")
            return
        self._say("排名  玩家          7日对战场次")
        for rank, (name, count) in enumerate(ranking, start=1):
            self._say(f"{rank:>4}  {name:<12}  {count}")

    def _show_win_rates(self):
        players = self.player_manager.list_players()
        if not players:
            self._say("暂无玩家数据。")
        for player in players:
            overall = self.analytics.get_win_rate(player.player_id)
            gomoku = self.analytics.get_win_rate(player.player_id, "gomoku")
            xiangqi = self.analytics.get_win_rate(player.player_id, "xiangqi")
            self._say(f"{player.name}: 总胜率 {overall:.1%} | 五子棋 {gomoku:.1%} | 象棋 {xiangqi:.1%}")
        period_choice = self._read_number("统计周期 1. 周  2. 月 (0 跳过): ", 0, 2)
        if period_choice in (None, 0):
            return
        period = "weekly" if period_choice == 1 else "monthly"
        statistics = self.analytics.get_win_rate_statistics(period=period)
        if not statistics:
            self._say("暂无已完成的对局数据。")
            return
        self._say("棋类      周期        对手水平      场次   胜率")
        for stat in statistics:
            self._say(
                f"{GAME_NAMES.get(stat['gameType'], stat['gameType']):<8}  "
                f"{stat['timePeriod']:<10}  {stat['opponentLevel']:<12}  "
                f"{stat['battles']:<5}  {stat['winRate']:.1%}"
            )

    def _choose_game_type_for_analysis(self):
        self._say("请选择棋类：")
        return self._select_game_type()

    def _show_patterns(self):
        game_type = self._choose_game_type_for_analysis()
        if game_type is None:
            return
        patterns = self.analytics.mine_opening_patterns(game_type)
        if not patterns:
            self._say("暂无足够的开局数据（需要至少 2 场已完成对局）。")
            return
        self._say("模式编号  支持度  高频开局序列")
        for pattern in patterns:
            self._say(f"{pattern['patternId']:<8}  {pattern['support']:<6}  {pattern['sequence']}")

    def _show_heatmap(self):
        game_type = self._choose_game_type_for_analysis()
        if game_type is None:
            return
        self._say(self.analytics.build_opening_heatmap(game_type))

    def _export_csv(self):
        path = self._ask("请输入导出文件路径 (默认 analysis_report.csv): ").strip()
        if not path:
            path = "analysis_report.csv"
        try:
            self.analytics.export_csv(path)
        except OSError as error:
            self._say(f"导出失败：{error}")
            return
        self._say(f"分析结果已导出到：{path}")

    # ------------------------------------------------------------------
    # System configuration
    # ------------------------------------------------------------------
    def system_config(self):
        while True:
            self._say("")
            self._say("----------------- 系统配置 -----------------")
            self._say("  1. 玩家管理")
            self._say("  2. 棋盘显示样式")
            self._say("  3. 清空所有系统数据")
            self._say("  0. 返回主菜单")
            choice = self._read_number("请选择: ", 0, 3)
            if choice is None:
                continue
            if choice == 0:
                return
            if choice == 1:
                self._manage_players()
            elif choice == 2:
                self._set_display_style()
            else:
                self._clear_all_data()

    def _manage_players(self):
        while True:
            self._say("  1. 查看玩家列表")
            self._say("  2. 创建玩家")
            self._say("  3. 删除玩家")
            self._say("  0. 返回")
            choice = self._read_number("请选择: ", 0, 3)
            if choice is None:
                continue
            if choice == 0:
                return
            if choice == 1:
                players = self.player_manager.list_players()
                if not players:
                    self._say("暂无玩家。")
                for player in players:
                    self._say(f"  ID {player.player_id}: {player.name}")
            elif choice == 2:
                name = self._ask("请输入玩家名称 (1-20 个字符): ")
                player = self.player_manager.create_player(name)
                if player is None:
                    self._say("创建失败：名称为空、过长或已存在。")
                else:
                    self._say(f"玩家 {player.name} 创建成功，ID 为 {player.player_id}。")
            else:
                player_id = self._ask("请输入要删除的玩家 ID: ").strip()
                if self.player_manager.delete_player(player_id):
                    self._say("玩家已删除。")
                else:
                    self._say("删除失败：玩家不存在。")

    def _set_display_style(self):
        self._say("  1. 紧凑 (compact)")
        self._say("  2. 标准 (standard)")
        self._say("  3. 扩展 (expanded)")
        choice = self._read_number("请选择显示样式: ", 1, 3)
        if choice is None:
            return
        style = DISPLAY_STYLES[choice - 1]
        self.config.set_display_style(style)
        self._say(f"棋盘显示样式已切换为：{DISPLAY_STYLE_NAMES[style]}")

    def _clear_all_data(self):
        confirm = self._ask("此操作将清空所有对局、玩家与日志数据，输入 YES 确认: ").strip()
        if confirm != "YES":
            self._say("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_default()
        self._say("系统数据已清空，配置已恢复默认。")
