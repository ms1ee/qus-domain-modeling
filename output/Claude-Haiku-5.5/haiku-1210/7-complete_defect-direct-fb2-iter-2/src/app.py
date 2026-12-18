"""Command line application controller: menus and flow orchestration."""

import os
import time

from data.database import DatabaseManager
from data.analytics import AnalyticsCenter
from game.player import PlayerManager
from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame
from utils.config import ConfigManager, BOARD_STYLES

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "battle.db")
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
EXPORT_PATH = os.path.join(DATA_DIR, "analysis_export.csv")

GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STATUS_NAMES = {"ongoing": "未完成", "finished": "已结束"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
MAIN_MENU = ["开始新对局", "继续对局", "查看历史数据", "数据分析中心", "退出系统"]


def _fmt_time(ts):
    if not ts:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


class App:
    def __init__(self, db_path=DB_PATH, config_path=CONFIG_PATH):
        self.config_path = config_path
        self.config = ConfigManager()
        self.config.load(config_path)
        self.db = DatabaseManager(db_path)
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)
        self.running = True
        self._closed = False

    # ----- lifecycle ------------------------------------------------------
    def run(self):
        try:
            self._show_recovery_notice()
            while self.running:
                self._print_main_menu()
                choice = self._ask_number("请选择功能编号: ", 1, len(MAIN_MENU))
                if choice == 1:
                    self._start_new_battle()
                elif choice == 2:
                    self._continue_battle()
                elif choice == 3:
                    self._view_history()
                elif choice == 4:
                    self._analysis_center()
                elif choice == 5:
                    self.running = False
                    print("感谢使用，再见！")
        except (EOFError, KeyboardInterrupt):
            print("\n检测到异常退出，未完成的对局已保存，可在下次【继续对局】中恢复。")
        finally:
            self.shutdown()

    def shutdown(self):
        if self._closed:
            return
        self._closed = True
        try:
            self.db.set_state("last_exit_time", str(int(time.time())))
        finally:
            self.config.save(self.config_path)
            self.db.close()

    def _show_recovery_notice(self):
        unfinished = self.db.list_unfinished_games()
        last_exit = self.db.get_state("last_exit_time")
        if last_exit:
            print(f"上次退出时间：{_fmt_time(int(last_exit))}")
        if unfinished:
            print(f"发现 {len(unfinished)} 场未完成的对局，可通过【继续对局】恢复。")

    def _print_main_menu(self):
        print("\n========== 棋类对战与数据统计系统 ==========")
        for idx, name in enumerate(MAIN_MENU, 1):
            print(f"{idx}. {name}")

    # ----- input helpers --------------------------------------------------
    @staticmethod
    def _ask_number(prompt, low, high):
        while True:
            text = input(prompt).strip()
            if text.isdigit() and low <= int(text) <= high:
                return int(text)
            print(f"输入错误：请输入 {low} 到 {high} 之间的数字。")

    def _pick_player(self, title, exclude=None, allow_new=True):
        while True:
            players = self.players.list_players()
            print(f"\n--- {title} ---")
            for idx, p in enumerate(players, 1):
                print(f"{idx}. {p.name} (ID {p.player_id})")
            if allow_new:
                print("n. 新建玩家")
            print("0. 返回")
            text = input("请选择: ").strip().lower()
            if text == "0":
                return None
            if allow_new and text == "n":
                name = input("请输入新玩家名称(最多12字符): ")
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称为空、超过12个字符或已存在。")
                    continue
                print(f"已创建玩家：{player.name}")
                return player
            if text.isdigit() and 1 <= int(text) <= len(players):
                player = players[int(text) - 1]
                if exclude is not None and player.player_id == exclude.player_id:
                    print("两名玩家不能相同，请重新选择。")
                    continue
                return player
            print("输入错误：请输入列表中的有效编号。")

    # ----- start new battle -----------------------------------------------
    def _start_new_battle(self):
        print("\n--- 开始新对局 ---")
        print("1. 五子棋")
        print("2. 中国象棋")
        print("3. 系统配置")
        print("0. 返回")
        choice = self._ask_number("请选择: ", 0, 3)
        if choice == 0:
            return
        if choice == 3:
            self._system_config()
            return
        game_type = "gomoku" if choice == 1 else "xiangqi"
        first_label = "黑方(先手)" if game_type == "gomoku" else "红方(先手)"
        second_label = "白方(后手)" if game_type == "gomoku" else "黑方(后手)"
        player1 = self._pick_player(f"选择{first_label}玩家")
        if player1 is None:
            return
        player2 = self._pick_player(f"选择{second_label}玩家", exclude=player1)
        if player2 is None:
            return
        if game_type == "gomoku":
            game = GomokuGame(player1, player2, self.db, self.config)
        else:
            game = XiangqiGame(player1, player2, self.db, self.config)
        game.play()

    # ----- continue battle ------------------------------------------------
    def _continue_battle(self):
        rows = self.db.list_unfinished_games()
        if not rows:
            print("当前没有未完成的对局。")
            return
        print("\n--- 未完成的对局 ---")
        for idx, g in enumerate(rows, 1):
            print(f"{idx}. [{g['game_id']}] {GAME_NAMES.get(g['game_type'], g['game_type'])} | "
                  f"{g['player1_name']} vs {g['player2_name']} | "
                  f"开始: {_fmt_time(g['start_time'])}")
        print("0. 返回")
        choice = self._ask_number("请选择要继续的对局: ", 0, len(rows))
        if choice == 0:
            return
        row = rows[choice - 1]
        player1 = self.players.get_player(row["player1_id"])
        player2 = self.players.get_player(row["player2_id"])
        if player1 is None or player2 is None:
            print("该对局的玩家已被删除，无法恢复。")
            return
        moves = self.db.load_cache(row["game_id"])
        try:
            if row["game_type"] == "gomoku":
                game = GomokuGame(player1, player2, self.db, self.config)
            else:
                game = XiangqiGame(player1, player2, self.db, self.config)
            print(f"已恢复对局 {row['game_id']}，共 {len(moves)} 步。")
            if row["game_type"] == "gomoku":
                game.resume(row["game_id"], moves, row["start_time"])
            else:
                game.resume(row["game_id"], moves, row["start_time"])
        except ValueError as exc:
            print(f"对局数据损坏，无法恢复：{exc}")
            return
        game.play()

    # ----- history --------------------------------------------------------
    def _view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        print("\n========== 历史对局 ==========")
        for g in games:
            winner = g["winner_name"] or ("无(平局)" if g["status"] == "finished" else "-")
            print("-" * 80)
            print(f"编号: {g['game_id']}  类型: {GAME_NAMES.get(g['game_type'], g['game_type'])}  "
                  f"状态: {STATUS_NAMES.get(g['status'], g['status'])}")
            print(f"玩家: {g['player1_name']} vs {g['player2_name']}  胜者: {winner}")
            print(f"开始: {_fmt_time(g['start_time'])}  结束: {_fmt_time(g['end_time'])}  "
                  f"总步数: {g['total_moves']}  结束原因: {g['end_reason'] or '-'}")
            print(f"步序: {g['move_sequence'] or '无'}")
        print("-" * 80)

    # ----- analysis center ------------------------------------------------
    def _analysis_center(self):
        while True:
            print("\n========== 数据分析中心 ==========")
            print("1. 玩家活跃度排行(滑动窗口)")
            print("2. 胜率统计")
            print("3. 开局热力图与高频走法序列")
            print("4. 导出分析结果(CSV)")
            print("0. 返回")
            choice = self._ask_number("请选择: ", 0, 4)
            if choice == 0:
                return
            if choice == 1:
                self._activity_report()
            elif choice == 2:
                self._win_rate_report()
            elif choice == 3:
                self._opening_report()
            elif choice == 4:
                os.makedirs(DATA_DIR, exist_ok=True)
                path = self.analytics.export_csv(EXPORT_PATH)
                print(f"分析结果已导出：{path}")

    def _activity_report(self):
        ranking = self.analytics.get_activity_ranking(7)
        print("\n--- 最近7天对局频次排行 ---")
        if not ranking:
            print("最近7天没有对局记录。")
            return
        for idx, (name, count) in enumerate(ranking, 1):
            print(f"{idx}. {name}: {count} 场")

    def _win_rate_report(self):
        player = self._pick_player("选择玩家", allow_new=False)
        if player is None:
            return
        print("1. 全部  2. 五子棋  3. 中国象棋")
        choice = self._ask_number("请选择对局类型: ", 1, 3)
        game_type = {1: None, 2: "gomoku", 3: "xiangqi"}[choice]
        print(f"总胜率：{self.analytics.get_win_rate(player.player_id, game_type):.2%}")
        weekly = self.analytics.get_win_rate_by_period(player.player_id, "weekly", game_type)
        monthly = self.analytics.get_win_rate_by_period(player.player_id, "monthly", game_type)
        print("按周胜率：" + (", ".join(f"{k}={v:.2%}" for k, v in weekly.items()) or "无数据"))
        print("按月胜率：" + (", ".join(f"{k}={v:.2%}" for k, v in monthly.items()) or "无数据"))
        levels = self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type)
        level_names = {"strong": "强(>=60%)", "medium": "中(>=40%)", "weak": "弱(<40%)"}
        print("按对手水平胜率：" + (", ".join(
            f"{level_names.get(k, k)}={v:.2%}" for k, v in levels.items()) or "无数据"))

    def _opening_report(self):
        grid = self.analytics.get_opening_heatmap(10)
        print()
        print(self.analytics.render_heatmap(grid))
        sequences = self.analytics.mine_frequent_sequences()
        print("\n高频开局走法序列（PrefixSpan）：")
        if not sequences:
            print("暂无满足最小支持度的序列。")
        for seq, support in sequences:
            print(f"  {' -> '.join(seq)}  (出现 {support} 场)")

    # ----- system config --------------------------------------------------
    def _system_config(self):
        while True:
            print("\n========== 系统配置 ==========")
            print("1. 玩家管理")
            print("2. 棋盘显示风格")
            print("3. 清空所有数据")
            print("0. 返回")
            choice = self._ask_number("请选择: ", 0, 3)
            if choice == 0:
                return
            if choice == 1:
                self._manage_players()
            elif choice == 2:
                self._choose_board_style()
            elif choice == 3:
                self._clear_all_data()

    def _manage_players(self):
        while True:
            players = self.players.list_players()
            print("\n--- 玩家管理 ---")
            for idx, p in enumerate(players, 1):
                print(f"{idx}. {p.name} (ID {p.player_id})")
            if not players:
                print("(暂无玩家)")
            print("1. 新建玩家  2. 删除玩家  0. 返回")
            choice = self._ask_number("请选择: ", 0, 2)
            if choice == 0:
                return
            if choice == 1:
                name = input("请输入玩家名称(最多12字符): ")
                player = self.players.create_player(name)
                print("创建成功。" if player else "创建失败：名称为空、超过12个字符或已存在。")
            elif choice == 2:
                if not players:
                    print("没有可删除的玩家。")
                    continue
                idx = self._ask_number("请输入要删除的玩家编号(0取消): ", 0, len(players))
                if idx == 0:
                    continue
                target = players[idx - 1]
                ok = self.players.delete_player(target.player_id)
                print(f"已删除玩家 {target.name}。" if ok else "删除失败。")

    def _choose_board_style(self):
        current = self.config.get_board_style()
        print(f"\n当前棋盘风格：{STYLE_NAMES.get(current, current)}")
        print("1. 紧凑  2. 标准  3. 扩展  0. 返回")
        choice = self._ask_number("请选择: ", 0, 3)
        if choice == 0:
            return
        style = ["compact", "standard", "expanded"][choice - 1]
        if self.config.set_board_style(style) and style in BOARD_STYLES:
            self.config.save(self.config_path)
            print(f"棋盘风格已切换为：{STYLE_NAMES[style]}")

    def _clear_all_data(self):
        print("警告：此操作将清空所有玩家、对局与日志数据，并恢复默认配置。")
        text = input("请输入 YES 确认清空: ").strip()
        if text != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset_to_default()
        self.config.save(self.config_path)
        print("所有数据已清空，系统已恢复默认状态。")
