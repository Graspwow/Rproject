import paramiko
import mysql.connector
import time
from datetime import datetime, timedelta
from api import settings
from api.utils import get_base_config, validate_url

# 服务器信息列表，添加 port 和 disk_path 字段
servers = [
    {'hostname': '135.31.64.140', 'username': 'liyingpeng', 'password': 'lyp@3229', 'gpu_number': 2, 'port': 22, 'disk_path': '/home'},
    {'hostname': '135.31.110.23', 'username': 'root', 'password': 'Gzdx@1024', 'gpu_number': 8, 'port': 22, 'disk_path': '/home'},
    {'hostname': '135.31.110.22', 'username': 'root', 'password': 'Gzdx@1024', 'gpu_number': 8, 'port': 22, 'disk_path': '/home'},
    # 可以在这里添加更多服务器
]

# 数据库连接信息
# db_hostname = '135.0.123.80'
# db_username = 'user08'
# db_password = 'User0804191446'
# db_name = 'xingtu_rag_test'
# db_table_processes = 'mon_monitor_gpu_th'  # GPU线程数据表
# db_table_gpu_info = 'mon_monitor_gpu_to'    # GPU合计数据表
# db_table_system = 'mon_monitor_system'       # 系统监控数据表

monitor_config = get_base_config("server_monitor")
db_hostname = validate_url('host', monitor_config)
db_port = validate_url('port', monitor_config)
db_username = validate_url('user', monitor_config)
db_password = validate_url('password', monitor_config)
db_name = validate_url('db', monitor_config)
db_table_processes = validate_url('db_table_processes', monitor_config)
db_table_gpu_info = validate_url('db_table_gpu_info', monitor_config)
db_table_system = validate_url('db_table_system', monitor_config)
collect_interval = validate_url('collect_interval', monitor_config)

def clean_old_data(cursor):
    # 计算60天前的日期
    delete_time = (datetime.now() - timedelta(days=60)).strftime('%Y-%m-%d %H:%M:%S')
    
    # 删除旧数据
    delete_processes_query = f"DELETE FROM {db_table_processes} WHERE timestamp < '{delete_time}'"
    delete_gpu_query = f"DELETE FROM {db_table_gpu_info} WHERE timestamp < '{delete_time}'"
    delete_system_query = f"DELETE FROM {db_table_system} WHERE timestamp < '{delete_time}'"
    
    cursor.execute(delete_processes_query)
    cursor.execute(delete_gpu_query)
    cursor.execute(delete_system_query)
    print(f"已删除旧数据。")

def data_exists(cursor, execution_time, gpu_id, pid):
    query = "SELECT COUNT(*) FROM mon_monitor_gpu_th WHERE timestamp = %s AND gpu_id = %s AND pid = %s"
    cursor.execute(query, (execution_time, gpu_id, pid))
    return cursor.fetchone()[0] > 0

def get_system_info_and_disk_usage(hostname, username, password, port, disk_path):
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    
    try:
        ssh.connect(hostname, username=username, password=password, port=port)
        print(f"成功连接到 {hostname}，获取系统信息和磁盘使用情况...")

        # 获取 CPU 核心总数
        cpu_command = "nproc"
        stdin, stdout, stderr = ssh.exec_command(cpu_command)
        total_cpu_cores = int(stdout.read().decode('utf-8').strip())

        # 获取已使用 CPU 核心数
        used_cpu_command = "mpstat -P ALL 1 1 | awk '/Average:/ {for (i=3; i<=NF; i++) if ($i < 100) count++} END {print count}'"
        stdin, stdout, stderr = ssh.exec_command(used_cpu_command)
        used_cpu_cores = int(stdout.read().decode('utf-8').strip())

        # 获取内存信息
        memory_command = "free -m | awk 'NR==2{printf \"%s %s\", $2, $3}'"
        stdin, stdout, stderr = ssh.exec_command(memory_command)
        total_memory, used_memory = map(int, stdout.read().decode('utf-8').strip().split())

        # 获取磁盘使用情况
        disk_command = f"df -m {disk_path} | awk 'NR==2{{print $2, $3}}'"
        stdin, stdout, stderr = ssh.exec_command(disk_command)
        total_disk, used_disk = stdout.read().decode('utf-8').strip().split()
        # # 统一换算磁盘单位为 MB
        # total_disk_mb = float(total_disk[:-1]) * 1024 if total_disk.endswith('T') else float(total_disk[:-1])
        # used_disk_mb = float(used_disk[:-1]) * 1024 if used_disk.endswith('T') else float(used_disk[:-1])

        # 打印获取到的系统信息
        print(f"服务器 {hostname} 的系统信息：")
        print(f"总 CPU 核心数: {total_cpu_cores}, 已使用核心数: {used_cpu_cores:.2f}")
        print(f"总内存: {total_memory} MB, 已使用内存: {used_memory} MB")
        print(f"总磁盘: {total_disk} MB, 已使用磁盘: {used_disk} MB")

        return total_cpu_cores, used_cpu_cores, total_memory, used_memory, total_disk, used_disk

    except Exception as e:
        print(f"获取系统信息或磁盘使用时发生错误: {e}")
        return None, None, None, None, None, None
    finally:
        ssh.close()
        print(f"SSH 连接到 {hostname} 已关闭。")

