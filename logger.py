"""
日志模块
统一的日志管理
"""

import logging
import os
from datetime import datetime

# 日志配置
LOG_FILE = os.path.join(os.path.dirname(__file__), "realtime_subtitle.log")
LOG_LEVEL = "DEBUG"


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
    
    if logger.handlers:
        return logger
    
    file_handler = logging.FileHandler(LOG_FILE, encoding='utf-8')
    file_handler.setLevel(logging.DEBUG)
    
    formatter = logging.Formatter(
        '%(asctime)s [%(levelname)s] %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    file_handler.setFormatter(formatter)
    
    logger.addHandler(file_handler)
    
    return logger


clear_log()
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
