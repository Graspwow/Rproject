#!/usr/bin/env python3
"""
混合文本对齐器 - 分层回退策略
结合 text_aligner 和 smart_text_aligner 的优势
"""

import difflib
import logging
import re
from typing import List, Dict, Tuple, Optional
from text_check.chainlink_corrector.utils import ValidationError



class HybridTextAligner:
    """分层回退的智能文本对齐器"""
    
    def __init__(self):
        self.used_positions = set()
        self.alignment_stats = {
            'exact_matches': 0,
            'fuzzy_matches': 0,
            'smart_matches': 0,
            'partial_matches': 0,
            'failed_matches': 0
        }
    
    def align_extractions(self, errors:List[ValidationError], source_text:str):
        """分层回退对齐策略"""
        if not source_text or not errors:
            return
        logging.info('🚀 启动分层回退对齐策略')
        logging.info('=' * 50)
        
        # 1. 智能排序：按优先级排序
        prioritized_extractions = self._prioritize_extractions(errors)
        
        aligned_extractions = []
        
        for _, (priority, error) in enumerate(prioritized_extractions):
            logging.info(f'优先级: {priority:.3f}')
            
            # 2. 第一层：精确匹配
            result = self._exact_match_align(error, source_text)
            if result:
                logging.info('   ✅ 精确匹配成功')
                self.alignment_stats['exact_matches'] += 1
                aligned_extractions.append(result)
                continue
            
            # 3. 第二层：模糊匹配
            result = self._fuzzy_match_align(error, source_text)
            if result:
                logging.info('   ✅ 模糊匹配成功')
                self.alignment_stats['fuzzy_matches'] += 1
                aligned_extractions.append(result)
                continue
            
            # 4. 第三层：智能位置分配
            result = self._smart_position_align(error, source_text)
            if result:
                logging.info('   ✅ 智能位置分配成功')
                self.alignment_stats['smart_matches'] += 1
                aligned_extractions.append(result)
                continue
            
            # 5. 第四层：部分匹配
            result = self._partial_match_align(error, source_text)
            if result:
                logging.info('   ✅ 部分匹配成功')
                self.alignment_stats['partial_matches'] += 1
                aligned_extractions.append(result)
                continue
            
            # 6. 失败处理
            logging.info('   ❌ 所有策略都失败')
            self.alignment_stats['failed_matches'] += 1
            error.alignment_status =  'FAILED'
            aligned_extractions.append(error)
        
        # 7. 输出统计信息
        self._print_alignment_stats()
        
        return aligned_extractions
    
    def _prioritize_extractions(self, errors:List[ValidationError]):
        """计算优先级并排序"""
        prioritized = []
        for error in errors:
            priority = self._calculate_priority(error.text)
            prioritized.append((priority, error))
        
        # 按优先级降序排序
        prioritized.sort(key=lambda x: x[0], reverse=True)
        return prioritized
    
    def _calculate_priority(self, text):
        """计算优先级"""
        # 长度权重：越短优先级越高
        length_score = 1.0 / len(text) if text else 0
        
        # 唯一性权重
        unique_chars = len(set(text)) if text else 0
        uniqueness_score = unique_chars / len(text) if text else 0
        
        return length_score * 0.4  + uniqueness_score * 0.6
    
    def _exact_match_align(self, error:ValidationError, source_text:str):
        """第一层：精确匹配"""
        extraction_text = error.text.replace("\n","")
        start = 0
        
        while True:
            pos = source_text.find(extraction_text, start)
            if pos == -1:
                break
            
            end_pos = pos + len(extraction_text)
            
            # 检查位置是否被占用
            if not self._is_position_used(pos, end_pos):
                # 分配位置
                self.used_positions.add((pos, end_pos))
                error.start_pos = pos
                error.end_pos = end_pos
                error.alignment_status = 'EXACT_MATCH'
                return error
            
            start = pos + 1
        
        return None
    
    def _fuzzy_match_align(self, error:ValidationError, source_text:str):
        """第二层：模糊匹配"""
        error_text = error.text
        best_match = None
        best_score = 0
        
        # 使用滑动窗口
        window_size = len(error_text) + 3
        for i in range(len(source_text) - len(error_text) + 1):
            window_text = source_text[i:i + window_size]
            similarity = difflib.SequenceMatcher(None, error_text, window_text).ratio()
            
            if similarity > 0.8 and similarity > best_score:
                end_pos = i + len(error_text)
                if not self._is_position_used(i, end_pos):
                    best_match = (i, end_pos)
                    best_score = similarity
        
        if best_match:
            start_pos, end_pos = best_match
            self.used_positions.add((start_pos, end_pos))
            error.start_pos = start_pos
            error.end_pos = end_pos
            error.alignment_status = 'FUZZY_MATCH'
            error.similarity_score = best_score
            return error
        
        return None
    
    def _smart_position_align(self, error:ValidationError, source_text:str):
        """第三层：智能位置分配"""
        error_text = error.text
        
        # 找到所有可能的位置
        all_positions = []
        start = 0
        while True:
            pos = source_text.find(error_text, start)
            if pos == -1:
                break
            all_positions.append(pos)
            start = pos + 1
        
        if not all_positions:
            return None
        
        # 计算每个位置的冲突分数
        position_scores = []
        for pos in all_positions:
            end_pos = pos + len(error_text)
            conflict_score = self._calculate_conflict_score(pos, end_pos)
            position_scores.append((pos, end_pos, conflict_score))
        
        # 按冲突分数排序，选择冲突最小的位置
        position_scores.sort(key=lambda x: x[2])
        best_pos, best_end, best_score = position_scores[0]
        
        # 分配位置（即使有冲突）
        self.used_positions.add((best_pos, best_end))
        error.start_pos = best_pos
        error.end_pos = best_end
        error.conflict_score = best_score
        return error
    
    def _partial_match_align(self, error:ValidationError, source_text:str):
        """第四层：部分匹配"""
        error_text = error.text
        
        # 移除标点符号和空格
        clean_extraction = re.sub(r'[，。！？；：""''（）【】《》、\s]', '', error_text)
        clean_source = re.sub(r'[，。！？；：""''（）【】《》、\s]', '', source_text)
        
        if clean_extraction in clean_source:
            # 找到在清理后文本中的位置
            clean_pos = clean_source.find(clean_extraction)
            
            # 映射回原始文本位置
            original_pos = self._map_clean_to_original(clean_pos, clean_extraction, source_text)
            
            if original_pos:
                start_pos, end_pos = original_pos
                if not self._is_position_used(start_pos, end_pos):
                    self.used_positions.add((start_pos, end_pos))
                    error.start_pos = start_pos
                    error.end_pos = end_pos
                    error.alignment_status = 'PARTIAL_MATCH'
                    return error
        
        return None
    
    def _map_clean_to_original(self, clean_pos, clean_text, original_text):
        """将清理后文本的位置映射回原始文本位置"""
        clean_count = 0
        start_pos = 0
        
        for i, char in enumerate(original_text):
            if re.match(r'[，。！？；：""''（）【】《》、\s]', char):
                continue
            
            if clean_count == clean_pos:
                start_pos = i
                break
            
            clean_count += 1
        else:
            return None
        
        # 找到结束位置
        clean_count = 0
        for i in range(start_pos, len(original_text)):
            if re.match(r'[，。！？；：""''（）【】《》、\s]', original_text[i]):
                continue
            
            clean_count += 1
            if clean_count == len(clean_text):
                end_pos = i + 1
                return start_pos, end_pos
        
        return None
    
    def _is_position_used(self, start_pos, end_pos):
        """检查位置是否被占用"""
        for used_start, used_end in self.used_positions:
            if start_pos < used_end and end_pos > used_start:
                return True
        return False
    
    def _calculate_conflict_score(self, start_pos, end_pos):
        """计算位置冲突分数"""
        if not self.used_positions:
            return 0.0
        
        total_conflict = 0
        for used_start, used_end in self.used_positions:
            overlap_start = max(start_pos, used_start)
            overlap_end = min(end_pos, used_end)
            
            if overlap_start < overlap_end:
                overlap_length = overlap_end - overlap_start
                overlap_ratio = overlap_length / min(end_pos - start_pos, used_end - used_start)
                total_conflict += overlap_ratio
        
        return total_conflict
    
    def _print_alignment_stats(self):
        """打印对齐统计信息"""
        logging.info('\n📊 对齐统计信息:')
        logging.info('=' * 50)
        total = sum(self.alignment_stats.values())
        for status, count in self.alignment_stats.items():
            percentage = (count / total * 100) if total > 0 else 0
            logging.info(f'   {status}: {count} ({percentage:.1f}%)')
        
        success_rate = (total - self.alignment_stats['failed_matches']) / total * 100 if total > 0 else 0
        logging.info(f'   总体成功率: {success_rate:.1f}%')

