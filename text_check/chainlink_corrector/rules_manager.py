"""
Chainlink Corrector规则管理器

支持多规则文件加载和管理，为未来扩展做准备
"""

import json
from pathlib import Path
from typing import List, Dict, Optional, Union
from .utils import get_categories


class RulesManager:
    """规则管理器"""
    
    def __init__(self, rules_dir: str = "rules"):
        """
        初始化规则管理器
        
        Args:
            rules_dir: 规则文件目录
        """
        self.rules_dir = Path(__file__).parent.parent / rules_dir
        self.loaded_rules = {}
        
        # 默认规则文件映射
        self.rule_files = {
            "document_content": "document_content.json",  # 公文内容
            "document_format": "document_format.json",    # 公文格式
            "writing_rules": "writing_rules.json",        # 行文规则
            "others": "others.json"                       # 其他规则
        }
    
    def load_rules(self, rule_type: str = "document_content") -> List[Dict]:
        """
        加载指定类型的规则
        
        Args:
            rule_type: 规则类型 ("document_content", "document_format", "writing_rules", "others")
            
        Returns:
            list: 规则列表
        """
        if rule_type in self.loaded_rules:
            return self.loaded_rules[rule_type]
        
        if rule_type not in self.rule_files:
            raise ValueError(f"不支持的规则类型: {rule_type}")
        
        rules_file = self.rule_files[rule_type]
        rules_path = self.rules_dir / rules_file
        
        if not rules_path.exists():
            print(f"⚠️ 规则文件不存在: {rules_file}，返回空规则列表")
            return []
        
        with open(rules_path, 'r', encoding='utf-8') as f:
            rules = json.load(f)
        
        self.loaded_rules[rule_type] = rules
        print(f"✅ 加载 {rule_type} 规则 {len(rules)} 条")
        return rules
    
    def load_all_rules(self) -> List[Dict]:
        """
        加载所有规则文件
        
        Returns:
            list: 合并的规则列表
        """
        all_rules = []
        
        for rule_type in self.rule_files.keys():
            try:
                rules = self.load_rules(rule_type)
                all_rules.extend(rules)
            except Exception as e:
                print(f"⚠️ 加载 {rule_type} 规则失败: {e}")
        
        print(f"✅ 总共加载规则 {len(all_rules)} 条")
        return all_rules
    
    def get_categories(self, rule_type: Optional[str] = None) -> List[str]:
        """
        获取错误类别
        
        Args:
            rule_type: 规则类型，None表示获取所有类别
            
        Returns:
            list: 错误类别列表
        """
        if rule_type:
            rules = self.load_rules(rule_type)
        else:
            rules = self.load_all_rules()
        
        return get_categories(rules)
    
    def add_rule_file(self, rule_type: str, file_name: str):
        """
        添加新的规则文件类型
        
        Args:
            rule_type: 规则类型名称
            file_name: 规则文件名
        """
        self.rule_files[rule_type] = file_name
        print(f"✅ 添加规则类型: {rule_type} -> {file_name}")
    
    def get_rule_types(self) -> List[str]:
        """获取所有支持的规则类型"""
        return list(self.rule_files.keys())
    
    def get_rule_stats(self) -> Dict[str, int]:
        """
        获取各规则类型的统计信息
        
        Returns:
            dict: 规则类型和数量的映射
        """
        stats = {}
        
        for rule_type in self.rule_files.keys():
            try:
                rules = self.load_rules(rule_type)
                stats[rule_type] = len(rules)
            except:
                stats[rule_type] = 0
        
        return stats


# 全局规则管理器实例
_rules_manager = None

def get_rules_manager() -> RulesManager:
    """获取全局规则管理器实例"""
    global _rules_manager
    if _rules_manager is None:
        _rules_manager = RulesManager()
    return _rules_manager
