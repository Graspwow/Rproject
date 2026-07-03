import argparse
import os
import json
import logging
from typing import Any, Dict, Optional
from functools import partial
import pandas as pd
from agent.canvas import Canvas
from api.db.services.dialog_service import LLMService
import sys
import io

# 确保 stdout 使用 UTF-8 编码
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

class DialogClient:
    def __init__(self, dsl: Dict[str, Any], stream: bool = False):
        self.stream = stream
        self.validate_dsl(dsl)
        self.canvas = Canvas(json.dumps(dsl), dsl.get("tenant_id"))
        self._setup_logging()
        self._printed_content = set()
    
    @staticmethod
    def validate_dsl(dsl: Dict[str, Any]) -> None:
        """验证DSL配置的有效性"""
        if not dsl.get("components"):
            raise ValueError("Missing required field: components")

    def _setup_logging(self) -> None:
        """设置日志配置"""
        # 设置根日志级别为 WARNING，抑制 HTTP 请求日志
        logging.getLogger().setLevel(logging.WARNING)
        
        # 设置当前类的日志
        self.logger = logging.getLogger(__name__)
        self.logger.setLevel(logging.INFO)
        
        # 创建控制台处理器
        console_handler = logging.StreamHandler()
        console_handler.setLevel(logging.INFO)
        formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
        console_handler.setFormatter(formatter)
        
        # 确保不重复添加处理器
        if not self.logger.handlers:
            self.logger.addHandler(console_handler)

    def _is_final_content(self, content: str) -> bool:
        """判断内容是否为最终结果"""
        return content.strip() and not content.endswith("...")

    def _process_stream_content(self, content: str, previous_content: str = "") -> str:
        """处理流式输出内容"""
        if self._is_final_content(content) and content not in self._printed_content:
            new_content = content[len(previous_content):]
            print(new_content, end='', flush=True)
            self._printed_content.add(content)
        return content

    def _process_normal_content(self, content: str) -> None:
        """处理普通输出内容"""
        if self._is_final_content(content) and content not in self._printed_content:
            print(content)
            self._printed_content.add(content)

    def _handle_response(self, response: Any) -> None:
        """处理不同类型的响应"""
        import types

        if self.stream:
            if isinstance(response, partial):
                cont = ""
                for item in response():
                    cont = self._process_stream_content(
                        self._get_content(item), cont
                    )
            elif isinstance(response, (list, tuple)):
                for item in response:
                    self._process_normal_content(self._get_content(item))
            elif isinstance(response, types.GeneratorType):
                for item in response:
                    self._process_normal_content(self._get_content(item))
            elif isinstance(response, dict):
                self._process_normal_content(self._get_content(response))
            else:
                self._process_normal_content(self._get_content(response))
        else:
            if isinstance(response, types.GeneratorType):
                for item in response:
                    self._process_normal_content(self._get_content(item))
            else:
                content = self._get_content(response)
                self._process_normal_content(content)

    @staticmethod
    def _get_content(response: Any) -> str:
        """从响应中提取内容"""
        if isinstance(response, pd.DataFrame):
            return response['content'].iloc[0] if not response.empty else ""
        elif isinstance(response, dict):
            # 使用json.dumps确保JSON格式，同时正确显示中文
            try:
                # 设置 ensure_ascii=False 并使用 'utf-8' 编码

                return json.dumps(
                    response,
                    ensure_ascii=True,  # 不使用ASCII编码
                    indent=2,            # 保持格式化
                    separators=(',', ': '),  # 使用标准JSON分隔符
                    sort_keys=False      # 保持原有顺序
                )
            except Exception as e:
                return str(response)
        elif isinstance(response, str):
            return response
        else:
            return str(response)

    def run(self) -> None:
        """运行对话客户端"""
        try:
            print("\n🤖 Welcome to Parameter Extractor Test Console 🤖")
            print("Commands:")
            print("  'exit' or 'quit': End the session")
            print("  'file <path>': Read input from file")
            print()
            
            while True:
                self._printed_content.clear()
                
                try:
                    response = self.canvas.run(stream=self.stream)
                    print("\n🤖 Bot:", end=' ')
                    self._handle_response(response)
                except Exception as e:
                    self.logger.error(f"Error processing response: {str(e)}")
                    print(f"\n❌ Error: {str(e)}")

                try:
                    user_input = input("\n👤 User: ").strip()
                    if user_input.lower() in ['exit', 'quit']:
                        print("\n👋 Goodbye!")
                        break
                    
                    # 处理文件输入命令
                    if user_input.lower().startswith('file '):
                        file_path = user_input[5:].strip()
                        try:
                            with open(file_path, 'r', encoding='utf-8') as f:
                                question = f.read()
                            print(f"📄 Reading from file: {file_path}")
                        except Exception as e:
                            print(f"\n❌ Error reading file: {str(e)}")
                            continue
                    else:
                        question = user_input
                        
                    self.canvas.add_user_input(question)
                except KeyboardInterrupt:
                    print("\n\n👋 Goodbye!")
                    break
                except Exception as e:
                    self.logger.error(f"Error processing user input: {str(e)}")
                    print(f"\n❌ Error: {str(e)}")

        except Exception as e:
            self.logger.error(f"Fatal error: {str(e)}")
            raise

def main():
    parser = argparse.ArgumentParser(description="Dialog DSL Client")
    dsl_default_path = os.path.join(
        os.path.dirname(os.path.realpath(__file__)),
        "dsl_examples",
        "param_test.json",
    )
    parser.add_argument(
        '-s', '--dsl',
        default=dsl_default_path,
        help="Path to DSL configuration file",
        type=str
    )
    parser.add_argument(
        '-m', '--stream',
        default=False,
        help="Enable stream output",
        action='store_true'
    )
    args = parser.parse_args()

    try:
        with open(args.dsl, "r", encoding='utf-8') as f:
            dsl = json.load(f)
        
        client = DialogClient(dsl, args.stream)
        client.run()
    except FileNotFoundError:
        print(f"Error: DSL file not found: {args.dsl}")
    except json.JSONDecodeError:
        print(f"Error: Invalid JSON in DSL file: {args.dsl}")
    except Exception as e:
        print(f"Error: {str(e)}")

if __name__ == '__main__':
    main()