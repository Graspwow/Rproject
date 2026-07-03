"""
Chainlink Corrector配置管理

简洁的配置类，支持环境变量和代码配置
"""

import os
from dataclasses import dataclass, field
from typing import List, Optional
from api.utils import get_base_config

model_config = get_base_config("text_check_llm", {})
model_id=model_config.get("check_model", 'qwen3-235b-a22b-instruct-2507')
api_key=model_config.get("api_key","sk-d057e9de264440458a2ff05c84206cfc")
base_url=model_config.get("base_url","https://dashscope.aliyuncs.com/compatible-mode/v1")

@dataclass
class CorrectorConfig:
    """Chainlink Corrector校验器配置"""

    # API配置
    model: str = model_id
    api_key: str = api_key
    base_url: str = base_url
    
    # 验证配置
    categories: List[str] = field(default_factory=lambda: [
        "SI词头符号使用不规范",
        "专业术语错误",
        "专名号错误",
        "书名号错误",
        "人名错误",
        "会议名称错误",
        "使用不规范的量名称",
        "使用已命令停止的异形词",
        "使用已废弃单位名称",
        "使用非法定或废弃单位",
        "冒号错误",
        "分号错误",
        "分隔号错误",
        "单位中文符号使用不规范",
        "单位名称错误",
        "单位国际符号误用",
        "句号错误",
        "叹号错误",
        "地名错误",
        "多字",
        "字母词误用",
        "异体字",
        "引号错误",
        "成语误用",
        "括号错误",
        "机构名称错误",
        "标点符号位置错误",
        "汉字数字的用法不当",
        "漏字",
        "特称不规范",
        "省略号错误",
        "破折号错误",
        "职务误用",
        "词语误用",
        "语法逻辑不规范",
        "语言表述不准确",
        "连接号错误",
        "逗号错误",
        "量符号下标不规范",
        "量符号的使用不规范",
        "错别字",
        "问号错误",
        "间隔号错误",
        "阿拉伯数字和汉字数字混用",
        "阿拉伯数字用法不当",
        "顿号错误"
    ])
    
    # 性能配置
    max_text_length: int = 512
    max_workers: int = 10
    timeout: int = 300
    
    # 调试配置
    debug: bool = False
    
    def __post_init__(self):
        """从环境变量加载配置"""
        if not self.api_key:
            self.api_key = (
                os.getenv("CHAINLINK_API_KEY") or 
                os.getenv("DASHSCOPE_API_KEY")
            )
        
        if os.getenv("CHAINLINK_BASE_URL"):
            self.base_url = os.getenv("CHAINLINK_BASE_URL")
        
        if os.getenv("CHAINLINK_DEBUG"):
            self.debug = os.getenv("CHAINLINK_DEBUG").lower() == "true"
    
    def validate(self):
        """验证配置有效性"""
        if not self.api_key:
            raise ValueError(
                "API密钥未设置。请设置环境变量 CHAINLINK_API_KEY 或 DASHSCOPE_API_KEY"
            )
        
        if self.max_text_length <= 0:
            raise ValueError("max_text_length必须大于0")
        
        if not self.categories:
            raise ValueError("categories不能为空")


# 预定义配置
FAST = CorrectorConfig(
    max_text_length=500,
    max_workers=5,
    categories=["语法逻辑不规范"]
)

STANDARD = CorrectorConfig(
    max_text_length=1024,
    max_workers=10,
    categories=[
         "SI词头符号使用不规范",
        "专业术语错误",
        "专名号错误",
        "书名号错误",
        "人名错误",
        "会议名称错误",
        "使用不规范的量名称",
        "使用已命令停止的异形词",
        "使用已废弃单位名称",
        "使用非法定或废弃单位",
        "冒号错误",
        "分号错误",
        "分隔号错误",
        "单位中文符号使用不规范",
        "单位名称错误",
        "单位国际符号误用",
        "句号错误",
        "叹号错误",
        "地名错误",
        "多字",
        "字母词误用",
        "异体字",
        "引号错误",
        "成语误用",
        "括号错误",
        "机构名称错误",
        "标点符号位置错误",
        "汉字数字的用法不当",
        "漏字",
        "特称不规范",
        "省略号错误",
        "破折号错误",
        "职务误用",
        "词语误用",
        "语法逻辑不规范",
        "语言表述不准确",
        "连接号错误",
        "逗号错误",
        "量符号下标不规范",
        "量符号的使用不规范",
        "错别字",
        "问号错误",
        "间隔号错误",
        "阿拉伯数字和汉字数字混用",
        "阿拉伯数字用法不当",
        "顿号错误"
    ]
)

THOROUGH = CorrectorConfig(
    max_text_length=5000,
    max_workers=20,
    categories=[
        "语言表述不准确",
        "语法逻辑不规范", 
        "地名错误",
        "机构名称不规范",
        "职务误用",
        "专业术语错误",
        "标点符号位置"
    ]
)
