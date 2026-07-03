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
from abc import ABC
import builtins
import json
import os
import logging
from functools import partial
from typing import Tuple, Union

import pandas as pd

from agent import settings

_FEEDED_DEPRECATED_PARAMS = "_feeded_deprecated_params"
_DEPRECATED_PARAMS = "_deprecated_params"
_USER_FEEDED_PARAMS = "_user_feeded_params"
_IS_RAW_CONF = "_is_raw_conf"


class ComponentParamBase(ABC):
    def __init__(self):
        self.output_var_name = "output"
        self.message_history_window_size = 22
        self.query = []
        self.inputs = []
        self.debug_inputs = []

    def set_name(self, name: str):
        self._name = name
        return self

    def check(self):
        raise NotImplementedError("Parameter Object should be checked.")

    @classmethod
    def _get_or_init_deprecated_params_set(cls):
        """
        获取或初始化废弃参数集合。

        该方法用于管理类的废弃参数。当首次调用时，它会检查类是否已有废弃参数集合，
        如果没有，则创建一个新集合，并在类中保存。后续调用将返回已保存的集合。

        Returns:
            set: 废弃参数的集合。
        """
        if not hasattr(cls, _DEPRECATED_PARAMS):
            setattr(cls, _DEPRECATED_PARAMS, set())
        return getattr(cls, _DEPRECATED_PARAMS)

    def _get_or_init_feeded_deprecated_params_set(self, conf=None):
        """
        获取或初始化已处理的过时参数集合。

        如果当前实例还没有该集合，会根据传入的配置初始化一个新的集合。
        如果配置未提供，则初始化为空集合。

        参数:
        - conf: 可选的配置字典，包含已处理的过时参数集合。

        返回:
        - 已处理的过时参数集合。
        """
        if not hasattr(self, _FEEDED_DEPRECATED_PARAMS):
            if conf is None:
                setattr(self, _FEEDED_DEPRECATED_PARAMS, set())
            else:
                setattr(
                    self,
                    _FEEDED_DEPRECATED_PARAMS,
                    set(conf[_FEEDED_DEPRECATED_PARAMS]),
                )
        return getattr(self, _FEEDED_DEPRECATED_PARAMS)

    def _get_or_init_user_feeded_params_set(self, conf=None):
        """
        获取或初始化用户输入参数的集合属性。

        如果当前对象没有 `_USER_FEEDED_PARAMS` 属性，则根据 `conf` 参数进行初始化。
        如果 `conf` 为 None，则初始化为空集合，否则使用 `conf` 中的 `_USER_FEEDED_PARAMS` 初始化。

        参数:
        - conf: 可选配置字典，用于初始化用户输入参数的集合。

        返回:
        - 用户输入参数的集合。
        """
        if not hasattr(self, _USER_FEEDED_PARAMS):
            if conf is None:
                setattr(self, _USER_FEEDED_PARAMS, set())
            else:
                setattr(self, _USER_FEEDED_PARAMS, set(conf[_USER_FEEDED_PARAMS]))
        return getattr(self, _USER_FEEDED_PARAMS)

    def get_user_feeded(self):
        """
        获取用户输入参数的集合
        """
        return self._get_or_init_user_feeded_params_set()

    def get_feeded_deprecated_params(self):
        """获取已处理的过时参数集合"""
        return self._get_or_init_feeded_deprecated_params_set()

    @property
    def _deprecated_params_set(self):
        """
        生成并返回一个包含所有已弃用参数名称的字典。

        该字典的键为参数名称，值固定为True，表示这些参数已被弃用。
        这个属性通过调用`get_feeded_deprecated_params`方法获取已弃用参数列表，
        并将列表中的每个元素转换为字典中的一个键值对。

        Returns:
            dict: 包含所有已弃用参数名称的字典，格式为 {参数名称: True}。
        """
        return {name: True for name in self.get_feeded_deprecated_params()}

    def __str__(self):
        return json.dumps(self.as_dict(), ensure_ascii=False)

    def as_dict(self):
        """
        将当前对象转换为字典格式。
        该方法用于将当前对象实例转换为字典数据结构。
        它依赖于内部函数 _recursive_convert_obj_to_dict 来执行递归转换。

        返回:
            dict: 包含当前对象所有非废弃、非内置属性值的字典。
        """
        def _recursive_convert_obj_to_dict(obj):
            """
            递归地将对象转换为字典。
            该内部函数遍历对象的所有属性，将每个属性转换为适当的字典格式。
            属性本身是对象的也会被递归转换。

            参数:
                obj: 要转换为字典的对象。

            返回:
                dict: 包含对象所有非废弃、非内置属性值的字典。
            """
            ret_dict = {}
            for attr_name in list(obj.__dict__):
                # 跳过废弃和内置属性
                if attr_name in [_FEEDED_DEPRECATED_PARAMS, _DEPRECATED_PARAMS, _USER_FEEDED_PARAMS, _IS_RAW_CONF]:
                    continue
                # get attr
                attr = getattr(obj, attr_name)
                # 如果属性是 DataFrame，将其转换为字典
                if isinstance(attr, pd.DataFrame):
                    ret_dict[attr_name] = attr.to_dict()
                    continue
                # 如果属性是对象且不是内置类型，递归转换
                if attr and type(attr).__name__ not in dir(builtins):
                    ret_dict[attr_name] = _recursive_convert_obj_to_dict(attr)
                else:
                    ret_dict[attr_name] = attr

            return ret_dict

        return _recursive_convert_obj_to_dict(self)

    def update(self, conf, allow_redundant=False):
        """
        更新配置参数。

        该方法根据提供的配置字典 `conf` 更新实例的参数。如果 `allow_redundant` 设置为 False，
        当遇到冗余参数时会抛出 ValueError。

        参数:
        - conf (dict): 包含配置参数的字典。
        - allow_redundant (bool): 是否允许冗余参数，默认为 False。

        返回:
        - 更新后的实例。
        """
        # 判断是否从原始配置中更新
        update_from_raw_conf = conf.get(_IS_RAW_CONF, True)
        if update_from_raw_conf:
            # 初始化或获取过时参数集合
            deprecated_params_set = self._get_or_init_deprecated_params_set()
            # 初始化或获取已馈送的过时参数集合
            feeded_deprecated_params_set = (
                self._get_or_init_feeded_deprecated_params_set()
            )
            # 初始化或获取用户已馈送参数集合
            user_feeded_params_set = self._get_or_init_user_feeded_params_set()
            # 标记配置为非原始配置
            setattr(self, _IS_RAW_CONF, False)
        else:
            # 如果不是从原始配置更新，获取已馈送的过时参数集合和用户已馈送参数集合
            feeded_deprecated_params_set = (
                self._get_or_init_feeded_deprecated_params_set(conf)
            )
            user_feeded_params_set = self._get_or_init_user_feeded_params_set(conf)

        def _recursive_update_param(param, config, depth, prefix):
            """
            递归更新参数。

            该内部函数递归地更新参数对象的属性，根据提供的配置字典 `config`。

            参数:
            - param: 参数对象。
            - config (dict): 包含配置参数的字典。
            - depth (int): 当前递归深度。
            - prefix (str): 当前参数的前缀。

            返回:
            - 更新后的参数对象。
            """
            # 检查递归深度，防止过深
            if depth > settings.PARAM_MAXDEPTH:
                raise ValueError("Param define nesting too deep!!!, can not parse it")

            inst_variables = param.__dict__
            redundant_attrs = []
            for config_key, config_value in config.items():
                # redundant attr 处理冗余属性
                if config_key not in inst_variables:
                    if not update_from_raw_conf and config_key.startswith("_"):
                        setattr(param, config_key, config_value)
                    else:
                        setattr(param, config_key, config_value)
                        # redundant_attrs.append(config_key)
                    continue

                full_config_key = f"{prefix}{config_key}"

                if update_from_raw_conf:
                    # 添加用户馈送的参数
                    # add user feeded params
                    user_feeded_params_set.add(full_config_key)

                    # 更新用户馈送的过时参数集合
                    # update user feeded deprecated param set
                    if full_config_key in deprecated_params_set:
                        feeded_deprecated_params_set.add(full_config_key)

                # 处理支持的属性
                # supported attr
                attr = getattr(param, config_key)
                if type(attr).__name__ in dir(builtins) or attr is None:
                    setattr(param, config_key, config_value)

                else:
                    # 递归设置对象属性
                    # recursive set obj attr
                    sub_params = _recursive_update_param(
                        attr, config_value, depth + 1, prefix=f"{prefix}{config_key}."
                    )
                    setattr(param, config_key, sub_params)

            if not allow_redundant and redundant_attrs:
                raise ValueError(
                    f"cpn `{getattr(self, '_name', type(self))}` has redundant parameters: `{[redundant_attrs]}`"
                )

            return param

        # 从根参数对象开始递归更新
        return _recursive_update_param(param=self, config=conf, depth=0, prefix="")

    def extract_not_builtin(self):
        """
        提取并返回当前对象中所有非内置类型的属性。

        该方法递归检查对象的每个属性，过滤掉不是内置类型的属性。
        目的是帮助理解对象内部非内置类型属性的结构和组成。

        返回:
            dict: 包含非内置类型属性名称及其值的字典。
        """
        def _get_not_builtin_types(obj):
            """
            递归构建并返回一个包含非内置类型属性的字典。

            参数:
                obj: 需要检查的对象。

            返回:
                dict: 包含非内置类型属性及其值的字典。
            """
            ret_dict = {}
            # 遍历对象的所有属性
            for variable in obj.__dict__:
                attr = getattr(obj, variable)
                # 检查属性是否为非内置类型
                if attr and type(attr).__name__ not in dir(builtins):
                    # 递归调用，处理嵌套对象
                    ret_dict[variable] = _get_not_builtin_types(attr)

            return ret_dict

        return _get_not_builtin_types(self)

    def validate(self):
        """
        验证参数的合法性。

        本方法首先定义了一组内置类型和验证函数，然后确定了参数验证的JSON文件路径，
        尝试读取并解析该文件，最后使用解析得到的验证规则对参数进行验证。
        """

        # 初始化内置类型列表和验证函数字典
        self.builtin_types = dir(builtins)
        self.func = {
            "ge": self._greater_equal_than,
            "le": self._less_equal_than,
            "in": self._in,
            "not_in": self._not_in,
            "range": self._range,
        }
        # 获取当前文件的绝对路径，并构建参数验证JSON文件的路径
        home_dir = os.path.abspath(os.path.dirname(os.path.realpath(__file__)))
        param_validation_path_prefix = home_dir + "/param_validation/"

        param_name = type(self).__name__
        param_validation_path = "/".join(
            [param_validation_path_prefix, param_name + ".json"]
        )

        validation_json = None

        # 尝试读取和解析参数验证的JSON文件
        try:
            with open(param_validation_path, "r") as fin:
                validation_json = json.loads(fin.read())
        except BaseException:
            return

        # 使用解析得到的验证规则对参数进行验证
        self._validate_param(self, validation_json)

    def _validate_param(self, param_obj, validation_json):
        """
        根据验证JSON校验参数。

        该方法主要用于检查param_obj中的参数是否符合validation_json中指定的条件。
        它根据validation_json中的规则验证基本数据类型的参数，并递归地验证非基本数据类型的参数。

        参数:
        - param_obj: 参数对象，包含需要校验的参数。
        - validation_json: 验证规则的JSON字典。
        """

        # 获取参数对象的默认部分名称
        default_section = type(param_obj).__name__
        # 获取参数对象的所有属性
        var_list = param_obj.__dict__

        # 遍历所有属性
        for variable in var_list:
            attr = getattr(param_obj, variable)

            # 检查属性是否为内置类型或None
            if type(attr).__name__ in self.builtin_types or attr is None:
                if variable not in validation_json:
                    continue

                # 获取当前变量的验证规则
                validation_dict = validation_json[default_section][variable]
                value = getattr(param_obj, variable)
                value_legal = False

                # 遍历验证规则，检查值是否合法
                for op_type in validation_dict:
                    if self.func[op_type](value, validation_dict[op_type]):
                        value_legal = True
                        break

                # 如果值不合法，抛出异常
                if not value_legal:
                    raise ValueError(
                        "Plase check runtime conf, {} = {} does not match user-parameter restriction".format(
                            variable, value
                        )
                    )

            # 如果属性在验证JSON中存在且不是内置类型，递归调用验证方法
            elif variable in validation_json:
                self._validate_param(attr, validation_json)

    @staticmethod
    def check_string(param, descr):
        if type(param).__name__ not in ["str"]:
            raise ValueError(
                descr + " {} not supported, should be string type".format(param)
            )

    @staticmethod
    def check_empty(param, descr):
        if not param:
            raise ValueError(
                descr + " does not support empty value."
            )

    @staticmethod
    def check_positive_integer(param, descr):
        if type(param).__name__ not in ["int", "long"] or param <= 0:
            raise ValueError(
                descr + " {} not supported, should be positive integer".format(param)
            )

    @staticmethod
    def check_positive_number(param, descr):
        if type(param).__name__ not in ["float", "int", "long"] or param <= 0:
            raise ValueError(
                descr + " {} not supported, should be positive numeric".format(param)
            )

    @staticmethod
    def check_nonnegative_number(param, descr):
        if type(param).__name__ not in ["float", "int", "long"] or param < 0:
            raise ValueError(
                descr
                + " {} not supported, should be non-negative numeric".format(param)
            )

    @staticmethod
    def check_decimal_float(param, descr):
        if type(param).__name__ not in ["float", "int"] or param < 0 or param > 1:
            raise ValueError(
                descr
                + " {} not supported, should be a float number in range [0, 1]".format(
                    param
                )
            )

    @staticmethod
    def check_boolean(param, descr):
        if type(param).__name__ != "bool":
            raise ValueError(
                descr + " {} not supported, should be bool type".format(param)
            )

    @staticmethod
    def check_open_unit_interval(param, descr):
        if type(param).__name__ not in ["float"] or param <= 0 or param >= 1:
            raise ValueError(
                descr + " should be a numeric number between 0 and 1 exclusively"
            )

    @staticmethod
    def check_valid_value(param, descr, valid_values):
        if param not in valid_values:
            raise ValueError(
                descr
                + " {} is not supported, it should be in {}".format(param, valid_values)
            )

    @staticmethod
    def check_defined_type(param, descr, types):
        if type(param).__name__ not in types:
            raise ValueError(
                descr + " {} not supported, should be one of {}".format(param, types)
            )

    @staticmethod
    def check_and_change_lower(param, valid_list, descr=""):
        if type(param).__name__ != "str":
            raise ValueError(
                descr
                + " {} not supported, should be one of {}".format(param, valid_list)
            )

        lower_param = param.lower()
        if lower_param in valid_list:
            return lower_param
        else:
            raise ValueError(
                descr
                + " {} not supported, should be one of {}".format(param, valid_list)
            )

    @staticmethod
    def _greater_equal_than(value, limit):
        """
        判断给定的值是否大于等于指定的界限。

        由于浮点数运算可能存在微小的误差，这里使用了一个小的容忍值（settings.FLOAT_ZERO）来避免因为误差导致的比较错误。

        参数:
        value (float): 需要比较的值。
        limit (float): 比较的界限值。

        返回:
        bool: 如果value大于等于limit减去一个小的容忍值，则返回True，否则返回False。
        """
        return value >= limit - settings.FLOAT_ZERO

    @staticmethod
    def _less_equal_than(value, limit):
        """
        判断给定的值是否小于等于指定的界限。

        由于浮点数运算可能存在微小的误差，这里使用了一个小的容忍值（settings.FLOAT_ZERO）来避免因为误差导致的比较错误。

        参数:
        value (float): 需要比较的值。
        limit (float): 比较的界限值。

        返回:
        bool: 如果value小于等于limit减去一个小的容忍值，则返回True，否则返回False。
        """
        return value <= limit + settings.FLOAT_ZERO

    @staticmethod
    def _range(value, ranges):
        """
        检查一个值是否在给定的范围列表中的任何一个范围内。

        该函数用于判断给定的值是否落在指定的范围列表中的任何一个范围内。
        考虑到浮点数误差，该函数会根据设置中的 `settings.FLOAT_ZERO` 进行微调，以确保比较的准确性。

        参数:
        - value: 需要检查的值。
        - ranges: 包含范围的可迭代对象。每个范围由一个元组表示，元组包含两个值，分别表示范围的左边界和右边界。

        返回:
        - 如果值在任何一个范围内，则返回 True；否则返回 False。
        """
        in_range = False
        for left_limit, right_limit in ranges:
            if (
                    left_limit - settings.FLOAT_ZERO
                    <= value
                    <= right_limit + settings.FLOAT_ZERO
            ):
                in_range = True
                break

        return in_range

    @staticmethod
    def _in(value, right_value_list):
        return value in right_value_list

    @staticmethod
    def _not_in(value, wrong_value_list):
        return value not in wrong_value_list

    def _warn_deprecated_param(self, param_name, descr):
        """
        过时参数警告
        """
        if self._deprecated_params_set.get(param_name):
            logging.warning(
                f"{descr} {param_name} is deprecated and ignored in this version."
            )

    def _warn_to_deprecate_param(self, param_name, descr, new_param):
        """
        过时参数警告并提示使用新的参数
        """
        if self._deprecated_params_set.get(param_name):
            logging.warning(
                f"{descr} {param_name} will be deprecated in future release; "
                f"please use {new_param} instead."
            )
            return True
        return False


