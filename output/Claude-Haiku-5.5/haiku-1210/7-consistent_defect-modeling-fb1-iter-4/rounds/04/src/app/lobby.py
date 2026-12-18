"""Command line lobby: main menu, battle flow, history, analysis center and system settings."""
import os
from datetime import datetime

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import DEFAULT_DATA_DIR, DISPLAY_STYLES

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_LABELS = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
MENU_ITEMS = [
    "Start New Battle",
    "Continue Battle",
    "View Historical Data",
    "Data Analysis Center",
    "Exit System",
]


def format_ts(timestamp):
    if timestamp is None:
        return "-"
    return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")


class Lobby:
    def __init__(self, db_manager, config_manager):
        self.db = db_manager
        self.config = config_manager
        self.players = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)

    # ----- main loop -----
    def run(self):
        self._report_unfinished()
        while True:
            self._print_menu()
            choice = input("请输入功能编号 (1-5；输入 s 进入系统设置): ").strip()
            if choice.lower() == "s":
                self.system_config()
                continue
            if not choice.isdigit() or not 1 <= int(choice) <= 5:
                print("输入错误：请输入 1 到 5 之间的数字编号。")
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
            else:
                print("系统已退出，未完成的对局已保存。")
                break

    def _print_menu(self):
        print("\n===== 棋类对战与数据统计系统 =====")
        for index, item in enumerate(MENU_ITEMS, start=1):
            print(f"{index}. {item}")
        print("=================================")

    def _report_unfinished(self):
        unfinished = self.db.list_games(status="in_progress")
        if unfinished:
            print(f"检测到 {len(unfinished)} 局未完成对局，可通过功能 2 继续。")

    def _player_names(self):
        return {p.player_id: p.name for p in self.players.list_players()}

    def _load_player(self, player_id):
        player = self.players.get_player(player_id)
        return player if player is not None else Player(player_id, player_id)

    # ----- battles -----
    def start_new_battle(self):
        game_type = self._choose_game_type()
        if game_type is None:
            return
        player1 = self._choose_player("玩家 1", None)
        if player1 is None:
            return
        player2 = self._choose_player("玩家 2", player1.player_id)
        if player2 is None:
            return
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        game.start_record()
        self._play(game)

    def _choose_game_type(self):
        print("\n请选择游戏类型：1. 五子棋  2. 中国象棋  0. 返回")
        while True:
            choice = input("选择: ").strip()
            if choice == "0":
                return None
            if choice == "1":
                return "gomoku"
            if choice == "2":
                return "xiangqi"
            print("输入错误：请输入 0、1 或 2。")

    def _choose_player(self, label, exclude_id):
        while True:
            players = self.players.list_players()
            print(f"\n请选择{label}（当前档案数 {len(players)}，建议上限 {self.config.get_max_player_profiles()}）：")
            for index, player in enumerate(players, start=1):
                print(f"  {index}. {player.name} ({player.player_id})")
            print("  n. 新建玩家    0. 返回")
            choice = input("选择: ").strip()
            if choice == "0":
                return None
            if choice.lower() == "n":
                name = input("请输入玩家名称: ").strip()
                player = self.players.create_player(name)
                if player is None:
                    print("输入错误：玩家名称不能为空且不超过 20 个字符。")
                    continue
                print(f"已创建玩家 {player.name} ({player.player_id})")
                return player
            if choice.isdigit() and 1 <= int(choice) <= len(players):
                player = players[int(choice) - 1]
                if player.player_id == exclude_id:
                    print("该玩家已被选为对手，请重新选择。")
                    continue
                return player
            print("输入错误：请输入列表中的编号、n 或 0。")

    def _play(self, game):
        game.run()
        if game.finished:
            if game.winner is not None:
                print(f"对局结束，胜者：{game.winner.name}（结果：{game.victory_result}）")
            else:
                print("对局结束，平局。")
        else:
            print("对局未结束，已保存记录。")

    def continue_battle(self):
        unfinished = self.db.list_games(status="in_progress")
        if not unfinished:
            print("没有未完成的对局。")
            return
        names = self._player_names()
        print("\n未完成对局：")
        for index, row in enumerate(unfinished, start=1):
            print(f"  {index}. #{row['game_id']} {GAME_LABELS.get(row['game_type'], row['game_type'])} "
                  f"{names.get(row['player1_id'], row['player1_id'])} vs "
                  f"{names.get(row['player2_id'], row['player2_id'])} 已走 {row['total_moves']} 步 "
                  f"(开始于 {format_ts(row['start_time'])})")
        choice = input("请选择对局编号 (0 返回): ").strip()
        if not choice.isdigit() or not 0 <= int(choice) <= len(unfinished):
            print("输入错误：请输入列表中的编号。")
            return
        if int(choice) == 0:
            return
        row = unfinished[int(choice) - 1]
        game_class = GAME_CLASSES.get(row["game_type"])
        if game_class is None:
            print("无法识别的游戏类型，无法继续该对局。")
            return
        player1 = self._load_player(row["player1_id"])
        player2 = self._load_player(row["player2_id"])
        game = game_class(player1, player2, self.db, self.config)
        game.attach_record(row["game_id"], row["start_time"])
        try:
            game.restore_from_sequence((row["move_sequence"] or "").split())
        except ValueError as exc:
            print(f"恢复对局失败：{exc}")
            return
        print("对局已恢复。")
        self._play(game)

    # ----- history -----
    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = self._player_names()
        print("\n===== 历史对局 =====")
        for row in games:
            winner = names.get(row["winner_id"], row["winner_id"]) if row["winner_id"] else "-"
            print(f"#{row['game_id']} | {GAME_LABELS.get(row['game_type'], row['game_type'])} | "
                  f"{names.get(row['player1_id'], row['player1_id'])} vs "
                  f"{names.get(row['player2_id'], row['player2_id'])} | "
                  f"开始 {format_ts(row['start_time'])} | 结束 {format_ts(row['end_time'])} | "
                  f"步数 {row['total_moves']} | 胜者 {winner} | 结果 {row['victory_result'] or '-'} | "
                  f"状态 {row['status']} | 关键走法 {row['key_move_sequence'] or '-'}")

    # ----- analysis -----
    def analysis_center(self):
        handlers = {
            "1": self._show_activity,
            "2": self._show_win_rates,
            "3": self._show_player_win_rate,
            "4": self._show_heatmap,
            "5": self._show_patterns,
            "6": self._export_csv,
        }
        while True:
            print("\n===== 数据分析中心 =====")
            print("1. 7日对局频率排行")
            print("2. 胜率统计（游戏类型/周期/对手等级）")
            print("3. 玩家胜率查询")
            print("4. 开局热力图")
            print("5. 高频走法序列挖掘")
            print("6. 导出分析结果 (CSV)")
            print("0. 返回主菜单")
            choice = input("请选择: ").strip()
            if choice == "0":
                return
            if choice in handlers:
                handlers[choice]()
            else:
                print("输入错误：请输入 0 到 6 之间的数字。")

    def _ask_game_type(self, allow_all=False):
        prompt = "游戏类型 1. 五子棋  2. 中国象棋"
        if allow_all:
            prompt += "  0. 全部"
        choice = input(prompt + ": ").strip()
        if choice == "1":
            return "gomoku"
        if choice == "2":
            return "xiangqi"
        if choice == "0" and allow_all:
            return None
        print("输入错误，已取消。")
        return "invalid"

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        print("\n===== 7日对局频率排行（滑动窗口） =====")
        if not ranking:
            print("最近 7 日没有对局记录。")
            return
        for index, (name, count) in enumerate(ranking, start=1):
            print(f"{index:>3}. {name}  对局数 {count}")

    def _show_win_rates(self):
        game_type = self._ask_game_type(allow_all=True)
        if game_type == "invalid":
            return
        period = input("统计周期 1. 周  2. 月: ").strip()
        period_type = {"1": "weekly", "2": "monthly"}.get(period)
        if period_type is None:
            print("输入错误，已取消。")
            return
        stats = self.analytics.win_rate_statistics(period_type, game_type)
        print("\n===== 胜率统计 =====")
        if not stats:
            print("暂无已完成对局。")
            return
        print(f"{'类型':<8}{'周期起始':<14}{'对手等级':<10}{'胜场':>6}{'总局数':>8}{'胜率':>10}")
        for stat in stats:
            print(f"{GAME_LABELS.get(stat.game_type, stat.game_type):<8}"
                  f"{stat.period_start.isoformat():<14}{stat.opponent_level:<10}"
                  f"{stat.wins:>6}{stat.total_games:>8}{stat.win_rate * 100:>9.1f}%")

    def _show_player_win_rate(self):
        players = self.players.list_players()
        if not players:
            print("暂无玩家档案。")
            return
        for index, player in enumerate(players, start=1):
            print(f"  {index}. {player.name} ({player.player_id})")
        choice = input("选择玩家编号 (0 返回): ").strip()
        if not choice.isdigit() or not 0 <= int(choice) <= len(players):
            print("输入错误，已取消。")
            return
        if int(choice) == 0:
            return
        player = players[int(choice) - 1]
        rate = self.analytics.get_win_rate(player.player_id)
        print(f"{player.name} 总胜率：{rate * 100:.1f}%")

    def _show_heatmap(self):
        game_type = self._ask_game_type()
        if game_type in (None, "invalid"):
            print("输入错误，已取消。" if game_type is None else "")
            return
        heatmap = self.analytics.opening_heatmap(game_type)
        print()
        print(heatmap.render_ascii())

    def _show_patterns(self):
        patterns = self.analytics.mine_frequent_sequences(None, lengths=(2, 3), min_support=2)
        print("\n===== 高频走法序列 =====")
        if not patterns:
            print("暂无满足支持度阈值的高频序列（需至少 2 局包含相同序列）。")
            return
        for pattern in patterns[:20]:
            print(f"{pattern.sequence:<24} 支持度 {pattern.support}")

    def _export_csv(self):
        default_path = os.path.join(DEFAULT_DATA_DIR, "analysis_export.csv")
        path = input(f"导出路径 (默认 {default_path}): ").strip() or default_path
        report = self.analytics.export_csv(path)
        print(f"分析结果已导出为 {report.format.upper()}：{report.file_path}")

    # ----- system configuration -----
    def system_config(self):
        while True:
            print("\n===== 系统设置 =====")
            print("1. 玩家管理")
            print(f"2. 棋盘显示样式（当前：{STYLE_LABELS.get(self.config.get_display_style())}）")
            print("3. 清空所有数据（恢复默认状态）")
            print("0. 返回主菜单")
            choice = input("请选择: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._switch_display_style()
            elif choice == "3":
                self._clear_all_data()
            else:
                print("输入错误：请输入 0 到 3 之间的数字。")

    def _manage_players(self):
        while True:
            players = self.players.list_players()
            print(f"\n玩家档案（{len(players)} 个，建议上限 {self.config.get_max_player_profiles()}）：")
            for index, player in enumerate(players, start=1):
                print(f"  {index}. {player.name} ({player.player_id})")
            print("  a. 新建玩家    d. 删除玩家    0. 返回")
            choice = input("请选择: ").strip().lower()
            if choice == "0":
                return
            if choice == "a":
                name = input("请输入玩家名称: ").strip()
                player = self.players.create_player(name)
                print(f"已创建 {player.name} ({player.player_id})" if player else "名称无效，创建失败。")
            elif choice == "d":
                number = input("请输入要删除的玩家编号: ").strip()
                if number.isdigit() and 1 <= int(number) <= len(players):
                    target = players[int(number) - 1]
                    self.players.delete_player(target.player_id)
                    print(f"已删除玩家 {target.name}。")
                else:
                    print("输入错误，已取消。")
            else:
                print("输入错误：请输入 a、d 或 0。")

    def _switch_display_style(self):
        print("棋盘显示样式：1. 紧凑  2. 标准  3. 扩展")
        choice = input("选择: ").strip()
        mapping = {"1": "compact", "2": "standard", "3": "expanded"}
        style = mapping.get(choice)
        if style is None or style not in DISPLAY_STYLES:
            print("输入错误，已取消。")
            return
        self.config.set_display_style(style)
        print(f"已切换为{STYLE_LABELS[style]}模式。")

    def _clear_all_data(self):
        confirm = input("此操作将删除所有对局与玩家数据并恢复默认设置，输入 YES 确认: ").strip()
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        print("系统数据已清空，已恢复默认状态。")
