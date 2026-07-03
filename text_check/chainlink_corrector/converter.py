"""
Chainlink Corrector富文本转换器

简洁的富文本JSON与纯文本转换功能
"""

import json
from typing import Dict, List, Any
from pathlib import Path


class CorrectorConverter:
    """Corrector富文本转换器"""
    
    def __init__(self):
        self.position_map = []
        self.plain_text = ""
    
    def to_text(self, json_data) -> str:
        """
        将富文本JSON转换为纯文本
        
        Args:
            json_data: JSON数据（字典、字符串或文件路径）
            
        Returns:
            str: 纯文本内容
        """
        # 处理不同输入类型
        if isinstance(json_data, (str, Path)):
            if Path(json_data).exists():
                with open(json_data, 'r', encoding='utf-8') as f:
                    data = json.load(f)
            else:
                data = json.loads(json_data)
        else:
            data = json_data
        
        # 重置状态
        self.position_map = []
        self.plain_text = ""
        
        # 提取文本
        if isinstance(data, dict) and "content" in data:
            self._extract_content(data["content"], [])
        
        return self.plain_text
    
    def _extract_content(self, content: List, path: List):
        """递归提取内容"""
        for i, item in enumerate(content):
            current_path = path + ["content", i]
            
            if isinstance(item, dict):
                item_type = item.get("type", "")
                
                if item_type == "text":
                    text = item.get("text", "")
                    if text:
                        start_pos = len(self.plain_text)
                        self.plain_text += text
                        end_pos = len(self.plain_text)
                        
                        # 记录位置映射
                        self.position_map.append({
                            "plain_start": start_pos,
                            "plain_end": end_pos,
                            "json_path": current_path + ["text"],
                            "text": text
                        })
                
                elif "content" in item:
                    self._extract_content(item["content"], current_path)
                    
                    # 段落换行
                    if item_type in ["paragraph", "heading"]:
                        start_pos = len(self.plain_text)
                        self.plain_text += "\n"
                        end_pos = len(self.plain_text)
                        
                        self.position_map.append({
                            "plain_start": start_pos,
                            "plain_end": end_pos,
                            "json_path": current_path,
                            "text": "\n",
                            "synthetic": True
                        })
    
    def find_positions(self, start: int, end: int) -> List[Dict]:
        """
        根据纯文本位置找到JSON位置
        
        Args:
            start: 开始位置
            end: 结束位置
            
        Returns:
            list: 位置映射信息
        """
        results = []
        
        for mapping in self.position_map:
            if (mapping["plain_start"] < end and mapping["plain_end"] > start):
                overlap_start = max(mapping["plain_start"], start)
                overlap_end = min(mapping["plain_end"], end)
                
                results.append({
                    "json_path": mapping["json_path"],
                    "overlap_range": (overlap_start, overlap_end),
                    "overlap_text": self.plain_text[overlap_start:overlap_end],
                    "synthetic": mapping.get("synthetic", False)
                })
        
        return results