class ComponentBase(ABC):
    component_name: str

    def __str__(self):
        """
        {
            "component_name": "Begin",
            "params": {}
        }
        """
        return """{{
            "component_name": "{}",
            "params": {},
            "output": {},
            "inputs": {}
        }}""".format(self.component_name,
                     self._param,
                     json.dumps(json.loads(str(self._param)).get("output", {}), ensure_ascii=False),
                     json.dumps(json.loads(str(self._param)).get("inputs", []), ensure_ascii=False)
        )

    def __init__(self, canvas, id, param: ComponentParamBase):
        self._canvas = canvas
        self._id = id
        self._param = param
        self._param.check()

    def get_dependent_components(self):
        cpnts = set([para["component_id"].split("@")[0] for para in self._param.query \
                     if para.get("component_id") \
                     and para["component_id"].lower().find("answer") < 0 \
                     and para["component_id"].lower().find("begin") < 0])
        return list(cpnts)

    def run(self, history, **kwargs):
        logging.debug("{}, history: {}, kwargs: {}".format(self, json.dumps(history, ensure_ascii=False),
                                                              json.dumps(kwargs, ensure_ascii=False)))
        self._param.debug_inputs = []
        try:
            # 调用内部执行函数，并将结果设置为输出
            res = self._run(history, **kwargs)
            self.set_output(res)
        except Exception as e:
            print(f"异常信息: {str(e)}")
            # 在遇到异常时，将异常信息封装为DataFrame并设置为输出，然后重新抛出异
            self.set_output(pd.DataFrame([{"content": str(e)}]))
            self.set_output(res)
            raise e

        return res

    def _run(self, history, **kwargs):
        """
        真正的执行函数，由子类实现
        """
        raise NotImplementedError()

    def output(self, allow_partial=True) -> Tuple[str, Union[pd.DataFrame, partial]]:
        """
        生成并返回输出数据。

        此方法根据允许返回部分结果的配置，返回相应的数据。如果允许部分结果，且结果不是DataFrame，则将其转换为DataFrame。
        如果不允许部分结果，则尝试将部分结果合并为完整的DataFrame。

        参数:
        allow_partial (bool): 是否允许返回部分结果。默认为True。

        返回:
        Tuple[str, Union[pd.DataFrame, partial]]: 一个元组，包含输出变量名和输出数据（可以是DataFrame或部分结果）。
        """
        # 获取输出变量
        o = getattr(self._param, self._param.output_var_name, None)

        # 检查输出是否为部分结果或DataFrame，如果不是，则将其转换为DataFrame
        if not isinstance(o, partial):
            if not isinstance(o, pd.DataFrame):
                if isinstance(o, list):
                    return self._param.output_var_name, pd.DataFrame(o).dropna()
                if o is None:
                    return self._param.output_var_name, pd.DataFrame()
                return self._param.output_var_name, pd.DataFrame([{"content": str(o)}])
            return self._param.output_var_name, o

        # 如果允许部分结果或输出不是部分结果，则直接返回输出变量名和输出数据
        if allow_partial or not isinstance(o, partial):
            if not isinstance(o, partial) and not isinstance(o, pd.DataFrame):
                return pd.DataFrame(o if isinstance(o, list) else [o])
            return self._param.output_var_name, o

        # 如果不允许部分结果，则将部分结果合并为一个DataFrame
        outs = None
        for oo in o():
            if not isinstance(oo, pd.DataFrame):
                outs = pd.DataFrame(oo if isinstance(oo, list) else [oo])
            else: outs = oo
        return self._param.output_var_name, outs

    def reset(self):
        setattr(self._param, self._param.output_var_name, None)
        self._param.inputs = []

    def set_output(self, v):
        setattr(self._param, self._param.output_var_name, v)

    def get_input(self):
        """
        获取当前组件的输入数据。

        该方法根据当前组件在画布中的路径位置，获取其上游组件的输出数据（如果有的话），
        并将这些数据合并成一个DataFrame对象返回。如果没有任何上游组件的输出数据，
        则返回当前画布历史记录中的最后一条记录。
        """

        if self._param.debug_inputs:
            return pd.DataFrame([{"content": v["value"]} for v in self._param.debug_inputs if v.get("value")])

        # 初始化上游组件的输出数据列表
        upstream_outs = []
        # 初始化反转后的组件路径列表
        reversed_cpnts = []

        # 如果画布路径长度大于1，将倒数第二个组件加入反转后的组件路径列表
        if len(self._canvas.path) > 1:
            reversed_cpnts.extend(self._canvas.path[-2])
        # 将最后一个组件加入反转后的组件路径列表
        reversed_cpnts.extend(self._canvas.path[-1])
        up_cpns = self.get_upstream()
        reversed_up_cpnts = [cpn for cpn in reversed_cpnts if cpn in up_cpns]

        if self._param.query:
            self._param.inputs = []
            outs = []
            for q in self._param.query:
                if q.get("component_id"):
                    if q["component_id"].split("@")[0].lower().find("begin") >= 0:
                        cpn_id, key = q["component_id"].split("@")
                        for p in self._canvas.get_component(cpn_id)["obj"]._param.query:
                            if p["key"] == key:
                                outs.append(pd.DataFrame([{"content": p.get("value", "")}]))
                                self._param.inputs.append({"component_id": q["component_id"],
                                                           "content": p.get("value", "")})
                                break
                        else:
                            assert False, f"找不到 {cpn_id} 的参数{key}"
                        continue

                    if q["component_id"].lower().find("answer") == 0:
                        txt = []
                        for r, c in self._canvas.history[::-1][:self._param.message_history_window_size][::-1]:
                            txt.append(f"{r.upper()}: {c}")
                        txt = "\n".join(txt)
                        self._param.inputs.append({"content": txt, "component_id": q["component_id"]})
                        outs.append(pd.DataFrame([{"content": txt}]))
                        continue

                    outs.append(self._canvas.get_component(q["component_id"])["obj"].output(allow_partial=False)[1])
                    self._param.inputs.append({"component_id": q["component_id"],
                                               "content": "\n".join(
                                                   [str(d["content"]) for d in outs[-1].to_dict('records')])})
                elif q.get("value"):
                    self._param.inputs.append({"component_id": None, "content": q["value"]})
                    outs.append(pd.DataFrame([{"content": q["value"]}]))
            if outs:
                df = pd.concat(outs, ignore_index=True)
                if "content" in df:
                    df = df.drop_duplicates(subset=['content']).reset_index(drop=True)
                return df

        upstream_outs = []

        for u in reversed_up_cpnts[::-1]:
            if self.get_component_name(u) in ["switch", "concentrator"]:
                continue
            if self.component_name.lower() == "generate" and self.get_component_name(u) == "retrieval":
                o = self._canvas.get_component(u)["obj"].output(allow_partial=False)[1]
                if o is not None:
                    o["component_id"] = u
                    upstream_outs.append(o)
                    continue
            #if self.component_name.lower()!="answer" and u not in self._canvas.get_component(self._id)["upstream"]: continue
            if self.component_name.lower().find("switch") < 0 \
                    and self.get_component_name(u) in ["relevant", "categorize"]:
                continue
            if u.lower().find("answer") >= 0:
                for r, c in self._canvas.history[::-1]:
                    if r == "user":
                        upstream_outs.append(pd.DataFrame([{"content": c, "component_id": u}]))
                        break
                break
            if self.component_name.lower().find("answer") >= 0 and self.get_component_name(u) in ["relevant"]:
                continue
            o = self._canvas.get_component(u)["obj"].output(allow_partial=False)[1]
            if o is not None:
                o["component_id"] = u
                upstream_outs.append(o)
            break

        assert upstream_outs, "无法推断组件输入的位置。请确定此组件的输入是谁的输出。"

        df = pd.concat(upstream_outs, ignore_index=True)
        if "content" in df:
            df = df.drop_duplicates(subset=['content']).reset_index(drop=True)

        self._param.inputs = []
        for _, r in df.iterrows():
            self._param.inputs.append({"component_id": r["component_id"], "content": r["content"]})

        return df

    def get_input_elements(self):
        if not self._param.query:
            return []
        eles = []
        for q in self._param.query:
            if q.get("component_id"):
                cpn_id = q["component_id"]
                if cpn_id.split("@")[0].lower().find("begin") >= 0:
                    cpn_id, key = cpn_id.split("@")
                    eles.extend(self._canvas.get_component(cpn_id)["obj"]._param.query)
                    continue
    
                eles.append({"name": self._canvas.get_component_name(cpn_id), "key": cpn_id})
            else:
                eles.append({"key": q.get("key", ""), "name": q.get("key", ""), "value": q.get("value", "")})
        return eles

    def get_stream_input(self):
        """
        获取流输入组件的值。

        本函数旨在从画布的路径中获取特定组件的输入值。它首先检查路径中是否有足够的组件来执行反向读取，
        然后根据特定条件选择合适的组件进行处理。
        """
        # 初始化一个列表，用于存储待处理的组件标识符
        reversed_cpnts = []

        # 如果路径中至少有两个组件，将倒数第二个组件的标识符添加到列表中
        if len(self._canvas.path) > 1:
            reversed_cpnts.extend(self._canvas.path[-2])

        # 将最后一个组件的标识符添加到列表中
        reversed_cpnts.extend(self._canvas.path[-1])
        up_cpns = self.get_upstream()
        reversed_up_cpnts = [cpn for cpn in reversed_cpnts if cpn in up_cpns]

        # 逆序遍历组件标识符列表，寻找符合条件的组件
        for u in reversed_up_cpnts[::-1]:
            if self.get_component_name(u) in ["switch", "answer"]:
                continue
            return self._canvas.get_component(u)["obj"].output()[1]

    @staticmethod
    def be_output(v):
        """
        将给定的值封装为一个包含单个列的DataFrame。

        该函数接受一个值作为输入，然后将其封装成一个包含单个列的pandas DataFrame对象。
        这个函数作为一个静态方法，可以直接通过类名调用，而无需实例化类的对象。

        参数:
        v: 任意类型
            要封装到DataFrame中的值。

        返回:
        pd.DataFrame
            一个包含单个列的DataFrame，该列的内容为传入的值v。
        """
        return pd.DataFrame([{"content": v}])

    def get_component_name(self, cpn_id):
        return self._canvas.get_component(cpn_id)["obj"].component_name.lower()

    @staticmethod
    def be_structured_json_output(v):
        """
        Helper method to create structured output with user predefined variables
        """
        return pd.DataFrame([{"content": json.dumps(v)}])
    
    def debug(self, **kwargs):
        return self._run([], **kwargs)
    
    def get_parent(self):
        pid = self._canvas.get_component(self._id)["parent_id"]
        return self._canvas.get_component(pid)["obj"]

    def get_upstream(self):
        cpn_nms = self._canvas.get_component(self._id)['upstream']
        return cpn_nms