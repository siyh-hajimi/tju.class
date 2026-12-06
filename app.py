# -*- coding: utf-8 -*-
"""打包入口：双击 exe 时启动本地服务并自动打开浏览器。

普通 Python 运行时也能用：
    python app.py
"""
import sys
from pathlib import Path

# 打包后资源在 _MEIPASS，未打包时就是本文件所在目录
BASE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
sys.path.insert(0, str(BASE / "src"))

if __name__ == "__main__":
    import server

    server.main(["--open"] + sys.argv[1:])
