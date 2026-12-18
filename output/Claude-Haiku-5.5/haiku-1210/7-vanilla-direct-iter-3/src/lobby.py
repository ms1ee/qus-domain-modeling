"""Command line lobby: main menu and all interaction flows."""

import os
import time

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import MAX_PLAYERS, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import DISPLAY_STYLES, PROJECT_ROOT

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
HELP_TEXT = {
    "gomoku": "指令：坐标(如 H8)落子 | undo 悔棋(仅一步) | forfeit 认输 | save 保存退出",
    "xiangqi": "指令：走子如 h9e9(列a-i+行0-9，起点接终点) | hint 提示(残局) | forfeit 认输 | save 保存退出",
}
MAIN_MENU = """
==========================================
      棋类对战与数据统计系统
==========================================
1. 开始新对局
2. 继续对局
3. 查看历史数据
4. 数据分析中心
5. 退出系统
=========================================="""


class Lobby:
    def __init__(self, db_manager, config_manager, input_func=input, output_func=print):
        self.db = db_manager
        self.config = config_manager
        self.players = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)
        self._input = input_func
        self._print = output_func

    def ask(self, prompt=""):
        return self._input(prompt).strip()

    # ---------------- entry ----------------
    def run(self):
        self.show_startup_notice()
        while True:
            self._print(MAIN_MENU)
            choice = self.ask("请输入功能编号(1-5): ")
            if choice == "1":
                self.start_new_battle()
            elif choice == "2":
                self.continue_battle()
            elif choice == "3":
                self.view_history()
            elif choice == "4":
                self.analysis_center()
            elif choice == "5":
                self._print("感谢使用，再见！")
                return
            else:
                self._print("输入无效，请输入 1 到 5 之间的数字。")

    def show_startup_notice(self):
        count = len(self.db.get_unfinished_games())
        if count:
            self._print(f"检测到 {count} 局未完成的对局，可通过【继续对局】恢复。")

    # ---------------- battles ----------------
    def start_new_battle(self):
        self._print("请选择游戏类型：\n1. 五子棋\n2. 中国象棋\n0. 返回")
        choice = self.ask("请输入编号: ")
        if choice == "0":
            return
        game_type = {"1": "gomoku", "2": "xiangqi"}.get(choice)
        if game_type is None:
            self._print("输入无效，请输入 0、1 或 2。")
            return
        first = self.select_player("请选择先手方玩家" +
                                   ("（黑子）" if game_type == "gomoku" else "（红方）"))
        if first is None:
            return
        second = self.select_player("请选择后手方玩家" +
                                    ("（白子）" if game_type == "gomoku" else "（黑方）"),
                                    exclude=first.player_id)
        if second is None:
            return
        game = GAME_CLASSES[game_type](first, second, self.db, self.config)
        game.start()
        self.play_game(game)

    def select_player(self, title, exclude=None):
        while True:
            self._print(f"\n{title}:")
            players = self.players.list_players()
            if players:
                for player in players:
                    self._print(f"  [{player.player_id}] {player.name}")
            else:
                self._print("  （暂无玩家）")
            self._print("输入玩家编号选择；n 新建玩家；m 系统配置；0 返回")
            choice = self.ask("请输入: ")
            if choice == "0":
                return None
            if choice.lower() == "n":
                player = self.create_player_flow()
                if player is None:
                    continue
                if exclude is not None and player.player_id == exclude:
                    self._print("不能选择同一玩家，请重新选择。")
                    continue
                return player
            if choice.lower() == "m":
                self.system_config_menu()
                continue
            if choice.isdigit():
                player = self.players.get_player(int(choice))
                if player is None:
                    self._print("未找到该玩家编号，请重新输入。")
                    continue
                if exclude is not None and player.player_id == exclude:
                    self._print("不能选择同一玩家，请重新选择。")
                    continue
                return player
            self._print("输入无效，请重新输入。")

    def create_player_flow(self):
        if len(self.players.list_players()) >= MAX_PLAYERS:
            self._print(f"玩家数量已达上限（{MAX_PLAYERS} 个），请先删除玩家。")
            return None
        name = self.ask("请输入玩家名称(1-20个字符): ")
        player = self.players.create_player(name)
        if player is None:
            self._print("创建失败：名称为空、过长或已存在。")
            return None
        self._print(f"玩家“{player.name}”创建成功（编号 {player.player_id}）。")
        return player

    def play_game(self, game):
        self._print(HELP_TEXT[game.GAME_TYPE])
        while not game.is_finished():
            self._print(game.render())
            self._print(game.status_text())
            text = self.ask("请输入指令: ")
            if not text:
                continue
            if text.lower() in ("save", "exit", "quit", "保存", "保存退出"):
                game.save_progress()
                self._print("对局已保存，可在【继续对局】中恢复。")
                return
            _, message = game.handle_command(text)
            self._print(message)
        self._print(game.render())
        self._print(game.result_text)

    def continue_battle(self):
        records = self.db.get_unfinished_games()
        if not records:
            self._print("当前没有未完成的对局。")
            return
        self._print("未完成的对局：")
        for index, rec in enumerate(records, 1):
            self._print(
                f"  {index}. 编号{rec['game_id']} | {GAME_NAMES.get(rec['game_type'], rec['game_type'])} | "
                f"{rec['player1_name']} vs {rec['player2_name']} | 已走 {rec['total_moves']} 步 | "
                f"开始于 {time.strftime('%Y-%m-%d %H:%M', time.localtime(rec['start_time']))}"
            )
        self._print("0. 返回")
        choice = self.ask("请选择要继续的对局编号: ")
        if choice == "0":
            return
        if not choice.isdigit() or not 1 <= int(choice) <= len(records):
            self._print("输入无效。")
            return
        rec = records[int(choice) - 1]
        player1 = self.players.get_player(rec["player1_id"])
        player2 = self.players.get_player(rec["player2_id"])
        if player1 is None or player2 is None:
            self._print("对局玩家已被删除，无法恢复该对局。")
            return
        game = GAME_CLASSES[rec["game_type"]](player1, player2, self.db, self.config)
        try:
            game.restore(rec["game_id"], rec["move_sequence"])
        except ValueError as exc:
            self._print(str(exc))
            return
        self._print("对局已恢复。")
        self.play_game(game)

    def view_history(self):
        records = self.db.get_all_games()
        if not records:
            self._print("暂无历史对局记录。")
            return
        self._print(f"{'编号':>4}  {'类型':<8} {'先手/红黑方':<12} {'后手':<12} "
                    f"{'开始时间':<17} {'步数':>4}  {'状态':<6} 胜者")
        for rec in records:
            finished = rec["status"] == "finished"
            status = "已结束" if finished else "进行中"
            if finished:
                winner = rec["winner_name"] or "平局"
            else:
                winner = "-"
            self._print(
                f"{rec['game_id']:>4}  {GAME_NAMES.get(rec['game_type'], ''):<8} "
                f"{rec['player1_name']:<12} {rec['player2_name']:<12} "
                f"{time.strftime('%Y-%m-%d %H:%M', time.localtime(rec['start_time'])):<17} "
                f"{rec['total_moves']:>4}  {status:<6} {winner}"
            )

    # ---------------- analysis ----------------
    def choose_existing_player(self, title):
        players = self.players.list_players()
        if not players:
            self._print("暂无玩家，请先在对局选择或系统配置中创建玩家。")
            return None
        self._print(title + ":")
        for player in players:
            self._print(f"  [{player.player_id}] {player.name}")
        choice = self.ask("请输入玩家编号(0 返回): ")
        if not choice.isdigit() or choice == "0":
            return None
        player = self.players.get_player(int(choice))
        if player is None:
            self._print("未找到该玩家编号。")
        return player

    def analysis_center(self):
        while True:
            self._print(
                "\n========== 数据分析中心 ==========\n"
                "1. 近7天对战频率排行\n"
                "2. 玩家胜率统计（按游戏类型）\n"
                "3. 胜率按时间段统计（周/月）\n"
                "4. 胜率按对手水平统计\n"
                "5. 五子棋开局热力图\n"
                "6. 高频走法序列挖掘\n"
                "7. 导出分析结果为 CSV\n"
                "0. 返回主菜单\n"
                "=================================="
            )
            choice = self.ask("请输入编号: ")
            if choice == "0":
                return
            if choice == "1":
                ranking = self.analytics.get_activity_ranking(7)
                if not ranking:
                    self._print("近7天没有对战记录。")
                for index, (name, count) in enumerate(ranking, 1):
                    self._print(f"{index:>3}. {name:<12} {count} 场")
            elif choice == "2":
                player = self.choose_existing_player("请选择玩家")
                if player:
                    self._print(f"{player.name} 总胜率：{self.analytics.get_win_rate(player.player_id):.2%}")
                    self._print(f"  五子棋胜率：{self.analytics.get_win_rate(player.player_id, 'gomoku'):.2%}")
                    self._print(f"  象棋胜率：{self.analytics.get_win_rate(player.player_id, 'xiangqi'):.2%}")
            elif choice == "3":
                player = self.choose_existing_player("请选择玩家")
                if player:
                    period = self.ask("请选择时间段 1. 周  2. 月: ")
                    key = {"1": "week", "2": "month"}.get(period)
                    if key is None:
                        self._print("输入无效。")
                        continue
                    stats = self.analytics.get_win_rate_by_period(player.player_id, key)
                    if not stats:
                        self._print("暂无已结束的对局数据。")
                    for label, rate in stats.items():
                        self._print(f"  {label}: {rate:.2%}")
            elif choice == "4":
                player = self.choose_existing_player("请选择玩家")
                if player:
                    for level, rate in self.analytics.get_win_rate_by_opponent_level(player.player_id).items():
                        self._print(f"  对手{level}: 胜率 {rate:.2%}")
            elif choice == "5":
                self._print(self.analytics.get_opening_heatmap("gomoku"))
            elif choice == "6":
                patterns = self.analytics.get_frequent_patterns("gomoku", length=2, min_support=2)
                if not patterns:
                    self._print("暂无满足支持度的高频走法序列。")
                for pattern, count in patterns:
                    self._print(f"  {' -> '.join(pattern)}  （出现于 {count} 局）")
            elif choice == "7":
                export_dir = os.path.join(PROJECT_ROOT, "data", "exports")
                os.makedirs(export_dir, exist_ok=True)
                default = os.path.join(export_dir, f"analysis_{time.strftime('%Y%m%d_%H%M%S')}.csv")
                path = self.ask(f"请输入导出路径(回车使用默认 {default}): ") or default
                try:
                    self.analytics.export_csv(path, days=7)
                    self._print(f"已导出到：{path}")
                except OSError as exc:
                    self._print(f"导出失败：{exc}")
            else:
                self._print("输入无效，请输入 0 到 7 之间的数字。")

    # ---------------- system configuration ----------------
    def system_config_menu(self):
        while True:
            self._print("\n========== 系统配置 ==========\n"
                        "1. 玩家管理（新建/删除）\n"
                        "2. 显示样式（当前：{}）\n"
                        "3. 清空全部数据（恢复默认状态）\n"
                        "0. 返回\n"
                        "==============================".format(
                            STYLE_NAMES.get(self.config.get_display_style(), "标准")))
            choice = self.ask("请输入编号: ")
            if choice == "0":
                return
            if choice == "1":
                self.manage_players()
            elif choice == "2":
                self.change_display_style()
            elif choice == "3":
                confirm = self.ask("此操作将删除所有玩家与对局数据，输入 YES 确认: ")
                if confirm == "YES":
                    self.db.clear_all_data()
                    self.config.reset_to_defaults()
                    self._print("系统数据已清空，已恢复默认状态。")
                else:
                    self._print("已取消。")
            else:
                self._print("输入无效。")

    def manage_players(self):
        while True:
            players = self.players.list_players()
            self._print("当前玩家：")
            if players:
                for player in players:
                    self._print(f"  [{player.player_id}] {player.name}")
            else:
                self._print("  （暂无玩家）")
            self._print("1. 新建玩家  2. 删除玩家  0. 返回")
            choice = self.ask("请输入编号: ")
            if choice == "1":
                self.create_player_flow()
            elif choice == "2":
                target = self.ask("请输入要删除的玩家编号: ")
                if target.isdigit() and self.players.delete_player(int(target)):
                    self._print("玩家已删除。")
                else:
                    self._print("删除失败：编号不存在。")
            elif choice == "0":
                return
            else:
                self._print("输入无效。")

    def change_display_style(self):
        self._print("请选择显示样式：1. 紧凑  2. 标准  3. 扩展  0. 返回")
        choice = self.ask("请输入编号: ")
        mapping = {"1": "compact", "2": "standard", "3": "expanded"}
        if choice in mapping and mapping[choice] in DISPLAY_STYLES:
            if self.config.set_display_style(mapping[choice]):
                self._print(f"显示样式已切换为：{STYLE_NAMES[mapping[choice]]}")
            else:
                self._print("保存失败。")
        elif choice != "0":
            self._print("输入无效。")
