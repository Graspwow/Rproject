#!/usr/bin/env python3
"""
文本对齐算法 - 模仿 LangExtract 的位置计算机制

功能：
1. 将提取的错误文本与原文进行精确匹配
2. 支持模糊匹配和容错处理
3. 处理重复文本和位置冲突
"""

import re
import logging
import difflib
from typing import List, Dict, Tuple, Optional, Union, NamedTuple
from dataclasses import dataclass, field
from enum import Enum
from text_check.chainlink_corrector.utils import ValidationError


class AlignmentStatus(Enum):
    """对齐状态枚举 - 模仿 LangExtract 的 AlignmentStatus"""
    MATCH_EXACT = "MATCH_EXACT"           # 精确匹配
    MATCH_FUZZY = "MATCH_FUZZY"          # 模糊匹配
    SMART_MATCH = "SMART_MATCH"          # 智能匹配
    FAILED = "FAILED"                    # 匹配失败


@dataclass
class MatchResult:
    """匹配结果数据类"""
    start_pos: int
    end_pos: int
    similarity_score: float
    alignment_status: AlignmentStatus
    conflict_score: float = 0.0


@dataclass
class AlignmentStats:
    """对齐统计信息数据类"""
    fuzzy_matches: int = 0
    smart_matches: int = 0
    failed_matches: int = 0
    
    @property
    def total(self) -> int:
        return self.fuzzy_matches + self.smart_matches + self.failed_matches
    
    @property
    def success_rate(self) -> float:
        if self.total == 0:
            return 0.0
        return (self.total - self.failed_matches) / self.total * 100


