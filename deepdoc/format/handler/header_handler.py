from deepdoc.format.handler.docx_handler import DocxHandler
from typing import Any, Dict,Optional
from io import BytesIO
from docx.shared import Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from deepdoc.format.enums.formart_type import FormartType
import logging

class HeaderHandler(DocxHandler):
   """
   头部处理器
   """
   def __init__(self,order):
        super().__init__(order=order)


   def handle(self, doc, html: str, config: Dict[str, Any], kwargs: Optional[Dict[str, Any]] = None) -> BytesIO:
      """
      生成文档头部信息
      
      Args:
         doc: Word文档对象
         **kwargs: 额外的配置参数
      """
      header_config = config.get('headConfig', {})
      format_type = config.get('formatType',FormartType.COMMON_TEMPLATE)
      if format_type == FormartType.COMMON_TEMPLATE.value:
         # 通用模板
         # 生成份号
         self._generate_semicolon(doc, header_config)
         # 生成紧急程度
         self._generate_urgency(doc, header_config)
         # 生成发文机关
         self._generate_issuing_agency(doc, header_config)

            # 添加空行
         doc.add_paragraph()
         doc.add_paragraph()

         # self._generate_issue_info(doc, header_config)
         self._generate_issue_info_tab(doc=doc,header_config=header_config)
         # 生成分割线
         self._generate_separator_line(doc, header_config)
      else:
         # 生成发文机关
         self._generate_issuing_agency(doc, header_config)
         # 生成分割线
         self._generate_separator_line(doc, header_config)

         issue_number = header_config.get("issueNumber")
         right_text = None
         if issue_number:
            right_text = header_config.get("issueNumberContent")

         self.create_left_right_aligned_paragraph(
               doc=doc,
               left_text= "000001",
               left_font="黑体",
               right_text= right_text
         )

            # 生成紧急程度
         self._generate_urgency(doc, header_config)
      if self._handler:
         return self._handler.handle(doc, html, config, kwargs)
      else:
         return self.docx_to_stream(doc=doc)

   def _generate_semicolon(self, doc, header_config: Dict) -> None:
        """生成份号"""
        if header_config.get('semicolon', False):
            para = doc.add_paragraph()
            run = para.add_run('00001')
            self.apply_font_style(run, '黑体', '16')


   def _generate_urgency(self, doc, header_config: Dict) -> None:
      """生成紧急程度"""
      if header_config.get('urgency', False):
         para = doc.add_paragraph()
         run = para.add_run('特急')
         self.apply_font_style(run, '黑体', '16')


   def _generate_issuing_agency(self, doc, header_config: Dict) -> None:
      """生成发文机关"""
      issuing_agencies = header_config.get('issuingAgencyList', [])
      is_file = header_config.get('isFile', False)
      
      for agency in issuing_agencies:
         para = doc.add_paragraph()
         text = f"{agency}{'文件' if is_file else ''}"
         run = para.add_run(text)
         
         # 设置发文机关样式
         self.apply_font_style(run, "方正小标宋简体", '42', bold=True, color=RGBColor(255, 0, 0))
         para.alignment = WD_ALIGN_PARAGRAPH.CENTER


   def _generate_issue_info_tab(self, doc, header_config: Dict) -> None:
      issue_number = header_config.get('issueNumber',False)
      issuer = header_config.get('issuer')
      
      if not issue_number and not issuer :
         return
      issue_number_content = None
      if issue_number:
         issue_number_content = header_config.get('issueNumberContent',"发文机关代字〔××××〕10 号")
      issuer_content = None
      if issuer:
         issuer_content = "签发人：×××"
      """
      通过tab的形式实现将发文机关字号和签发人 左右对齐的形式
      """
      para = self.create_left_right_aligned_paragraph(
         doc=doc,
         left_text = issue_number_content,
         right_text = issuer_content
      )
      align = header_config.get("issueRefAlign","left")
      para.alignment = self.align_mapping.get(align)
   

   def _generate_separator_line(self, doc, header_config: Dict) -> None:
        """生成分割线"""
        if header_config.get('separatorLine', False):
            try:
                self.add_picture(doc=doc,picture_path = self.docx_format_img_config.get('red_line'),height=Cm(0.06))
            except FileNotFoundError:
                logging.error("分割线图片文件不存在")