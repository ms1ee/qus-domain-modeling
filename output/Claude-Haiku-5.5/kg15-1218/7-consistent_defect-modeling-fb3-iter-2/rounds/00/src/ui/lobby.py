"""Game lobby, menus and interaction flows."""
import os
import time

from data.analytics import AnalyticsCenter  # noqa: F401  (documented dependency)
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import DISPLAY_STYLE_NAMES, DISPLAY_STYLES

MENU_OPTIONS = ["开始新对战", "继续对战", "查看历史数据", "数据分析中心", "退出系统"]
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STATUS_NAMES = {"in_progress": "进行中", "finished": "已结束", "draw": "和棋", "suspended": "已暂停"}
EXPORT_DIR = "boardgame_data"


def fmt_time(timestamp):
    if timestamp is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))


class GameLobby:
    def __init__(self, db_manager, config_manager, player_manager, analytics_center):
        self.db = db_manager
        self.config = config_manager
        self.player_manager = player_manager
        self.analytics = analytics_center
        self.menu_options = list(MENU_OPTIONS)
        self.last_exit_time = config_manager.last_exit_time

    # ---------------- input helpers ----------------
    @staticmethod
    def _input(prompt):
        return input(prompt).strip()

    def _read_choice(self, prompt, valid):
        while True:
            text = self._input(prompt)
            if text in valid:
                return text
            print("输入无效，请输入有效的选项编号。")

    @staticmethod
    def _game_class(game_type):
        return GomokuGame if game_type == "gomoku" else XiangqiGame

    # ---------------- main loop ----------------
    def run(self):
        self._print_startup_notice()
        try:
            while True:
                self._print_main_menu()
                choice = self._read_choice("请输入选项编号(1-5)，输入 c 进入系统配置: ",
                                           {"1", "2", "3", "4", "5", "c", "C"})
                if choice == "1":
                    self._start_new_battle()
                elif choice == "2":
                    self._continue_battle()
                elif choice == "3":
                    self._view_history()
                elif choice == "4":
                    self._analysis_center()
                elif choice == "5":
                    self._exit_system()
                    return
                elif choice.lower() == "c":
                    self._system_config()
        except EOFError:
            self._exit_system()

    def _print_startup_notice(self):
        print("\n欢迎使用棋类对战与数据统计系统！")
        if self.last_exit_time:
            print(f"上次退出时间: {fmt_time(self.last_exit_time)}")
        unfinished = self.db.get_unfinished_games()
        if unfinished:
            print(f"检测到 {len(unfinished)} 场未完成的对战，可通过“继续对战”恢复。")

    def _print_main_menu(self):
        print("\n============ 主菜单 ============")
        for index, option in enumerate(self.menu_options, 1):
            print(f"{index}. {option}")
        print("=================================")

    def _exit_system(self):
        self.config.set_last_exit_time(time.time())
        self.config.save()
        print("感谢使用，再见！")

    # ---------------- battles ----------------
    def _select_player(self, title, exclude_id=None):
        while True:
            players = self.player_manager.list_players()
            quick = players[:self.config.max_player_profiles]
            print(f"\n{title}")
            if quick:
                for index, player in enumerate(quick, 1):
                    print(f"{index}. {player.name} (ID: {player.player_id}, 等级 {player.level})")
            else:
                print("（暂无玩家档案）")
            print("n. 新建玩家    0. 返回    或直接输入玩家ID")
            text = self._input("请选择: ")
            if text == "0":
                return None
            if text.lower() == "n":
                name = self._input("请输入玩家名称(1-20字符): ")
                candidate = self.player_manager.create_player(name)
                if candidate is None:
                    print("玩家名称无效，请重新输入。")
                    continue
                print(f"已创建玩家 {candidate.name}，ID: {candidate.player_id}")
            elif text.isdigit() and 1 <= int(text) <= len(quick):
                candidate = quick[int(text) - 1]
            else:
                candidate = self.player_manager.get_player(text)
                if candidate is None:
                    print("未找到该玩家ID，请重新选择。")
                    continue
            if exclude_id and candidate.player_id == exclude_id:
                print("同一玩家不能同时参与对局，请重新选择。")
                continue
            return candidate

    def _start_new_battle(self):
        print("\n选择对战类型: 1. 五子棋  2. 中国象棋  0. 返回")
        choice = self._read_choice("请选择: ", {"0", "1", "2"})
        if choice == "0":
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"
        first = self._select_player("选择先手玩家(五子棋黑子 / 象棋红方)")
        if first is None:
            return
        second = self._select_player("选择后手玩家(五子棋白子 / 象棋黑方)", exclude_id=first.player_id)
        if second is None:
            return
        game = self._game_class(game_type)(first, second, self.db, self.config)
        game.run()
        self._after_battle(game, game_type)

    def _continue_battle(self):
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            print("没有未完成的对战。")
            return
        print("\n未完成的对战:")
        for index, row in enumerate(unfinished, 1):
            p1 = self.player_manager.get_player(row["player1_id"])
            p2 = self.player_manager.get_player(row["player2_id"])
            names = f"{p1.name if p1 else row['player1_id']} vs {p2.name if p2 else row['player2_id']}"
            print(f"{index}. [{row['game_id']}] {GAME_NAMES.get(row['game_type'], row['game_type'])} "
                  f"{names} 开始于 {fmt_time(row['start_time'])}")
        print("0. 返回")
        valid = {"0"} | {str(i) for i in range(1, len(unfinished) + 1)}
        choice = self._read_choice("请选择要继续的对战: ", valid)
        if choice == "0":
            return
        row = unfinished[int(choice) - 1]
        p1 = self.player_manager.get_player(row["player1_id"])
        p2 = self.player_manager.get_player(row["player2_id"])
        if p1 is None or p2 is None:
            print("对战玩家信息缺失，无法继续该对局。")
            return
        moves = self.db.get_moves(row["game_id"])
        game = self._game_class(row["game_type"])(p1, p2, self.db, self.config)
        game.run(game_id=row["game_id"], resume_moves=moves)
        self._after_battle(game, row["game_type"])

    def _after_battle(self, game, game_type):
        if game.status == "suspended":
            print("对局已保存，可通过“继续对战”恢复。")
            return
        if game.winner is not None:
            print(f"对局结束，胜者：{game.winner.name}")
            self.player_manager.refresh_level(game.winner.player_id)
        else:
            print("对局结束，和棋。")

    # ---------------- history ----------------
    def _view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对战记录。")
            return
        names = {p["player_id"]: p["name"] for p in self.db.get_players()}
        print("\n================ 历史对战记录 ================")
        for row in games:
            winner = names.get(row["winner_id"], "-") if row["winner_id"] else "-"
            status = STATUS_NAMES.get(row["status"], row["status"])
            print(f"编号: {row['game_id']} | 类型: {GAME_NAMES.get(row['game_type'], row['game_type'])} | "
                  f"对阵: {names.get(row['player1_id'], row['player1_id'])} vs "
                  f"{names.get(row['player2_id'], row['player2_id'])}")
            print(f"    开始: {fmt_time(row['start_time'])} | 结束: {fmt_time(row['end_time'])} | "
                  f"总步数: {row['total_moves']} | 胜者: {winner} | 状态: {status}")
            print(f"    关键走法: {row['move_sequence'] or '-'}")
        print("==============================================")

    # ---------------- analysis center ----------------
    def _choose_game_type(self):
        print("游戏类型: 0. 全部  1. 五子棋  2. 中国象棋")
        choice = self._read_choice("请选择: ", {"0", "1", "2"})
        return {"0": None, "1": "gomoku", "2": "xiangqi"}[choice]

    def _analysis_center(self):
        while True:
            print("\n============ 数据分析中心 ============")
            print("1. 七日对战频次排行")
            print("2. 胜率统计")
            print("3. 高频走法序列 (SPMF风格挖掘)")
            print("4. 开局热力图")
            print("5. 导出分析结果(CSV)")
            print("0. 返回")
            choice = self._read_choice("请选择: ", {"0", "1", "2", "3", "4", "5"})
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
                self._export()

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        print("\n七日对战频次排行:")
        if not ranking:
            print("最近7天暂无对战记录。")
        for rank, (name, count) in enumerate(ranking, 1):
            print(f"第{rank}名: {name} - {count} 场")

    def _show_win_rate(self):
        game_type = self._choose_game_type()
        print("统计周期: 1. 每周  2. 每月")
        period = "weekly" if self._read_choice("请选择: ", {"1", "2"}) == "1" else "monthly"
        print(f"\n按{'周' if period == 'weekly' else '月'}统计胜率:")
        for name, label, games, wins, rate in self.analytics.get_win_rate_by_period(game_type, period):
            print(f"{label} {name}: {wins}/{games} 胜率 {rate:.2%}")
        print("\n按对手等级统计胜率:")
        for name, level, games, wins, rate in self.analytics.get_win_rate_by_opponent_level(game_type):
            print(f"{name} 对阵等级{level}: {wins}/{games} 胜率 {rate:.2%}")

    def _show_sequences(self):
        game_type = self._choose_game_type()
        patterns = self.analytics.get_frequent_sequences(game_type)
        print("\n高频走法序列 (开局前8手内的连续子序列):")
        if not patterns:
            print("暂无满足条件的高频序列。")
        for pattern, support in patterns:
            print(f"{pattern}  (支持度: {support})")

    def _show_heatmap(self):
        print("选择热力图类型: 1. 五子棋  2. 中国象棋")
        game_type = "gomoku" if self._read_choice("请选择: ", {"1", "2"}) == "1" else "xiangqi"
        print(self.analytics.get_opening_heatmap(game_type))

    def _export(self):
        print("导出内容: 1. 七日活跃排行  2. 月胜率  3. 高频走法序列")
        section = {"1": "activity", "2": "winrate", "3": "sequences"}[
            self._read_choice("请选择: ", {"1", "2", "3"})]
        game_type = self._choose_game_type() if section != "activity" else None
        default = os.path.join(EXPORT_DIR, f"export_{section}.csv")
        path = self._input(f"请输入导出路径(默认 {default}): ") or default
        try:
            written = self.analytics.export_analysis(path, section, game_type)
            print(f"已导出到: {written}")
        except (OSError, ValueError) as exc:
            print(f"导出失败: {exc}")

    # ---------------- system configuration ----------------
    def _system_config(self):
        while True:
            print("\n============ 系统配置 ============")
            print("1. 玩家管理")
            print("2. 切换棋盘显示样式")
            print("3. 清空所有数据")
            print("0. 返回")
            choice = self._read_choice("请选择: ", {"0", "1", "2", "3"})
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._switch_style()
            elif choice == "3":
                self._clear_all()

    def _manage_players(self):
        while True:
            players = self.player_manager.list_players()
            print(f"\n玩家档案 ({len(players)} 个，快速选择列表上限 {self.config.max_player_profiles}):")
            for player in players:
                print(f"- {player.name} (ID: {player.player_id}, 等级 {player.level})")
            print("1. 新建玩家  2. 删除玩家  0. 返回")
            choice = self._read_choice("请选择: ", {"0", "1", "2"})
            if choice == "0":
                return
            if choice == "1":
                name = self._input("请输入玩家名称(1-20字符): ")
                player = self.player_manager.create_player(name)
                print(f"已创建玩家 {player.name}，ID: {player.player_id}" if player else "玩家名称无效。")
            else:
                pid = self._input("请输入要删除的玩家ID: ")
                if self.player_manager.delete_player(pid):
                    print("玩家已删除。")
                else:
                    print("未找到该玩家ID。")

    def _switch_style(self):
        current = DISPLAY_STYLE_NAMES.get(self.config.board_display_style)
        print(f"当前棋盘样式: {current}")
        print("1. 紧凑  2. 标准  3. 展开  0. 返回")
        choice = self._read_choice("请选择: ", {"0", "1", "2", "3"})
        if choice == "0":
            return
        style = DISPLAY_STYLES[int(choice) - 1]
        self.config.set_board_display_style(style)
        self.config.save()
        print(f"棋盘样式已切换为: {DISPLAY_STYLE_NAMES[style]}")

    def _clear_all(self):
        confirm = self._input("此操作将清空所有数据，输入 YES 确认: ")
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        self.config.save()
        self.last_exit_time = None
        print("所有数据已清空，系统已恢复默认状态。")
