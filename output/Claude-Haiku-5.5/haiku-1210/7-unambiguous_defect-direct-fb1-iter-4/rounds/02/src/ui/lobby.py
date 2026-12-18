"""Game lobby: main menu, battle selection, history, analysis and system configuration."""

import os
import time

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES, DATA_DIR, MAX_NAME_LENGTH

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
RESULT_NAMES = {"win": "五连/吃将", "forfeit": "认输", "stalemate": "无子可动",
                "draw": "平局", "king": "吃将"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


def format_time(ts):
    if not ts:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


class Lobby:
    MENU_ITEMS = ("开始新对局", "继续对局", "查看历史数据", "数据分析中心", "退出系统")

    def __init__(self, db_manager, config_manager):
        self.db = db_manager
        self.config = config_manager
        self.player_manager = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)

    # ----- helpers -----
    def _name_map(self):
        return {p["player_id"]: p["name"] for p in self.db.get_players()}

    def _name_of(self, player_id, names):
        return names.get(player_id, f"已删除玩家#{player_id}")

    @staticmethod
    def _ask_int(prompt):
        text = input(prompt).strip()
        if not text.isdigit():
            return None
        return int(text)

    def _print_menu(self):
        print("\n==================== 棋类对战与数据统计系统 ====================")
        for i, item in enumerate(self.MENU_ITEMS, start=1):
            print(f"  {i}. {item}")
        print("  提示：输入 C 进入系统配置（玩家管理 / 棋盘样式 / 清空数据）")
        print("===============================================================")

    def _print_unfinished_notice(self):
        count = len(self.db.get_unfinished_games())
        if count:
            print(f"检测到 {count} 局未完成的对局，可通过『继续对局』恢复。")

    # ----- main loop -----
    def run(self):
        try:
            self._print_unfinished_notice()
            while True:
                self._print_menu()
                choice = input("请输入功能编号 (1-5): ").strip()
                if choice.lower() == "c":
                    self.system_config_menu()
                    continue
                if not choice.isdigit() or not (1 <= int(choice) <= 5):
                    print("输入错误：请输入 1 到 5 之间的数字编号。")
                    continue
                index = int(choice)
                if index == 1:
                    self.start_new_battle()
                elif index == 2:
                    self.continue_battle()
                elif index == 3:
                    self.view_history()
                elif index == 4:
                    self.analysis_center()
                else:
                    self.exit_system()
                    return
        except EOFError:
            self.exit_system()

    def exit_system(self):
        self.config.save()
        print("未完成的对局已自动保存。感谢使用，再见！")

    # ----- player selection -----
    def _create_player_interactive(self):
        name = input(f"请输入新玩家名称 (1-{MAX_NAME_LENGTH} 个字符): ")
        player = self.player_manager.create_player(name)
        if player is None:
            print("创建失败：名称为空、重复、超过长度或玩家数量已达上限。")
        else:
            print(f"玩家创建成功：编号 {player.player_id}，名称 {player.name}")
        return player

    def _select_player(self, prompt, exclude_id=None):
        players = self.player_manager.list_players()
        if not players:
            print("当前没有玩家，请先创建玩家。")
            return self._create_player_interactive()
        print("现有玩家：")
        for p in players:
            print(f"  [{p.player_id}] {p.name}")
        text = input(f"{prompt} (输入玩家编号；n 新建玩家；0 取消): ").strip()
        if text == "0":
            return None
        if text.lower() == "n":
            return self._create_player_interactive()
        if not text.isdigit():
            print("输入错误：请输入玩家编号。")
            return None
        player = self.player_manager.get_player(int(text))
        if player is None:
            print("不存在该玩家编号。")
            return None
        if exclude_id is not None and player.player_id == exclude_id:
            print("两名玩家不能相同。")
            return None
        return player

    # ----- battles -----
    def _run_game(self, game, game_id=None):
        try:
            game.start(game_id)
            game.play()
        except KeyboardInterrupt:
            game.save_progress()
            print("\n对局已中断并保存，可在『继续对局』中恢复。")

    def start_new_battle(self):
        print("请选择对局类型：1. 五子棋  2. 中国象棋  0. 返回")
        choice = input("请输入编号: ").strip()
        if choice == "0":
            return
        if choice not in ("1", "2"):
            print("输入错误：请输入 0、1 或 2。")
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"
        player1 = self._select_player("请选择玩家1（五子棋为黑方/象棋为红方）")
        if player1 is None:
            return
        player2 = self._select_player("请选择玩家2", exclude_id=player1.player_id)
        if player2 is None:
            return
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        self._run_game(game)

    def continue_battle(self):
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            print("没有可继续的未完成对局。")
            return
        names = self._name_map()
        print("未完成的对局：")
        for g in unfinished:
            print(f"  [{g['game_id']}] {GAME_NAMES.get(g['game_type'], g['game_type'])}  "
                  f"{self._name_of(g['player1_id'], names)} vs {self._name_of(g['player2_id'], names)}  "
                  f"开始于 {format_time(g['start_time'])}  已下 {g['total_moves']} 手")
        game_id = self._ask_int("请输入要继续的对局编号 (0 返回): ")
        if not game_id:
            return
        record = self.db.get_game(game_id)
        if record is None or record["status"] != "ongoing":
            print("未找到该未完成对局。")
            return
        player1 = self.player_manager.get_player(record["player1_id"]) or Player(
            record["player1_id"], self._name_of(record["player1_id"], names))
        player2 = self.player_manager.get_player(record["player2_id"]) or Player(
            record["player2_id"], self._name_of(record["player2_id"], names))
        game = GAME_CLASSES[record["game_type"]](player1, player2, self.db, self.config)
        self._run_game(game, game_id)

    # ----- history -----
    def view_history(self):
        games = self.db.get_all_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = self._name_map()
        print(f"{'编号':>4} {'类型':<6} {'玩家1':<12} {'玩家2':<12} {'开始时间':<19} "
              f"{'步数':>4} {'结果':<10} {'状态'}")
        for g in games:
            if g["status"] == "finished":
                if g["winner_id"] is None:
                    result = "平局"
                else:
                    result = f"{self._name_of(g['winner_id'], names)}胜({RESULT_NAMES.get(g['result_type'], '')})"
                status = "已结束"
            else:
                result = "-"
                status = "未完成"
            print(f"{g['game_id']:>4} {GAME_NAMES.get(g['game_type'], ''):<6} "
                  f"{self._name_of(g['player1_id'], names):<12} "
                  f"{self._name_of(g['player2_id'], names):<12} "
                  f"{format_time(g['start_time']):<19} {g['total_moves']:>4} {result:<10} {status}")
        detail_id = self._ask_int("输入对局编号查看走法记录 (回车返回): ") if input_has_value() else None
        if detail_id:
            self._show_game_detail(detail_id, names)

    def _show_game_detail(self, game_id, names):
        record = self.db.get_game(game_id)
        if record is None:
            print("没有该对局。")
            return
        print(f"对局 {game_id} 走法: {record['move_sequence'] or '（尚无已保存走法）'}")
        logs = self.db.get_operation_logs(game_id)
        if logs:
            print("操作日志:")
            for log in logs:
                print(f"  {format_time(log['logged_at'])} {log['action']}")

    # ----- analysis -----
    def analysis_center(self):
        while True:
            print("\n----------- 数据分析中心 -----------")
            print("  1. 最近7天对局频次排名（滑动窗口）")
            print("  2. 胜率统计")
            print("  3. 开局高频序列与ASCII热力图")
            print("  4. 导出分析结果为CSV")
            print("  0. 返回主菜单")
            choice = input("请输入编号: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._show_activity()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                self._show_opening()
            elif choice == "4":
                self._export_csv()
            else:
                print("输入错误：请输入 0 到 4 之间的数字。")

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("最近7天没有对局记录。")
            return
        print(f"{'排名':>4}  {'玩家':<12} 对局次数")
        for i, (name, count) in enumerate(ranking, start=1):
            print(f"{i:>4}  {name:<12} {count}")

    def _show_win_rates(self):
        players = self.player_manager.list_players()
        if not players:
            print("暂无玩家。")
            return
        for p in players:
            print(f"  [{p.player_id}] {p.name}")
        pid = self._ask_int("请输入玩家编号 (0 返回): ")
        if not pid:
            return
        player = self.player_manager.get_player(pid)
        if player is None:
            print("不存在该玩家编号。")
            return
        print("类型筛选: 1. 全部  2. 五子棋  3. 中国象棋")
        type_choice = input("请输入编号: ").strip()
        game_type = {"2": "gomoku", "3": "xiangqi"}.get(type_choice)
        print(f"{player.name} 总胜率: {self.analytics.get_win_rate(pid, game_type):.2%}")
        weekly = self.analytics.get_win_rate_by_period(pid, "weekly", game_type)
        monthly = self.analytics.get_win_rate_by_period(pid, "monthly", game_type)
        print("按周胜率:")
        for k, v in weekly.items():
            print(f"  {k}: {v:.2%}")
        print("按月胜率:")
        for k, v in monthly.items():
            print(f"  {k}: {v:.2%}")
        print("按对手水平胜率:")
        for level, rate in self.analytics.get_win_rate_by_opponent_level(pid, game_type).items():
            print(f"  对手{level}: {rate:.2%}")

    def _show_opening(self):
        result = self.analytics.get_opening_heatmap("gomoku")
        print(f"统计对局数: {result['game_count']}")
        if result["patterns"]:
            print("高频开局序列（PrefixSpan，前10手）:")
            for pattern, support in result["patterns"]:
                print(f"  {' -> '.join(pattern)}  (支持度 {support})")
        else:
            print("暂无足够的高频开局序列。")
        if result["heatmap"]:
            print("开局热力图:")
            print(result["heatmap"])

    def _export_csv(self):
        default_path = os.path.join(DATA_DIR, "analysis_export.csv")
        path = input(f"请输入导出路径 (回车默认 {default_path}): ").strip() or default_path
        try:
            self.analytics.export_analysis_csv(path, days=7)
            print(f"分析结果已导出：{path}")
        except OSError as exc:
            print(f"导出失败：{exc}")

    # ----- system configuration -----
    def system_config_menu(self):
        while True:
            print("\n----------- 系统配置 -----------")
            print("  1. 玩家管理")
            print("  2. 棋盘显示样式切换")
            print("  3. 清空所有数据")
            print("  0. 返回主菜单")
            choice = input("请输入编号: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self.player_management()
            elif choice == "2":
                self.board_style_menu()
            elif choice == "3":
                self.clear_all_data()
            else:
                print("输入错误：请输入 0 到 3 之间的数字。")

    def player_management(self):
        while True:
            print("\n----- 玩家管理 -----")
            print("  1. 查看玩家  2. 创建玩家  3. 删除玩家  0. 返回")
            choice = input("请输入编号: ").strip()
            if choice == "0":
                return
            if choice == "1":
                players = self.player_manager.list_players()
                if not players:
                    print("暂无玩家。")
                for p in players:
                    print(f"  [{p.player_id}] {p.name}")
            elif choice == "2":
                self._create_player_interactive()
            elif choice == "3":
                pid = self._ask_int("请输入要删除的玩家编号: ")
                if pid is None:
                    print("输入错误：请输入数字编号。")
                    continue
                confirm = input("确认删除该玩家？(y/n): ").strip().lower()
                if confirm == "y" and self.player_manager.delete_player(pid):
                    print("玩家已删除。")
                else:
                    print("未删除（玩家不存在或已取消）。")
            else:
                print("输入错误：请输入 0 到 3 之间的数字。")

    def board_style_menu(self):
        current = self.config.get_board_style()
        print(f"当前样式: {STYLE_NAMES.get(current, current)}")
        print("  1. 紧凑 (compact)  2. 标准 (standard)  3. 扩展 (expanded)  0. 返回")
        choice = input("请输入编号: ").strip()
        mapping = {"1": "compact", "2": "standard", "3": "expanded"}
        if choice in mapping and mapping[choice] in BOARD_STYLES:
            self.config.set_board_style(mapping[choice])
            print(f"棋盘样式已切换为: {STYLE_NAMES[mapping[choice]]}")
        elif choice != "0":
            print("输入错误：请输入 0 到 3 之间的数字。")

    def clear_all_data(self):
        confirm = input("警告：此操作将清空所有玩家与对局数据并恢复默认设置。输入 YES 确认: ").strip()
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset()
        print("所有数据已清空，系统已恢复默认状态。")


def input_has_value():
    """Return True if the user wants to enter a detail id (prompted by caller)."""
    return True
