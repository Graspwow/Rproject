"""
Chainlink工具函数

通用的工具函数和数据类
"""

import json
import time
from dataclasses import dataclass,asdict
from typing import List, Optional, Any, Dict
from pathlib import Path


@dataclass
class ValidationError:
    """验证错误"""
    
    type: str                    # 错误类型
    text: str                    # 错误文本
    id: str = ""
    suggestion: str = ""         # 修正建议
    explanation: str = ""        # 错误解释
    position: Optional[int] = None  # 位置信息
    json_paths: Optional[List] = None  # JSON路径
    start_pos:  Optional[int] = None # 起始位置
    end_pos:  Optional[int] = None  # 结束位置
    alignment_status: Optional[str] = "" # 对齐状态
    similarity_score: Optional[float] = 0.0 # 相似得分
    conflict_score: Optional[float] = 0.0 # 冲突得分
    first_level_class: Optional[str] = ""  # 第一层级分类
    error_lable: Optional[str] = "" # 错误标签
    para_id: Optional[str] = ""
    context: Optional[str] = ""

    def to_dict(self) -> dict:
        """转换为可序列化的字典"""
        return asdict(self)


@dataclass 
class ValidationResult:
    """验证结果"""
    errors: List[ValidationError]
    text: str
    error_count: int
    categories: List[str]
    duration: float = 0.0
    
    def __post_init__(self):
        self.error_count = len(self.errors)
    
    def summary(self) -> str:
        """获取结果摘要"""
        return f"检查完成：发现 {self.error_count} 个错误，用时 {self.duration:.1f} 秒"
    
    def print(self, show_details: bool = True):
        """打印结果"""
        print(f"📝 Chainlink验证结果")
        print(f"文本长度: {len(self.text)} 字符")
        print(f"检查类别: {', '.join(self.categories)}")
        print(f"发现错误: {self.error_count} 个")
        print(f"处理时间: {self.duration:.1f} 秒")
        print()
        
        if self.error_count == 0:
            print("✅ 未发现错误")
            return
        
        for i, error in enumerate(self.errors, 1):
            print(f"{i}. 【{error.type}】")
            print(f"   错误: {error.text}")
            if show_details:
                if error.explanation:
                    print(f"   解释: {error.explanation}")
                if error.suggestion:
                    print(f"   建议: {error.suggestion}")
                if error.position is not None:
                    print(f"   位置: {error.position}")
            print()


def load_rules(rules_file: str = "document_content.json") -> List[Dict]:
    """
    加载验证规则
    
    Args:
        rules_file: 规则文件路径
        
    Returns:
        list: 规则列表
    """
    # 查找规则文件
    possible_paths = [
        Path(rules_file),
        Path(__file__).parent.parent / rules_file,
        Path(__file__).parent.parent / "rules" / rules_file,
    ]
    
    for path in possible_paths:
        if path.exists():
            with open(path, 'r', encoding='utf-8') as f:
                rules = json.load(f)
                print(f"✅ 加载规则 {len(rules)} 条 ({rules_file})")
                return rules
    
    raise FileNotFoundError(f"找不到规则文件: {rules_file}")


def get_categories(rules: List[Dict]) -> List[str]:
    """
    从规则中提取错误类别
    
    Args:
        rules: 规则列表
        
    Returns:
        list: 错误类别列表
    """
    return list(set(rule.get("extraction_class", "") for rule in rules if rule.get("extraction_class")))


def measure_time(func):
    """时间测量装饰器"""
    def wrapper(*args, **kwargs):
        start = time.time()
        result = func(*args, **kwargs)
        duration = time.time() - start
        if hasattr(result, 'duration'):
            result.duration = duration
        return result
    return wrapper


def safe_get(data: Dict, *keys, default=None):
    """安全获取嵌套字典值"""
    for key in keys:
        if isinstance(data, dict) and key in data:
            data = data[key]
        else:
            return default
    return data
