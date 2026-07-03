
import logging
import json
import time
import uuid

from flask import request,Response
from api.utils.api_utils import  validate_request, build_error_result,server_error_response,get_json_result
from check_license import license_required
from deepdoc.format.docx_formater import DocxFormarter
from api.utils import get_base_config
from api.db.services.official_doc_service import OfficialDocService, TaskManager




# 避免存在某些服务器会将其转成int类型
template_json_mapping = {str(k): v for k, v in get_base_config("template_json_mapping", {}).items()} 



@manager.route('/quick_format', methods=['POST'])
@license_required
@validate_request("doc_html","template_id")
def quick_format():
    """
    模板套头
    """
    err_msg = None
    stream = None
    try:
        req_body = request.json
        doc_html = req_body.get('doc_html')
        template_id = req_body.get('template_id')
        config = template_json_mapping.get(template_id)
        if not config:
            err_msg = "This template is not supported temporarily"
        else:
            time_rt = int(time.time() * 1000)
            file_name = f'output-{time_rt}.docx'
            parser = DocxFormarter(config_source=config,input_html=doc_html)
            stream = parser.generate_docx()
    except Exception as e:
        logging.error(f'格式化出错:e={str(e)}')
        err_msg = str(e)
    if err_msg:
        return build_error_result(code = 500,error_msg=err_msg)
    
    return Response(
                stream.getvalue(),      
                mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                headers={
                    'Content-Disposition': f'attachment; filename={file_name}'
                }
            ) 


@manager.route('/doc_check_v3', methods=['POST'])
@license_required
@validate_request("plan_id","doc_array")  
def doc_check_v3():
    """
    公文校对v3版本
    """
    try:
        req = request.json
        doc_array = req.get('doc_array')
        plan_id = req.get('plan_id')
        # 生成唯一的任务ID
        task_id = str(uuid.uuid4())

        def exec_text_check():
            """
            执行文本校对，分块校验
            """
            try:
                for errors in OfficialDocService.execute_check_v3(plan_id=plan_id,input_data=doc_array,task_id=task_id):
                    yield "data:" + json.dumps({"code": 200, "msg": "", "data": errors}, ensure_ascii=False) + "\n\n"
            except Exception as e:
                logging.error(f'error:{str(e)}')
                yield "data:" + json.dumps({"code": 500, "msg": str(e),"data": False},
                                                ensure_ascii=False) + "\n\n"
            yield "data:" + json.dumps({"code": 200, "msg": "", "data": True}, ensure_ascii=False) + "\n\n"

        # 设置响应头
        resp = Response(exec_text_check(), mimetype="text/event-stream")
        resp.headers.add_header("Cache-control", "no-cache")
        resp.headers.add_header("Connection", "keep-alive")
        resp.headers.add_header("X-Accel-Buffering", "no")
        resp.headers.add_header("Content-Type", "text/event-stream; charset=utf-8")
        resp.headers.add_header("X-Task-ID", task_id)
        return resp
    except Exception as e:
        server_error_response(e)


@manager.route('/cancel_check', methods=['POST'])
@license_required
@validate_request("task_id")
def cancel_check():
    """
    取消公文校对
    """
    try:
        req = request.json
        task_id = req.get('task_id')
        
        task_manager = TaskManager()
        success = task_manager.cancel_task(task_id)
        
        if success:
            logging.info(f"任务 {task_id} 取消成功")
            return get_json_result(data=f"任务 {task_id} 取消成功")
        else:
            logging.warning(f"任务 {task_id} 不存在或已完成")
            return get_json_result(data="任务不存在或已完成")
    except Exception as e:
        logging.error(f'取消任务失败: {str(e)}')
        return build_error_result(code=500, error_msg=str(e))



    