def get_gpu_info_and_processes(hostname, username, password, gpu_number, port):
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())

    print(f"尝试连接到服务器 {hostname}，端口 {port}...")
    
    try:
        ssh.connect(hostname, username=username, password=password, port=port)
        print(f"成功连接到 {hostname}。")

        stdin, stdout, stderr = ssh.exec_command('sudo su -')
        stdin.write(password + '\n')
        stdin.flush()

        gpu_command = 'nvidia-smi'
        print("获取 GPU 信息...")
        stdin, stdout, stderr = ssh.exec_command(gpu_command)
        gpu_info = stdout.read().decode('utf-8')
        print("GPU 信息获取成功。")

        lines = gpu_info.splitlines()
        gpu_data = []

        for i in range(1, gpu_number + 1):
            gpu_id = None
            used_memory = None
            total_memory = None

            for index, line in enumerate(lines):
                if index == 8 + 4 * (i - 1):
                    parts = line.split('|')
                    if len(parts) >= 3:
                        gpu_name = parts[1].strip()
                        gpu_id = gpu_name[0] if gpu_name else ""

                if index == 9 + 4 * (i - 1):
                    parts = line.split('|')
                    if len(parts) >= 3:
                        gpu_memory = parts[2].strip()
                        used_memory, total_memory = gpu_memory.split('/')
                        used_memory = used_memory.replace('MiB', '').strip()
                        total_memory = total_memory.replace('MiB', '').strip()

            gpu_id_int = int(gpu_id) if gpu_id.isdigit() else 0
            used_memory_int = int(used_memory) if used_memory.isdigit() else 0
            total_memory_int = int(total_memory) if total_memory.isdigit() else 0

            gpu_data.append({
                'GPU ID': gpu_id_int,
                'Used Memory': used_memory_int,
                'Total Memory': total_memory_int,
                'Server IP': hostname
            })

            print(f"服务器 {hostname} : GPU ID: {gpu_id_int}, Used Memory: {used_memory_int}, Total Memory: {total_memory_int}")

        # 获取进程信息
        print("获取进程信息...")
        stdin, stdout, stderr = ssh.exec_command(gpu_command)
        output = stdout.read().decode('utf-8')

        lines = output.strip().splitlines()
        processes = []
        in_process_section = False

        for line in lines:
            if "Processes:" in line:
                in_process_section = True
                continue

            if in_process_section:
                if line.strip().startswith('|'):
                    parts = line.split('|')
                    if len(parts) > 1:
                        process_info = parts[1].strip().split()
                        if len(process_info) >= 5:
                            gpu_id = process_info[0]
                            pid = process_info[3]

                            try:
                                pid = int(pid)
                            except ValueError:
                                continue

                            memory_used = process_info[-1]
                            memory_used_value = memory_used.replace('MiB', '').strip()

                            memory_used_value = int(memory_used_value) if memory_used_value.isdigit() else 0

                            user_command = f"ps -o user= -p {pid}"
                            stdin, stdout, stderr = ssh.exec_command(user_command)
                            username = stdout.read().decode('utf-8').strip()

                            cpu_command = f"ps -o %cpu= -p {pid}"
                            stdin, stdout, stderr = ssh.exec_command(cpu_command)
                            cpu_usage = stdout.read().decode('utf-8').strip()

                            cpu_usage = float(cpu_usage) if cpu_usage else 0.0

                            gpu_details = next((gpu for gpu in gpu_data if gpu['GPU ID'] == int(gpu_id)), None)
                            if gpu_details:
                                total_memory = gpu_details['Total Memory']
                                used_memory = gpu_details['Used Memory']
                            else:
                                total_memory = 0
                                used_memory = 0

                            processes.append({
                                'GPU': int(gpu_id),
                                'PID': pid,
                                'Username': username,
                                'CPU Usage': cpu_usage,
                                'Memory Used': memory_used_value,
                                'Used Memory': used_memory,
                                'Total Memory': total_memory,
                                'Server IP': hostname
                            })

        print(f"从 {hostname} 获取到 {len(processes)} 个进程信息。")
        return processes, gpu_data  # 返回进程和 GPU 数据

    except Exception as e:
        print(f"发生错误: {e}")
        return [], []
    finally:
        ssh.close()
        print(f"SSH 连接到 {hostname} 已关闭。")

