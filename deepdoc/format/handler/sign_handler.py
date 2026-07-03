from deepdoc.format.handler.docx_handler import DocxHandler
from typing import Any, Dict,Optional
from io import BytesIO

class SignHandler(DocxHandler):

    """
    署名处理器
    """

    def __init__(self,order):
        super().__init__(order=order)

    def handle(self, doc, html: str, config: Dict[str, Any], kwargs:Optional[Dict[str, Any]]  = None) -> BytesIO:
        """
        生成签名配置
        """
        sign_config = config.get('signConfig')
        # 获取到签章数量
        sign_num = sign_config.get('signNum', 1)
        
        sign_style = config.get("signStyle")
        font_family = sign_style.get('fontFamily','仿宋_GB2312')
        font_size = sign_style.get('fontSize','16')
        text_align = sign_style.get('textAlign','left')
        font_weight = sign_style.get('fontWeight',False)
        text_decoration = sign_style.get('textDecoration',False)
        italic = sign_style.get('italic',False)
        seal_date_content = sign_config.get('sealDateContent','××××年××月××日')
        sign_enable = sign_config.get("signEnable")
        if sign_enable:
             # 第一排
            sign_content = sign_config.get("signContent")
            tab_num = self._get_tab_count(seal_date_content,font_size=font_size,cur_text=sign_content,cur_text_num=sign_num)
            sign_para = doc.add_paragraph()
            for i in range(sign_num):
                # 签名
                sign_run = sign_para.add_run(sign_content)
                self.apply_font_style(sign_run,font_name=font_family,font_size=font_size,
                bold=font_weight,italic=italic,text_decoration=text_decoration)
                if sign_num > 1 and i < sign_num - 1:
                    # 追加制表符
                    sign_para.add_run("\t"*tab_num)
            sign_para.alignment = self.align_mapping.get(text_align)
            if sign_num > 1:
                sign_para.paragraph_format.right_indent = self.safe_font_size(font_size) * 2

        seal_enable = sign_config.get("sealEnable")
        if seal_enable:
            # 第二排
            seal_para = doc.add_paragraph()
            sealContent = sign_config.get('sealContent','（加盖公章）')
            tab_num = self._get_tab_count(seal_date_content,font_size=font_size,cur_text=sealContent,cur_text_num=sign_num)
            for i in range(sign_num):
                # 公章
                seal_run = seal_para.add_run(sealContent)
                self.apply_font_style(seal_run,font_name=font_family,font_size=font_size,
                bold=font_weight,italic=italic,text_decoration=text_decoration)
                if sign_num > 1 and i < sign_num - 1:
                    # 追加制表符
                    seal_para.add_run("\t"*tab_num)
            seal_para.alignment = self.align_mapping.get(text_align)
            if sign_num > 1:
                seal_para.paragraph_format.right_indent = self.safe_font_size(font_size)

        seal_date_enable = sign_config.get('sealDateEnable')
        if seal_date_enable:
            seal_date_para = doc.add_paragraph()
            
            seal_date_run = seal_date_para.add_run(seal_date_content)
            self.apply_font_style(seal_date_run,font_name=font_family,font_size=font_size,
                bold=font_weight,italic=italic,text_decoration=text_decoration)
            seal_date_para.alignment = self.align_mapping.get(text_align)
        
        if self._handler:
            return self._handler.handle(doc,html,config,kwargs)
        else:
            return self.docx_to_stream(doc)

    
    def _get_tab_count(self,depend_text,cur_text,font_size,cur_text_num = 1) -> int:
        font_size = self.safe_font_size(font_size)
         # 固定左边缩进四个字符，右边缩进两个字符
        depend_len = (len(depend_text) * font_size) 
        cur_len = len(cur_text) * cur_text_num * font_size
        return int(depend_len / cur_len)