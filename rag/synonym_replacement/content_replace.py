"""
内容同义词替换工具

功能简介：
    本模块实现了同义词最大匹配替换功能。支持通过同义词文件或文本动态加载同义词对，对输入文本或大模型输出内容进行批量替换。

主要接口：
    replace_synonyms_api(request: dict, default_keyword_file: str = "syno_from_baidu_hanyu.txt") -> dict

调用方法示例：
    from content_replace import replace_synonyms_api

    # 对用户输入内容进行替换
    req_input = {
        "point": "replace.input",
        "query": "他已经死了，川普是谁",
        # 可选参数
        # "keyword_file": "your_synonym_file.txt",
        # "keyword_text": "死 去世\n川普 特朗普"
    }
    resp_input = replace_synonyms_api(req_input)
    print(resp_input)

    # 对大模型输出内容进行替换
    req_output = {
        "point": "replace.output",
        "answer": "他已经死了，川普是谁",
        # 可选参数
        # "keyword_file": "your_synonym_file.txt",
        # "keyword_text": "死 去世\n川普 特朗普"
    }
    resp_output = replace_synonyms_api(req_output)
    print(resp_output)

【请求结构说明】

1. 对用户输入内容进行替换（point = "replace.input"）：
    {
        "point": "replace.input",
        "query": "待处理文本",
        "keyword_file": "同义词文件路径",   # 可选
        "keyword_text": "同义词对文本"    # 可选，每行格式：原词 替换词
    }

2. 对大模型输出内容进行替换（point = "replace.output"）：
    {
        "point": "replace.output",
        "answer": "待处理文本",
        "keyword_file": "同义词文件路径",   # 可选
        "keyword_text": "同义词对文本"    # 可选，每行格式：原词 替换词
    }

【返回结构说明】

- 对用户输入内容（replace.input）：
    - 如果发生了替换，返回：
        {
            "labeled": True,
            "text": "替换后的文本"
        }
    - 如果未发生替换，返回：
        {
            "labeled": False
        }

- 对大模型输出内容（replace.output）：
    - 如果发生了替换，返回：
        {
            "labeled": True,
            "answered": "替换后的文本"
        }
    - 如果未发生替换，返回：
        {
            "labeled": False
        }
"""


class REPLACEFilter():
    def __init__(self):
        self.keyword_chains = {}
        self.delimit = '\x00'
        self.synonyms = {}  # 存储同义词对，key是要替换的词，value是替换后的词

    def add(self, keyword):
        if not isinstance(keyword, str):
            keyword = str(keyword)
        keyword = keyword.lower()
        chars = keyword.strip()
        if not chars:
            return
        level = self.keyword_chains
        for i in range(len(chars)):
            if chars[i] in level:
                level = level[chars[i]]
            else:
                if not isinstance(level, dict):
                    break
                for j in range(i, len(chars)):
                    level[chars[j]] = {}
                    last_level, last_char = level, chars[j]
                    level = level[chars[j]]
                last_level[last_char] = {self.delimit: 0}
                break
        if i == len(chars) - 1:
            level[self.delimit] = 0

    def parse(self, path):
        with open(path, encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                parts = line.split(' ', 1)
                if len(parts) == 2:
                    word_to_replace, replacement = parts
                    self.synonyms[word_to_replace.lower()] = replacement
                    self.add(word_to_replace)  # 添加原词到REPLACE树中

    def filter(self, message):
        if not isinstance(message, str):
            message = str(message)
        original_message = message
        message = message.lower()
        ret = []
        start = 0
        while start < len(message):
            level = self.keyword_chains
            step_ins = 0
            longest_match = None
            longest_match_len = 0
            for idx, char in enumerate(message[start:]):
                if char in level:
                    step_ins += 1
                    level = level[char]
                    if self.delimit in level:
                        # 记录最长匹配
                        longest_match = original_message[start:start + step_ins]
                        longest_match_len = step_ins
                else:
                    break
            if longest_match:
                word_lower = longest_match.lower()
                if word_lower in self.synonyms:
                    ret.append(self.synonyms[word_lower])
                else:
                    ret.append(longest_match)
                start += longest_match_len
            else:
                ret.append(original_message[start])
                start += 1
        return ''.join(ret)

    def detect(self, message):
        message = message.lower()
        start = 0
        while start < len(message):
            level = self.keyword_chains
            for char in message[start:]:
                if char in level:
                    if self.delimit in level[char]:
                        return True
                    level = level[char]
                else:
                    break
            start += 1
        return False


class ContentReplace:
    def __init__(self, default_keyword_file=None):
        self.rep = REPLACEFilter()
        if default_keyword_file:
            self.rep.parse(default_keyword_file)

    def replaced(self, request):
        # 处理请求中可能包含的同义词
        self._process_keywords(request)

        point = request.get("point")
        if point == "replace.input":
            return self._process_input(request.get("query"))
        elif point == "replace.output":
            return self._process_output(request.get("answer"))
        else:
            return {"error": "Invalid point type"}

    def _process_keywords(self, request):
        keyword_file = request.get("keyword_file")
        keyword_text = request.get("keyword_text")
        if keyword_file:
            self.rep.parse(keyword_file)
        if keyword_text:
            for line in keyword_text.splitlines():
                line = line.strip()
                if not line:
                    continue
                parts = line.split(' ', 1)
                if len(parts) == 2:
                    word_to_replace, replacement = parts
                    self.rep.synonyms[word_to_replace.lower()] = replacement
                    self.rep.add(word_to_replace)

    def _process_input(self, query):
        if query is None:
            return {"labeled": False}
        filtered = self.rep.filter(query)
        if filtered != query:
            return {
                "labeled": True,
                "text": filtered
            }
        else:
            return {"labeled": False}

    def _process_output(self, answer):
        if answer is None:
            return {"labeled": False}
        filtered = self.rep.filter(answer)
        if filtered != answer:
            return {
                "labeled": True,
                "answered": filtered
            }
        else:
            return {"labeled": False}


DEFAULT_KEYWORD_FILE = "syno_from_baidu_hanyu.txt"


def replace_synonyms_api(request: dict, default_keyword_file: str = DEFAULT_KEYWORD_FILE) -> dict:
    replacer = ContentReplace(default_keyword_file)
    return replacer.replaced(request)
