"""
Chainlink Corrector - Chainlink品牌的中文文档智能校验组件

专业的中文文档校验解决方案，基于大语言模型，支持语法、词汇、标点、格式等多种错误检测。
这是Chainlink生态系统中的文档校验组件。

基础用法:
    import chainlink_corrector
    
    # 验证文档
    result = chainlink_corrector.validate("要验证的文档")
    
    # 验证富文本JSON
    result = chainlink_corrector.validate_json("document.json")
    
    # 快速检查
    errors = chainlink_corrector.check("文档内容")

高级用法:
    # 配置校验器
    chainlink_corrector.configure(
        api_key="your-api-key",
        categories=["语法错误", "词汇错误"]
    )
    
    # 获取支持的错误类别
    categories = chainlink_corrector.categories()
"""

from .validator import CorrectorValidator
from .config import CorrectorConfig

__version__ = "1.0.0"
__author__ = "Chainlink Team"
__component__ = "Corrector"

# 全局验证器实例
_validator = None

def _get_validator():
    """获取全局验证器实例"""
    global _validator
    if _validator is None:
        _validator = CorrectorValidator()
    return _validator

def configure(**kwargs):
    """
    配置Chainlink Corrector校验器
    
    Args:
        api_key (str): API密钥
        base_url (str): API基础URL
        categories (list): 默认检查的错误类别
        debug (bool): 调试模式
        **kwargs: 其他配置参数
    
    Example:
        chainlink_corrector.configure(
            api_key="your-api-key",
            categories=["语法错误", "词汇错误"],
            debug=True
        )
    """
    global _validator
    _validator = CorrectorValidator(**kwargs)

def validate(text, categories=None, **kwargs):
    """
    验证文档内容
    
    Args:
        text (str): 要验证的文档内容
        categories (list, optional): 要检查的错误类别
        **kwargs: 其他验证参数
        
    Returns:
        ValidationResult: 验证结果对象
        
    Example:
        result = chainlink.validate("这是一个测试文档")
        print(f"发现 {result.error_count} 个错误")
    """
    validator = _get_validator()
    return validator.validate_text(text, categories=categories, **kwargs)

def validate_json(json_data, categories=None, **kwargs):
    """
    验证富文本JSON文档
    
    Args:
        json_data (str|dict|Path): JSON文件路径、JSON字符串或字典
        categories (list, optional): 要检查的错误类别
        **kwargs: 其他验证参数
        
    Returns:
        ValidationResult: 验证结果对象
        
    Example:
        result = chainlink.validate_json("document.json")
        print(f"发现 {result.error_count} 个错误")
    """
    validator = _get_validator()
    return validator.validate_json(json_data, categories=categories, **kwargs)

def validate_text(text, categories=None, **kwargs):
    """
    验证文本文档
    
    Args:
        text (str): 纯文本
        categories (list, optional): 要检查的错误类别
        **kwargs: 其他验证参数
        
    Returns:
        ValidationResult: 验证结果对象
        
    Example:
        result = chainlink.validate_json("document.json")
        print(f"发现 {result.error_count} 个错误")
    """
    validator = _get_validator()
    return validator.validate_text(text, categories=categories, **kwargs)

def check(text, categories=None):
    """
    快速检查文档，返回简化的错误列表
    
    Args:
        text (str): 要检查的文档内容
        categories (list, optional): 要检查的错误类别
        
    Returns:
        list: 错误信息列表
        
    Example:
        errors = chainlink.check("测试文档")
        for error in errors:
            print(f"{error.type}: {error.text} -> {error.suggestion}")
    """
    validator = _get_validator()
    return validator.quick_check(text, categories=categories)

def categories():
    """
    获取所有支持的错误类别
    
    Returns:
        list: 错误类别列表
        
    Example:
        cats = chainlink.categories()
        print(f"支持 {len(cats)} 种错误类别")
    """
    validator = _get_validator()
    return validator.get_categories()

def reset():
    """重置验证器配置"""
    global _validator
    _validator = None

# 导出主要接口
__all__ = [
    'configure',
    'validate', 
    'validate_json',
    'validate_text',
    'check',
    'categories',
    'reset',
    'CorrectorValidator',
    'CorrectorConfig'
]
