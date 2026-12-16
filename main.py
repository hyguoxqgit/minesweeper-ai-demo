"""扫雷程序入口：创建界面并启动主循环。

运行方式：python main.py
启动后进入主菜单，可选择单人模式或双人竞速（PvP）。
"""

from ui import App


def main() -> None:
    """启动应用，进入主菜单。"""
    App().run()


if __name__ == "__main__":
    main()
