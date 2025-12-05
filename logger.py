"""
日志模块
统一的日志管理
"""

import logging
import os
from datetime import datetime

# 日志配置
LOG_FILE = os.path.join(os.path.dirname(__file__), "realtime_subtitle.log")
LOG_LEVEL = "INFO"


def clear_log():
    """清理日志文件"""
    if os.path.exists(LOG_FILE):
        try:
            os.remove(LOG_FILE)
        except:
            pass


def setup_logger(name: str = "RealtimeSubtitle") -> logging.Logger:
    """
    设置日志记录器
    
    Args:
        name: 日志记录器名称
    
    Returns:
        配置好的日志记录器
    """
    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, LOG_LEVEL.upper(), logging.INFO))
    
    # 如果已经有处理器，不重复添加
    if logger.handlers:
        return logger
    
    # 创建文件处理器
    file_handler = logging.FileHandler(LOG_FILE, encoding='utf-8')
    file_handler.setLevel(logging.DEBUG)
    
    # 创建格式化器
    formatter = logging.Formatter(
        '%(asctime)s [%(levelname)s] %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    file_handler.setFormatter(formatter)
    
    # 添加处理器
    logger.addHandler(file_handler)
    
    return logger


# 启动时清理旧日志
clear_log()

# 全局日志记录器
logger = setup_logger()


def log_info(message: str):
    """记录信息日志"""
    logger.info(message)


def log_debug(message: str):
    """记录调试日志"""
    logger.debug(message)


def log_warning(message: str):
    """记录警告日志"""
    logger.warning(message)


def log_error(message: str):
    """记录错误日志"""
    logger.error(message)


def log_performance(message: str):
    """记录性能日志"""
    logger.info(f"[PERF] {message}")
