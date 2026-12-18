"""Command line application: game lobby, system configuration, history and analysis menus."""
import os
import time

from data.analytics import AnalyticsCenter, GAME_TYPE_NAMES
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLE_NAMES, BOARD_STYLES, DATA_DIR, ConfigManager

GAME_TYPE_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}


class GameApp:
    def __init__(self, db_path=None, config_path=None):
        self.config = ConfigManager(config_path)
        self.db = DatabaseManager(db_path)
        self.player_manager = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    # ---- entry ----
    def run(self):
        print("\n欢迎使用棋类对战与数据统计系统")
        self._report_unfinished()
        try:
            while True:
                self._print_main_menu()
                choice = self.ask_choice("请输入功能编号(1-5): ", 1, 5)
                if choice == 1:
                    self.start_new_battle()
                elif choice == 2:
                    self.continue_battle()
                elif choice == 3:
                    self.view_history()
                elif choice == 4:
                    self.analysis_center()
                else:
                    print("感谢使用，再见！")
                    break
        except (KeyboardInterrupt, EOFError):
            print("\n检测到异常退出，未完成对局已自动保存。")
        finally:
            self.config.save()
            self.db.close()

    @staticmethod
    def _print_main_menu():
        print("\n========== 棋类对战与数据统计系统 ==========")
        print("1. 开始新对局")
        print("2. 继续对局")
        print("3. 查看历史数据")
        print("4. 数据分析中心")
        print("5. 退出系统")

    def _report_unfinished(self):
        info = self.config.get_unfinished_game()
        if info:
            print(f"检测到上次未完成的对局(编号 {info.get('game_id')})，可通过【2. 继续对局】恢复。")

    def ask_choice(self, prompt, low, high):
        while True:
            text = input(prompt).strip()
            if text.isdigit() and low <= int(text) <= high:
                return int(text)
            print(f"输入无效，请输入 {low} 到 {high} 之间的数字。")

    # ---- helpers ----
    def _name_of(self, player_id):
        if player_id is None:
            return "-"
        name = self.db.get_player_name(player_id)
        return name if name is not None else "已删除玩家"

    def _player_from_db(self, player_id):
        player = self.player_manager.get_player(player_id)
        return player if player is not None else Player(player_id, "已删除玩家")

    @staticmethod
    def _format_time(timestamp):
        if not timestamp:
            return "-"
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(timestamp))

    @staticmethod
    def _create_game(game_type, player1, player2, db, config):
        if game_type == "gomoku":
            return GomokuGame(player1, player2, db, config)
        return XiangqiGame(player1, player2, db, config)

    def create_player_interactive(self):
        name = input("请输入新玩家昵称(1-12个字符): ").strip()
        player = self.player_manager.create_player(name)
        if player is None:
            print("创建失败：昵称为空、过长、已存在，或玩家数量已达上限(20人)。")
        else:
            print(f"已创建玩家 {player.name}（编号 {player.player_id}）")
        return player

    def select_player(self, title, exclude=None):
        """Returns a Player, or None when the user chooses to go back."""
        while True:
            players = self.player_manager.list_players()
            print(f"\n{title}")
            if not players:
                print("  (暂无玩家)")
            for player in players:
                print(f"  {player.player_id}. {player.name}")
            print("  n. 新建玩家    0. 返回")
            text = input("请输入玩家编号: ").strip().lower()
            if text == "0":
                return None
            if text == "n":
                player = self.create_player_interactive()
                if player is not None:
                    return player
                continue
            if text.isdigit():
                selected = next((p for p in players if p.player_id == int(text)), None)
                if selected is None:
                    print("编号不存在，请重新选择。")
                    continue
                if exclude is not None and selected.player_id == exclude.player_id:
                    print("两位玩家不能相同。")
                    continue
                return selected
            print("输入无效，请输入玩家编号、n 或 0。")

    # ---- 1. start new battle ----
    def start_new_battle(self):
        while True:
            print("\n===== 开始新对局 =====")
            print("1. 五子棋    2. 中国象棋    3. 系统配置    0. 返回")
            choice = self.ask_choice("请选择: ", 0, 3)
            if choice == 0:
                return
            if choice == 3:
                self.system_config()
                continue
            game_type = "gomoku" if choice == 1 else "xiangqi"
            first_title = "请选择第一位玩家(黑子)" if game_type == "gomoku" else "请选择第一位玩家(红方)"
            second_title = "请选择第二位玩家(白子)" if game_type == "gomoku" else "请选择第二位玩家(黑方)"
            player1 = self.select_player(first_title)
            if player1 is None:
                continue
            player2 = self.select_player(second_title, exclude=player1)
            if player2 is None:
                continue
            game = self._create_game(game_type, player1, player2, self.db, self.config)
            game.start_game()
            game.run()
            return

    # ---- 2. continue battle ----
    def continue_battle(self):
        games = self.db.get_ongoing_games()
        if not games:
            print("没有未完成的对局。")
            return
        print("\n===== 未完成的对局 =====")
        self._print_game_table(games)
        text = input("请输入要继续的对局编号(回车返回): ").strip()
        if not text:
            return
        if not text.isdigit():
            print("输入无效，请输入对局编号。")
            return
        record = next((g for g in games if g["game_id"] == int(text)), None)
        if record is None:
            print("未找到该未完成对局。")
            return
        player1 = self._player_from_db(record["player1_id"])
        player2 = self._player_from_db(record["player2_id"])
        game = self._create_game(record["game_type"], player1, player2, self.db, self.config)
        try:
            game.resume_game(record["game_id"])
        except ValueError as exc:
            print(f"无法继续该对局：{exc}")
            return
        print(f"已恢复对局 {record['game_id']}，已走 {len(game.history)} 手。")
        game.run()

    def _print_game_table(self, games):
        header = (f"{'编号':>5} {'类型':<8} {'黑/红方':<10} {'白/黑方':<10} "
                  f"{'开始时间':<17} {'手数':>4} {'状态':<8} 胜者")
        print(header)
        for g in games:
            if g["status"] == "finished":
                winner = self._name_of(g["winner_id"]) if g["winner_id"] is not None else "平局"
            else:
                winner = "-"
            print(f"{g['game_id']:>5} {GAME_TYPE_LABELS.get(g['game_type'], g['game_type']):<8} "
                  f"{self._name_of(g['player1_id']):<10} {self._name_of(g['player2_id']):<10} "
                  f"{self._format_time(g['start_time']):<17} {g['total_moves']:>4} "
                  f"{g['status']:<8} {winner}")

    # ---- 3. history ----
    def view_history(self):
        games = self.db.get_all_games()
        if not games:
            print("暂无历史对局记录。")
            return
        print("\n===== 历史对局 =====")
        self._print_game_table(games)
        text = input("输入对局编号查看完整走法(回车返回): ").strip()
        if not text:
            return
        if not text.isdigit():
            print("输入无效，请输入对局编号。")
            return
        game = next((g for g in games if g["game_id"] == int(text)), None)
        if game is None:
            print("未找到该对局。")
            return
        print(f"对局 {game['game_id']} 结束时间: {self._format_time(game['end_time'])}")
        print(f"走法序列: {game['move_sequence'] or '（无）'}")

    # ---- 4. analysis center ----
    def analysis_center(self):
        while True:
            print("\n===== 数据分析中心 =====")
            print("1. 近7天活跃度排行")
            print("2. 胜率统计")
            print("3. 高频走法序列挖掘")
            print("4. 开局热力图(五子棋)")
            print("5. 导出分析结果(CSV)")
            print("0. 返回")
            choice = self.ask_choice("请选择: ", 0, 5)
            if choice == 0:
                return
            if choice == 1:
                self._show_activity()
            elif choice == 2:
                self._show_win_rate()
            elif choice == 3:
                self._show_sequences()
            elif choice == 4:
                print(self.analytics.render_heatmap(self.analytics.get_opening_heatmap("gomoku", 10)))
            else:
                self._export()

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        print("\n排名  玩家          近7天对局数")
        for rank, (name, count) in enumerate(ranking, start=1):
            print(f"{rank:>4}  {name:<12}  {count}")
        if not ranking:
            print("暂无玩家数据。")

    def _show_win_rate(self):
        players = self.player_manager.list_players()
        if not players:
            print("暂无玩家数据。")
            return
        for player in players:
            print(f"  {player.player_id}. {player.name}")
        text = input("请输入玩家编号(回车返回): ").strip()
        if not text.isdigit() or not any(p.player_id == int(text) for p in players):
            if text:
                print("输入无效或玩家不存在。")
            return
        player_id = int(text)
        print("1. 全部  2. 五子棋  3. 中国象棋")
        choice = self.ask_choice("请选择游戏类型: ", 1, 3)
        game_type = {1: None, 2: "gomoku", 3: "xiangqi"}[choice]
        rate = self.analytics.get_win_rate(player_id, game_type)
        print(f"{GAME_TYPE_NAMES[game_type]} 总胜率: {rate:.1%}")
        for period, label in (("weekly", "周"), ("monthly", "月")):
            print(f"按{label}统计:")
            rows = self.analytics.get_win_rate_by_period(player_id, period)
            if not rows:
                print("  暂无数据")
            for name, period_rate, total in rows:
                print(f"  {name}: 胜率 {period_rate:.1%}（{total} 场）")
        print("按对手水平统计:")
        levels = self.analytics.get_win_rate_by_opponent_level(player_id)
        if not levels:
            print("  暂无数据")
        for level, (level_rate, total) in levels.items():
            print(f"  对手{level}水平: 胜率 {level_rate:.1%}（{total} 场）")

    def _show_sequences(self):
        for game_type in ("gomoku", "xiangqi"):
            print(f"\n{GAME_TYPE_NAMES[game_type]} 高频走法序列(最小支持度2):")
            patterns = self.analytics.get_frequent_sequences(game_type, min_support=2)
            if not patterns:
                print("  暂无满足条件的序列")
            for pattern, support in patterns:
                print(f"  {' → '.join(pattern)}    支持度: {support}")

    def _export(self):
        default_path = os.path.join(DATA_DIR, "analysis_export.csv")
        path = input(f"请输入导出路径(回车使用 {default_path}): ").strip() or default_path
        try:
            self.analytics.export_csv(path)
            print(f"分析结果已导出到: {path}")
        except OSError as exc:
            print(f"导出失败: {exc}")

    # ---- 5. system configuration (reached from 1. 开始新对局 -> 3) ----
    def system_config(self):
        while True:
            style_name = BOARD_STYLE_NAMES[self.config.get_board_style()]
            print("\n===== 系统配置 =====")
            print("1. 玩家管理")
            print(f"2. 棋盘显示模式(当前: {style_name})")
            print("3. 清空所有数据并恢复默认状态")
            print("0. 返回")
            choice = self.ask_choice("请选择: ", 0, 3)
            if choice == 0:
                return
            if choice == 1:
                self.player_management()
            elif choice == 2:
                self._choose_board_style()
            else:
                confirm = input("此操作将删除所有对局与玩家数据并恢复默认设置，输入 YES 确认: ").strip()
                if confirm == "YES":
                    self.db.clear_all_data()
                    self.config.reset()
                    print("系统已恢复默认状态。")
                else:
                    print("已取消。")

    def _choose_board_style(self):
        print("1. 紧凑(compact)  2. 标准(standard)  3. 扩展(expanded)")
        choice = self.ask_choice("请选择显示模式: ", 1, 3)
        style = BOARD_STYLES[choice - 1]
        if self.config.set_board_style(style):
            print(f"棋盘显示模式已切换为: {BOARD_STYLE_NAMES[style]}")
        else:
            print("保存配置失败。")

    def player_management(self):
        while True:
            players = self.player_manager.list_players()
            print("\n===== 玩家管理 =====")
            if not players:
                print("  (暂无玩家)")
            for player in players:
                print(f"  {player.player_id}. {player.name}")
            print("1. 新建玩家    2. 删除玩家    0. 返回")
            choice = self.ask_choice("请选择: ", 0, 2)
            if choice == 0:
                return
            if choice == 1:
                self.create_player_interactive()
            else:
                text = input("请输入要删除的玩家编号: ").strip()
                if not text.isdigit():
                    print("输入无效，请输入玩家编号。")
                    continue
                if self.player_manager.delete_player(int(text)):
                    print("玩家已删除（历史对局记录保留）。")
                else:
                    print("未找到该玩家。")
