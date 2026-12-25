"""A-share research toolkit.

设计原则：
1. 原始数据与特征/标签分层存放，原始层不覆盖；
2. 特征只使用当日及历史信息；标签使用未来可交易价格；
3. 回测严格按 walk-forward + purge/embargo，信号日与成交日分离；
4. 所有下载均可断点续传、可审计。
"""

__version__ = "0.1.0"
