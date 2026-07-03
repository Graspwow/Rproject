"""
Chainlink Corrector核心验证器

简洁优雅的文档校验实现
"""

import sys
from pathlib import Path
from typing import List, Optional, Union, Dict, Any,Tuple

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

import langextract as lx
from .config import CorrectorConfig, STANDARD
from .models import CorrectorModel
from .converter import CorrectorConverter
from .utils import ValidationResult, ValidationError, load_rules, get_categories, measure_time
from .rules_manager import get_rules_manager
import logging

class CorrectorValidator:
    """Chainlink Corrector文档校验器"""
    
    def __init__(self, config: Optional[CorrectorConfig] = None, **kwargs):
        """
        初始化验证器
        
        Args:
            config: 配置对象
            **kwargs: 配置参数
        """
        # 处理配置
        if config is None:
            config = CorrectorConfig(**kwargs) if kwargs else STANDARD
        elif kwargs:
            # 更新配置
            for key, value in kwargs.items():
                if hasattr(config, key):
                    setattr(config, key, value)
        
        config.validate()
        self.config = config
        
        # 初始化组件
        self.converter = CorrectorConverter()
        self.model = CorrectorModel(
            api_key=config.api_key,
            base_url=config.base_url,
            model_id=config.model,
            timeout=config.timeout
        )
        
        # 加载规则（当前只加载公文内容规则，未来可扩展）
        self.rules_manager = get_rules_manager()
        self.rules = self.rules_manager.load_rules("document_content")
        self.available_categories = get_categories(self.rules)
    
    @measure_time
    def validate_text(self, text: str, categories: Optional[List[str]] = None, **kwargs) -> ValidationResult:
        """
        验证纯文本
        
        Args:
            text: 文本内容
            categories: 检查的错误类别
            **kwargs: 其他参数
            
        Returns:
            ValidationResult: 验证结果
        """
        # 应用文本长度限制
        if len(text) > self.config.max_text_length:
            text = text[:self.config.max_text_length]
        
        # 设置检查类别
        categories = categories or self.config.categories

             
        # 构建样例和提示词
        examples,category_mapping = self._build_examples(categories)
        prompt = self._build_prompt(categories)
        logging.info("调用模型开始.......")
        # 执行LangExtract
        result = lx.extract(
            text_or_documents=text,
            prompt_description=prompt,
            examples=examples,
            model=self.model,
            max_char_buffer=512,
            max_workers=self.config.max_workers,
            extraction_passes=1,
            debug=self.config.debug,
            fence_output=True,
            use_schema_constraints=False
        )
        logging.info(f"调用模型结束.......开始处理结果值....")
        # 转换结果
        errors = []
        for extraction in result.extractions:
            attrs = extraction.attributes or {}
            extraction_class = extraction.extraction_class
            cls_cate_mapping = category_mapping.get(extraction_class,{})
            error = ValidationError(
                type=extraction_class,
                text=extraction.extraction_text,
                context=attrs.get('error_context', ''),
                suggestion=attrs.get('correction_part', ''),
                explanation=attrs.get('explanation', ''),
                position=extraction.char_interval.start_pos if extraction.char_interval else None,
                first_level_class=cls_cate_mapping.get('first_level_class',""),
                error_lable=cls_cate_mapping.get('error_label',"")
            )
            errors.append(error)
        
        logging.info(f"处理结果值完成...错误列表:{errors}")
        return ValidationResult(
            errors=errors,
            text=text,
            error_count=len(errors),
            categories=categories
        )
    
    @measure_time
    def validate_json(self, json_data: Union[str, Dict, Path], categories: Optional[List[str]] = None, **kwargs) -> ValidationResult:
        """
        验证富文本JSON
        
        Args:
            json_data: JSON数据
            categories: 检查的错误类别
            **kwargs: 其他参数
            
        Returns:
            ValidationResult: 验证结果
        """
        # 转换为纯文本
        plain_text = self.converter.to_text(json_data)
        
        # 验证纯文本
        result = self.validate_text(plain_text, categories, **kwargs)
        
        # 添加JSON位置信息
        for error in result.errors:
            if error.position is not None:
                # 假设错误文本长度为计算结束位置
                end_pos = error.position + len(error.text)
                json_positions = self.converter.find_positions(error.position, end_pos)
                error.json_paths = json_positions
        
        return result
    
    def quick_check(self, text: str, categories: Optional[List[str]] = None) -> List[ValidationError]:
        """
        快速检查，返回简化结果
        
        Args:
            text: 文本内容
            categories: 检查的错误类别
            
        Returns:
            list: 错误列表
        """
        result = self.validate_text(text, categories)
        return result.errors
    
    def get_categories(self) -> List[str]:
        """获取支持的错误类别"""
        return self.available_categories.copy()
    
    def _build_examples(self, categories: List[str]) -> Tuple[List[lx.data.ExampleData],Dict]:
        """构建验证样例"""
        # 过滤规则
        selected_rules = [
            rule for rule in self.rules 
            if rule.get("extraction_class") in categories
        ]

        # 记录分类的扩展映射
        category_extend_mappig = {}   
        
        # 按类别分组
        groups = {}
        for rule in selected_rules:
            extraction_class = rule["extraction_class"]
            cls = extraction_class
           
            category_extend_mappig[extraction_class] = {
                "first_level_class": rule["check_category"],
                "error_label": rule['error_label']
            }
            groups.setdefault(cls, []).append(rule)
        
        # 构建样例
        examples = []
        for cls, rules in groups.items():
            for i in range(0, len(rules), 3):  # 每3个规则一组
                batch = rules[i:i+3]
                text = " ".join(r["accurate_error"] for r in batch)
                
                extractions = []
                for rule in batch:
                    # 构造新的 key: extraction_class + "_group"
                    description_key = f"{rule['extraction_class']}_group"
                    
                    attributes = {
                        "error_group": rule.get("error_group", ""),
                        "error_label": rule.get("error_label", ""),
                        "explanation": rule.get("explanation", ""),
                        "error_context": rule.get("extraction_text"),
                        "correction_part": rule.get("correction_part")
                    }
                    
                    # 添加拼接的 description 信息
                    if rule.get("description"):
                        attributes[description_key] = rule.get("description")
                    
                    extractions.append(lx.data.Extraction(
                        extraction_class=rule["extraction_class"],
                        extraction_text=rule["accurate_error"],
                        attributes=attributes
                    ))
                
                examples.append(lx.data.ExampleData(
                    text=text,
                    extractions=extractions
                ))
        
        return examples,category_extend_mappig
    
    def _build_prompt(self, categories: List[str]) -> str:
        """构建提示词"""
        return self._build_advanced_prompt(categories)
    
    def _build_advanced_prompt(self, categories: List[str]) -> str:
        """构建高级提示词，包含严格的约束规则"""
        # 构建类别白名单
        if not categories:
            classes_allow = "（不限制）"
        elif len(categories) == 1:
            classes_allow = categories[0]
        else:
            classes_allow = "\n".join(f"   - {cat}" for cat in categories)
        
        # 构建描述枚举（基于规则中的实际 description）
        desc_enums = self._build_description_enums(categories)
        desc_block = self._format_description_constraints(desc_enums)

        out_put_format = """
        ```json
            { "extractions": [  {   "错别字": "今添",      "错别字_attributes": {        "error_group": "文字错误",       "error_label": "语言类错误",        "explanation": "\\"添\\"是同音误用，应为汉字\\"天\\"。",       "error_context": "今添我们要去玩",       "correction_part": "今添",        "错别字_group": "疑似同音字"      }    }  ]}
        ```
        """
        return f"""
# 公文错误检测专家

## 角色
你是专业的公文错误检测专家，专门识别和分类文本错误。

## 任务
从给定文本中准确提取指定类别的错误，严格遵循错误提取原则。

## 错误类别
{classes_allow}

## 具体描述
{desc_block}

## 提取规则

### extraction_class(错误类别)
- **准确性** - 不可胡乱编造，请严格使用"错误类别"中提供的类别

### error_context(错误上下文)提取
- **提取范围** - 在错误文本基础上前后各提取5个字左右
- **完整性** - 确保包含完整的错误文本
- **原文来源** - 必须来自原文内容

### extraction_text(错误文本)提取
1. **准确性优先** - 不确定的错误跳过，无错误时不强行检错
2. **严格匹配** - 只针对提供的类别提取错误，不脱离给定类别
3. **分类准确** - 不可将A错误分类到B类别
4. **忽略换行** - 不受换行符影响
5. **简短提取** - 错误文本尽可能简短
6. **不重复检错** - 同一字词不重复检测
7. **包含关系** - 必须包含在error_context中

### correction_part(建议)生成
1. **基于错误文本** - 基于extraction_text纠错后的文本
2. **避免空建议** - 不能出现建议为空的情况
3. **保持原意** - 不改变原文意思
4. **逻辑一致** - 建议替换后不能产生新的错误

### explanation(原因)生成
1. **避免空原因** - 不能出现原因为空的情况
2. **参考具体描述** - 生成时可以参考具体描述
3. **简洁明了** - 原因描述要简洁易懂

## 例子
1.建议不可脱离原文独立发散，或者恶意截断

### 正确案例
原文：北京市朝阳省的居民很多。
建议：北京市朝阳区的居民很多。
### 错误案例
原文：北京市朝阳省的居民很多。
建议：北京市朝阳区

## 输出
必须输出markdown格式，如：
{out_put_format}
""".strip()
    
    def _build_description_enums(self, categories: List[str]) -> Dict[str, List[str]]:
        """从规则中构建描述枚举"""
        desc_enums = {}
        
        # 过滤规则
        selected_rules = [
            rule for rule in self.rules 
            if rule.get("extraction_class") in categories
        ]
        
        # 按类别收集描述
        for rule in selected_rules:
            cls = rule["extraction_class"]
            desc = rule.get("description", "")
            if desc and cls not in desc_enums:
                desc_enums[cls] = []
            if desc and desc not in desc_enums[cls]:
                desc_enums[cls].append(desc)
        
        return desc_enums
    
    def _format_description_constraints(self, desc_enums: Dict[str, List[str]]) -> str:
        """格式化描述约束"""
        if not desc_enums:
            return "   - 未提供每类别描述枚举。"
        
        constraints = []
        for cls, descriptions in desc_enums.items():
            desc_list = "\n".join(f"     - {desc}" for desc in descriptions)
            constraints.append(
                f'   - 对于 extraction_class="{cls}"，description 必须完全是以下之一：\n{desc_list}'
            )
        
        return "\n".join(constraints)
