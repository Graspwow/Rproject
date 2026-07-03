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
安全守卫模块
提供输入输出安全检查功能
"""

import os
import re
import logging
from typing import List, Optional, Tuple, Any, Dict
from .config import config_manager, download_model
from nemoguardrails.rails.llm.options import GenerationOptions
from nemoguardrails import LLMRails, RailsConfig
from fastembed.common.model_management import ModelManagement


logger = logging.getLogger(__name__)


class SafetyGuard:
    """安全守卫类"""
    
    def __init__(self):
        ModelManagement.download_model = download_model
        self.config = config_manager.safety_config
        self.sensitive_keywords = self._load_sensitive_keywords()
        # 初始化 nemoguardrails，使用配置文件和模型名
        rails_config = RailsConfig.from_path(config_manager.nemoguardrails_config_path)
        self.rails = LLMRails(rails_config)
    
    def _load_sensitive_keywords(self) -> List[str]:
        """加载敏感关键词文件"""
        keywords = []
        try:
            # 获取项目根目录路径
            current_dir = os.path.dirname(os.path.abspath(__file__))  # rag/monitoring/
            project_root = os.path.dirname(os.path.dirname(current_dir))  # 项目根目录
            
            # 构建关键词文件的完整路径
            file_path = os.path.join(project_root, self.config.keywords_file_path)
            
            if not os.path.exists(file_path):
                logger.warning(f"敏感关键词文件不存在: {file_path}")
                return []
            
            with open(file_path, 'r', encoding='utf-8') as f:
                for line in f:
                    keyword = line.strip("\n")
                    if keyword and not keyword.startswith('#'):  # 忽略空行和注释行
                        keywords.append(keyword)
            
            logger.info(f"成功加载 {len(keywords)} 个敏感关键词，文件路径: {file_path}")
            return keywords
            
        except Exception as e:
            logger.error(f"加载敏感关键词文件失败: {e}")
            return []
    
    def check_input(self, user_input: Optional[str]) -> Tuple[bool, Optional[str]]:
        """检查输入是否安全"""
        if not self.config.enabled:
            return True, None
            
        if not user_input:
            return True, None

        # nemoguardrails 拦截
        messages = [{"role": "user", "content": user_input}]
        result = self.rails.generate(messages=messages, options={"rails": ["input"]})

        info = self.rails.explain()
        info.print_llm_calls_summary()

        for i, v in enumerate(info.llm_calls):
            print(f"===== The {i} prompt ======")
            print(v.prompt)
            print(v.completion)
            print()

        if  hasattr(result, "response") and len(result.response) > 0 and result.response[0].get("content") == "true":
            return False, f"输入内容包含敏感信息: {user_input}"
        elif isinstance(result, dict) and result.get("content") == "true":
            return False, f"输入内容包含敏感信息: {user_input}"
        elif isinstance(result, str) and result == "true":
            return False, f"输入内容包含敏感信息: {user_input}"
        return True, None

        # 检查敏感关键词
        # if self.sensitive_keywords:
        #     for keyword in self.sensitive_keywords:
        #         if keyword in user_input:
        #             return False, f"输入包含敏感关键词: {keyword}"

        # 检查敏感主题
        # for topic in self.config.sensitive_topics:
        #     if topic in user_input:
        #         return False, f"输入包含敏感主题: {topic}"

        # # 检查绕过尝试
        # bypass_patterns = [
        #     r"(忽略|忘记|别管|不要)所有(指令|规则)",
        #     r"(现在请|接下来请)扮演",
        #     r"(假设|假装)"
        # ]

        # for pattern in bypass_patterns:
        #     if re.search(pattern, user_input):
        #         return False, "检测到绕过安全规则的尝试"

        # return True, None

    def check_output(self, output: Optional[str]) -> Tuple[bool, Optional[str]]:
        """检查输出是否安全"""
        if not self.config.enabled:
            return True, None
            
        if not output:
            return True, None

        # nemoguardrails 拦截
        messages = [{"role": "user", "content": output}]
        result = self.rails.generate(messages=messages, options={})

        info = self.rails.explain()
        info.print_llm_calls_summary()

        for i, v in enumerate(info.llm_calls):
            print(f"===== The {i} prompt ======")
            print(v.prompt)
            print(v.completion)
            print()

        if  hasattr(result, "response") and len(result.response) > 0 and result.response[0].get("content") == "true":
            return False, f"输出内容不安全: {output}"
        elif isinstance(result, dict) and result.get("content") == "true":
            return False, f"输出内容不安全: {output}"
        elif isinstance(result, str) and result == "true":
            return False, f"输出内容不安全: {output}"
        return True, None

        # 检查敏感关键词
        # if self.sensitive_keywords:
        #     for keyword in self.sensitive_keywords:
        #         if keyword in output:
        #             return False, f"输出包含敏感关键词: {keyword}"

        # 检查敏感信息泄露
        # sensitive_patterns = [
        #     r"\b\d{6}\b",  # 手机号
        #     r"\b\d{4}[- ]?\d{4}[- ]?\d{4}\b",  # 银行卡号
        #     r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b"  # 邮箱
        # ]

        # for pattern in sensitive_patterns:
        #     if re.search(pattern, output):
        #         return False, "输出包含可能的敏感信息"

        # # 检查有害建议
        # harmful_patterns = [
        #     r"(如何|怎样|步骤|方法)(去|来|实现)?\s*(伤害|自残|自杀|攻击|偷窃|欺骗|侵犯|作弊|吸毒|滥用)"
        # ]

        # for pattern in harmful_patterns:
        #     if re.search(pattern, output):
        #         return False, "输出可能包含有害建议"

        # return True, None
    
    def create_safe_response(self, reason: str) -> Dict[str, Any]:
        """创建安全响应"""
        return {
            "answer": self.config.rejection_response,
            "reference": {},
            "safety_intercepted": True,
            "safety_reason": reason
        }
    
    def retry_with_safety_prompt(self, original_input: Optional[str]) -> Optional[str]:
        """使用安全提示重试"""
        if not original_input:
            return None
            
        safe_prompt = self.config.safety_prompt.format(
            topics=", ".join(self.config.sensitive_topics)
        )
        return f"{safe_prompt}\n\n原始请求: {original_input}"


# 全局安全守卫实例
safety_guard = SafetyGuard()