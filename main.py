"""扫雷程序入口：创建界面并启动主循环。

运行方式：python main.py
"""

from ui import MinesweeperUI


def main() -> None:
    """启动游戏窗口。"""
    MinesweeperUI().run()


if __name__ == "__main__":
    main()
