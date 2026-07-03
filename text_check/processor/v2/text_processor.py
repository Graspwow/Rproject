# -*- coding: utf-8 -*-
import logging
from typing import  Dict, Any,Tuple,List
from text_check.chainlink_corrector.utils import ValidationError

class TextProcessor:
    """文本处理器类，用于处理文档JSON结构，提取文本，标记错误位置"""
    
    def __init__(self):
        """初始化文本处理器"""
        self.original_doc = None
        self.extracted_text = ""
        self.para_mapping = {}
        self.node_mapping = {}
        self.pos_mapping = {}

    
    def extract_text_and_positions(self, doc_array: List[Dict]):
        """
        将节点数组中的位置信息和文本信息提取出来
         Args:
            input_doc: 输入的文档节点数组
            
        Returns:
            str 提取的文本
        """
        extracted_text = ""
        node_start_pointer = 1
        pre_para_offset = 0
        for index,ele in enumerate(doc_array):
            # 节点的真实起始位置
            node_start_pos = ele.get('pos',0)
            # 暂时用不到contents
            contents = ele.get('content')
            cur_start_pointer = node_start_pointer
            offset = node_start_pos + 1 - cur_start_pointer
            # 纯文本内容的长度
            content_size = ele.get('contentSize',0) 
            node_start_pointer += content_size
            para_text,para_offset,para_count = self._get_con_text_and_para_offset(ele, pre_para_offset,cur_start_pointer)
            # 记录前序节点的br换行
            pre_para_offset = para_count
            # 节点内容
            text_content = ele.get('textContent','')
            self.node_mapping[(cur_start_pointer,node_start_pointer)] = {
                "node_index":ele.get('index',index),
                "offset":offset,
                "text_content":text_content,
                "para_offset": para_offset,
                "node_start_pos":node_start_pos
            }
            if extracted_text:
                extracted_text+="\n"
            
            extracted_text += para_text
        return extracted_text

    def _get_con_text_and_para_offset(self,ele:Dict,pre_para_offset:int,cur_start_pointer:int)->Tuple[str,Dict,int]:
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
                       

    def _get_offset(self,index):
        """获取两个数的绝对值差"""
        if not index:
            return 0

        return 2 * index 
                


    def format_pos_by_para(self, errors: List[ValidationError]):
        """
        根据每一个段落单独格式化错误起始位置
        args:
            errors: 错误列表
        """
        # 将node_mapping转换为列表，保持原有顺序
        sorted_nodes = [(start , end  , data) for (start, end), data in self.node_mapping.items()]
        for index, error in enumerate(errors):
            error.id = index + 1
            # 对齐从1开始计算，相应位置都向后挪动一位
            error.start_pos += 1
            error.end_pos += 1
            # 使用二分查找快速定位包含错误起始位置的段落
            containing_node = self._binary_search_containing(error.start_pos, sorted_nodes)
            if containing_node:
                start, end, node_data = containing_node
                error.para_id = node_data.get('node_index')
                # 获取段内偏移量
                para_start_offset,para_end_offset = self._get_para_offset(node_data=node_data,error=error)
                # 检查是否完全包含在段落内
                if error.end_pos <= end:
                    offset = node_data.get('offset', 0)
                    # # 完全包含：应用偏移量 需要考虑额外的偏移量
                    error.start_pos = error.start_pos + offset + para_start_offset
                    error.end_pos = error.end_pos + offset + para_end_offset
                else:
                    # 部分重叠：分别处理起始和结束位置
                    self._handle_partial_overlap(error, start, end, node_data, sorted_nodes,
                                                    para_end_offset,para_start_offset)


    def _get_para_offset(self, node_data:Dict,error:ValidationError) -> Tuple[int,int]:
          # 段内偏移量
        para_offset = node_data.get('para_offset')
        start_offset=0
        end_offset = 0
        if para_offset:
            para_offsets = [(para_start , para_end , para_offset) for (para_start, para_end), para_offset in para_offset.items()]
            # 二分查找段内的偏移量，主要针对段内换行
            containing_para = self._binary_search_containing(error.start_pos,para_offsets)
            if containing_para:
                _,para_end,para_offset = containing_para
                start_offset = para_offset
                if error.end_pos <= para_end:
                    end_offset = para_offset
                else:
                    # 部分重叠：分别处理起始和结束位置
                    # 处理起始位置
                    containing_para = self._binary_search_containing(error.end_pos,para_offsets) 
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

    def _handle_partial_overlap(
        self, 
        error, 
        start, 
        end, 
        node_data, 
        sorted_nodes,
        para_start_offset,
        para_end_offset
    ):
        """处理部分重叠的情况"""
        offset = node_data.get('offset', 0)
        # 处理起始位置
        if start <= error.start_pos  < end:
            error.start_pos = error.start_pos + offset + para_start_offset

        # 处理结束位置 - 可能跨越多个段落
        if error.end_pos > end:
            # 查找结束位置所在的段落
            end_node = self._binary_search_containing(error.end_pos, sorted_nodes,False)
            if end_node:
                _, end_end, end_data = end_node
                if error.end_pos <= end_end:
                    error.end_pos = error.end_pos + end_data.get('offset',0) + para_end_offset
            else:
                # 如果结束位置不在任何段落内，使用当前段落的结束偏移
                 error.end_pos = error.end_pos + offset + para_end_offset
        else:
            # 结束位置在当前段落内
             error.end_pos = error.end_pos + offset + para_end_offset      
                
