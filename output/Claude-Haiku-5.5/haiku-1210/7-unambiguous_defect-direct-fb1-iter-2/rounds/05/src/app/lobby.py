"""Main lobby: main menu, battle start/continue, history, analysis center and system configuration."""
import os
import time
from datetime import datetime

from data.analytics import AnalyticsCenter, render_heatmap
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES, DEFAULT_DATA_DIR, ConfigManager
from utils.console import confirm, prompt_choice, prompt_text

GAME_TYPE_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
RESULT_TEXT = {
    "five_in_a_row": "五连获胜",
    "forfeit": "认输",
    "resign": "认输",
    "draw": "和棋",
    "checkmate": "将死",
    "stalemate": "困毙（无子可动）",
}
EXPORT_DIR = os.path.join(DEFAULT_DATA_DIR, "exports")


def _fmt_time(ts):
    if not ts:
        return "-"
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")


class Lobby:
    def __init__(self, db_manager=None, config_manager=None):
        self.config = config_manager or ConfigManager()
        self.db = db_manager or DatabaseManager()
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    # ----- main loop ---------------------------------------------------------
    def run(self):
        print("=" * 44)
        print("     棋类对战与数据统计系统")
        print("=" * 44)
        self._report_unfinished()
        try:
            while True:
                self._print_main_menu()
                choice = prompt_choice("请输入功能编号 [1-5]: ", ["1", "2", "3", "4", "5"])
                if choice == "1":
                    self.start_new_battle()
                elif choice == "2":
                    self.continue_battle()
                elif choice == "3":
                    self.view_history()
                elif choice == "4":
                    self.analysis_center()
                else:
                    break
        except KeyboardInterrupt:
            print("\n检测到中断信号。")
        finally:
            self.exit_system()

    def _print_main_menu(self):
        print("\n========== 主菜单 ==========")
        print("1. 开始新对局")
        print("2. 继续对局")
        print("3. 查看历史数据")
        print("4. 数据分析中心")
        print("5. 退出系统")
        print("=" * 28)

    def _report_unfinished(self):
        unfinished = self.db.list_unfinished_games()
        if unfinished:
            print(f"检测到 {len(unfinished)} 局未完成对局，可通过“继续对局”恢复。")

    def exit_system(self):
        unfinished = [g["id"] for g in self.db.list_unfinished_games()]
        self.config.record_exit(unfinished)
        self.db.close()
        print("感谢使用，再见！")

    # ----- helpers -----------------------------------------------------------
    def _player_names(self):
        return {p.player_id: p.name for p in self.players.list_players()}

    def _create_player_interactive(self):
        name = prompt_text(f"请输入新玩家名称（1-12个非空白字符）: ")
        player = self.players.create_player(name)
        if player is None:
            print("创建失败：名称为空/包含空白/重复，或玩家数量已达上限。")
        else:
            print(f"玩家创建成功：[{player.player_id}] {player.name}")
        return player

    def _select_player(self, title, exclude_id=None):
        while True:
            players = self.players.list_players()
            print(f"\n{title}")
            if not players:
                print("  （暂无玩家）")
            for player in players:
                print(f"  [{player.player_id}] {player.name}")
            text = prompt_text("输入玩家编号选择，n=新建玩家，回车=取消: ")
            if text == "":
                return None
            if text.lower() == "n":
                self._create_player_interactive()
                continue
            if not text.isdigit():
                print("输入无效：请输入玩家编号。")
                continue
            player = self.players.get_player(int(text))
            if player is None:
                print("未找到该玩家。")
                continue
            if exclude_id is not None and player.player_id == exclude_id:
                print("两名玩家不能相同，请重新选择。")
                continue
            return player

    def _create_game(self, game_type, player1, player2):
        if game_type == "gomoku":
            return GomokuGame(player1, player2, self.db, self.config)
        return XiangqiGame(player1, player2, self.db, self.config)

    def _print_result(self, game):
        reason = RESULT_TEXT.get(game.result_reason, game.result_reason)
        if game.winner is None:
            print(f"对局结束：平局（{reason}）")
        else:
            print(f"对局结束：{game.winner.name} 获胜（{reason}）")
        print("对局数据已保存。")

    # ----- battles -----------------------------------------------------------
    def start_new_battle(self):
        while True:
            print("\n--- 开始新对局 ---")
            print("1. 五子棋")
            print("2. 中国象棋")
            print("3. 系统配置")
            print("0. 返回主菜单")
            choice = prompt_choice("请选择: ", ["0", "1", "2", "3"])
            if choice == "0":
                return
            if choice == "3":
                self.system_config()
                continue
            game_type = "gomoku" if choice == "1" else "xiangqi"
            first = "黑子" if game_type == "gomoku" else "红方(先手)"
            second = "白子" if game_type == "gomoku" else "黑方"
            player1 = self._select_player(f"选择{first}玩家")
            if player1 is None:
                continue
            player2 = self._select_player(f"选择{second}玩家", exclude_id=player1.player_id)
            if player2 is None:
                continue
            game = self._create_game(game_type, player1, player2)
            result = game.play()
            if result == "finished":
                self._print_result(game)
            else:
                print("对局已暂存。")
            return

    def continue_battle(self):
        unfinished = self.db.list_unfinished_games()
        if not unfinished:
            print("当前没有未完成的对局。")
            return
        names = self._player_names()
        print("\n--- 未完成对局 ---")
        for index, game in enumerate(unfinished, start=1):
            print(f"{index}. [ID {game['id']}] {GAME_TYPE_NAMES.get(game['game_type'], game['game_type'])} "
                  f"{names.get(game['player1_id'], '?')} vs {names.get(game['player2_id'], '?')} "
                  f"开始于 {_fmt_time(game['start_time'])}")
        text = prompt_text("输入序号继续对局（回车取消）: ")
        if text == "":
            return
        if not text.isdigit() or not (1 <= int(text) <= len(unfinished)):
            print("输入无效：请输入列表中的序号。")
            return
        record = unfinished[int(text) - 1]
        player1 = self.players.get_player(record["player1_id"])
        player2 = self.players.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            print("对局玩家信息已丢失，无法恢复该对局。")
            return
        game = self._create_game(record["game_type"], player1, player2)
        try:
            game.restore(record["id"], self.db.load_moves(record["id"]), record["start_time"])
        except ValueError as exc:
            print(f"恢复失败：{exc}")
            return
        print("对局已从缓存中恢复。")
        result = game.play()
        if result == "finished":
            self._print_result(game)
        else:
            print("对局已暂存。")

    # ----- history -----------------------------------------------------------
    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = self._player_names()
        print(f"\n{'ID':>4}  {'类型':<8}{'红/黑方(先手/后手)':<24}{'开始时间':<20}"
              f"{'结束时间':<20}{'步数':>5}  {'胜者':<12}{'状态':<12}")
        for g in games:
            p1 = names.get(g["player1_id"], "?")
            p2 = names.get(g["player2_id"], "?")
            winner = names.get(g["winner_id"], "-") if g["winner_id"] else ("平局" if g["status"] == "finished" else "-")
            status = "已结束" if g["status"] == "finished" else "进行中"
            print(f"{g['id']:>4}  {GAME_TYPE_NAMES.get(g['game_type'], g['game_type']):<8}"
                  f"{p1 + ' vs ' + p2:<24}{_fmt_time(g['start_time']):<20}"
                  f"{_fmt_time(g['end_time']):<20}{g['total_moves']:>5}  {winner:<12}{status:<12}")
        text = prompt_text("输入对局ID查看详情（回车返回）: ")
        if text == "":
            return
        if not text.isdigit():
            print("输入无效：请输入对局ID。")
            return
        self._show_game_detail(int(text), names)

    def _show_game_detail(self, game_id, names):
        g = self.db.get_game(game_id)
        if g is None:
            print("未找到该对局。")
            return
        print(f"\n--- 对局详情 ID {g['id']} ---")
        print(f"对局类型: {GAME_TYPE_NAMES.get(g['game_type'], g['game_type'])}")
        print(f"红/黑方(先手/后手): {names.get(g['player1_id'], '?')} / {names.get(g['player2_id'], '?')}")
        print(f"开始时间: {_fmt_time(g['start_time'])}")
        print(f"结束时间: {_fmt_time(g['end_time'])}")
        print(f"总步数: {g['total_moves']}")
        print(f"胜者: {names.get(g['winner_id'], '无/平局') if g['winner_id'] else '无/平局'}")
        print(f"状态: {'已结束' if g['status'] == 'finished' else '进行中'}")
        print(f"结果原因: {RESULT_TEXT.get(g['result_reason'], g['result_reason'] or '-')}")
        print(f"关键走法序列: {g['move_sequence'] or '-'}")
        print(f"创建时间: {_fmt_time(g['created_at'])}")
        print("操作日志:")
        logs = self.db.get_operation_logs(game_id)
        if not logs:
            print("  （无）")
        for log in logs:
            print(f"  {_fmt_time(log['timestamp'])} {log['operation']} {log['detail'] or ''}")

    # ----- analysis center ---------------------------------------------------
    def analysis_center(self):
        while True:
            print("\n--- 数据分析中心 ---")
            print("1. 最近7日对局频次排行")
            print("2. 胜率统计")
            print("3. 高频走法序列与开局热力图")
            print("4. 导出分析结果(CSV)")
            print("0. 返回主菜单")
            choice = prompt_choice("请选择: ", ["0", "1", "2", "3", "4"])
            if choice == "0":
                return
            if choice == "1":
                self._show_activity()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                self._show_sequences()
            else:
                self._export_menu()

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("最近7天暂无对局数据。")
            return
        print("\n最近7天对局频次排行（滑动窗口统计）:")
        for index, (name, count) in enumerate(ranking, start=1):
            print(f"  第{index}名  {name:<12} {count} 局")

    def _select_game_type(self):
        print("对局类型: 0=全部 1=五子棋 2=中国象棋")
        choice = prompt_choice("请选择: ", ["0", "1", "2"])
        return {"0": None, "1": "gomoku", "2": "xiangqi"}[choice]

    def _show_win_rates(self):
        player = self._select_player("选择要查看胜率的玩家")
        if player is None:
            return
        game_type = self._select_game_type()
        overall = self.analytics.get_win_rate(player.player_id, game_type)
        print(f"\n{player.name} 总胜率: {overall:.2%}")
        for period in ("weekly", "monthly"):
            rates = self.analytics.get_win_rate_by_period(player.player_id, period, game_type)
            label = "周" if period == "weekly" else "月"
            print(f"按{label}胜率:")
            if not rates:
                print("  （暂无数据）")
            for key, rate in rates.items():
                print(f"  {key}: {rate:.2%}")
        print("按对手等级胜率:")
        for label, rate in self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type).items():
            print(f"  {label}: {rate:.2%}")

    def _show_sequences(self):
        game_type = self._select_game_type()
        patterns = self.analytics.mine_frequent_sequences(game_type, min_support=2, max_length=3)
        print("\n高频走法序列（前10手，支持度>=2）:")
        if not patterns:
            print("  （暂无足够数据）")
        for pattern, support in patterns[:10]:
            print(f"  {' -> '.join(pattern)}  (出现 {support} 局)")
        heatmap_type = game_type or "gomoku"
        grid = self.analytics.get_opening_heatmap(heatmap_type)
        print("\n" + render_heatmap(grid, heatmap_type))

    def _export_menu(self):
        print("1. 玩家胜率汇总  2. 最近7日活跃度排行")
        choice = prompt_choice("请选择导出内容: ", ["1", "2"])
        stamp = time.strftime("%Y%m%d_%H%M%S")
        if choice == "1":
            path = os.path.join(EXPORT_DIR, f"player_summary_{stamp}.csv")
            self.analytics.export_player_summary(path)
        else:
            path = os.path.join(EXPORT_DIR, f"activity_ranking_{stamp}.csv")
            self.analytics.export_activity_ranking(path, days=7)
        print(f"分析结果已导出：{path}")

    # ----- system configuration ----------------------------------------------
    def system_config(self):
        while True:
            print("\n--- 系统配置 ---")
            print("1. 玩家管理")
            print("2. 棋盘显示样式")
            print("3. 清空所有数据")
            print("0. 返回")
            choice = prompt_choice("请选择: ", ["0", "1", "2", "3"])
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._set_board_style()
            else:
                self._clear_all_data()

    def _manage_players(self):
        while True:
            players = self.players.list_players()
            print("\n--- 玩家管理 ---")
            if not players:
                print("  （暂无玩家）")
            for player in players:
                print(f"  [{player.player_id}] {player.name}")
            print("1. 创建玩家  2. 删除玩家  0. 返回")
            choice = prompt_choice("请选择: ", ["0", "1", "2"])
            if choice == "0":
                return
            if choice == "1":
                self._create_player_interactive()
            else:
                text = prompt_text("输入要删除的玩家编号: ")
                if not text.isdigit():
                    print("输入无效：请输入玩家编号。")
                    continue
                if confirm(f"确认删除玩家 {text}?"):
                    if self.players.delete_player(int(text)):
                        print("玩家已删除。")
                    else:
                        print("未找到该玩家。")

    def _set_board_style(self):
        current = self.config.get_board_style()
        print(f"\n当前棋盘样式: {STYLE_NAMES.get(current, current)}")
        print("1. 紧凑  2. 标准  3. 扩展  0. 返回")
        choice = prompt_choice("请选择: ", ["0", "1", "2", "3"])
        if choice == "0":
            return
        style = BOARD_STYLES[int(choice) - 1]
        self.config.set_board_style(style)
        print(f"棋盘样式已切换为: {STYLE_NAMES[style]}")

    def _clear_all_data(self):
        if not confirm("确认清空所有对局与玩家数据并恢复默认设置？此操作不可恢复"):
            print("已取消。")
            return
        self.db.clear_all_data()
        self.config.reset_to_default()
        print("所有数据已清空，系统已恢复默认状态。")
