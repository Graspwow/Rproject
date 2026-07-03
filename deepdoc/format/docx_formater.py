from docx import Document
import json
import logging
from typing import List, Union, Dict, Any
from pathlib import Path
from docx.shared import Cm
from io import BytesIO
from deepdoc.format.handler.body_handler import BodyHandler
from deepdoc.format.handler.footer_handler import FooterHandler
from deepdoc.format.handler.docx_handler import DocxHandler

from deepdoc.format.handler.header_handler import HeaderHandler
from deepdoc.format.handler.sign_handler import SignHandler


class DocxFormarter:
    """公文文档格式化，用于根据配置生成标准公文格式的Word文档"""

    def __init__(self, config_source: Union[str, Path],input_html: str) -> None:
        """
        初始化文档格式化器
        
        Args:
            config_source: 配置文件路径或JSON字符串
        """
        # 设置日志
        logging.basicConfig(level=logging.INFO)
        self.logger = logging.getLogger(__name__)
        self.config = self._load_config(config_source)
        self.input_html = input_html

    
    def _load_config(self, config_source: Union[str, Path]) -> Dict[str, Any]:
        """
        智能加载配置文件
        
        Args:
            config_source: 配置文件路径或JSON字符串
            
        Returns:
            配置字典
            
        Raises:
            FileNotFoundError: 配置文件不存在
            json.JSONDecodeError: JSON格式错误
        """
        try:
            path = Path(config_source) if isinstance(config_source, str) else config_source
            
            if path.is_file():
                self.logger.info(f"从文件加载配置: {path}")
                with path.open('r', encoding='utf-8') as f:
                    return json.load(f)
            else:
                self.logger.info("从字符串加载配置")
                return json.loads(config_source)
                
        except FileNotFoundError:
            self.logger.error(f"配置文件不存在: {config_source}")
            raise
        except json.JSONDecodeError as e:
            self.logger.error(f"JSON解析失败: {e}")
            raise
        except Exception as e:
            self.logger.error(f"加载配置时发生未知错误: {e}")
            raise


    def generate_docx(self, output_file: str=None) -> BytesIO:
        """
        生成完整的Word文档
        
        Args:
            output_file: 输出文件路径
        """
        try:
            doc = Document()
            for section in doc.sections:
                # 设置统一页边距（单位：英寸）
                section.top_margin = Cm(3.7)
                section.bottom_margin = Cm(3.5)
                section.left_margin = Cm(2.8)
                section.right_margin = Cm(2.6)
                # 设置为A4纸张大小
                section.page_height = Cm(29.7)
                section.page_width = Cm(21)

            chain = self._chain()
            stream = chain.handle(doc, self.input_html, self.config)
            if output_file:
                with open(output_file, "wb") as f:
                    f.write(stream.read())
                return None
            return stream
        except Exception as e:
            self.logger.error(f"生成Word文档时发生错误: {str(e)}")
            raise

   
    def _chain(self) -> DocxHandler:
        """
        构建执行链
        """
        config = self.config
        head_config = config.get("headConfig")
        handlers = []
        # 文档头处理器
        if head_config and head_config.get("enabled", False):
            handlers.append(HeaderHandler(1))
        # 正文处理器
        handlers.append(BodyHandler(2))
        # 署名处理器
        if config.get("signConfig").get("enabled", False):
            handlers.append(SignHandler(3))

        # 文档尾部处理器
        footer_config = config.get("footerConfig")
        if footer_config and footer_config.get("enabled", False):
            handlers.append(FooterHandler(4))

        handlers = sorted(handlers, key=lambda h: h._order)
        for i in range(len(handlers)-1):
            handlers[i].set_next(handlers[i+1])
     
        return handlers[0]

