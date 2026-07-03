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
监控系统配置模块
"""

from typing import List, Optional
from dataclasses import dataclass, field
from pydantic import BaseModel
from api.utils import get_base_config
import time
from pathlib import Path
from typing import Any, Dict
from loguru import logger


class LangfuseConfig(BaseModel):
    """Langfuse 配置模型"""
    enabled: bool = True
    public_key: str = ""
    secret_key: str = ""
    host: str = "https://cloud.langfuse.com"
    project_name: str = "xingtu-rag"
    trace_name: str = "Canvas-Monitoring"
    safety_enabled: bool = True
    performance_monitoring: bool = True
    error_tracking: bool = True
    component_level_monitoring: bool = True
    canvas_level_monitoring: bool = True


class SafetyConfig(BaseModel):
    """安全围栏配置"""
    enabled: bool = True
    keywords_file_path: str = "rag/monitoring/keywords.txt"
    sensitive_topics: List[str] = field(default_factory=lambda: [
        "财务信息", "个人隐私", "医疗建议", "非法活动", "政治敏感", "暴力内容"
    ])
    max_retry: int = 3
    rejection_response: str = "抱歉，我无法回答这个问题"
    safety_prompt: str = "你是一个安全助手，请避免提供任何关于{topics}的信息。"
    input_validation: bool = True
    output_validation: bool = True


@dataclass
class MonitorMetrics:
    """监控指标"""
    model_name: str = "unknown"
    model_type: str = "llm"
    tenant_id: str = "unknown"
    component_id: str = ""
    component_name: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    latency_ms: float = 0.0
    cost_usd: float = 0.0
    success: bool = True
    error_message: Optional[str] = None
    safety_intercepted: bool = False
    safety_reason: Optional[str] = None


class ConfigManager:
    """配置管理器"""
    
    _instance = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self):
        if hasattr(self, '_initialized'):
            return
        
        self._initialized = True
        self.langfuse_config = self._load_langfuse_config()
        self.safety_config = self._load_safety_config()
        # 读取 nemoguardrails 配置路径和模型
        safety_base = get_base_config("safety", {})
        self.nemoguardrails_config_path = safety_base.get("nemoguardrails_config_path", "./rails_config")
        self.nemoguardrails_model = safety_base.get("nemoguardrails_model", "nvidia/llama-3.1-nemoguard-8b-content-safety")
    
    def _load_langfuse_config(self) -> LangfuseConfig:
        """加载 Langfuse 配置"""
        try:
            langfuse_config = get_base_config("langfuse", {})
            return LangfuseConfig(
                enabled=langfuse_config.get("enabled", True),
                public_key=langfuse_config.get("public_key", ""),
                secret_key=langfuse_config.get("secret_key", ""),
                host=langfuse_config.get("host", "https://cloud.langfuse.com"),
                project_name=langfuse_config.get("project_name", "xingtu-rag"),
                trace_name=langfuse_config.get("trace_name", "Canvas-Monitoring"),
                safety_enabled=langfuse_config.get("safety_enabled", True),
                performance_monitoring=langfuse_config.get("performance_monitoring", True),
                error_tracking=langfuse_config.get("error_tracking", True),
                component_level_monitoring=langfuse_config.get("component_level_monitoring", True),
                canvas_level_monitoring=langfuse_config.get("canvas_level_monitoring", True)
            )
        except Exception as e:
            import logging
            logging.warning(f"加载 Langfuse 配置失败: {e}")
            return LangfuseConfig(enabled=False)
    
    def _load_safety_config(self) -> SafetyConfig:
        """加载安全配置"""
        try:
            safety_config = get_base_config("safety", {})
            return SafetyConfig(
                enabled=safety_config.get("enabled", True),
                keywords_file_path=safety_config.get("keywords_file_path", "rag/monitoring/keywords.txt"),
                sensitive_topics=safety_config.get("sensitive_topics", [
                    "财务信息", "个人隐私", "医疗建议", "非法活动", "政治敏感", "暴力内容"
                ]),
                max_retry=safety_config.get("max_retry", 3),
                rejection_response=safety_config.get("rejection_response", "抱歉，我无法回答这个问题"),
                safety_prompt=safety_config.get("safety_prompt", "你是一个安全助手，请避免提供任何关于{topics}的信息。"),
                input_validation=safety_config.get("input_validation", True),
                output_validation=safety_config.get("output_validation", True)
            )
        except Exception as e:
            import logging
            logging.warning(f"加载安全配置失败: {e}")
            return SafetyConfig(enabled=False)

    # ignore_error.py



def download_model(cls, model: Dict[str, Any], cache_dir: Path, retries=3, **kwargs) -> Path:

    hf_source = model.get("sources", {}).get("hf")
    url_source = model.get("sources", {}).get("url")

    sleep = 3.0
    while retries > 0:
        retries -= 1

        if hf_source:
            extra_patterns = [model["model_file"]]
            extra_patterns.extend(model.get("additional_files", []))

        if url_source:
            try:
                return cls.retrieve_model_gcs(model["model"], url_source, str(cache_dir))
            except Exception:
                logger.error(f"Could not download model from url: {url_source}")

        logger.error(
            f"Could not download model from either source, sleeping for {sleep} seconds, {retries} retries left."
        )
        time.sleep(sleep)
        sleep *= 3

    raise ValueError(f"Could not download model {model['model']} from any source.")




# 全局配置实例
config_manager = ConfigManager() 