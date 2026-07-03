from deepdoc.format.handler.docx_handler import DocxHandler
from typing import Any, Dict,Optional
from io import BytesIO
from docx.shared import  Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from deepdoc.format.enums.formart_type import FormartType


class FooterHandler(DocxHandler):

    def __init__(self,order):
        super().__init__(order=order)

    def handle(self, doc, html: str, config: Dict[str, Any], kwargs: Optional[Dict[str, Any]] = None) -> BytesIO:
        """
        生成文档尾部信息
        
        Args:
            doc: Word文档对象
        """
        #  实现尾部生成逻辑
        footerConfig = config.get('footerConfig', {})
        if not footerConfig.get('enabled', False):
            return
        # 发文机关\署名\成文日期
        #self._generate_issuing_unit_and_date(doc, footerConfig)
        doc.add_paragraph()
        doc.add_paragraph()
        # 主送机关/抄送
        is_appended_mid_line = self._generate_main_or_copy_office(doc, footerConfig,config.get("formatType"))
        # 印发机关/日期
        self._generate_issue_office(doc, footerConfig, is_appended_mid_line)

        if self._handler:
            return self._handler.handle(doc, html, config, kwargs)
        else:
            return self.docx_to_stream(doc)


    def _generate_main_or_copy_office(self, doc, footerConfig: Dict,format_type) -> bool:
        """生成主送机关或抄送机关"""
        main_office_enabled = footerConfig.get('mainOffice', False)
        copy_office_enabled = footerConfig.get('copyOffice', False)
        is_appended_mid_line = False
        if FormartType.COMMON_TEMPLATE.value == format_type:

            if main_office_enabled or copy_office_enabled:
                # 追加gray_line1图片
                self.add_picture(doc, self.docx_format_img_config.get('gray_line1'), Cm(0.05))
                is_appended_mid_line = True
            
            if main_office_enabled:
                # 追加gray_line1图片
                main_office  = doc.add_paragraph()
                main_office_content = footerConfig.get('mainOfficeContent',' 主送：机关一、机关二、机关三、机关四、机关五、机关六')
                main_office_run = main_office.add_run(" " + main_office_content)
                self.apply_font_style(main_office_run, "仿宋_GB2312", '14')
                main_office.alignment = WD_ALIGN_PARAGRAPH.LEFT
            if footerConfig.get('copyOffice', False):
                # 追加gray_line2图片
                copy_office  = doc.add_paragraph()
                copy_office_content = footerConfig.get('copyOfficeContent',' 抄送：机关一、机关二、机关三、机关四、机关五、机关六')
                copy_office_run = copy_office.add_run(" " + copy_office_content)
                self.apply_font_style(copy_office_run, "仿宋_GB2312", '14')
                copy_office.alignment = WD_ALIGN_PARAGRAPH.LEFT
                
            if main_office_enabled or copy_office_enabled:
                # 追加gray_line2图片
                self.add_picture(doc,  self.docx_format_img_config.get('gray_line2'), Cm(0.05))
        else:
            if footerConfig.get('copyOffice', False):
                copy_office_content = footerConfig.get("copyOfficeContent",' 抄送：机关一、机关二、机关三、机关四、机关五、机关六')
                ain_office  = doc.add_paragraph()
                copy_office_run = ain_office.add_run(" " + copy_office_content)
                self.apply_font_style(copy_office_run, "仿宋_GB2312", '14')
                ain_office.alignment = WD_ALIGN_PARAGRAPH.LEFT
            
        return is_appended_mid_line

    
    def _generate_issue_office(self, doc, footerConfig: Dict, is_appended_mid_line) -> None:
        """生成印发机关"""
        if footerConfig.get('issueOffice', False):
            if not is_appended_mid_line:
                # 追加gray_line1图片
                self.add_picture(doc,  self.docx_format_img_config.get('gray_line1'), Cm(0.05))

            # 印发机关
            issue_office_content = footerConfig.get('issueOfficeContent',' 印发机关：×××')
            # 印发日期
            issue_date_content = footerConfig.get('issueDateContent','××××年××月××日印发 ')
             # 计算印发机关宽度
            self.create_left_right_aligned_paragraph(doc, issue_office_content, issue_date_content,left_font="仿宋_GB2312", left_size='14',right_font="仿宋_GB2312", right_size='14')
            # 追加gray_line1图片
            self.add_picture(doc,  self.docx_format_img_config.get('gray_line1'), Cm(0.06))
