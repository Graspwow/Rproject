#
#  Copyright 2024 The InfiniFlow Authors. All Rights Reserved.
#
#  Licensed under the Apache License, Version 2.0 (the "License");
#  you may not use this file except in compliance with the License.
#  You may obtain a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0
#
#  Unless required by applicable law or agreed to in writing, software
#  distributed under the License is distributed on an "AS IS" BASIS,
#  WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#  See the License for the specific language governing permissions and
#  limitations under the License.
#
import logging
import importlib
import json
import traceback
from abc import ABC
from copy import deepcopy
from functools import partial

import pandas as pd
import time
import ctypes

from agent.component import component_class
from agent.component.base import ComponentBase


class Canvas(ABC):
    """
    dsl = {
        "components": {
            "Begin": {
                "obj":{
                    "component_name": "Begin",
                    "params": {},
                },
                "downstream": ["answer_0"],
                "upstream": [],
            },
            "answer_0": {
                "obj": {
                    "component_name": "Answer",
                    "params": {}
                },
                "downstream": ["retrieval_0"],
                "upstream": ["Begin", "generate_0"],
            },
            "retrieval_0": {
                "obj": {
                    "component_name": "Retrieval",
                    "params": {}
                },
                "downstream": ["generate_0"],
                "upstream": ["answer_0"],
            },
            "generate_0": {
                "obj": {
                    "component_name": "Generate",
                    "params": {}
                },
                "downstream": ["answer_0"],
                "upstream": ["retrieval_0"],
            }
        },
        "history": [],
        "messages": [],
        "reference": [],
        "path": [["begin"]],
        "answer": []
    }
    """

    def __init__(self, dsl: str, tenant_id=None):
        self.path = []
        self.history = []
        self.messages = []
        self.answer = []
        self.components = {}
        self.dsl = json.loads(dsl) if dsl else {
            "components": {
                "Begin": {
                    "obj": {
                        "component_name": "Begin",
                        "params": {
                            "prologue": "Hi there!"
                        }
                    },
                    "downstream": [],
                    "upstream": []
                }
            },
            "history": [],
            "messages": [],
            "reference": [],
            "path": [],
            "answer": []
        }
        self._tenant_id = tenant_id
        self._embed_id = ""
        self.load()
        self._stop_generation = False
        self._last_access_time = time.time()

    def load(self):
        """
        加载组件和配置信息。

        本方法主要负责从DSL（领域特定语言）中提取组件和配置信息，并进行必要的初始化和校验。
        它确保了组件的完整性和正确性，同时设置了组件间的连接和历史消息等信息。
        """
        # 从DSL中加载组件定义
        self.components = self.dsl["components"]

        # 初始化组件名称集合，用于后续的校验
        cpn_nms = set({})
        for k, cpn in self.components.items():
            cpn_nms.add(cpn["obj"]["component_name"])

        # 确保必须存在'Begin'和'Answer'组件，这是流程定义中的两个关键组件
        assert "Begin" in cpn_nms, "必须有一个“开始”组件。"
        assert "Answer" in cpn_nms, "必须有一个“人机交互”组件。"

        # 再次遍历组件，进行组件实例化和参数配置
        for k, cpn in self.components.items():
            cpn_nms.add(cpn["obj"]["component_name"])
            # 获取对应组件参数类
            param = component_class(cpn["obj"]["component_name"] + "Param")()
            param.update(cpn["obj"]["params"])
            param.check()
            # 获取组件实例
            cpn["obj"] = component_class(cpn["obj"]["component_name"])(self, k, param)
            # 对于分类组件，处理其下游组件连接
            if cpn["obj"].component_name == "Categorize":
                for _, desc in param.category_description.items():
                    if desc["to"] not in cpn["downstream"]:
                        cpn["downstream"].append(desc["to"])

        # 从DSL中加载路径、历史消息、对话内容等信息
        self.path = self.dsl["path"]
        self.history = self.dsl["history"]
        self.messages = self.dsl["messages"]
        self.answer = self.dsl["answer"]
        self.reference = self.dsl["reference"]
        # 加载嵌入ID，如果有的话
        self._embed_id = self.dsl.get("embed_id", "")

    def __str__(self):
        """
        实现对象的字符串表示形式，将对象的关键信息格式化为JSON字符串。

        此方法首先将对象的关键属性（如路径、历史记录、消息等）存储到一个字典（self.dsl）中，
        然后构建一个新的字典（dsl），将self.dsl中的大部分内容深拷贝到这个新的字典中。
        对于components，它特别处理，将每个component的对象转换为JSON格式的字符串表示形式，
        而其他属性则直接深拷贝。最后，这个方法返回新字典的JSON格式字符串表示。

        返回:
        - string: 对象的JSON字符串表示形式。
        """
        # 将当前对象的关键属性更新到self.dsl字典中
        self.dsl["path"] = self.path
        self.dsl["history"] = self.history
        self.dsl["messages"] = self.messages
        self.dsl["answer"] = self.answer
        self.dsl["reference"] = self.reference
        self.dsl["embed_id"] = self._embed_id

        # 初始化一个新的字典，用于构建对象的字符串表示形式
        dsl = {
            "components": {}
        }

        # 深拷贝self.dsl中的非components属性到新的字典中
        for k in self.dsl.keys():
            if k in ["components"]: continue
            dsl[k] = deepcopy(self.dsl[k])

        # 处理components，将每个component的对象转换为JSON格式的字符串表示形式
        for k, cpn in self.components.items():
            if k not in dsl["components"]:
                dsl["components"][k] = {}
            for c in cpn.keys():
                if c == "obj":
                    dsl["components"][k][c] = json.loads(str(cpn["obj"]))
                    continue
                dsl["components"][k][c] = deepcopy(cpn[c])

        # 返回对象的JSON字符串表示形式
        return json.dumps(dsl, ensure_ascii=False)

    def __str_dsl__(self):
        # 将当前对象的关键属性更新到self.dsl字典中
        self.dsl["path"] = self.path
        self.dsl["history"] = self.history
        self.dsl["messages"] = self.messages
        self.dsl["answer"] = self.answer
        self.dsl["reference"] = self.reference
        self.dsl["embed_id"] = self._embed_id

        # 初始化一个新的字典，用于构建对象的字符串表示形式
        dsl = {
            "components": {}
        }

        # 深拷贝self.dsl中的非components属性到新的字典中
        for k in self.dsl.keys():
            if k != "components":
                dsl[k] = deepcopy(self.dsl[k])

        # 处理components，将每个component的对象转换为JSON格式的字符串表示形式
        for k, cpn in self.components.items():
            dsl["components"][k] = {}
            for c, v in cpn.items():
                if c == "obj":
                    # 使用json.dumps确保obj的字符串表示被正确转义
                    dsl["components"][k][c] = json.loads(json.dumps(json.loads(str(v)), ensure_ascii=False))
                else:
                    dsl["components"][k][c] = deepcopy(v)

        # 返回对象的JSON字符串表示形式，确保所有特殊字符都被正确处理
        return json.dumps(dsl, ensure_ascii=False)

    def reset(self):
        self.path = []
        self.history = []
        self.messages = []
        self.answer = []
        self.reference = []
        for k, cpn in self.components.items():
            self.components[k]["obj"].reset()
        self._embed_id = ""
        self._stop_generation = False

    def get_stop_generation(self):
        """获取停止标志"""
        return self._stop_generation


    def stop_generation(self):
        """停止生成过程"""
        self._stop_generation = True
        if hasattr(self, '_current_thread') and self._current_thread is not None:
            try:
                self._async_raise(self._current_thread.ident, SystemExit)
            except:
                pass

    def _async_raise(self, tid, exctype):
        """强制终止线程"""
        if not isinstance(tid, int):
            raise TypeError("线程ID必须是一个整数！")
        res = ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_long(tid),
                                                         ctypes.py_object(exctype))
        if res == 0:
            raise ValueError("无效的线程ID！")
        elif res != 1:
            ctypes.pythonapi.PyThreadState_SetAsyncExc(tid, 0)
            raise SystemError("线程退出失败！")


    def update_access_time(self):
        """更新最后访问时间"""
        self._last_access_time = time.time()

    def get_component_name(self, cid):
        for n in self.dsl["graph1"]["nodes"]:
            if cid == n["id"]:
                return n["data"]["name"]
        return ""

    def run(self, **kwargs):
        """
        执行对话流中的组件，并处理对话历史和路径。

        参数:
        **kwargs: 传递给组件的额外参数。

        返回:
        ans: 组件执行的结果。
        """
        import threading
        from concurrent.futures import ThreadPoolExecutor, Future

        def stop_thread(thread):
            """停止指定线程"""
            if thread is not None:
                self._async_raise(thread.ident, SystemExit)

        def run_component_in_thread(cpn, **kwargs):
            """在线程中运行组件"""
            try:
                return cpn.run(self.history, **kwargs)
            except SystemExit:
                return {"content": "[已停止生成]", "stop": True}
            except Exception as e:
                return ComponentBase.be_output(str(e))

        # 重置停止标志
        self._stop_generation = False
        # 当前运行的线程
        self._current_thread = None

        # 如果已有答案，则尝试从答案中获取下一个组件ID并执行
        if self.answer:
            cpn_id = self.answer[0]
            self.answer.pop(0)
            try:
                with ThreadPoolExecutor(max_workers=1) as executor:
                    future = executor.submit(run_component_in_thread,
                                             self.components[cpn_id]["obj"],
                                             **kwargs)
                    self._current_thread = list(executor._threads)[0]

                    while not future.done():
                        if self._stop_generation:
                            stop_thread(self._current_thread)
                            self.path.pop()
                            yield {"content": "[已停止生成]", "stop": True}
                            return
                        time.sleep(0.1)

                    ans = future.result()
            except Exception as e:
                ans = ComponentBase.be_output(str(e))
            self.path[-1].append(cpn_id)
            if kwargs.get("stream"):
                for an in ans():
                    if self._stop_generation:
                        yield {"content": "[已停止生成]", "stop": True}
                        break
                    yield an
            else:
                yield ans
            return

        # 如果路径为空，则从开始组件启动对话流
        if not self.path:
            self.components["Begin"]["obj"].run(self.history, **kwargs)
            self.path.append(["Begin"])

        self.path.append([])
        ran = -1
        waiting = []
        without_dependent_checking = []

        def prepare2run(cpns):
            """
            准备并运行指定的组件。

            参数:
            cpns: 组件列表，准备运行这些组件。
            """
            nonlocal ran, ans
            for c in cpns:
                if self._stop_generation:
                    yield {"content": "[已停止生成]", "stop": True}
                    return

                if self.path[-1] and c == self.path[-1][-1]:
                    continue
                cpn = self.components[c]["obj"]
                if cpn.component_name == "Answer":
                    self.answer.append(c)
                else:
                    logging.debug(f"Canvas.prepare2run: {c}")
                    if c not in without_dependent_checking:
                        cpids = cpn.get_dependent_components()
                        if any([cc not in self.path[-1] for cc in cpids]):
                            if c not in waiting:
                                waiting.append(c)
                            continue
                    yield "*'{}'* 正在运行...🕞".format(self.get_component_name(c))

                    if cpn.component_name.lower() == "iteration":
                        st_cpn = cpn.get_start()
                        assert st_cpn, "未找到迭代的启动组件."
                        if not st_cpn["obj"].end():
                            cpn = st_cpn["obj"]
                            c = cpn._id

                    try:
                        if self._stop_generation:
                            yield {"content": "[已停止生成]", "stop": True}
                            return

                        with ThreadPoolExecutor(max_workers=1) as executor:
                            future = executor.submit(run_component_in_thread,
                                                     cpn,
                                                     **kwargs)
                            self._current_thread = list(executor._threads)[0]

                            while not future.done():
                                if self._stop_generation:
                                    stop_thread(self._current_thread)
                                    self.path.pop()
                                    yield {"content": "[已停止生成]", "stop": True}
                                    return
                                time.sleep(0.1)

                            ans = future.result()
                        print(ans)
                        # yield "{}".format(ans.get("content"))

                    except Exception as e:
                        logging.exception(f"Canvas.run got exception: {e}")
                        self.path[-1].append(c)
                        ran += 1
                        raise e
                    self.path[-1].append(c)
            ran += 1


        downstream = self.components[self.path[-2][-1]]["downstream"]
        if not downstream and self.components[self.path[-2][-1]].get("parent_id"):
            cid = self.path[-2][-1]
            pid = self.components[cid]["parent_id"]
            o, _ = self.components[cid]["obj"].output(allow_partial=False)
            oo, _ = self.components[pid]["obj"].output(allow_partial=False)
            self.components[pid]["obj"].set_output(pd.concat([oo, o], ignore_index=True).dropna())
            downstream = [pid]

        for m in prepare2run(downstream):
            yield {"content": m, "running_status": True}

        while 0 <= ran < len(self.path[-1]):
            if self._stop_generation:
                yield {"content": "[已停止生成]", "stop": True}
                return

            logging.debug(f"Canvas.run: {ran} {self.path}")
            cpn_id = self.path[-1][ran]
            cpn = self.get_component(cpn_id)
            if not any([cpn["downstream"], cpn.get("parent_id"), waiting]):
                break

            loop = self._find_loop()
            if loop:
                raise OverflowError(f"循环太多: {loop}")

            downstream = []
            if cpn["obj"].component_name.lower() in ["switch", "categorize", "relevant"]:
                switch_out = cpn["obj"].output()[1].iloc[0, 0]
                assert switch_out in self.components, \
                    "{}'的输出: {} 无效.".format(cpn_id, switch_out)
                downstream = [switch_out]
            else:
                downstream = cpn["downstream"]

            # 检查下游的所有上游组件是否都已执行
            all_upstreams_executed = True

            if not downstream and cpn.get("parent_id"):
                pid = cpn["parent_id"]
                _, o = cpn["obj"].output(allow_partial=False)
                _, oo = self.components[pid]["obj"].output(allow_partial=False)
                self.components[pid]["obj"].set_output(pd.concat([oo.dropna(axis=1), o.dropna(axis=1)], ignore_index=True).dropna())
                downstream = [pid]


            if all_upstreams_executed:
                for m in prepare2run(downstream):
                    yield {"content": m, "running_status": True}


            if ran >= len(self.path[-1]) and waiting:
                without_dependent_checking = waiting
                waiting = []
                for m in prepare2run(without_dependent_checking):
                    yield {"content": m, "running_status": True}
                without_dependent_checking = []
                ran -= 1

        if self.answer:
            cpn_id = self.answer[0]
            self.answer.pop(0)
            with ThreadPoolExecutor(max_workers=1) as executor:
                future = executor.submit(run_component_in_thread,
                                         self.components[cpn_id]["obj"],
                                         **kwargs)
                self._current_thread = list(executor._threads)[0]

                while not future.done():
                    if self._stop_generation:
                        stop_thread(self._current_thread)
                        self.path.pop()
                        yield {"content": "[已停止生成]", "stop": True}
                        return
                    time.sleep(0.1)

                ans = future.result()

            self.path[-1].append(cpn_id)
            if kwargs.get("stream"):
                assert isinstance(ans, partial)
                for an in ans():
                    if self._stop_generation:
                        yield {"content": "[已停止生成]", "stop": True}
                        break
                    yield an
            else:
                yield ans
        else:
            raise Exception("对话流无法与您交互。请在流的末尾添加一个“交互”组件。")

    def get_component(self, cpn_id):
        return self.components[cpn_id]

    def get_tenant_id(self):
        return self._tenant_id

    def get_history(self, window_size):
        convs = []
        for role, obj in self.history[window_size * -1:]:
            if isinstance(obj, list) and obj and all([isinstance(o, dict) for o in obj]):
                convs.append({"role": role, "content": '\n'.join([str(s.get("content", "")) for s in obj])})
            else:
                convs.append({"role": role, "content": str(obj)})
        return convs


    def add_user_input(self, question):
        self.history.append(("user", question))

    def set_embedding_model(self, embed_id):
        self._embed_id = embed_id

    def get_embedding_model(self):
        return self._embed_id

    def _find_loop(self, max_loops=6):
        """
        尝试在当前路径中寻找循环路径。

        参数:
        - max_loops: 最大循环次数，默认为6。

        返回:
        - 如果找到循环路径，则返回循环路径的字符串表示。
        - 如果未找到循环路径，则返回False。
        """
        # 获取当前路径的逆序
        path = self.path[-1][::-1]
        # 如果路径长度小于2，则无法形成循环，返回False
        if len(path) < 2:
            return False

        # 遍历路径，寻找包含"answer"的节点，并截断之后的部分
        for i in range(len(path)):
            if path[i].lower().find("answer") == 0 or path[i].lower().find("iterationitem") == 0:
                path = path[:i]
                break

        # 如果截断后的路径长度小于2，则无法形成循环，返回False
        if len(path) < 2:
            return False

        # 尝试找到路径中的循环模式
        for l in range(2, len(path) // 2):
            # 构建潜在的循环模式字符串
            pat = ",".join(path[0:l])
            # 将路径构建为字符串
            path_str = ",".join(path)
            # 如果循环模式的长度大于等于路径字符串的长度，则无法形成循环，返回False
            if len(pat) >= len(path_str):
                return False

            # 初始化循环次数
            loop = max_loops
            # 检查路径字符串是否以循环模式开头，直到循环次数用尽或模式不再匹配
            while path_str.find(pat) == 0 and loop >= 0:
                loop -= 1
                # 如果循环模式的长度加上分隔符的长度大于等于路径字符串的长度，则无法继续匹配，返回False
                if len(pat)+1 >= len(path_str):
                    return False
                # 从路径字符串中移除当前匹配的循环模式
                path_str = path_str[len(pat)+1:]

            # 如果循环次数用尽，表明找到了循环模式，构建并返回循环路径的字符串表示
            if loop < 0:
                pat = " => ".join([p.split(":")[0] for p in path[0:l]])
                return pat + " => " + pat

        # 如果未找到循环模式，返回False
        return False

    def get_prologue(self):
        """
        获取开场白
        """
        return self.components["Begin"]["obj"]._param.prologue

    def set_global_param(self, **kwargs):
        for k, v in kwargs.items():
            for q in self.components["Begin"]["obj"]._param.query:
                if k != q["key"]:
                    continue
                q["value"] = v

    def get_preset_param(self):
        return self.components["Begin"]["obj"]._param.query

    def get_component_input_elements(self, cpnnm):
        return self.components[cpnnm]["obj"].get_input_elements()