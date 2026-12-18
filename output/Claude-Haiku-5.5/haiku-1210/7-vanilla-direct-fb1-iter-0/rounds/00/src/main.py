"""Command line entry point: game lobby, system configuration and menus."""
import os
import sys
import time

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from data.database import DatabaseManager, split_moves  # noqa: E402
from data.analytics import AnalyticsCenter  # noqa: E402
from game.player import PlayerManager  # noqa: E402
from game.gomoku import GomokuGame  # noqa: E402
from game.xiangqi import XiangqiGame  # noqa: E402
from utils.config import ConfigManager, BOARD_STYLES  # noqa: E402

DB_FILE_NAME = "boardgame.db"
GAME_TYPE_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}


def fmt_time(ts):
    if not ts:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


def print_table(headers, rows):
    widths = [len(str(h)) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(str(cell)))
    print("  ".join(str(h).ljust(widths[i]) for i, h in enumerate(headers)))
    print("  ".join("-" * w for w in widths))
    for row in rows:
        print("  ".join(str(c).ljust(widths[i]) for i, c in enumerate(row)))


def read_choice(prompt, options):
    while True:
        raw = input(prompt).strip()
        if raw in options:
            return raw
        print(f"输入无效，请输入 {' / '.join(options)} 中的数字。")


class App:
    def __init__(self, db_path=None):
        self.config = ConfigManager()
        self.db = DatabaseManager(db_path or os.path.join(os.getcwd(), DB_FILE_NAME))
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)
        self.running = True

    # ----- lobby -----
    def run(self):
        print("\n欢迎使用命令行棋类对战与数据统计系统")
        self._report_unfinished()
        while self.running:
            self._print_menu()
            choice = read_choice("请选择功能 [1-5]（输入 c 进入系统配置）: ",
                                 ("1", "2", "3", "4", "5", "c", "C"))
            if choice == "1":
                self.start_new_battle()
            elif choice == "2":
                self.continue_battle()
            elif choice == "3":
                self.view_history()
            elif choice == "4":
                self.analysis_center()
            elif choice == "5":
                self.running = False
            else:
                self.system_config()
        self.db.close()
        print("感谢使用，再见！")

    def _print_menu(self):
        print("\n========== 主菜单 ==========")
        print("1. 开始新对局 (Start New Battle)")
        print("2. 继续对局 (Continue Battle)")
        print("3. 查看历史数据 (View Historical Data)")
        print("4. 数据分析中心 (Data Analysis Center)")
        print("5. 退出系统 (Exit System)")
        print("c. 系统配置 (System Configuration)")

    def _report_unfinished(self):
        unfinished = self.db.get_unfinished_games()
        if unfinished:
            print(f"检测到 {len(unfinished)} 场未完成的对局，可在【继续对局】中恢复。")

    # ----- helpers -----
    def _pick_game_type(self):
        print("\n请选择游戏类型: 1. 五子棋  2. 中国象棋  0. 返回")
        choice = read_choice("请输入序号: ", ("0", "1", "2"))
        return {"1": "gomoku", "2": "xiangqi"}.get(choice)

    def _pick_player(self, title, exclude_id=None):
        candidates = [p for p in self.players.list_players() if p.player_id != exclude_id]
        print(f"\n{title}")
        for i, p in enumerate(candidates, 1):
            print(f"  {i}. {p.name} (ID {p.player_id})")
        print("  0. 返回")
        while True:
            raw = input("请输入序号: ").strip()
            if raw == "0":
                return None
            if raw.isdigit() and 1 <= int(raw) <= len(candidates):
                return candidates[int(raw) - 1]
            print("输入无效，请输入列表中的序号。")

    def _create_game(self, game_type, p1, p2):
        cls = GomokuGame if game_type == "gomoku" else XiangqiGame
        return cls(p1, p2, self.db, self.config)

    # ----- 1. new battle -----
    def start_new_battle(self):
        game_type = self._pick_game_type()
        if game_type is None:
            return
        if len(self.players.list_players()) < 2:
            print("至少需要两名选手，请先在系统配置中创建选手。")
            return
        p1 = self._pick_player("选择选手1（五子棋为黑方，象棋为红方）")
        if p1 is None:
            return
        p2 = self._pick_player("选择选手2", exclude_id=p1.player_id)
        if p2 is None:
            return
        game = self._create_game(game_type, p1, p2)
        result = game.play()
        self._after_play(result)

    def _after_play(self, result):
        if result == "finished":
            print("对局结束，结果已保存。")
        else:
            print("对局已保存，可在【继续对局】中恢复。")

    # ----- 2. continue battle -----
    def continue_battle(self):
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            print("当前没有未完成的对局。")
            return
        names = {p.player_id: p.name for p in self.players.list_players()}
        rows = []
        for i, g in enumerate(unfinished, 1):
            rows.append((i, g["game_id"], GAME_TYPE_NAMES.get(g["game_type"], g["game_type"]),
                         names.get(g["player1_id"], "?"), names.get(g["player2_id"], "?"),
                         fmt_time(g["start_time"]), g["total_moves"]))
        print_table(["序号", "对局ID", "类型", "选手1", "选手2", "开始时间", "已走步数"], rows)
        print("  0. 返回")
        while True:
            raw = input("请选择要继续的对局序号: ").strip()
            if raw == "0":
                return
            if raw.isdigit() and 1 <= int(raw) <= len(unfinished):
                record = unfinished[int(raw) - 1]
                break
            print("输入无效，请输入列表中的序号。")

        p1 = self.players.get_player(record["player1_id"])
        p2 = self.players.get_player(record["player2_id"])
        if p1 is None or p2 is None:
            print("无法恢复对局：选手信息已被删除。")
            return
        game = self._create_game(record["game_type"], p1, p2)
        game.game_id = record["game_id"]
        game.start_time = record["start_time"]
        if not game.restore_from_moves(split_moves(record["move_sequence"])):
            print("数据恢复失败：存档走法无效。")
            return
        print("对局数据已恢复。")
        result = game.play(resume=True)
        self._after_play(result)

    # ----- 3. history -----
    def view_history(self):
        games = self.db.query_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = {p.player_id: p.name for p in self.players.list_players()}
        rows = []
        for g in games:
            winner = names.get(g["winner_id"], "-") if g["winner_id"] is not None else "-"
            rows.append((
                g["game_id"], GAME_TYPE_NAMES.get(g["game_type"], g["game_type"]),
                names.get(g["player1_id"], "?"), names.get(g["player2_id"], "?"),
                fmt_time(g["start_time"]), fmt_time(g["end_time"]),
                g["total_moves"], winner, g["status"],
            ))
        print_table(["对局ID", "类型", "选手1", "选手2", "开始时间", "结束时间",
                     "总步数", "胜者", "状态"], rows)

    # ----- 4. analysis center -----
    def analysis_center(self):
        while True:
            print("\n========== 数据分析中心 ==========")
            print("1. 7日活跃度排行 (Activity Ranking)")
            print("2. 胜率统计 (Win Rate)")
            print("3. 开局热力图 (Opening Heatmap)")
            print("4. 高频走法序列 (Frequent Sequences)")
            print("5. 导出CSV (Export CSV)")
            print("0. 返回")
            choice = read_choice("请选择: ", ("0", "1", "2", "3", "4", "5"))
            if choice == "0":
                return
            if choice == "1":
                ranking = self.analytics.get_activity_ranking(7)
                print_table(["排名", "选手", "7日对局数"],
                            [(i, n, c) for i, (n, c) in enumerate(ranking, 1)])
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                grid = self.analytics.get_opening_heatmap("gomoku", 3)
                print(self.analytics.render_heatmap(grid))
            elif choice == "4":
                patterns = self.analytics.mine_frequent_sequences()
                if not patterns:
                    print("暂无满足支持度的高频走法序列。")
                for pattern, support in patterns[:20]:
                    print(f"{' -> '.join(pattern)}  (支持度 {support})")
            elif choice == "5":
                path = input("请输入导出文件路径 [默认 analysis_export.csv]: ").strip()
                path = path or "analysis_export.csv"
                try:
                    self.analytics.export_csv(path, days=7)
                    print(f"分析结果已导出至 {path}")
                except OSError as exc:
                    print(f"导出失败: {exc}")

    def _show_win_rate(self):
        player = self._pick_player("选择要统计的选手")
        if player is None:
            return
        print("游戏类型: 1. 全部  2. 五子棋  3. 中国象棋")
        gt_choice = read_choice("请选择: ", ("1", "2", "3"))
        game_type = {"1": None, "2": "gomoku", "3": "xiangqi"}[gt_choice]
        rate = self.analytics.get_win_rate(player.player_id, game_type)
        print(f"总胜率: {rate:.2%}")
        weekly = self.analytics.get_win_rate_by_period(player.player_id, "weekly", game_type)
        monthly = self.analytics.get_win_rate_by_period(player.player_id, "monthly", game_type)
        if weekly:
            print("周胜率:")
            for k, v in weekly.items():
                print(f"  {k}: {v:.2%}")
        if monthly:
            print("月胜率:")
            for k, v in monthly.items():
                print(f"  {k}: {v:.2%}")
        levels = self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type)
        names = {"high": "强对手", "medium": "中等对手", "low": "弱对手"}
        if levels:
            print("按对手等级胜率:")
            for k, v in levels.items():
                print(f"  {names[k]}: {v:.2%}")

    # ----- 5. system configuration -----
    def system_config(self):
        while True:
            print("\n========== 系统配置 ==========")
            print("1. 选手管理 (Player Management)")
            print("2. 棋盘显示样式 (Board Style)")
            print("3. 清空所有数据 (Clear All Data)")
            print("0. 返回")
            choice = read_choice("请选择: ", ("0", "1", "2", "3"))
            if choice == "0":
                return
            if choice == "1":
                self._player_management()
            elif choice == "2":
                self._board_style()
            elif choice == "3":
                self._clear_all()

    def _player_management(self):
        while True:
            print("\n--- 选手管理 ---")
            print("1. 创建选手  2. 删除选手  3. 查看选手  0. 返回")
            choice = read_choice("请选择: ", ("0", "1", "2", "3"))
            if choice == "0":
                return
            if choice == "1":
                name = input("请输入选手名称(最多20字符): ")
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称为空、重复，或已达到 10 名选手上限。")
                else:
                    print(f"已创建选手 {player.name} (ID {player.player_id})")
            elif choice == "2":
                player = self._pick_player("选择要删除的选手")
                if player is not None and self.players.delete_player(player.player_id):
                    print(f"已删除选手 {player.name}")
            elif choice == "3":
                players = self.players.list_players()
                if not players:
                    print("暂无选手。")
                else:
                    print_table(["ID", "名称"], [(p.player_id, p.name) for p in players])

    def _board_style(self):
        print(f"当前样式: {self.config.get_board_style()}")
        print("1. compact  2. standard  3. expanded  0. 返回")
        choice = read_choice("请选择: ", ("0", "1", "2", "3"))
        if choice == "0":
            return
        style = list(BOARD_STYLES)[int(choice) - 1]
        if self.config.set_board_style(style):
            print(f"棋盘样式已切换为 {style}")
        else:
            print("切换失败。")

    def _clear_all(self):
        confirm = input("此操作将清空所有选手与对局数据并恢复默认设置，输入 YES 确认: ").strip()
        if confirm != "YES":
            print("已取消。")
            return
        self.db.clear_all()
        self.config.reset()
        print("系统数据已清空，已恢复默认状态。")


def main():
    app = App()
    try:
        app.run()
    except (EOFError, KeyboardInterrupt):
        print("\n系统已退出。")
        app.db.close()


if __name__ == "__main__":
    main()
