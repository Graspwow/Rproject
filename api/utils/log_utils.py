import logging
import os
import sys
from logging.handlers import TimedRotatingFileHandler
from threading import Lock
from typing import Optional


class LoggerFactory:
    """
    一个日志工厂类，用于创建和管理日志记录器。
    支持不同的日志输出方式（控制台或文件），并可以方便地配置日志格式。
    """

    formatter_pattern = "%(asctime)-15s %(levelname)-8s (%(process)d) %(filename)-20s:%(lineno)-4d - %(message)s"

    # 跟日志配置-控制台输出
    root_formatter = logging.Formatter(formatter_pattern)
    for handler in logging.root.handlers[:]:
        logging.root.removeHandler(handler)
    root_console_handler = logging.StreamHandler(sys.stdout)
    root_console_handler.setFormatter(root_formatter)
    logging.root.addHandler(root_console_handler)
    logging.root.setLevel(logging.INFO)

    # 保存已创建的日志记录器和对应的路径
    _loggers = {}
    _lock = Lock()

    @staticmethod
    def init_logger(logger_name: str, log_path: Optional[str] = None, level: int = logging.INFO,
                    use_root=False) -> logging.Logger:
        """
        初始化日志记录器。

        :param logger_name: 日志记录器的名称
        :param log_path: 日志文件路径。如果为空，则仅输出到控制台。
        :param level: 日志记录级别
        :param use_root: 是否使用根日志输出
        :return: 配置好的日志记录器
        :raises ValueError: 如果 logger_name 已存在但 log_path 不一致
        """
        with LoggerFactory._lock:
            # 检查是否已存在该名称的日志记录器
            if logger_name in LoggerFactory._loggers:
                existing_log_path = LoggerFactory._loggers[logger_name]
                if log_path and existing_log_path != log_path:
                    raise ValueError(f"Logger '{logger_name}' 已存在，但 log_path 不一致：\n"
                                     f"现有路径: {existing_log_path}, 提供路径: {log_path}")
                return logging.getLogger(logger_name)
            if use_root:
                logger = logging.root
            else:
                logger = LoggerFactory.new_logger(logger_name, level)

            # 格式化器
            formatter = logging.Formatter(LoggerFactory.formatter_pattern)

            # PyCharm 启动时，仅输出到控制台
            if os.getenv('PYCHARM_HOSTED') == "1" or log_path is None:
                console_handler = logging.StreamHandler(sys.stdout)
                console_handler.setFormatter(formatter)
                logger.addHandler(console_handler)
                logger.info(f"{logger_name}启动方式: PyCharm 或仅控制台输出")
                LoggerFactory._loggers[logger_name] = None
            else:
                # 确保日志目录存在
                log_dir = os.path.dirname(log_path)
                if not os.path.exists(log_dir):
                    os.makedirs(log_dir, exist_ok=True)

                # 按天滚动日志文件，并保留最近7天的日志
                file_handler = TimedRotatingFileHandler(log_path, when='D', interval=1, backupCount=7, encoding='utf-8')
                file_handler.setFormatter(formatter)

                # 控制台处理器
                # console_handler = logging.StreamHandler(sys.stdout)
                # console_handler.setFormatter(formatter)

                logger.addHandler(file_handler)
                # logger.addHandler(console_handler)

                logger.info(f"{logger_name} 启动方式: 脚本启动，日志路径: {log_path}")
                LoggerFactory._loggers[logger_name] = log_path

            return logger

    @staticmethod
    def new_logger(name, level):
        logger = logging.getLogger(name)
        logger.propagate = False
        logger.setLevel(level)
        return logger
