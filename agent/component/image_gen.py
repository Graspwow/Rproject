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
import json
import random
import re
from api.db import LLMType
from api.db.services.llm_service import LLMBundle
from agent.component.base import ComponentBase, ComponentParamBase


class ImgGenerateParam(ComponentParamBase):
    """
    Define the ImgGenerate component parameters.
    """

    def __init__(self):
        super().__init__()
        self.llm_id = ""
        self.prompt = ""
        self.control_image = ""
        self.height = 512
        self.width = 512
        self.num_inference_steps = 20
        self.guidance_scale = 10.0
        self.seed = 20

    def check(self):
        self.check_empty(self.llm_id, "[Generate] LLM")
        # self.check_empty(self.prompt, "[Generate] Prompt")
        # self.check_empty(self.control_image, "[Generate] Control Image")
        # self.check_nonnegative_number(self.height, "[Generate] Height")
        # self.check_nonnegative_number(self.width, "[Generate] Width")
        # self.check_nonnegative_number(self.num_inference_steps, "[Generate] Num Inference Steps")
        # self.check_decimal_float(self.guidance_scale, "[Generate] Guidance Scale")
        # self.check_nonnegative_number(self.seed, "[Generate] Seed")

    def gen_conf(self, data: dict=None):
        conf = {}
        if data is None:
            if self.height > 0: conf["height"] = self.height
            if self.width > 0: conf["width"] = self.width
            if self.num_inference_steps > 0: conf["num_inference_steps"] = self.num_inference_steps
            if self.guidance_scale > 0: conf["guidance_scale"] = self.guidance_scale
            if self.seed > 0: conf["seed"] = self.seed
        else:
            conf["height"] = int(data["height"]) if "height" in data and data["height"] != "" else 512
            conf["width"] = int(data["width"]) if "width" in data and data["width"] != "" else 512
            conf["num_inference_steps"] = int(data["num_inference_steps"]) if "num_inference_steps" in data and data["num_inference_steps"] != "" else 10
            conf["guidance_scale"] = float(data["guidance_scale"]) if "guidance_scale" in data and data["guidance_scale"] != "" else 10.0
            conf["seed"] = int(data["seed"]) if "seed" in data and data["seed"] != "" else random.randint(1, 10000)
        return conf


class ImgGenerate(ComponentBase):
    component_name = "ImgGenerate"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # self._ensure_translation_packages()

    def _ensure_translation_packages(self):
        from argostranslate import package, translate
        """确保安装了必要的翻译包"""
        try:
            installed_languages = translate.get_installed_languages()
            if not installed_languages:
                package.update_package_index()
                available_packages = package.get_available_packages()
                for pkg in available_packages:
                    if (pkg.from_code == "zh" and pkg.to_code == "en") or \
                            (pkg.from_code == "en" and pkg.to_code == "zh"):
                        package.install_from_path(pkg.download())
        except Exception as e:
            print(f"安装语言包出错: {str(e)}")

    def _detect_language(self, text):
        """
        检测文本的语言
        :param text: 要检测的文本
        :return: 检测到的语言代码
        """
        if any('\u4e00' <= char <= '\u9fff' for char in text):
            return "zh"
        return "en"

    def _translate_text(self, text, from_lang=None, to_lang="en"):
        from argostranslate import translate
        """
        翻译文本
        :param text: 要翻译的文本
        :param from_lang: 源语言代码（如果为None则自动检测）
        :param to_lang: 目标语言代码
        :return: 翻译后的文本
        """
        try:
            if from_lang is None:
                from_lang = self._detect_language(text)

            if from_lang == to_lang:
                return text

            installed_languages = translate.get_installed_languages()
            from_lang_matches = [lang for lang in installed_languages if lang.code == from_lang]
            to_lang_matches = [lang for lang in installed_languages if lang.code == to_lang]

            if not from_lang_matches or not to_lang_matches:
                print(f"未找到语言对: {from_lang} -> {to_lang}")
                return text

            translation = from_lang_matches[0].get_translation(to_lang_matches[0])
            return translation.translate(text)
        except Exception as e:
            print(f"翻译出错: {str(e)}")
            return text

    def get_dependent_components(self):
        cpnts = set([para["component_id"].split("@")[0] for para in self._param.parameters \
                     if para.get("component_id") \
                     and para["component_id"].lower().find("answer") < 0 \
                     and para["component_id"].lower().find("begin") < 0])
        return list(cpnts)

    def _run(self, history, **kwargs):
        diff_mdl = LLMBundle(self._canvas.get_tenant_id(), LLMType.IMAGE2IMAGE, self._param.llm_id)
        ans = self.get_input()
        param = str(self._param)
        self._param.inputs = []
        for para in self._param.parameters:
            if not para.get("component_id"):
                continue
            component_id = para["component_id"].split("@")[0]
            if para["component_id"].lower().find("@") >= 0:
                cpn_id, key = para["component_id"].split("@")
                for p in self._canvas.get_component(cpn_id)["obj"]._param.query:
                    if p["key"] == key:
                        kwargs[para["key"]] = p.get("value", "")
                        self._param.inputs.append(
                            {"component_id": para["component_id"], "content": kwargs[para["key"]]})
                        break
                else:
                    assert False, f"找不到{cpn_id}的参数{key}"
                continue

            cpn = self._canvas.get_component(component_id)["obj"]
            if cpn.component_name.lower() == "answer":
                hist = self._canvas.get_history(1)
                if hist:
                    hist = hist[0]["content"]
                else:
                    hist = ""
                kwargs[para["key"]] = hist
                continue
            _, out = cpn.output(allow_partial=False)
            if "content" not in out.columns:
                kwargs[para["key"]] = ""
            else:
                # if cpn.component_name.lower() == "retrieval":
                #     retrieval_res.append(out)
                kwargs[para["key"]] = "  - " + "\n - ".join(
                    [o if isinstance(o, str) else str(o) for o in out["content"]])
            self._param.inputs.append({"component_id": para["component_id"], "content": kwargs[para["key"]]})

        for n, v in kwargs.items():
            param = re.sub(r"\{%s\}" % re.escape(n), str(v).replace("\\", " "), param)

        param_dict = json.loads(param)
        prompt = param_dict["prompt"] if param_dict["prompt"] is not "" else ans["content"][0]
        # 检测并翻译非英文提示词
        detected_lang = self._detect_language(prompt)
        if detected_lang != "en":
            translated_prompt = self._translate_text(prompt, from_lang=detected_lang, to_lang="en")
            if translated_prompt != prompt:
                print(f"提示词已从{detected_lang}翻译为英文: {translated_prompt}")
                prompt = translated_prompt
        gen_conf = self._param.gen_conf(param_dict)
        ans = diff_mdl.transform(system=prompt, gen_conf=gen_conf, image=param_dict["control_image"], history=[])

        return ImgGenerate.be_output(ans)
