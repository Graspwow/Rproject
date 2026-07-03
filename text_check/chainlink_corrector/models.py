"""
Chainlink Corrector语言模型集成

简化的模型接口，专注于中文文档校验场景
"""

import os
import json
import httpx
import time
from typing import Iterator, Sequence, Any
from dataclasses import dataclass
import sys
from pathlib import Path
from api.db.services.llm_service import LLMService
from api.db import LLMType
from api.utils import get_base_config
import logging
# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from langextract.inference import BaseLanguageModel, ScoredOutput
from langextract import schema, data
from langextract.providers import registry

model_config = get_base_config("text_check_llm", {})

@registry.register(r'^chainlink', r'^qwen')
@dataclass 
class CorrectorModel(BaseLanguageModel):
    """Chainlink Corrector专用语言模型"""
    
    model_id: str  
    base_url: str
    api_key: str = None
    format_type: data.FormatType = data.FormatType.JSON
    temperature: float = 0.0
    max_workers: int = 10
    max_tokens: int = 2048  # 限制输出长度，提高性能
    _client: httpx.Client = None
    _extra_kwargs: dict[str, Any] = None
    
    def __init__(
        self,
        format_type: data.FormatType = data.FormatType.JSON,
        temperature: float = 0.0,
        max_workers: int = 10,
        max_tokens: int = 2048,
        **kwargs,
    ) -> None:
        """Initialize the Chainlink OpenAI compatible language model.
        
        Args:
            model_id: The Qwen model ID to use.
            api_key: API key for Chainlink service.
            base_url: Base URL for Chainlink API.
            format_type: Output format (JSON or YAML).
            temperature: Sampling temperature.
            max_workers: Maximum number of parallel API calls.
            **kwargs: Extra parameters.
        """
        
        
        self.model_id = model_config.get("check_model","qwen3-235b-a22b-instruct-2507")
        self.api_key = model_config.get("api_key")
        self.base_url = model_config.get("base_url","https://dashscope.aliyuncs.com/compatible-mode/v1")
        logging.info(f"model id {self.model_id}")
        logging.info(f"api_key:{self.api_key}")
        logging.info(f"base_url:{self.base_url}")
        
        self.format_type = format_type
        self.temperature = temperature
        self.max_workers = max_workers
        self.max_tokens = max_tokens
        self._extra_kwargs = kwargs or {}
        
        if not self.api_key:
            raise ValueError('API key not provided. Set CHAINLINK_API_KEY environment variable or pass api_key parameter.')
        
        # print(f"🔗 Chainlink Model initialized: {self.model_id} @ {self.base_url}")
        
        # Initialize the HTTP client for Chainlink with longer timeout
        # 大文档处理需要更长的超时时间
        timeout_config = httpx.Timeout(
            connect=30.0,   # 连接超时
            read=300.0,     # 读取超时 (5分钟)
            write=60.0,     # 写入超时
            pool=300.0      # 连接池超时
        )
        self._client = httpx.Client(timeout=timeout_config)
        
        super().__init__(
            constraint=schema.Constraint(constraint_type=schema.ConstraintType.NONE)
        )
    
    def _process_single_prompt(self, prompt: str, config: dict) -> ScoredOutput:
        """Process a single prompt and return the response with retry mechanism."""
        max_retries = 3
        retry_delay = 2  # seconds
        
        for attempt in range(max_retries):
            try:
                # Prepare the system message for structured output
                system_message = ''
                if self.format_type == data.FormatType.JSON:
                    system_message = (
                        'You are a helpful assistant that responds in JSON format.'
                    )
                elif self.format_type == data.FormatType.YAML:
                    system_message = (
                        'You are a helpful assistant that responds in YAML format.'
                    )
                
                # Prepare the request
                url = f"{self.base_url}/chat/completions"
                headers = {
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json"
                }
                request_data = {
                    "model": self.model_id,
                    "messages": [
                        {"role": "system", "content": system_message},
                        {"role": "user", "content": prompt}
                    ],
                    "temperature": config.get('temperature', self.temperature),
                    "n": 1,
                }
                
                # 只有明确设置时才添加max_tokens限制，否则让模型自由输出
                if config.get('max_output_tokens'):
                    request_data["max_tokens"] = config['max_output_tokens']
                # 注释掉默认的max_tokens限制，让12万上下文的模型自由发挥
                # elif self.max_tokens:
                #     request_data["max_tokens"] = self.max_tokens
                if config.get('top_p'):
                    request_data["top_p"] = config['top_p']
                
                # print(f"Sending request to {url} (attempt {attempt + 1}/{max_retries})")
                
                # Send the request
                response = self._client.post(url, headers=headers, json=request_data)
                
                if response.status_code != 200:
                    error_msg = f"HTTP {response.status_code} - {response.text}"
                    if attempt < max_retries - 1:
                        print(f"Request failed: {error_msg}. Retrying in {retry_delay} seconds...")
                        time.sleep(retry_delay)
                        continue
                    else:
                        raise ValueError(f"DashScope API error: {error_msg}")
                
                # Extract the response text
                result = response.json()
                output_text = result["choices"][0]["message"]["content"]
                
                # Request successful
                # print(f"✅ Request successful on attempt {attempt + 1}")
                # Debug output disabled for cleaner logs
                
                return ScoredOutput(score=1.0, output=output_text)
                
            except (httpx.ReadTimeout, httpx.ConnectTimeout) as e:
                if attempt < max_retries - 1:
                    print(f"Timeout on attempt {attempt + 1}: {str(e)}. Retrying in {retry_delay} seconds...")
                    time.sleep(retry_delay)
                    retry_delay *= 2  # Exponential backoff
                else:
                    raise ValueError(f"DashScope API timeout after {max_retries} attempts: {str(e)}") from e
            except Exception as e:
                if attempt < max_retries - 1:
                    print(f"Error on attempt {attempt + 1}: {str(e)}. Retrying in {retry_delay} seconds...")
                    time.sleep(retry_delay)
                else:
                    raise ValueError(f"DashScope API error: {str(e)}") from e
    
    def infer(
        self, batch_prompts: Sequence[str], **kwargs
    ) -> Iterator[Sequence[ScoredOutput]]:
        """Process a batch of prompts and yield results."""
        config = {
            'temperature': kwargs.get('temperature', self.temperature),
        }
        if 'max_output_tokens' in kwargs:
            config['max_output_tokens'] = kwargs['max_output_tokens']
        if 'top_p' in kwargs:
            config['top_p'] = kwargs['top_p']
        
        for prompt in batch_prompts:
            result = self._process_single_prompt(prompt, config)
            yield [result]
    
   