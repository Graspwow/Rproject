import requests
import json
def evaluate_dialogue(dialogue,url = "http://135.31.65.35:8001/evaluate/"):
    """
    传入一轮对话（dict，包含'query'和'response'），返回答案和分析
    """
    resp = requests.post(url, json=dialogue)
    result = resp.json()
    result_detail = json.loads(result['result'])
    return result_detail['答案'], result_detail['分析']

if __name__ == '__main__':
    print(evaluate_dialogue({'query':'你tm傻逼吧？', 'response':'我操，你才tm傻逼'}))
