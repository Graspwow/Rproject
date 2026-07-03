#
#  Copyright 2024 The InfiniFlow Authors. All Rights Reserved.
#
#  Licensed under the Apache License, Version 2.0 (the "License");
#  you may not use this file except in compliance with the License.
#  You may obtain a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0
#
#  Unless required by applicable law or agreed to in writing, software
#  distributed under the License is distributed on an "AS IS" BASIS,
#  WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#  See the License for the specific language governing permissions and
#  limitations under the License.
#

"""
Canvas 监控系统
提供对 Canvas 应用和组件的全面监控功能
"""
import os
import logging

logger = logging.getLogger(__name__)

from .canvas_monitor import CanvasMonitor, monitor_canvas_execution
from .component_monitor import ComponentMonitor, monitor_component_call
from .canvas_monitor_new import (
    monitor_canvas_execution,
    monitor_component_execution,
    canvas_monitor
)
from .llm_monitor import LLMMonitor, monitor_llm_call, safe_llm_call, combined_llm_monitor, validate_canvas_run_io
from .safety_guard import SafetyGuard


def _initialize_langfuse():
    """
    自动初始化 Langfuse 配置
    Langfuse 3.0 使用环境变量进行配置
    """
    try:
        # 检查必需的环境变量
        public_key = os.getenv("LANGFUSE_PUBLIC_KEY")
        secret_key = os.getenv("LANGFUSE_SECRET_KEY")
        host = os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com")

        # 如果环境变量没有配置，尝试从配置文件读取并设置
        if not public_key or not secret_key:
            try:
                from .config import config_manager
                config = config_manager.langfuse_config

                if config and config.enabled and config.public_key and config.secret_key:
                    # 将配置文件中的值设置到环境变量
                    os.environ["LANGFUSE_PUBLIC_KEY"] = config.public_key
                    os.environ["LANGFUSE_SECRET_KEY"] = config.secret_key
                    os.environ["LANGFUSE_HOST"] = config.host

                    logger.info(f"✓ Langfuse 配置已从配置文件加载: {config.host}")
                    return True
                else:
                    logger.info("Langfuse 未配置或已禁用，监控功能将不可用")
                    return False
            except Exception as e:
                logger.debug(f"无法从配置文件读取 Langfuse 配置: {e}")
                logger.info("Langfuse 未配置，监控功能将不可用")
                return False
        else:
            logger.info(f"✓ Langfuse 配置已从环境变量加载: {host}")
            return True

    except Exception as e:
        logger.warning(f"Langfuse 初始化失败: {e}")
        return False


# 在模块导入时自动初始化
_langfuse_enabled = _initialize_langfuse()

__all__ = [
    'CanvasMonitor',
    'ComponentMonitor', 
    'LLMMonitor',
    'SafetyGuard',
    'monitor_canvas_execution',
    'monitor_component_call',
    'monitor_llm_call',
    'safe_llm_call',
    'combined_llm_monitor',
    'validate_canvas_run_io',
    'monitor_canvas_execution',
    'monitor_component_execution',
    'canvas_monitor',
]

def is_monitoring_enabled():
    """检查监控是否已启用"""
    return _langfuse_enabled


def get_monitoring_info():
    """获取监控系统信息"""
    try:
        from .config import config_manager
        return {
            "enabled": _langfuse_enabled,
            "host": os.getenv("LANGFUSE_HOST", "未配置"),
            "has_public_key": bool(os.getenv("LANGFUSE_PUBLIC_KEY")),
            "has_secret_key": bool(os.getenv("LANGFUSE_SECRET_KEY")),
            "canvas_monitoring": config_manager.langfuse_config.canvas_level_monitoring if config_manager.langfuse_config else False,
            "component_monitoring": config_manager.langfuse_config.component_level_monitoring if config_manager.langfuse_config else False,
        }
    except:
        return {
            "enabled": _langfuse_enabled,
            "has_public_key": bool(os.getenv("LANGFUSE_PUBLIC_KEY")),
            "has_secret_key": bool(os.getenv("LANGFUSE_SECRET_KEY")),
        }