def insert_into_db(processes, gpu_data, system_info, execution_time):
    if not processes and not gpu_data and not system_info:
        print("没有要插入的数据。")
        return

    try:
        db_connection = mysql.connector.connect(
            host=db_hostname,
            user=db_username,
            password=db_password,
            database=db_name
        )
        cursor = db_connection.cursor()
        print("连接到数据库成功，准备插入数据...")

        # 清理旧数据
        clean_old_data(cursor)

        # 插入进程数据
        for info in processes:
            if not data_exists(cursor, execution_time, info['GPU'], info['PID']):
                insert_data = (
                    execution_time,
                    info['GPU'],
                    info['PID'],
                    info['Username'],
                    info['CPU Usage'],
                    info['Memory Used'],
                    info['Used Memory'],
                    info['Total Memory'],
                    info['Server IP']
                )

                cursor.execute(
                    f"INSERT INTO {db_table_processes} (timestamp, gpu_id, pid, username, cpu_usage, gpu_memory_usage, used_memory, total_memory, ip) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                    insert_data
                )
                print(f"成功插入进程数据: {insert_data}")
            else:
                print(f"数据已存在，不插入: {info['GPU']} - {info['PID']}")

        # 插入系统信息
        if system_info:
            total_cpu_cores, used_cpu_cores, total_memory, used_memory, total_disk, used_disk, server_ip = system_info
            insert_data_system = (
                execution_time,
                total_cpu_cores,
                used_cpu_cores,
                total_memory,
                used_memory,
                total_disk,
                used_disk,
                server_ip
            )

            cursor.execute(
                f"INSERT INTO {db_table_system} (timestamp, cpu_total, cpu_usage, mem_total, mem_used, disk_total, disk_used, ip) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                insert_data_system
            )

        db_connection.commit()
        print(f"成功插入系统信息数据。")

        # 插入 GPU 数据
        for gpu in gpu_data:
            if not data_exists(cursor, execution_time, gpu['GPU ID'], None):  # 检查 GPU 数据
                insert_data_gpu = (
                    execution_time,
                    gpu['GPU ID'],
                    gpu['Used Memory'],
                    gpu['Total Memory'],
                    gpu['Server IP']
                )

                cursor.execute(
                    f"INSERT INTO {db_table_gpu_info} (timestamp, gpu_id, used_memory, total_memory, ip) VALUES (%s, %s, %s, %s, %s)",
                    insert_data_gpu
                )
                print(f"成功插入 GPU 数据: {insert_data_gpu}")
            else:
                print(f"GPU 数据已存在，不插入: {gpu['GPU ID']}")

        db_connection.commit()
        print(f"成功插入 {len(processes)} 条进程数据和 {len(gpu_data)} 条 GPU 数据。")

    except mysql.connector.Error as db_error:
        print(f"数据库错误: {db_error}")
    finally:
        if db_connection.is_connected():
            cursor.close()
            db_connection.close()
            print("数据库连接已关闭。")

if __name__ == '__main__':

    settings.init_settings()

    # 每30秒采集一次数据
    try:
        while True:
            all_processes = []
            execution_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

            for server in servers:
                processes, gpu_data = get_gpu_info_and_processes(
                    server['hostname'],
                    server['username'],
                    server['password'],
                    server['gpu_number'],
                    server['port']
                )
                all_processes.extend(processes)

                # 获取系统信息和磁盘使用信息
                system_info = get_system_info_and_disk_usage(server['hostname'], server['username'], server['password'], server['port'], server['disk_path'])
                if system_info:
                    system_info += (server['hostname'],)  # 添加服务器 IP

                insert_into_db(all_processes, gpu_data, system_info, execution_time)

            print("等待 30 秒进行下一次数据采集...")
            time.sleep(collect_interval)

    except KeyboardInterrupt:
        print("数据采集已停止。")