class TextAligner:
    """分层回退的智能文本对齐器"""
    
    # 类常量
    MIN_SIMILARITY_THRESHOLD = 0.9
    LENGTH_WEIGHT = 0.4
    UNIQUENESS_WEIGHT = 0.6
    
    def __init__(self):
        self.used_positions: set[Tuple[int, int]] = set()
        self.alignment_stats = AlignmentStats()
    
    def align_extractions(self, errors: List[ValidationError], source_text: str) -> None:
        """分层回退对齐策略
        
        Args:
            errors: 验证错误列表
            source_text: 源文本
        """
        if not source_text or not errors:
            return
            
        logging.info('🚀 启动分层回退对齐策略')
        logging.info('=' * 50)
        
        # 智能排序：按优先级排序
        prioritized_extractions = self._prioritize_extractions(errors)
        
        for priority, error in prioritized_extractions:
            logging.info(f'优先级: {priority:.3f}')
            
            # 第1层：模糊匹配（上下文匹配）
            if self._fuzzy_match_align(error, source_text):
                logging.info(f'   ✅ 模糊匹配成功，成功文本:{error.text},成功文本上下文:{error.context}')
                self.alignment_stats.fuzzy_matches += 1
                continue
            
            # 第2层：智能位置分配
            if self._smart_position_align(error, source_text):
                logging.info(f'   ✅ 智能位置分配成功，成功文本:{error.text},成功文本上下文:{error.context}')
                self.alignment_stats.smart_matches += 1
                continue
            
            # 失败处理
            logging.info(f'   ❌ 所有策略都失败,失败文本:{error.text},失败文本上下文:{error.context}')
            self.alignment_stats.failed_matches += 1
            error.alignment_status = AlignmentStatus.FAILED
        
        # 输出统计信息
        self._print_alignment_stats()
    
    def _prioritize_extractions(self, errors: List[ValidationError]) -> List[Tuple[float, ValidationError]]:
        """计算优先级并排序
        
        Args:
            errors: 验证错误列表
            
        Returns:
            按优先级排序的(优先级, 错误)元组列表
        """
        prioritized = [
            (self._calculate_priority(error.text), error) 
            for error in errors
        ]
        
        # 按优先级降序排序
        prioritized.sort(key=lambda x: x[0], reverse=True)
        return prioritized
    
    def _calculate_priority(self, text: str) -> float:
        """计算优先级
        
        Args:
            text: 待计算优先级的文本
            
        Returns:
            优先级分数
        """
        if not text:
            return 0.0
            
        # 长度权重：越短优先级越高
        length_score = 1.0 / len(text)
        
        # 唯一性权重
        unique_chars = len(set(text))
        uniqueness_score = unique_chars / len(text)
        
        return length_score * self.LENGTH_WEIGHT + uniqueness_score * self.UNIQUENESS_WEIGHT
    
    def _fuzzy_match_align(self, error: ValidationError, source_text: str) -> bool:
        """模糊匹配对齐
        
        Args:
            error: 验证错误对象
            source_text: 源文本
            
        Returns:
            是否匹配成功
        """
        error_text = error.text
        error_context = error.context
        
        # 检查错误文本是否在上下文中
        context_start = error_context.find(error_text)
        if context_start == -1:
            return False
        
        best_match = None
        best_score = 0.0
        
        # 使用滑动窗口
        window_size = len(error_context)
        for i in range(len(source_text) - window_size + 1):
            window_text = source_text[i:i + window_size]
            matcher = difflib.SequenceMatcher(None, error_context, window_text)
            similarity = matcher.ratio()
            
            if similarity > self.MIN_SIMILARITY_THRESHOLD and similarity > best_score:
                # 获取匹配块来找到error_context在window_text中的起始位置
                matching_blocks = matcher.get_matching_blocks()
                context_start_in_window = self._get_context_start_position(matching_blocks)
                
                if context_start_in_window is not None:
                    # 在匹配的上下文中定位错误文本
                    start_pos = self._find_sub_text(error_text, error_context)
                    
                    if start_pos != -1:
                        start_pos = i + start_pos + context_start_in_window
                        end_pos = start_pos + len(error_text)
                        best_match = (start_pos, end_pos)
                        best_score = similarity
        
        if best_match:
            start_pos, end_pos = best_match
            self.used_positions.add((start_pos, end_pos))
            error.start_pos = start_pos
            error.end_pos = end_pos
            error.alignment_status = AlignmentStatus.MATCH_FUZZY
            error.similarity_score = best_score
            return True
        
        return False
    
    def _get_context_start_position(self, matching_blocks: List) -> Optional[int]:
        """获取上下文在窗口中的起始位置
        
        Args:
            matching_blocks: 匹配块列表
            
        Returns:
            起始位置，如果未找到则返回None
        """
        if not matching_blocks:
            return None
        return matching_blocks[0].b
    
    def _find_sub_text(self, sub_text: str, text: str, pre_start: int = 0) -> int:
        """递归查找子串，避免位置冲突
        
        Args:
            sub_text: 要查找的子串
            text: 目标文本
            pre_start: 预开始位置
            
        Returns:
            子串在文本中的位置，未找到返回-1
        """
        sub_end = pre_start + len(sub_text)
        if self._is_position_used(pre_start, sub_end):
            # 检测到位置已经被占用，继续寻找下一个位置
            return self._find_sub_text(sub_text, text, pre_start=sub_end + 1)
        
        return text.find(sub_text, pre_start)
    
    def _smart_position_align(self, error: ValidationError, source_text: str) -> bool:
        """智能位置分配
        
        Args:
            error: 验证错误对象
            source_text: 源文本
            
        Returns:
            是否分配成功
        """
        error_text = error.text
        
        # 找到所有可能的位置
        all_positions = self._find_all_positions(error_text, source_text)
        if not all_positions:
            return False
        
        # 计算每个位置的冲突分数
        position_scores = [
            (pos, pos + len(error_text), self._calculate_conflict_score(pos, pos + len(error_text)))
            for pos in all_positions
        ]
        
        # 按冲突分数排序，选择冲突最小的位置
        position_scores.sort(key=lambda x: x[2])
        best_pos, best_end, best_score = position_scores[0]
        
        # 分配位置（即使有冲突）
        self.used_positions.add((best_pos, best_end))
        error.start_pos = best_pos
        error.end_pos = best_end
        error.conflict_score = best_score
        error.alignment_status = AlignmentStatus.SMART_MATCH
        return True
    
    def _find_all_positions(self, text: str, source: str) -> List[int]:
        """查找文本在源文本中的所有位置
        
        Args:
            text: 要查找的文本
            source: 源文本
            
        Returns:
            所有匹配位置的列表
        """
        positions = []
        start = 0
        while True:
            pos = source.find(text, start)
            if pos == -1:
                break
            positions.append(pos)
            start = pos + 1
        return positions
    
    def _is_position_used(self, start_pos: int, end_pos: int) -> bool:
        """检查位置是否被占用
        
        Args:
            start_pos: 开始位置
            end_pos: 结束位置
            
        Returns:
            是否被占用
        """
        for used_start, used_end in self.used_positions:
            if start_pos < used_end and end_pos > used_start:
                return True
        return False
    
    def _calculate_conflict_score(self, start_pos: int, end_pos: int) -> float:
        """计算位置冲突分数
        
        Args:
            start_pos: 开始位置
            end_pos: 结束位置
            
        Returns:
            冲突分数
        """
        if not self.used_positions:
            return 0.0
        
        total_conflict = 0.0
        for used_start, used_end in self.used_positions:
            overlap_start = max(start_pos, used_start)
            overlap_end = min(end_pos, used_end)
            
            if overlap_start < overlap_end:
                overlap_length = overlap_end - overlap_start
                overlap_ratio = overlap_length / min(end_pos - start_pos, used_end - used_start)
                total_conflict += overlap_ratio
        
        return total_conflict
    
    def _print_alignment_stats(self) -> None:
        """打印对齐统计信息"""
        logging.info('\n📊 对齐统计信息:')
        logging.info('=' * 50)
        
        stats = self.alignment_stats
        for status, count in [
            ('fuzzy_matches', stats.fuzzy_matches),
            ('smart_matches', stats.smart_matches),
            ('failed_matches', stats.failed_matches)
        ]:
            percentage = (count / stats.total * 100) if stats.total > 0 else 0
            logging.info(f'   {status}: {count} ({percentage:.1f}%)')
        
        logging.info(f'   总体成功率: {stats.success_rate:.1f}%')
    
    def reset(self) -> None:
        """重置对齐器状态"""
        self.used_positions.clear()
        self.alignment_stats = AlignmentStats()