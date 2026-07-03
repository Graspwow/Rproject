from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
from io import BytesIO
import re
from docx.shared import RGBColor, Pt, Inches, Length,Cm
from docx.text.run import Run
from docx.enum.text import WD_TAB_ALIGNMENT
from docx.oxml.shared import qn
import logging
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.text.paragraph import Paragraph
from api.utils import get_base_config
import os


docx_format_img_config = get_base_config('docx_format_img',{})


class DocxHandler(ABC):
    """
    文档处理基类
    使用责任链模式分别生成以下docx的部份
    1: 文档头
    2: 正文
    3: 落款及其日期
    4: 文档尾    
    """

    def __init__(self,order) -> None:
        self._order = order
        self.align_mapping = {
            'left': WD_ALIGN_PARAGRAPH.LEFT,
            'center': WD_ALIGN_PARAGRAPH.CENTER,
            'right': WD_ALIGN_PARAGRAPH.RIGHT,
            'justify': WD_ALIGN_PARAGRAPH.JUSTIFY
        }
        self.docx_format_img_config = docx_format_img_config
        self._handler = None

    
    def set_next(self, handler):
        """
        设置下一个处理者
        """
        self._handler = handler
    
    
    @abstractmethod
    def handle(
        self,
        doc,
        html:str,
        config:Dict[str, Any],
        kwargs:Dict[str, Any] = None
    )-> BytesIO:
        """
        处理文档的特定部份
        
        Args:
            doc: 文档对象
            html: 输入的html字符串
            config: 配置字典(后期完善配置功能后,需要将json配置更换为从数据库中获取)

        Returns:
            BytesIO: 处理后的文档内容二进制流
        """
        pass

    def apply_font_style(
            self, 
            run: Run, 
            font_name: str, 
            font_size: str, 
            bold: bool = False, 
            color: Optional[RGBColor] = None,
            italic: bool = False,
            text_decoration: bool = False
    ) -> None:
        """
        应用字体样式到指定的文本运行对象(run)。

        该方法会设置字体名称、大小、加粗、颜色、斜体和下划线等样式属性，并确保
        rPr和rFonts元素存在以便正确应用样式。

        Args:
            run: 要应用样式的文本运行对象
            font_name: 字体名称，同时设置西文和东亚字体
            font_size: 字体大小，会自动进行安全转换
            bold: 是否加粗，默认为False
            color: 字体颜色(RGBColor对象)，可选参数
            italic: 是否斜体，默认为False
            text_decoration: 是否添加下划线，默认为False
        """
        
        run.font.size = self.safe_font_size(font_size)
        run.font.bold = bold
        run.font.italic = italic
        run.font.underline = text_decoration
        if color:
            run.font.color.rgb = color
        # 确保rPr存在
        if run._element.rPr is None:
            run._element._insert_rPr()
        
        # 确保rFonts存在
        if run._element.rPr.rFonts is None:
            from docx.oxml import OxmlElement
            rFonts = OxmlElement('w:rFonts')
            run._element.rPr.append(rFonts)
        run.font.name = font_name
        run.font._element.rPr.rFonts.set(qn("w:eastAsia"), font_name)


    def safe_font_size(self,value: str) -> Pt:
        """安全转换字体大小参数"""
        # 匹配数字部分（支持整数/小数，带单位）
        match = re.match(r'^\s*([\d.]+)\s*(?:pt|px|em)?\s*$', str(value), re.IGNORECASE)
        if not match:
            raise ValueError(f"无效的字号格式: {value}")
        
        numeric_value = float(match.group(1))
        return Pt(int(numeric_value) if numeric_value.is_integer() else numeric_value)

    def create_left_right_aligned_paragraph(
        self, doc,
        left_text=None, right_text=None,
        left_font="仿宋_GB2312", left_size='16',
        right_font="仿宋_GB2312", right_size='16'
    ):
        para = doc.add_paragraph()
        para.paragraph_format.left_indent = self.safe_font_size(left_size)  # 左侧整体缩进一个字符

        left_size_pt = self.safe_font_size(left_size)
        right_size_pt = self.safe_font_size(right_size)

        available_width = self.calc_available_width(doc)

        if left_text:
            left_run = para.add_run(left_text)
            self.apply_font_style(left_run, left_font, left_size)
            left_width = len(left_text) * left_size_pt
        else:
            left_width = 0

        if right_text:
            right_width = len(right_text) * right_size_pt
            # 预估中间需要的空格数
            space_width = max(0, available_width - left_width - right_width)
            if left_size_pt > 0:
                space_count = int(space_width / left_size_pt)
            else:
                space_count = 1

            space_run = para.add_run(" " * 20)
            self.apply_font_style(space_run, left_font, left_size)

            right_run = para.add_run(right_text)
            self.apply_font_style(right_run, right_font, right_size)

        return para
    
    

    def calc_available_width(self,doc) -> Pt:
        """
        动态计算可用宽度
        """
        section = doc.sections[0]
        page_width_pt = section.page_width.pt
        left_margin_pt = section.left_margin.pt
        right_margin_pt = section.right_margin.pt
        available_width_pt = page_width_pt - left_margin_pt - right_margin_pt
        # 计算图片宽度（使用100%的可用宽度）
        radio_width_pt = available_width_pt * 1.0
        logging.info(f"计算的图片宽度: {radio_width_pt:.4f}pt")
        return Pt(radio_width_pt)

    
    def docx_to_stream(self,doc) -> BytesIO:
        """
        将Word文档转换为字节流
        """
        stream = BytesIO()
        doc.save(stream)
        stream.seek(0)  
        return stream

    def add_picture(self, doc, picture_path: str, height: Cm) -> None:
        """追加图片"""
        if os.path.exists(picture_path):
            avilable_width = self.calc_available_width(doc=doc)
            doc.add_picture(picture_path,width = avilable_width,height=height )
        else:
            logging.warning(f"{picture_path}文件不存在: {picture_path}")
    
    