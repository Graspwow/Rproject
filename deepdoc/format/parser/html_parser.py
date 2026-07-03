import re
from bs4 import BeautifulSoup
from typing import Dict, List
import logging
from deepdoc.format.enums.title_level_mapping import TitleLevelMapping

# 标题级别映射
TITLE_LEVEL_MAPPING = {
    'h1': TitleLevelMapping.ONT_LEVEL_TITLE_STYLE.value,
    'h2': TitleLevelMapping.TWO_LEVEL_TITLE_STYLE.value,
    'h3': TitleLevelMapping.THREE_LEVEL_TITLE_STYLE.value,
    'h4': TitleLevelMapping.FOUR_LEVEL_TITLE_STYLE.value,
    'h5': TitleLevelMapping.FIVE_LEVEL_TITLE_STYLE.value,
    'h6': TitleLevelMapping.SIX_LEVEL_TITLE_STYLE.value
}


class HtmlParser:
    """HTML解析器，用于将HTML内容转换为结构化数据"""

    def __init__(self, html_content: str):
        """
        初始化HTML解析器
        
        Args:
            html_content: HTML内容字符串
        """
        self.html_content = html_content
        self.elements = []  # 存储所有解析结果
        self.main_title = None  # 主标题（第一行少于10字）
        self.sub_title = None   # 副标题（第二行少于10字）
        # 备选标题（一、xxx到六、xxx）
        self.backup_titles = {
            "ontLevelTitleStyle": [], 
            "twoLevelTitleStyle": [], 
            "threeLevelTitleStyle": [], 
            "fourLevelTitleStyle": [], 
            "fiveLevelTitleStyle": [], 
            "sixLevelTitleStyle": []
        }  

    @staticmethod
    def parse_html_content(html_content: str) -> Dict[str, List]:
        """
        解析HTML内容，提取标题和正文
        
        Args:
            html_content: HTML内容字符串
            
        Returns:
            包含elements和backup_heads的字典
            
        Raises:
            Exception: 当HTML格式异常时抛出
        """
        try:
            soup = BeautifulSoup(html_content, 'html.parser')
        except Exception as e:
            logging.error(f"HTML格式异常: {e}")
            raise Exception("HTML格式异常，无法解析")
        
        parser = HtmlParser(html_content)
        parser._parse_elements(soup)
        
        return {
            'elements': parser.elements,
            'main_title': parser.main_title,
            'sub_title': parser.sub_title,
            'backup_titles': parser.backup_titles
        }


    def _parse_elements(self, soup: BeautifulSoup):
        """解析HTML元素"""
        # 查找body标签，如果存在则处理body内的元素，否则处理整个文档
        body = soup.find('body')
        if body:
            # 处理body内的顶层元素
            top_level_elements = body.find_all(
                ['h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'div', 'p', 'span'], 
                recursive=False
            )
        else:
            # 如果没有body标签，处理整个文档的顶层元素
            top_level_elements = soup.find_all(
                ['h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'div', 'p', 'span'], 
                recursive=False
            )
        
        # 记录处理的行数
        line_count = 0
        
        for element in top_level_elements:
            line_count += 1
            self._process_element(element, line_count)


    def _process_element(self, element, line_count: int):
        """
        处理单个元素
        
        Args:
            element: BeautifulSoup元素
            line_count: 当前处理的行数
        """
        # 获取文本内容
        text_content = element.get_text(strip=True)
        if not text_content:
            return
        
        tag_name = element.name
        
        # 先检查是否是第一行或第二行的短文本（优先级高于h1-h6标签）
        if line_count == 1 and len(text_content) <= 28:
            self.main_title = {
                'type': 'mainTitleStyle',
                'is_need_focus_back':False,
                'content': text_content,
                'tag_name': tag_name,
                'line_count': line_count
            }
            # 同时添加到elements中
            self.elements.append(self.main_title)
            logging.info(f"设置主标题: {text_content}")
            return
        # elif line_count == 2 and len(text_content) <= 10:
        #     self.sub_title = {
        #         'type': 'subTitleStyle',
        #         'is_need_focus_back':False,
        #         'content': text_content,
        #         'tag_name': tag_name,
        #         'line_count': line_count
        #     }
        #     # 同时添加到elements中
        #     self.elements.append(self.sub_title)
        #     logging.info(f"设置副标题: {text_content}")
        #     return
        
        if tag_name in ['h1', 'h2', 'h3', 'h4', 'h5', 'h6']:
            # 1. 真正被h1-h6标签包裹起来的内容
            self._process_heading_element(element, text_content, tag_name)
        elif tag_name in ['div', 'p']:
            # 处理块级元素
            self._process_block_element(element, text_content, tag_name, line_count)
        elif tag_name == 'span':
            # 处理span元素
            self._process_span_element(element, text_content, tag_name, line_count)


    def _process_heading_element(self, element, text_content: str, tag_name: str):
        """处理标题元素"""
        level = int(tag_name[1])  # 提取数字
        element_type = TITLE_LEVEL_MAPPING[tag_name]
        
        self.elements.append({
            'type': element_type,
            'is_need_focus_back':True,
            'content': text_content,
            'tag_name': tag_name,
            'level': level
        })
        
        logging.info(f"处理标题: {text_content} (级别: {level})")


    def _process_block_element(self, element, text_content: str, tag_name: str, line_count: int):
        """处理块级元素"""
        # 检查是否包含其他块级元素
        block_children = element.find_all(
            ['h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'div', 'p'], 
            recursive=False
        )
        
        if block_children:
            # 如果有块级子元素，递归处理子元素
            for child in block_children:
                self._process_element(child, line_count)
        else:
            # 直接处理文本内容
            self._process_text_content(text_content, tag_name, line_count)


    def _process_text_content(self, text_content: str, tag_name: str, line_count: int):
        """处理文本内容"""
        # 定义标题匹配规则
        title_patterns = [
            (r'^[一二三四五六][、\.\s]', 1),           # 一级标题：一、xxx 或 一.xxx 或 一 xxx
            (r'^[（(][一二三四五六][）)]', 2),           # 二级标题：（一）xxx 或 (一)xxx
            (r'^[123456][\.\s]', 3),                    # 三级标题：1.xxx 或 1 xxx
            (r'^[（(][123456][）)]', 4),                 # 四级标题：(1)xxx 或 （1）xxx
        ]
        
        # 检查是否为标题
        for pattern, level in title_patterns:
            is_title = self._is_chinese_number_title(text_content, pattern)
            if is_title and len(text_content) <= 28:
                self._append_backup_title(text_content, tag_name, line_count, level)
                return
        
        # 其余作为正文处理
        self.elements.append({
            'type': 'textStyle',
            'is_need_focus_back': False,
            'content': text_content,
            'tag_name': tag_name,
            'line_count': line_count
        })

    def _append_backup_title(self, text_content: str, tag_name: str, line_count: int, level: int) -> None:
        """添加备选标题"""
        logging.info(f"添加备选标题: {text_content} (级别: {level})")
        
        title_type = TITLE_LEVEL_MAPPING[f'h{level}']
        backup_title = {
            'type': title_type,
            'is_need_focus_back': False,
            'content': text_content,
            'tag_name': tag_name,
            'line_count': line_count,
            'level': level
        }
        
        # 添加到备选标题列表
        self.backup_titles[title_type].append(backup_title)
        # 添加到元素列表
        self.elements.append(backup_title)

    def _process_span_element(self, element, text_content: str, tag_name: str, line_count: int):
        """处理span元素"""
        parent = element.parent
        if parent and parent.name in ['div', 'p']:
            # 如果父元素是块级元素，检查是否需要处理
            parent_text = parent.get_text(strip=True)
            if parent_text != text_content:
                # 如果不同，说明span是父元素的一部分，应该由父元素处理
                return
        
        # 如果父元素不是块级元素，作为独立文本处理
        self._process_text_content(text_content, tag_name, line_count)


    def _is_chinese_number_title(self, text: str, regex: str) -> bool:
        """检查是否是中文数字格式的标题"""
        return bool(re.match(regex, text))


    def get_statistics(self) -> Dict:
        """获取解析统计信息"""
        return {
            'total_elements': len(self.elements),
            'has_main_title': self.main_title is not None,
            'has_sub_title': self.sub_title is not None,
            'backup_titles_count': {level: len(titles) for level, titles in self.backup_titles.items()}
        }