from deepdoc.format.handler.docx_handler import DocxHandler
from typing import Any, Dict, Optional
from deepdoc.format.parser.html_parser import HtmlParser
from docx.oxml.ns import qn
from docx.oxml.shared import OxmlElement
from docx.enum.text import WD_ALIGN_PARAGRAPH
from deepdoc.format.enums.mark import Mark
from io import BytesIO
from deepdoc.format.enums.title_level_mapping import TitleLevelMapping

class BodyHandler(DocxHandler):

    def __init__(self,order):
        super().__init__(order=order)
    

    def handle(self, doc, html: str, config: Dict[str, Any], kwargs: Optional[Dict[str, Any]] = None) -> BytesIO:
        body_start = doc.add_paragraph()
        self._add_hidden_bookmark(mark_name=Mark.START, paragraph=body_start)

        # : 实现正文生成逻辑
        result = HtmlParser.parse_html_content(html)
        for element in result['elements']:
            type = element['type']
            config_ = config.get(type)
            if config_:
                self._fill_body(doc, element, config_)
            else:
                body = doc.add_paragraph()
                body.add_run(element['content'])

        body_end = doc.add_paragraph()
        self._add_hidden_bookmark(mark_name=Mark.END, paragraph=body_end)

        if self._handler:
           return self._handler.handle(doc, html, config, kwargs)
        else:
            return self.docx_to_stream(doc)

    def _add_hidden_bookmark(self, mark_name, paragraph):
        """添加隐藏的书签标记"""
        bookmark_start = OxmlElement('w:bookmarkStart')
        bookmark_start.set(qn('w:id'), '0')
        bookmark_start.set(qn('w:name'), mark_name.value)
        paragraph._p.append(bookmark_start)
        
        # 创建书签结束标记
        bookmark_end = OxmlElement('w:bookmarkEnd')
        bookmark_end.set(qn('w:id'), '0')
        paragraph._p.append(bookmark_end)

    
    def _fill_body(self, doc, element: Dict,config: Dict) -> None:
        fill_para = doc.add_paragraph()
        fill_run = fill_para.add_run(element['content'])
        font_size = config.get('fontSize','16')
        self.apply_font_style(
            fill_run, 
            font_name=config.get('fontFamily',"仿宋_GB2312"), 
            font_size=font_size,
            bold=config.get('fontWeight',False),
            text_decoration=config.get('textDecoration',False),
            italic=config.get('italic',False)
        )
        fill_para.alignment = self.align_mapping.get(config.get('textAlign', 'left'), WD_ALIGN_PARAGRAPH.LEFT)
        # 固定值行距28榜
        fill_para.paragraph_format.line_spacing = self.safe_font_size(config.get('lineHeight', '28'))
        # 首行所经两个字符
        if element.get('type') == 'textStyle' or element.get('type') in [item.value for item in TitleLevelMapping]:
            # 正文则首行缩进两个字符
            fill_para.paragraph_format.first_line_indent = 2 * self.safe_font_size(font_size)