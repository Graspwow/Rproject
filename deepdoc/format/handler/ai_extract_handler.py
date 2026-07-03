from deepdoc.format.handler.docx_handler import DocxHandler
from typing import Dict, Any, BytesIO

class AiExtractHandler(DocxHandler):
    """
    ai提取出标题、正文等分好类的数据
    """

    def handle(
        self, 
        doc, 
        html: str, 
        config: Dict[str, Any], 
        kwargs: Dict[str, Any]
    ) -> BytesIO:
        """
        1: 解析了html后 将文本给模型 识别出标题、正文等分好类的数据
        2: 将数据存入kwargs中【后续处理器优先使用kwargs中的数据】
        """
        raise NotImplementedError("暂未支持AI提取功能！")