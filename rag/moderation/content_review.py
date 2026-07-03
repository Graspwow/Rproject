class DFAFilter():
    def __init__(self):
        self.keyword_chains = {}
        self.delimit = '\x00'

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
            for keyword in f:
                self.add(keyword.strip())

    def filter(self, message, repl="*"):
        if not isinstance(message, str):
            message = str(message)
        message = message.lower()
        ret = []
        start = 0
        while start < len(message):
            level = self.keyword_chains
            step_ins = 0
            for char in message[start:]:
                if char in level:
                    step_ins += 1
                    if self.delimit not in level[char]:
                        level = level[char]
                    else:
                        ret.append(repl * step_ins)
                        start += step_ins - 1
                        break
                else:
                    ret.append(message[start])
                    break
            else:
                ret.append(message[start])
            start += 1

        return ''.join(ret)

class ContentModerator:
    def __init__(self, default_keyword_file=None):
        self.dfa = DFAFilter()
        if default_keyword_file:
            self.dfa.parse(default_keyword_file)

    def process_keywords(self, keyword_file=None, keyword_text=None):
        if keyword_file:
            self.dfa.parse(keyword_file)
        if keyword_text:
            for line in keyword_text.splitlines():
                keyword = line.strip()
                if keyword:
                    self.dfa.add(keyword)

    def process_input(self, query):
        if query is None:
            return {
                "flagged": False,
                "queried" : query
                }
        filtered = self.dfa.filter(query)
        if filtered != query:
            return {
                "flagged": True,
                "preset_response": "抱歉，您的问题包含敏感内容。"
            }
        else:
            return {
                "flagged": False,
                "queried" : query
                    }

    def process_output(self, text):
        if text is None:
            return {
                "flagged": False,
                "text" : text
                }
        filtered = self.dfa.filter(text)
        if filtered != text:
            return {
                "flagged": True,
                "text": filtered
            }
        else:
            return {
                "flagged": False,
                "text" : text
                }


def moderate_content(request: dict, default_keyword_file="keywords.txt") -> dict:
    moderator = ContentModerator(default_keyword_file)
    moderator.process_keywords(
        keyword_file=request.get("keyword_file"),
        keyword_text=request.get("keyword_text")
    )
    point = request.get("point")
    if point == "moderation.input":
        return moderator.process_input(request.get("query"))
    elif point == "moderation.output":
        return moderator.process_output(request.get("text"))
    else:
        return {"error": "Invalid point type"}