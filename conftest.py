# 讓 pytest 將 discord_bot/ 加入 sys.path，支援扁平與套件匯入
import sys
import os

sys.path.insert(0, os.path.dirname(__file__))
