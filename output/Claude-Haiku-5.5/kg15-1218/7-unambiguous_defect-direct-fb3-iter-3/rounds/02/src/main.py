"""Command line entry point: menu, battle flows, statistics and system configuration."""

import os
import sys
import time

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from data.database import DatabaseManager  # noqa: E402
from data.analytics import AnalyticsCenter  # noqa: E402
from game.player import PlayerManager  # noqa: E402
from game.gomoku import GomokuGame  # noqa: E402
from game.xiangqi import XiangqiGame  # noqa: E402
from utils.config import ConfigManager, VALID_BOARD_STYLES  # noqa: E402

PROJECT_ROOT = os.path.dirname(_SRC_DIR)
DB_PATH = os.path.join(PROJECT_ROOT, "runtime_data", "battle.db")
EXPORT_PATH = os.path.join(PROJECT_ROOT, "runtime_data", "analysis_export.csv")
MAX_PLAYER_LIMIT_TEXT = "20"
GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_CHOICES = {"1": "compact", "2": "standard", "3": "expanded"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


def ask_int(prompt, low, high):
    while True:
        raw = input(prompt).strip()
        if raw.isdigit() and low <= int(raw) <= high:
            return int(raw)
        print(f"输入错误：请输入 {low}-{high} 之间的数字。")


def fmt_time(ts):
    if not ts:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


class App:
    def __init__(self, db, config):
        self.db = db
        self.config = config
        self.player_mgr = PlayerManager(db)
        self.analytics = AnalyticsCenter(db)

    # ----- main menu ------------------------------------------------------
    def run(self):
        self._report_unfinished()
        while True:
            self._print_menu()
            choice = input("请输入功能编号: ").strip().upper()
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
                return
            elif choice == "C":
                self.system_config()
            else:
                print("输入错误：请输入 1-5 之间的数字（输入 C 进入系统配置）。")

    @staticmethod
    def _print_menu():
        print("\n========== 棋类对战与数据统计系统 ==========")
        print("1. 开始新对局")
        print("2. 继续对局")
        print("3. 查看历史数据")
        print("4. 数据分析中心")
        print("5. 退出系统")
        print("C. 系统配置")
        print("=" * 44)

    def _report_unfinished(self):
        count = len(self.db.get_ongoing_games())
        if count:
            print(f"检测到 {count} 局未完成的对局，可通过“继续对局”恢复。")

    # ----- players --------------------------------------------------------
    def _create_player_interactive(self):
        name = input("请输入新玩家名称(最多12字符): ")
        player = self.player_mgr.create_player(name)
        if player is None:
            print(f"创建失败：名称为空、名称重复、超过长度或玩家数量已达上限({MAX_PLAYER_LIMIT_TEXT})。")
        else:
            print(f"玩家“{player.name}”创建成功，编号 {player.player_id}。")
        return player

    def choose_player(self, title, exclude=None):
        while True:
            players = self.player_mgr.list_players()
            print(title)
            if not players:
                print("  (暂无玩家)")
            for p in players:
                print(f"  [{p.player_id}] {p.name}")
            raw = input("输入玩家编号选择，或输入 N 新建玩家: ").strip().upper()
            if raw == "N":
                player = self._create_player_interactive()
                if player is None:
                    continue
                if exclude is not None and player.player_id == exclude.player_id:
                    print("错误：两名玩家不能相同。")
                    continue
                return player
            if raw.isdigit():
                player = self.player_mgr.get_player(int(raw))
                if player is None:
                    print("错误：玩家编号不存在。")
                elif exclude is not None and player.player_id == exclude.player_id:
                    print("错误：两名玩家不能相同。")
                else:
                    return player
            else:
                print("输入错误，请重新输入。")

    # ----- battles --------------------------------------------------------
    def _run_game(self, game):
        result = game.play()
        if result == "finished":
            print("对局已结束，数据已保存。")
        else:
            print("对局已暂停并保存，可通过“继续对局”恢复。")

    def start_new_battle(self):
        print("请选择对局类型: 1. 五子棋  2. 中国象棋  0. 返回")
        choice = ask_int("请输入编号: ", 0, 2)
        if choice == 0:
            return
        game_type = "gomoku" if choice == 1 else "xiangqi"
        player1 = self.choose_player("选择先手玩家（黑方/红方）:")
        player2 = self.choose_player("选择后手玩家（白方/黑方）:", exclude=player1)
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        self._run_game(game)

    def continue_battle(self):
        rows = self.db.get_ongoing_games()
        if not rows:
            print("当前没有未完成的对局。")
            return
        print("未完成的对局:")
        for index, row in enumerate(rows, 1):
            print(f"{index}. 对局#{row['game_id']} [{GAME_NAMES[row['game_type']]}] "
                  f"{row['player1_name']} vs {row['player2_name']} "
                  f"已走{row['total_moves']}步 开始于 {fmt_time(row['start_time'])}")
        print("0. 返回")
        index = ask_int("请选择要继续的对局编号: ", 0, len(rows))
        if index == 0:
            return
        row = rows[index - 1]
        player1 = self.player_mgr.get_player(row["player1_id"])
        player2 = self.player_mgr.get_player(row["player2_id"])
        if player1 is None or player2 is None:
            print("无法恢复：对局中的玩家已被删除。")
            return
        game = GAME_CLASSES[row["game_type"]](player1, player2, self.db, self.config)
        tokens = row["move_sequence"].split()
        try:
            game.restore_from_record(row["game_id"], row["start_time"], tokens)
        except ValueError as exc:
            print(f"恢复失败: {exc}")
            return
        print(f"已恢复对局，共 {len(tokens)} 步。")
        if game.finished:
            game._finish_record()
            print("该对局在恢复过程中已结束，结果已保存。")
            return
        self._run_game(game)

    # ----- history --------------------------------------------------------
    def view_history(self):
        rows = self.db.get_all_games()
        if not rows:
            print("暂无历史对局记录。")
            return
        for row in rows:
            winner = row["winner_name"] or ("平局" if row["result"] == "draw" else "-")
            key_moves = " ".join(row["move_sequence"].split()[:10]) or "-"
            print("-" * 72)
            print(f"对局编号: {row['game_id']}    类型: {GAME_NAMES.get(row['game_type'], row['game_type'])}")
            print(f"玩家: {row['player1_name']} vs {row['player2_name']}")
            print(f"开始: {fmt_time(row['start_time'])}    结束: {fmt_time(row['end_time'])}")
            print(f"总步数: {row['total_moves']}    胜者: {winner}    结果: {row['result'] or '-'}")
            print(f"状态: {row['status']}    关键走法(前10步): {key_moves}")
        print("-" * 72)
        print(f"共 {len(rows)} 条记录。")

    # ----- analysis -------------------------------------------------------
    def analysis_center(self):
        while True:
            print("\n----- 数据分析中心 -----")
            print("1. 玩家活跃度排名（近7天）")
            print("2. 胜率统计")
            print("3. 开局模式与热力图")
            print("4. 导出分析结果为CSV")
            print("0. 返回主菜单")
            choice = ask_int("请输入编号: ", 0, 4)
            if choice == 0:
                return
            if choice == 1:
                self._show_ranking()
            elif choice == 2:
                self._show_win_rate()
            elif choice == 3:
                self._show_openings()
            elif choice == 4:
                self._export_csv()

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近7天内暂无对局数据。")
            return
        print(f"{'名次':<6}{'玩家':<16}{'对局次数':>8}")
        for index, (name, count) in enumerate(ranking, 1):
            print(f"{index:<6}{name:<16}{count:>8}")

    def _show_win_rate(self):
        raw = input("请输入玩家编号: ").strip()
        if not raw.isdigit():
            print("错误：玩家编号必须是数字。")
            return
        player = self.player_mgr.get_player(int(raw))
        if player is None:
            print("错误：玩家编号不存在。")
            return
        print("类型: 0. 全部  1. 五子棋  2. 中国象棋")
        choice = ask_int("请输入编号: ", 0, 2)
        game_type = {0: None, 1: "gomoku", 2: "xiangqi"}[choice]
        rate = self.analytics.get_win_rate(player.player_id, game_type)
        print(f"{player.name} 胜率: {rate * 100:.2f}%")
        for period in ("weekly", "monthly"):
            print(f"-- 按{'周' if period == 'weekly' else '月'}统计 --")
            data = self.analytics.get_win_rate_by_period(player.player_id, period)
            if not data:
                print("  暂无数据")
            for label, value in data.items():
                print(f"  {label}: {value * 100:.2f}%")
        print("-- 按对手等级统计 --")
        level_names = {"novice": "新手", "intermediate": "进阶", "expert": "高手"}
        data = self.analytics.get_win_rate_by_opponent_level(player.player_id)
        if not data:
            print("  暂无数据")
        for level, value in data.items():
            print(f"  对手{level_names.get(level, level)}: {value * 100:.2f}%")

    def _show_openings(self):
        patterns = self.analytics.get_opening_sequences(min_support=2, max_len=4, first_n=10)
        print("高频开局走法模式(前10步, 支持度>=2):")
        if not patterns:
            print("  暂无满足条件的模式。")
        for pattern, support in patterns[:15]:
            print(f"  {' -> '.join(pattern):<24} 支持度: {support}")
        matrix = self.analytics.get_opening_heatmap(first_n=10)
        print()
        print(AnalyticsCenter.render_heatmap(matrix))

    def _export_csv(self):
        path = input(f"请输入导出路径(回车默认 {EXPORT_PATH}): ").strip() or EXPORT_PATH
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            self.analytics.export_csv(path, days=7)
            print(f"分析结果已导出: {path}")
        except OSError as exc:
            print(f"导出失败: {exc}")

    # ----- system configuration -------------------------------------------
    def system_config(self):
        while True:
            print("\n----- 系统配置 -----")
            print("1. 玩家管理")
            print("2. 棋盘显示样式")
            print("3. 清空所有数据")
            print("0. 返回主菜单")
            choice = ask_int("请输入编号: ", 0, 3)
            if choice == 0:
                return
            if choice == 1:
                self._manage_players()
            elif choice == 2:
                self._switch_style()
            elif choice == 3:
                self._clear_all()

    def _manage_players(self):
        while True:
            print("\n-- 玩家管理 --")
            print("1. 查看玩家  2. 新建玩家  3. 删除玩家  0. 返回")
            choice = ask_int("请输入编号: ", 0, 3)
            if choice == 0:
                return
            if choice == 1:
                players = self.player_mgr.list_players()
                if not players:
                    print("暂无玩家。")
                for p in players:
                    print(f"  [{p.player_id}] {p.name}")
            elif choice == 2:
                self._create_player_interactive()
            elif choice == 3:
                raw = input("请输入要删除的玩家编号: ").strip()
                if not raw.isdigit():
                    print("错误：玩家编号必须是数字。")
                    continue
                if self.player_mgr.delete_player(int(raw)):
                    print("玩家已删除。")
                else:
                    print("删除失败：玩家不存在或正在参与未完成的对局。")

    def _switch_style(self):
        current = self.config.get_board_style()
        print(f"当前样式: {STYLE_NAMES.get(current, current)}")
        print("1. 紧凑  2. 标准  3. 扩展  0. 返回")
        choice = ask_int("请选择样式: ", 0, 3)
        if choice == 0:
            return
        style = STYLE_CHOICES[str(choice)]
        if self.config.set_board_style(style):
            print(f"棋盘样式已切换为: {STYLE_NAMES[style]}")

    def _clear_all(self):
        confirm = input("此操作将清空所有对局与玩家数据并恢复默认设置，输入 YES 确认: ").strip()
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        print("所有数据已清空，系统已恢复默认状态。")


def main():
    db = DatabaseManager(DB_PATH)
    config = ConfigManager()
    app = App(db, config)
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已中断，未完成的对局已保存。")
    finally:
        db.close()


if __name__ == "__main__":
    main()
