"""Command line application: game lobby, battle flow, history, analysis and configuration."""

import os
import time

from data.analytics import AnalyticsCenter, PERIODS
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import ConfigManager

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DATA_DIR = os.path.join(PROJECT_ROOT, "battle_data")
DB_PATH = os.path.join(DATA_DIR, "battle_records.db")
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")

MAIN_MENU = ("开始新对局", "继续对局", "查看历史数据", "数据分析中心", "退出系统")
GAME_CHOICES = {"1": ("五子棋", GomokuGame), "2": ("中国象棋", XiangqiGame)}
GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_TYPE_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_CHOICES = {"1": "compact", "2": "standard", "3": "expanded"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
STATUS_NAMES = {"in_progress": "进行中", "finished": "已结束"}
VICTORY_NAMES = {"five_in_row": "五连", "checkmate": "将杀", "stalemate": "困毙",
                 "forfeit": "认输", "draw": "和棋", "win": "胜利"}


class ExitRequested(Exception):
    """Raised when standard input is closed, to leave the application cleanly."""


def _format_time(ts):
    if not ts:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(float(ts)))


class BattleApp:
    def __init__(self, db_path=DB_PATH, config_path=CONFIG_PATH):
        self.db = DatabaseManager(db_path)
        self.config = ConfigManager(config_path)
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    # ----- helpers -----------------------------------------------------------
    def ask(self, prompt=""):
        try:
            return input(prompt)
        except EOFError:
            raise ExitRequested() from None

    def shutdown(self):
        try:
            unfinished = len(self.db.get_unfinished_games())
            self.db.set_setting("last_exit_time", str(time.time()))
            self.db.set_setting("unfinished_battles", str(unfinished))
        finally:
            self.db.close()

    # ----- lobby -------------------------------------------------------------
    def show_header(self):
        last_exit = self.db.get_setting("last_exit_time")
        unfinished = self.db.get_unfinished_games()
        print("=" * 44)
        print("        棋类对战与数据统计系统")
        print("=" * 44)
        if last_exit:
            print(f"上次退出时间: {_format_time(float(last_exit))}")
        if unfinished:
            print(f"检测到 {len(unfinished)} 局未完成的对局，可通过【继续对局】恢复。")

    def show_main_menu(self):
        print("\n主菜单")
        for index, name in enumerate(MAIN_MENU, 1):
            print(f"  {index}. {name}")
        print("  (输入 c 进入系统配置)")

    def run(self):
        try:
            self.show_header()
            while True:
                self.show_main_menu()
                choice = self.ask("请选择功能编号: ").strip().lower()
                if choice == "c":
                    self.system_config_menu()
                    continue
                if not choice.isdigit() or not 1 <= int(choice) <= len(MAIN_MENU):
                    print("输入错误：请输入 1 至 5 之间的数字编号。")
                    continue
                action = int(choice)
                if action == 1:
                    self.start_new_battle()
                elif action == 2:
                    self.continue_battle()
                elif action == 3:
                    self.view_history()
                elif action == 4:
                    self.analysis_center()
                else:
                    print("感谢使用，再见！")
                    break
        except ExitRequested:
            print("\n检测到输入结束，系统即将退出。")
        except KeyboardInterrupt:
            print("\n系统已中断退出。")
        finally:
            self.shutdown()

    # ----- player selection --------------------------------------------------
    def select_player(self, title, exclude_id=None):
        while True:
            players = self.players.list_players()
            print(f"\n{title}")
            visible = [p for p in players if p.player_id != exclude_id]
            if visible:
                for player in visible:
                    print(f"  [{player.player_id}] {player.name}")
            else:
                print("  (暂无可选玩家)")
            raw = self.ask("输入玩家ID选择，n 新建玩家，0 返回: ").strip().lower()
            if raw == "0":
                return None
            if raw == "n":
                name = self.ask("请输入新玩家名称: ")
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称不能为空、不能超过20个字符且不能重复。")
                    continue
                print(f"已创建玩家 [{player.player_id}] {player.name}")
                return player
            if raw.isdigit():
                player = self.players.get_player(int(raw))
                if player is None:
                    print("未找到该玩家ID。")
                    continue
                if exclude_id is not None and player.player_id == exclude_id:
                    print("两位玩家不能相同。")
                    continue
                return player
            print("输入错误，请重新选择。")

    # ----- battles -----------------------------------------------------------
    def run_game(self, game):
        try:
            result = game.play()
        except KeyboardInterrupt:
            if game.recorder is not None:
                game.recorder.flush()
            print("\n对局已中断，已保存当前进度。")
            return
        except Exception as exc:  # keep the lobby alive on unexpected errors
            if game.recorder is not None:
                game.recorder.flush()
            print(f"\n对局出现异常，已保存最近的对局数据: {exc}")
            return
        if result == "suspended":
            print("对局已暂停，可在【继续对局】中恢复。")

    def start_new_battle(self):
        print("\n选择游戏类型:")
        print("  1. 五子棋")
        print("  2. 中国象棋")
        print("  0. 返回")
        choice = self.ask("请选择: ").strip()
        if choice == "0":
            return
        if choice not in GAME_CHOICES:
            print("输入错误，请输入 0、1 或 2。")
            return
        _, game_cls = GAME_CHOICES[choice]
        side_names = ("黑方", "白方") if game_cls is GomokuGame else ("红方", "黑方")
        player1 = self.select_player(f"选择第一位玩家（{side_names[0]}）")
        if player1 is None:
            return
        player2 = self.select_player(f"选择第二位玩家（{side_names[1]}）",
                                     exclude_id=player1.player_id)
        if player2 is None:
            return
        game = game_cls(player1, player2, self.db, self.config)
        self.run_game(game)

    def continue_battle(self):
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            print("当前没有未完成的对局。")
            return
        print("\n未完成的对局:")
        for g in unfinished:
            print(f"  [{g['game_id']}] {GAME_TYPE_NAMES.get(g['game_type'], g['game_type'])}  "
                  f"{g['player1_name']} vs {g['player2_name']}  步数:{g['total_moves']}  "
                  f"开始:{_format_time(g['start_time'])}")
        raw = self.ask("输入要继续的对局编号（0 返回）: ").strip()
        if raw == "0" or not raw:
            return
        selected = next((g for g in unfinished if str(g["game_id"]) == raw), None)
        if selected is None:
            print("未找到该对局编号。")
            return
        player1 = self.players.get_player(selected["player1_id"])
        player2 = self.players.get_player(selected["player2_id"])
        if player1 is None or player2 is None:
            print("对局玩家信息缺失，无法恢复。")
            return
        game_cls = GAME_CLASSES.get(selected["game_type"])
        if game_cls is None:
            print("未知的游戏类型，无法恢复。")
            return
        game = game_cls(player1, player2, self.db, self.config)
        try:
            game.resume(selected["game_id"], selected["move_sequence"])
        except ValueError as exc:
            print(f"对局恢复失败: {exc}")
            return
        print("对局已恢复。")
        self.run_game(game)

    # ----- history -----------------------------------------------------------
    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        print("\n编号 | 类型 | 玩家1 | 玩家2 | 开始时间 | 结束时间 | 步数 | 胜者 | 结果 | 状态")
        for g in games:
            print(f"{g['game_id']} | {GAME_TYPE_NAMES.get(g['game_type'], g['game_type'])} | "
                  f"{g['player1_name']} | {g['player2_name']} | {_format_time(g['start_time'])} | "
                  f"{_format_time(g['end_time'])} | {g['total_moves']} | "
                  f"{g['winner_name'] or '-'} | "
                  f"{VICTORY_NAMES.get(g['victory_result'], g['victory_result'] or '-')} | "
                  f"{STATUS_NAMES.get(g['status'], g['status'])}")
        raw = self.ask("输入对局编号查看详情（回车返回）: ").strip()
        if not raw:
            return
        selected = next((g for g in games if str(g["game_id"]) == raw), None)
        if selected is None:
            print("未找到该对局编号。")
            return
        print(f"\n对局 {selected['game_id']} 详情:")
        print(f"  关键走法: {selected['key_move_sequence'] or '-'}")
        print(f"  完整走法: {selected['move_sequence'] or '-'}")
        print("  操作日志:")
        logs = self.db.get_operation_logs(selected["game_id"])
        if not logs:
            print("    (无)")
        for log in logs:
            print(f"    [{_format_time(log['timestamp'])}] {log['operation_type']}: "
                  f"{log['description']}")

    # ----- analysis ----------------------------------------------------------
    def _select_game_type(self):
        raw = self.ask("选择游戏类型 1=五子棋 2=中国象棋: ").strip()
        if raw == "1":
            return "gomoku"
        if raw == "2":
            return "xiangqi"
        print("输入错误。")
        return None

    def _select_export_path(self, default_name):
        raw = self.ask(f"输入导出文件路径（回车默认 battle_data/{default_name}）: ").strip()
        return raw or os.path.join(DATA_DIR, default_name)

    def analysis_center(self):
        while True:
            print("\n数据分析中心")
            print("  1. 七日对局活跃度排名")
            print("  2. 玩家胜率统计")
            print("  3. 高频开局序列挖掘")
            print("  4. 开局热力图")
            print("  5. 导出分析结果（CSV）")
            print("  0. 返回")
            choice = self.ask("请选择: ").strip()
            if choice == "0":
                return
            if choice == "1":
                ranking = self.analytics.get_activity_ranking(7)
                if not ranking:
                    print("最近7天没有对局数据。")
                for index, (name, count) in enumerate(ranking, 1):
                    print(f"  第{index}名: {name}  {count} 局")
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                game_type = self._select_game_type()
                if game_type is None:
                    continue
                patterns = self.analytics.get_opening_patterns(game_type)
                if not patterns:
                    print("暂无足够的已结束对局用于挖掘。")
                for pattern in patterns[:20]:
                    print(f"  {pattern.sequence}  出现 {pattern.frequency} 局  "
                          f"支持度 {pattern.support:.2%}")
            elif choice == "4":
                game_type = self._select_game_type()
                if game_type is None:
                    continue
                print(self.analytics.get_opening_heatmap(game_type))
            elif choice == "5":
                self._export_menu()
            else:
                print("输入错误，请输入 0 至 5 之间的编号。")

    def _show_win_rates(self):
        raw = self.ask("输入玩家ID: ").strip()
        if not raw.isdigit():
            print("玩家ID必须为数字。")
            return
        player = self.players.get_player(int(raw))
        if player is None:
            print("未找到该玩家。")
            return
        print(f"\n{player.name} 的胜率:")
        print(f"  总体: {self.analytics.get_win_rate(player.player_id):.2%}")
        for game_type, name in GAME_TYPE_NAMES.items():
            print(f"  {name}: {self.analytics.get_win_rate(player.player_id, game_type):.2%}")
        period = self.ask("统计周期 1=周 2=月（回车默认周）: ").strip()
        period_name = PERIODS[1] if period == "2" else PERIODS[0]
        for item in self.analytics.get_win_rate_breakdown(player.player_id, period_name):
            print(f"  {GAME_TYPE_NAMES.get(item['game_type'], item['game_type'])} | "
                  f"{item['period']} | 对手:{item['opponent_level']} | "
                  f"胜率 {item['win_rate']:.2%} ({item['games']} 局)")

    def _export_menu(self):
        print("导出内容: 1=活跃度排名 2=玩家胜率 3=高频开局序列")
        choice = self.ask("请选择: ").strip()
        stamp = int(time.time())
        try:
            if choice == "1":
                path = self._select_export_path(f"activity_{stamp}.csv")
                saved = self.analytics.export_activity_csv(path, 7)
            elif choice == "2":
                raw = self.ask("输入玩家ID: ").strip()
                if not raw.isdigit():
                    print("玩家ID必须为数字。")
                    return
                path = self._select_export_path(f"winrate_{raw}_{stamp}.csv")
                saved = self.analytics.export_win_rate_csv(path, int(raw))
            elif choice == "3":
                game_type = self._select_game_type()
                if game_type is None:
                    return
                path = self._select_export_path(f"patterns_{game_type}_{stamp}.csv")
                saved = self.analytics.export_pattern_csv(path, game_type)
            else:
                print("输入错误。")
                return
        except OSError as exc:
            print(f"导出失败: {exc}")
            return
        print(f"导出完成: {saved}")

    # ----- system configuration ---------------------------------------------
    def system_config_menu(self):
        while True:
            style = STYLE_NAMES.get(self.config.display_style, self.config.display_style)
            print("\n系统配置")
            print("  1. 玩家管理（创建/删除）")
            print(f"  2. 棋盘显示样式（当前: {style}）")
            print("  3. 清空所有数据")
            print("  0. 返回")
            choice = self.ask("请选择: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self.manage_players()
            elif choice == "2":
                print("  1. 紧凑  2. 标准  3. 扩展")
                selected = self.ask("请选择样式: ").strip()
                if selected not in STYLE_CHOICES:
                    print("输入错误。")
                    continue
                if self.config.set_display_style(STYLE_CHOICES[selected]):
                    print(f"棋盘显示样式已切换为: {STYLE_NAMES[STYLE_CHOICES[selected]]}")
            elif choice == "3":
                confirm = self.ask("此操作将删除全部数据并恢复默认状态，输入 YES 确认: ")
                if confirm.strip() == "YES":
                    self.db.clear_all_data()
                    self.config.reset_to_default()
                    print("所有数据已清空，系统已恢复默认状态。")
                else:
                    print("已取消。")
            else:
                print("输入错误。")

    def manage_players(self):
        while True:
            print("\n玩家管理")
            players = self.players.list_players()
            if players:
                for player in players:
                    print(f"  [{player.player_id}] {player.name}")
            else:
                print("  (暂无玩家)")
            print("  1. 创建玩家  2. 删除玩家  0. 返回")
            choice = self.ask("请选择: ").strip()
            if choice == "0":
                return
            if choice == "1":
                name = self.ask("请输入玩家名称: ")
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称不能为空、不能超过20个字符且不能重复。")
                else:
                    print(f"已创建玩家 [{player.player_id}] {player.name}")
            elif choice == "2":
                raw = self.ask("请输入要删除的玩家ID: ").strip()
                if raw.isdigit() and self.players.delete_player(int(raw)):
                    print("玩家已删除。")
                else:
                    print("删除失败：未找到该玩家ID。")
            else:
                print("输入错误。")
