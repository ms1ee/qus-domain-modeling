"""Command line application: lobby, system configuration, battle loop and analysis menus."""
import os
import time

from data.database import DatabaseManager
from data.analytics import AnalyticsCenter, render_heatmap
from game.player import PlayerManager
from game.gomoku import GomokuGame, format_position
from game.xiangqi import XiangqiGame, format_move_text
from utils.config import (
    ConfigManager,
    DEFAULT_DB_PATH,
    DATA_DIR,
    DISPLAY_STYLES,
    DISPLAY_STYLE_NAMES,
)

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
RESULT_NAMES = {"win": "胜利", "draw": "平局", "forfeit": "认输"}
EXPORT_DIR = os.path.join(DATA_DIR, "exports")


def format_time(timestamp):
    if not timestamp:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))


def token_label(game_type, token):
    """Convert a stored move token into a human readable label."""
    parts = [int(x) for x in token.split(",")]
    if game_type == "gomoku":
        return format_position(parts[0], parts[1])
    return format_move_text(parts)


class App:
    """Top-level controller of the command line system."""

    def __init__(self, db_path=None, config_path=None):
        self.config = ConfigManager(config_path)
        self.db = DatabaseManager(db_path or DEFAULT_DB_PATH)
        self.player_manager = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    # ------------------------------------------------------------------
    # Lobby
    # ------------------------------------------------------------------
    def run(self):
        try:
            self.show_startup_notice()
            while True:
                self.print_main_menu()
                choice = input("请输入功能编号: ").strip()
                if choice == "1":
                    self.start_new_battle()
                elif choice == "2":
                    self.continue_battle()
                elif choice == "3":
                    self.view_history()
                elif choice == "4":
                    self.analysis_center()
                elif choice == "5":
                    if self.confirm("确认退出系统?"):
                        print("感谢使用，再见！")
                        break
                elif choice.lower() == "c":
                    self.system_config_menu()
                else:
                    print("输入无效，请输入 1-5 之间的数字编号。")
        except (EOFError, KeyboardInterrupt):
            print("\n系统已中断退出。")
        finally:
            self.db.close()

    def print_main_menu(self):
        print("\n==============================")
        print("   棋类对战与数据统计系统")
        print("==============================")
        print("1. 开始新对局")
        print("2. 继续对局")
        print("3. 查看历史数据")
        print("4. 数据分析中心")
        print("5. 退出系统")
        print("(输入 C 进入系统配置)")

    def show_startup_notice(self):
        pending = self.config.get_unfinished_game()
        if pending:
            name = GAME_NAMES.get(pending.get("game_type"), "未知")
            print(f"检测到上次未完成的{name}对局 (ID: {pending.get('game_id')})，可通过“继续对局”恢复。")

    def confirm(self, prompt):
        answer = input(f"{prompt} (y/n): ").strip().lower()
        return answer in ("y", "yes", "是")

    # ------------------------------------------------------------------
    # Battles
    # ------------------------------------------------------------------
    def choose_game_type(self):
        while True:
            print("请选择对局类型:")
            print("  1. 五子棋")
            print("  2. 中国象棋")
            print("  0. 返回")
            choice = input("> ").strip()
            if choice == "1":
                return "gomoku"
            if choice == "2":
                return "xiangqi"
            if choice == "0":
                return None
            print("输入无效，请输入列表中的编号。")

    def select_player(self, title, exclude_id=None):
        while True:
            players = self.player_manager.list_players()
            print(title)
            for index, player in enumerate(players, 1):
                print(f"  {index}. {player.name} (ID: {player.player_id})")
            print("  N. 新建玩家")
            print("  0. 返回")
            choice = input("> ").strip()
            if choice == "0":
                return None
            if choice.lower() == "n":
                name = input("请输入玩家名称: ")
                player = self.player_manager.create_player(name)
                if player is None:
                    print("创建失败：名称为空、过长或已存在。")
                    continue
                print(f"玩家 {player.name} 创建成功 (ID: {player.player_id})")
                return player
            if choice.isdigit() and 1 <= int(choice) <= len(players):
                player = players[int(choice) - 1]
                if exclude_id is not None and player.player_id == exclude_id:
                    print("两名玩家不能相同，请重新选择。")
                    continue
                return player
            print("输入无效，请输入列表中的编号。")

    def start_new_battle(self):
        game_type = self.choose_game_type()
        if game_type is None:
            return
        player1 = self.select_player("请选择玩家1:")
        if player1 is None:
            return
        player2 = self.select_player("请选择玩家2:", exclude_id=player1.player_id)
        if player2 is None:
            return
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        game.start_new()
        print(f"对局已创建 (ID: {game.game_id})，{player1.name} vs {player2.name}")
        self.run_game(game)

    def continue_battle(self):
        rows = self.db.find_unfinished_games()
        if not rows:
            print("当前没有未完成的对局。")
            return
        print("未完成的对局:")
        for index, row in enumerate(rows, 1):
            print(f"  {index}. ID {row['game_id']} | {GAME_NAMES.get(row['game_type'], row['game_type'])} | "
                  f"{row['player1_name']} vs {row['player2_name']} | 已走 {row['total_moves']} 步 | "
                  f"开始于 {format_time(row['start_time'])}")
        print("  0. 返回")
        choice = input("请选择要继续的对局: ").strip()
        if not choice.isdigit() or not (0 <= int(choice) <= len(rows)):
            print("输入无效。")
            return
        if int(choice) == 0:
            return
        row = rows[int(choice) - 1]
        player1 = self.player_manager.get_player(row["player1_id"])
        player2 = self.player_manager.get_player(row["player2_id"])
        if player1 is None or player2 is None:
            print("对局玩家信息缺失，无法恢复。")
            return
        game = GAME_CLASSES[row["game_type"]](player1, player2, self.db, self.config)
        try:
            game.resume(row["game_id"], row["start_time"], self.db.get_logs(row["game_id"]))
        except ValueError as error:
            print(f"恢复对局失败: {error}")
            return
        print(f"对局 {row['game_id']} 已恢复，共 {len(game.moves)} 步。")
        self.run_game(game)

    def run_game(self, game):
        message = ""
        is_xiangqi = isinstance(game, XiangqiGame)
        while not game.finished:
            print()
            print(game.render())
            side_name = game.SIDE_LABELS[game.current_side]
            print(f"第 {len(game.moves) + 1} 手 | 当前: {game.current_player().name} ({side_name})")
            print(f"{game.player1.name}({game.SIDE_LABELS[0]}) vs {game.player2.name}({game.SIDE_LABELS[1]})")
            if message:
                print(message)
                message = ""
            commands = "输入落子坐标 | u 撤销上一步 | q 认输 | s 保存退出"
            if is_xiangqi:
                commands += " | t 提示"
            print(commands)
            try:
                text = input("> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                game.suspend()
                print("对局已保存，可通过“继续对局”恢复。")
                return
            if not text:
                continue
            lowered = text.lower()
            if lowered == "s":
                game.suspend()
                print("对局已保存，可通过“继续对局”恢复。")
                return
            if lowered == "u":
                _, message = game.undo()
            elif lowered == "q":
                if self.confirm("确认认输?"):
                    game.forfeit(game.current_side)
                    message = "已认输。"
            elif lowered == "t" and is_xiangqi:
                message = game.tip()
            else:
                move = game.parse_input(text)
                if move is None:
                    message = "输入格式错误，请按示例输入，如 H8（五子棋）或 C4-C5（象棋）。"
                else:
                    _, message = game.try_move(move)
        self.config.clear_unfinished_game(game.game_id)
        print(self.describe_result(game))

    def describe_result(self, game):
        if game.winner_side is None:
            return "对局结束：平局。"
        winner = game.player_of_side(game.winner_side)
        return f"对局结束：{winner.name} 获胜（{RESULT_NAMES.get(game.result, '')}）。"

    # ------------------------------------------------------------------
    # History
    # ------------------------------------------------------------------
    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        for game in games:
            sequence = [s for s in game["move_sequence"].split(";") if s]
            key_moves = " ".join(token_label(game["game_type"], t) for t in sequence[:10])
            print("-" * 60)
            print(f"对局ID: {game['game_id']}  类型: {GAME_NAMES.get(game['game_type'], game['game_type'])}")
            print(f"玩家: {game['player1_name']} (ID {game['player1_id']}) vs "
                  f"{game['player2_name']} (ID {game['player2_id']})")
            print(f"开始时间: {format_time(game['start_time'])}  结束时间: {format_time(game['end_time'])}")
            print(f"总步数: {game['total_moves']}  胜者: {game['winner_name'] or '-'}  "
                  f"结果: {RESULT_NAMES.get(game['result'], '进行中')}  状态: {game['status']}")
            print(f"关键走法序列(前10手): {key_moves if key_moves else '-'}")
        print("-" * 60)

    # ------------------------------------------------------------------
    # Analysis center
    # ------------------------------------------------------------------
    def analysis_center(self):
        while True:
            print("\n===== 数据分析中心 =====")
            print("1. 近7天活跃度排行")
            print("2. 玩家胜率统计")
            print("3. 开局热力图与高频走法")
            print("4. 导出分析结果 (CSV)")
            print("0. 返回主菜单")
            choice = input("请选择: ").strip()
            if choice == "1":
                self.show_activity_ranking()
            elif choice == "2":
                self.show_win_rate()
            elif choice == "3":
                self.show_opening_analysis()
            elif choice == "4":
                self.export_menu()
            elif choice == "0":
                return
            else:
                print("输入无效，请输入列表中的编号。")

    def show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近7天没有对局记录。")
            return
        print("近7天活跃度排行（对局次数）:")
        for index, (name, count) in enumerate(ranking, 1):
            print(f"  {index}. {name}: {count} 场")

    def _select_player_by_id(self):
        players = self.player_manager.list_players()
        if not players:
            print("暂无玩家。")
            return None
        for player in players:
            print(f"  ID {player.player_id}: {player.name}")
        text = input("请输入玩家ID (0返回): ").strip()
        if not text.isdigit():
            print("输入无效。")
            return None
        player = self.player_manager.get_player(int(text))
        if player is None:
            print("未找到该玩家。")
        return player

    def show_win_rate(self):
        player = self._select_player_by_id()
        if player is None:
            return
        pid = player.player_id
        print(f"\n{player.name} 的胜率统计:")
        print(f"  总体胜率: {self.analytics.get_win_rate(pid):.2%}")
        for game_type, name in GAME_NAMES.items():
            print(f"  {name}胜率: {self.analytics.get_win_rate(pid, game_type):.2%}")
        for period, title in (("weekly", "周"), ("monthly", "月")):
            print(f"  按{title}统计:")
            stats = self.analytics.get_win_rate_by_period(pid, period)
            if not stats:
                print("    暂无数据")
            for label, rate in stats.items():
                print(f"    {label}: {rate:.2%}")
        levels = self.analytics.get_win_rate_by_opponent_level(pid)
        for key, title in (("high", "高水平对手"), ("low", "低水平对手")):
            rate = levels.get(key)
            print(f"  对阵{title}胜率: {'暂无数据' if rate is None else f'{rate:.2%}'}")

    def show_opening_analysis(self):
        print("请选择对局类型: 1. 五子棋  2. 中国象棋")
        choice = input("> ").strip()
        game_type = {"1": "gomoku", "2": "xiangqi"}.get(choice)
        if game_type is None:
            print("输入无效。")
            return
        grid = self.analytics.get_opening_heatmap(game_type)
        print(render_heatmap(game_type, grid))
        for length in (2, 3):
            print(f"\n高频连续走法序列（长度 {length}）:")
            patterns = self.analytics.mine_frequent_sequences(game_type, length=length, min_support=2, top_n=5)
            if not patterns:
                print("  暂无满足支持度的序列。")
            for sequence, support in patterns:
                labels = " -> ".join(token_label(game_type, t) for t in sequence)
                print(f"  {labels}  (出现于 {support} 局)")

    def export_menu(self):
        print("请选择导出内容:")
        print("  1. 近7天活跃度排行")
        print("  2. 玩家胜率统计")
        print("  3. 开局热力图")
        print("  0. 返回")
        choice = input("> ").strip()
        if choice == "0":
            return
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        default_name = {"1": f"activity_{timestamp}.csv",
                        "2": f"win_rate_{timestamp}.csv",
                        "3": f"heatmap_{timestamp}.csv"}.get(choice)
        if default_name is None:
            print("输入无效。")
            return
        path = input(f"导出路径 (回车默认 {os.path.join(EXPORT_DIR, default_name)}): ").strip()
        if not path:
            path = os.path.join(EXPORT_DIR, default_name)
        try:
            if choice == "1":
                self.analytics.export_activity_csv(path, 7)
            elif choice == "2":
                self.analytics.export_win_rate_csv(path)
            else:
                game_type = input("对局类型 (gomoku/xiangqi): ").strip().lower()
                if game_type not in GAME_CLASSES:
                    print("对局类型无效。")
                    return
                self.analytics.export_heatmap_csv(path, game_type)
            print(f"已导出到: {path}")
        except OSError as error:
            print(f"导出失败: {error}")

    # ------------------------------------------------------------------
    # System configuration
    # ------------------------------------------------------------------
    def system_config_menu(self):
        while True:
            print("\n===== 系统配置 =====")
            print("1. 玩家管理")
            print("2. 棋盘显示模式切换")
            print("3. 清空所有数据（恢复默认状态）")
            print("0. 返回主菜单")
            choice = input("请选择: ").strip()
            if choice == "1":
                self.manage_players()
            elif choice == "2":
                self.switch_display_style()
            elif choice == "3":
                self.clear_all_data()
            elif choice == "0":
                return
            else:
                print("输入无效，请输入列表中的编号。")

    def manage_players(self):
        while True:
            players = self.player_manager.list_players()
            print("\n当前玩家:")
            if not players:
                print("  （暂无玩家）")
            for player in players:
                print(f"  ID {player.player_id}: {player.name}")
            print("1. 新建玩家  2. 删除玩家  0. 返回")
            choice = input("> ").strip()
            if choice == "1":
                name = input("请输入玩家名称: ")
                player = self.player_manager.create_player(name)
                print("创建成功。" if player else "创建失败：名称为空、过长或已存在。")
            elif choice == "2":
                text = input("请输入要删除的玩家ID: ").strip()
                if not text.isdigit():
                    print("输入无效。")
                    continue
                if self.player_manager.delete_player(int(text)):
                    print("删除成功。")
                else:
                    print("删除失败：玩家不存在或已有对局记录。")
            elif choice == "0":
                return
            else:
                print("输入无效。")

    def switch_display_style(self):
        current = self.config.get_display_style()
        print(f"当前显示模式: {DISPLAY_STYLE_NAMES[current]}")
        for index, style in enumerate(DISPLAY_STYLES, 1):
            print(f"  {index}. {DISPLAY_STYLE_NAMES[style]}")
        choice = input("请选择模式编号 (回车取消): ").strip()
        if not choice:
            return
        if choice.isdigit() and 1 <= int(choice) <= len(DISPLAY_STYLES):
            style = DISPLAY_STYLES[int(choice) - 1]
            self.config.set_display_style(style)
            print(f"已切换为{DISPLAY_STYLE_NAMES[style]}。")
        else:
            print("输入无效。")

    def clear_all_data(self):
        if not self.confirm("警告：将清空所有对局、玩家与配置数据，确认继续?"):
            print("已取消。")
            return
        self.db.clear_all()
        self.config.reset_to_defaults()
        print("所有数据已清空，系统已恢复为默认状态。")
