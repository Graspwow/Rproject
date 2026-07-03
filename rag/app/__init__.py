#
#  Copyright 2025 The InfiniFlow Authors. All Rights Reserved.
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

from timeit import default_timer as timer


def get_time_gap(start, end=None):
    """
    获取时间差
    :param start: 开始时间
    :param end: 结束时间,不传的话默认当前时间
    :return:
    """
    if end:
        return "{:.2f}".format(end - start)
    return "{:.2f}".format(timer() - start)
