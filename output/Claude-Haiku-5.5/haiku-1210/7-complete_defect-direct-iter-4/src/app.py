"""Application controller: main menu and high-level workflows."""
import os
import time

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import ConfigManager, DISPLAY_MODES
from utils.console import (
    confirm,
    print_title,
    read_input,
    read_int_in_range,
    read_menu_choice,
)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
MODE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
STATUS_NAMES = {"ongoing": "未完成", "finished": "已完成"}


def _format_time(timestamp):
    if not timestamp:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(timestamp))


class App:
    """Top-level controller for the command line application."""

    def __init__(self, db_path=None, config_path=None):
        default_db = os.path.join(PROJECT_ROOT, "data", "game_records.db")
        self.db = DatabaseManager(db_path or default_db)
        self.config = ConfigManager(config_path)
        self.player_manager = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    # ------------------------------------------------------------------ main
    def run(self):
        try:
            print_title("命令行棋类对战与数据统计系统")
            self._notify_unfinished()
            while True:
                self._print_main_menu()
                choice = read_menu_choice("请选择功能编号: ", ["1", "2", "3", "4", "5"])
                if choice == "1":
                    self.start_new_battle()
                elif choice == "2":
                    self.continue_battle()
                elif choice == "3":
                    self.view_history()
                elif choice == "4":
                    self.analysis_center()
                else:
                    print("感谢使用，再见！")
                    break
        finally:
            self.db.close()

    def _print_main_menu(self):
        print()
        print("1. 开始新对战")
        print("2. 继续对战")
        print("3. 查看历史数据")
        print("4. 数据分析中心")
        print("5. 退出系统")

    def _notify_unfinished(self):
        unfinished = self.db.get_unfinished_games()
        if unfinished:
            print(f"检测到 {len(unfinished)} 局未完成的对局，可通过“继续对战”恢复。")

    def _player_names(self):
        return {p.player_id: p.name for p in self.player_manager.list_players()}

    def _create_game(self, game_type, player1, player2):
        if game_type == "gomoku":
            return GomokuGame(player1, player2, self.db, self.config)
        return XiangqiGame(player1, player2, self.db, self.config)

    def _after_battle(self, result):
        if result == "suspended":
            print("对局进度已保存，可在“继续对战”中恢复。")
        else:
            print("对局已结束，数据已记录。")

    # ------------------------------------------------------- new / continue
    def start_new_battle(self):
        while True:
            print_title("开始新对战")
            print("1. 五子棋")
            print("2. 中国象棋")
            print("3. 系统配置")
            print("0. 返回主菜单")
            choice = read_menu_choice("请选择: ", ["0", "1", "2", "3"])
            if choice == "0":
                return
            if choice == "3":
                self.system_config()
                continue
            game_type = "gomoku" if choice == "1" else "xiangqi"
            player1 = self._choose_player("请选择玩家一（五子棋黑方 / 象棋红方，先手）")
            if player1 is None:
                continue
            player2 = self._choose_player(
                "请选择玩家二", exclude_id=player1.player_id
            )
            if player2 is None:
                continue
            game = self._create_game(game_type, player1, player2)
            result = game.start()
            self._after_battle(result)
            return

    def _choose_player(self, prompt, exclude_id=None):
        while True:
            players = self.player_manager.list_players()
            print(prompt)
            if players:
                for player in players:
                    print(f"  {player.player_id}. {player.name}")
            else:
                print("  （暂无玩家）")
            print("  0. 新建玩家")
            print("  q. 返回")
            text = read_input("请输入编号: ").lower()
            if text == "q":
                return None
            if text == "0":
                name = read_input("请输入新玩家名称: ")
                player = self.player_manager.create_player(name)
                if player is None:
                    print("创建失败：名称为空、过长或已存在。")
                    continue
                print(f"已创建玩家：{player.name}（编号 {player.player_id}）")
                return player
            if text.isdigit():
                pid = int(text)
                if exclude_id is not None and pid == exclude_id:
                    print("两名玩家不能相同，请重新选择。")
                    continue
                player = self.player_manager.get_player(pid)
                if player is not None:
                    return player
            print("输入无效，请输入列表中的玩家编号。")

    def continue_battle(self):
        print_title("继续对战")
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            print("没有未完成的对局。")
            return
        names = self._player_names()
        for game in unfinished:
            print(
                f"  {game['game_id']}. [{GAME_NAMES.get(game['game_type'], '')}] "
                f"{names.get(game['player1_id'], '已删除')} vs "
                f"{names.get(game['player2_id'], '已删除')}  "
                f"手数 {game['total_moves']}  开始 {_format_time(game['start_time'])}"
            )
        text = read_input("请输入要继续的对局编号（回车返回）: ")
        if not text.isdigit():
            return
        record = next((g for g in unfinished if g["game_id"] == int(text)), None)
        if record is None:
            print("未找到该未完成的对局。")
            return
        player1 = self.player_manager.get_player(record["player1_id"])
        player2 = self.player_manager.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            print("对局的参与玩家已被删除，无法恢复。")
            return
        moves = self.db.load_moves(record["game_id"])
        if not moves and record["move_sequence"]:
            moves = []
            for index, text_move in enumerate(record["move_sequence"].split(";")):
                if text_move:
                    owner = player1 if index % 2 == 0 else player2
                    moves.append((text_move, owner.player_id))
        game = self._create_game(record["game_type"], player1, player2)
        try:
            result = game.resume(record["game_id"], moves)
        except ValueError as exc:
            print(f"恢复对局失败：{exc}")
            return
        self._after_battle(result)

    # ------------------------------------------------------------- history
    def view_history(self):
        print_title("历史对局数据")
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = self._player_names()
        print(
            f"{'编号':>4} | {'类型':<6} | {'玩家一':<8} | {'玩家二':<8} | "
            f"{'开始时间':<16} | {'结束时间':<16} | {'手数':>4} | {'胜者':<8} | 状态"
        )
        for g in games:
            winner = names.get(g["winner_id"], "已删除") if g["winner_id"] is not None else "-"
            print(
                f"{g['game_id']:>4} | {GAME_NAMES.get(g['game_type'], g['game_type']):<6} | "
                f"{names.get(g['player1_id'], '已删除'):<8} | "
                f"{names.get(g['player2_id'], '已删除'):<8} | "
                f"{_format_time(g['start_time']):<16} | "
                f"{_format_time(g['end_time']):<16} | {g['total_moves']:>4} | "
                f"{winner:<8} | {STATUS_NAMES.get(g['status'], g['status'])}"
            )
        text = read_input("输入对局编号查看着法与操作日志（回车返回）: ")
        if text.isdigit():
            self._show_game_detail(int(text))

    def _show_game_detail(self, game_id):
        game = self.db.get_game(game_id)
        if game is None:
            print("未找到该对局。")
            return
        names = self._player_names()
        print(f"对局 {game_id}：{GAME_NAMES.get(game['game_type'], '')}")
        print(
            f"玩家：{names.get(game['player1_id'], '已删除')} vs "
            f"{names.get(game['player2_id'], '已删除')}"
        )
        moves = self.db.load_moves(game_id)
        print("着法序列：")
        if moves:
            line = []
            for index, (text, pid) in enumerate(moves, start=1):
                line.append(f"{index}.{text}({names.get(pid, '?')})")
            print("  " + "  ".join(line))
        else:
            print("  （无）")
        print("操作日志：")
        logs = self.db.get_operation_logs(game_id)
        if not logs:
            print("  （无）")
        for log in logs:
            print(f"  [{_format_time(log['timestamp'])}] {log['operation']} {log['detail']}")

    # ------------------------------------------------------------ analysis
    def analysis_center(self):
        while True:
            print_title("数据分析中心")
            print("1. 玩家活跃度排行（近7日）")
            print("2. 胜率统计")
            print("3. 开局热力图与高频着法序列")
            print("4. 导出分析结果（CSV）")
            print("0. 返回主菜单")
            choice = read_menu_choice("请选择: ", ["0", "1", "2", "3", "4"])
            if choice == "0":
                return
            if choice == "1":
                self._show_activity()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_heatmap()
            else:
                self._export_analysis()

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近7日暂无对战记录。")
            return
        print("近7日对战频率排行：")
        for rank, (name, count) in enumerate(ranking, start=1):
            print(f"  {rank:>2}. {name}  对局数 {count}")

    def _show_win_rate(self):
        players = self.player_manager.list_players()
        if not players:
            print("暂无玩家。")
            return
        for player in players:
            print(f"  {player.player_id}. {player.name}")
        text = read_input("请输入玩家编号: ")
        if not text.isdigit() or self.player_manager.get_player(int(text)) is None:
            print("玩家不存在。")
            return
        pid = int(text)
        print("游戏类型：1. 全部  2. 五子棋  3. 中国象棋")
        type_choice = read_menu_choice("请选择: ", ["1", "2", "3"])
        game_type = {"1": None, "2": "gomoku", "3": "xiangqi"}[type_choice]
        rate = self.analytics.get_win_rate(pid, game_type)
        print(f"总体胜率：{rate:.1%}")
        print("时间维度：1. 按周  2. 按月  0. 不统计")
        period_choice = read_menu_choice("请选择: ", ["0", "1", "2"])
        if period_choice != "0":
            period = "week" if period_choice == "1" else "month"
            by_period = self.analytics.get_win_rate_by_period(pid, period, game_type)
            print("按时间统计胜率：")
            for key, value in by_period.items():
                print(f"  {key}: {value:.1%}")
        by_level = self.analytics.get_win_rate_by_opponent_level(pid, game_type)
        print("按对手水平统计胜率：")
        if not by_level:
            print("  （暂无数据）")
        for level, value in by_level.items():
            print(f"  {level}: {value:.1%}")

    def _show_heatmap(self):
        result = self.analytics.get_opening_heatmap(
            "gomoku", opening_length=3, min_support=2, top_k=10
        )
        print(f"统计五子棋对局数：{result['sequences_count']}")
        print(result["ascii"])
        patterns = result["patterns"]
        if not patterns:
            print("暂无满足支持度阈值的高频着法序列。")
        else:
            print("高频开局着法序列：")
            for sequence, support in patterns:
                print(f"  {' -> '.join(sequence)}  （出现 {support} 次）")

    def _export_analysis(self):
        default_path = os.path.join(PROJECT_ROOT, "data", "analysis_export.csv")
        text = read_input(f"请输入导出文件路径（回车使用 {default_path}）: ")
        path = text or default_path
        try:
            written = self.analytics.export_summary_csv(path, days=7)
        except OSError as exc:
            print(f"导出失败：{exc}")
            return
        print(f"导出成功：{written}")

    # -------------------------------------------------------------- config
    def system_config(self):
        while True:
            print_title("系统配置")
            mode = self.config.display_mode
            print("1. 玩家管理")
            print(f"2. 棋盘显示样式（当前：{MODE_NAMES.get(mode, mode)}）")
            print("3. 清空全部数据")
            print("0. 返回")
            choice = read_menu_choice("请选择: ", ["0", "1", "2", "3"])
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._switch_display_mode()
            else:
                self._clear_all_data()

    def _manage_players(self):
        while True:
            players = self.player_manager.list_players()
            print("当前玩家：")
            if not players:
                print("  （暂无玩家）")
            for player in players:
                print(f"  {player.player_id}. {player.name}")
            print("1. 新建玩家")
            print("2. 删除玩家")
            print("0. 返回")
            choice = read_menu_choice("请选择: ", ["0", "1", "2"])
            if choice == "0":
                return
            if choice == "1":
                name = read_input("请输入玩家名称: ")
                player = self.player_manager.create_player(name)
                if player is None:
                    print("创建失败：名称为空、过长或已存在。")
                else:
                    print(f"已创建玩家：{player.name}（编号 {player.player_id}）")
            else:
                text = read_input("请输入要删除的玩家编号: ")
                if text.isdigit() and self.player_manager.delete_player(int(text)):
                    print("玩家已删除。")
                else:
                    print("删除失败：玩家不存在。")

    def _switch_display_mode(self):
        print("1. 紧凑模式  2. 标准模式  3. 扩展模式")
        choice = read_menu_choice("请选择: ", ["1", "2", "3"])
        mode = DISPLAY_MODES[int(choice) - 1]
        self.config.set_display_mode(mode)
        print(f"棋盘显示样式已切换为：{MODE_NAMES[mode]}")

    def _clear_all_data(self):
        if not confirm("确认清空全部数据并恢复默认设置吗？(y/n): "):
            print("已取消。")
            return
        self.db.clear_all()
        self.config.reset()
        print("全部数据已清空，系统已恢复默认状态。")
