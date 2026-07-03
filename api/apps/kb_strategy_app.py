from flask import request, jsonify

from api import settings
from api.utils.api_utils import get_json_result, validate_request
from rag.jyj import kb_policy_client
from rag.jyj import enable


#
# @manager.route('/replace', methods=['POST'])  # noqa: F821
# @validate_request("datasets", "user_id")
# def replace_kb_policy():
#     """
#     知识库策略覆盖 - 替换全部知识库策略
#     POST /replace
#
#     入参:
#     {
#         "datasets": [
#             {
#                 "id": "知识库ID",
#                 "secretLevel": 0,
#                 "name": "知识库名称",
#                 "users": [
#                     {
#                         "id": "用户ID",
#                         "name": "用户名称",
#                         "secretLevel": 0
#                     }
#                 ]
#             }
#         ],
#         "user_id":""
#     }
#
#     出参:
#     {
#         "code": 0,
#         "message": "success",
#         "data": "覆盖应用id为xxx的第三方知识库访问控制策略成功"
#     }
#     """
#     try:
#         data = request.json
#         # 构建datasets用于header
#         user_id = data.get("user_id")
#         datasets = []
#         for dataset in data['datasets']:
#             datasets.append({
#                 "id": dataset.get('id'),
#                 "secretLevel": dataset.get('secretLevel', 0),
#                 "name": dataset.get('name', '')
#             })
#         if enable:
#             result = kb_policy_client.replace_kb_policy(user_id, data, datasets)
#         else:
#             result = {"code": 0, "message": "success", "data": "覆盖应用id为xxx的第三方知识库访问控制策略成功"}
#         return build_response(result)
#
#     except Exception as e:
#         return jsonify({"code": 500, "message": f"策略覆盖失败: {str(e)}"})
#

@manager.route('/update', methods=['POST'])  # noqa: F821
@validate_request("datasets", "user_id")
def update_kb_policy():
    """
    知识库策略更新 - 更新已有知识库策略
    POST /update

    入参:
    {
        "datasets": [
            {
                "id": "知识库ID",
                "secretLevel": 0,
                "name": "知识库名称",
                "users": [
                    {
                        "id": "用户ID",
                        "name": "用户名称",
                        "secretLevel": 0
                    }
                ]
            }
        ],
        "user_id":""
    }

    出参:
    {
        "code": 0,
        "message": "success",
        "data": "更新应用id为xxx的第三方知识库访问控制策略成功"
    }
    """
    try:

        data = request.json
        # 构建datasets用于header
        user_id = data.get("user_id")
        datasets = []
        for dataset in data['datasets']:
            datasets.append({
                "id": dataset.get('id'),
                "secretLevel": dataset.get('secretLevel', 0),
                "name": dataset.get('name', '')
            })
        if enable:
            result = kb_policy_client.update_kb_policy(user_id, data, datasets)
        else:
            result = {"code": 0, "message": "success", "data": "更新应用id为xxx的第三方知识库访问控制策略成功"}
        return build_response(result)
    except Exception as e:
        return jsonify({"code": 500, "message": f"策略更新失败: {str(e)}"})


@manager.route('/delete', methods=['POST'])  # noqa: F821
@validate_request("datasets", "user_id")
def delete_kb_policy():
    """
    知识库策略删除 - 删除对应知识库策略
    POST /delete

    入参:
    {
        "datasets": [
            {
                "id": "知识库ID",
                "secretLevel": 0,
                "name": "知识库名称"
            }
        ],
        "user_id":""
    }

    出参:
    {
        "code": 0,
        "message": "success",
        "data": "删除应用id为xxx的第三方知识库访问控制策略成功"
    }
    """
    try:
        data = request.json
        # 构建datasets用于header
        user_id = data.get("user_id")
        datasets = data['datasets']
        # 根据测试案例适配返回格式
        if enable:
            result = kb_policy_client.delete_kb_policy(user_id, datasets)
        else:
            result = {"code": 0, "message": "success", "data": "删除应用id为xxx的第三方知识库访问控制策略成功"}
        return build_response(result)
    except Exception as e:
        return jsonify({"code": 500, "message": f"策略删除失败: {str(e)}"})


@manager.route('/query', methods=['GET'])  # noqa: F821
def query_kb_policy():
    """
    知识库策略查询 - 查询知识库策略
    GET /query

    入参参数:
    - kb_id: 知识库ID (可选)
    - start_page: 分页起始页码，默认为1 (可选)
    - limit: 分页每页行数，默认为10 (可选)
    - user_id: 用户id

    出参:
    {
        "code": 0,
        "message": "success",
        "data": {
            "startPage": 1,
            "limit": 10,
            "total": 4,
            "list": [
                {
                    "id": "知识库ID",
                    "secretLevel": 0,
                    "name": "知识库名称",
                    "users": [
                        {
                            "id": "用户ID",
                            "name": "用户名称",
                            "secretLevel": 0
                        }
                    ]
                }
            ]
        }
    }
    """
    try:
        user_id = request.headers.get('User-Id') or request.args.get('user_id')
        if not user_id:
            return jsonify({"code": 400, "message": "用户ID不能为空"})

        # 获取查询参数
        kb_id = request.args.get('kb_id')
        start_page = int(request.args.get('start_page', 1))
        limit = int(request.args.get('limit', 10))

        # 处理datasets参数
        user_id = request.args.get('user_id')
        datasets = [{"id": kb_id, "secretLevel": 0, "name": ""}]
        if enable:
            result = kb_policy_client.query_kb_policy(datasets, kb_id, user_id, start_page, limit)
        else:
            result = {"code": 0, "message": "success", "data": {"startPage": 1, "limit": 10, "total": 4, "list": [
                {"id": "知识库ID", "secretLevel": 0, "name": "知识库名称",
                 "users": [{"id": "用户ID", "name": "用户名称", "secretLevel": 0}]}]}}
        return build_response(result)

    except Exception as e:
        return jsonify({"code": 500, "message": f"策略查询失败: {str(e)}"})


def build_response(result):
    print(f"知识库策略返回数据:{result}")
    # 根据测试案例适配返回格式
    if result.get('code') == 0:
        return get_json_result(data=result['data'])
    else:
        return get_json_result(data=False, msg=result['msg'],
                               code=settings.RetCode.DATA_ERROR)
