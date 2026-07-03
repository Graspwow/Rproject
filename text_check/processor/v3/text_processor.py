# -*- coding: utf-8 -*-
import logging
from typing import  Dict, Any,Tuple,List
from text_check.chainlink_corrector.utils import ValidationError
from text_check.snowflake.snow_flake import SnowflakeIDGenerator

class TextProcessor:
    """文本处理器类，用于处理文档JSON结构，提取文本，标记错误位置"""
    
    def __init__(self):
        """初始化文本处理器"""
        self.extracted_text = ""
        self.node_mapping = {}
        self.snow_flake_generator = SnowflakeIDGenerator()

    
    def extract_text_and_positions(self, doc_array: List[Dict]):
        """
        将节点数组中的位置信息和文本信息提取出来
         Args:
            input_doc: 输入的文档节点数组
            
        Returns:
            str 提取的文本
        """
        node_start_pointer = 0
        nodes = []
        for index,ele in enumerate(doc_array):
            # 节点的真实起始位置
            node_start_pos = ele.get('pos',0)
            cur_start_pointer = node_start_pos
            para_text,para_offset,_ = self._get_con_text_and_para_offset(ele,cur_start_pointer)
            
            # 节点内容
            text_content = ele.get('textContent','')
             # 纯文本内容的长度
            content_size = ele.get('contentSize',0) 
            node_start_pointer += content_size

            node = {
                "node_index":ele.get('index',index),
                "text_content":text_content,
                "text_content_with_mark": para_text,
                "para_offset": para_offset,
                "node_start_pos":node_start_pos
            }
            nodes.append(node)
        return nodes

    def _get_con_text_and_para_offset(self,ele:Dict,cur_start_pointer:int,pre_para_offset:int=0)->Tuple[str,Dict,int]:
        """
        根据content来生成内容 并 记录下段内偏移量
        """
        contents = ele.get('content')
        para_offset = {}
        para_text = ""
        br_count = 0
        if contents:
            content_pointer = 0
            if cur_start_pointer:
                content_pointer += cur_start_pointer
            if pre_para_offset:
                br_count += pre_para_offset
            for content in contents:
                content_type = content.get('type')
                if content_type:
                    if content_type == 'text':
                        text = content.get('text')
                        para_text += text
                        start_pos = content_pointer
                        content_pointer += len(text)
                        # 记录当前文本前的换行符 后续需要加上偏移量
                        para_offset[(start_pos,content_pointer)] = br_count
                        
                    if content_type == 'hardBreak':
                        br_count += 1
                        # <br/>换行
                        para_text += "\n"
        return para_text, para_offset,br_count

    
    def format_pos_by_para(self, errors: List[ValidationError],node:Dict[str,Any]) -> List[Dict[str,Any]]:
        """
        根据每一个段落单独格式化错误起始位置
        args:
            errors: 错误列表
        """
        error_dicts = []
        for error in errors:
            if  error.start_pos is None or error.end_pos is None:
                continue
            error.id = self.snow_flake_generator.generate_id()
            # 找到当前错误的段内偏移量
            para_start_offset,para_end_offset = self._get_para_offset(node=node,error=error)   
            # 当前node的起始位置  
            cur_node_start_pos = node.get('node_start_pos',0) 
            error.start_pos = error.start_pos + cur_node_start_pos + para_start_offset + 1
            error.end_pos = error.end_pos + cur_node_start_pos +  para_end_offset + 1
            error_dicts.append(error.to_dict())
        return error_dicts

    def _get_para_offset(self, node:Dict,error:ValidationError) -> Tuple[int,int]:
        """
        获取段内偏移量
        """
        para_offset = node.get('para_offset')
        node_start_pos = node.get('node_start_pos',0) 
        start_offset=0
        end_offset = 0
        absolute_start_pos = error.start_pos + node_start_pos
        absolute_end_pos = error.end_pos + node_start_pos
        if para_offset:
            para_offsets = [(para_start , para_end , para_offset) for (para_start, para_end), para_offset in para_offset.items()]
            # 二分查找段内的偏移量，主要针对段内换行
            containing_para = self._binary_search_containing(absolute_start_pos,para_offsets)
            if containing_para:
                _,para_end,para_offset = containing_para
                start_offset = para_offset
                if error.end_pos <= para_end:
                    end_offset = para_offset
                else:
                    # 部分重叠：分别处理起始和结束位置
                    # 处理起始位置
                    containing_para = self._binary_search_containing(absolute_end_pos,para_offsets) 
                    if containing_para:
                        _,_,para_offset = containing_para
                        end_offset = para_offset
        return start_offset,end_offset        


    def _binary_search_containing(self, pos, intervals, left_close:bool = True):
        """使用二分查找找到包含指定位置的区间"""
        left, right = 0, len(intervals) - 1
        
        while left <= right:
            mid = (left + right) // 2
            start, end, data = intervals[mid]
            
            if (left_close and start <= pos < end ) or (not left_close and start < pos <= end):
                return (start, end, data)
            elif pos < start:
                right = mid - 1
            else:  # pos >= end
                left = mid + 1
        
        return None

 
            
