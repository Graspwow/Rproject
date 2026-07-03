#!/usr/bin/env python3
import os
import re
import sys
import datetime
import subprocess
from Crypto.Cipher import AES
from binascii import a2b_hex
from functools import wraps

from api import settings
from api.utils import get_base_config, validate_url

settings.init_settings()

res = get_base_config("license")
file_path = res.get("file_path")

## License check
def license_check():
    license_dic = parse_license_file(file_path)

    sign = decrypt(license_dic['Sign'])

    sign_list = sign.split('#')

    mac = sign_list[0].strip()

    date = sign_list[1].strip()

    # Check license file is modified or not.
    if (mac != license_dic['MAC']) or (date != license_dic['Date']):
        print('*Error*: 许可证文件已修改!')
        sys.exit(1)

    # Check MAC and effective date invalid or not.
    if len(sign_list) == 2:

        mac = get_mac()

        current_date = datetime.datetime.now().strftime('%Y%m%d')
        # print(current_date)
        # Must run this script under specified MAC.
        if sign_list[0] != mac:
            print('*Error*: 无效的HOST!')

            sys.exit(1)

        # Current time must be before effective date.
        # print(sign_list[1])
        if sign_list[1] < current_date:
            print('*Error*: 许可证已过期!')
            sys.exit(1)

    else:
        print('*Error*: 许可证文件上的签名设置错误.')

        sys.exit(1)


def parse_license_file(license_file: str = None):
    license_dic = {}
    if license_file == None or license_file == "":
        license_file = "./conf/License.dat"

    with open(license_file, 'r') as LF:

        for line in LF.readlines():

            if re.match('^\s*(\S+)\s*:\s*(\S+)\s*$', line):
                my_match = re.match('^\s*(\S+)\s*:\s*(\S+)\s*$', line)

                license_dic[my_match.group(1)] = my_match.group(2)

    return (license_dic)


def decrypt(content):

    aes = AES.new(b'2025032020240520', AES.MODE_CBC, b'2025032020240520')

    decrypted_content = aes.decrypt(a2b_hex(content.encode('utf-8')))

    decrypted_content = decrypted_content.rstrip(b' ')

    return (decrypted_content.decode('utf-8'))


def get_mac():
    mac = res.get("mac")

    # TODO get mac address
    # SP = subprocess.Popen('/sbin/ifconfig eno3', shell=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
    #                       stderr=subprocess.PIPE)
    # (stdout, stderr) = SP.communicate()
    #
    # for line in str(stdout, 'utf-8').split('\n'):
    #     if re.match('^\s*ether\s+(\S+)\s+.*$', line):
    #         my_match = re.match('^\s*ether\s+(\S+)\s+.*$', line)
    #
    #         # mac = my_match.group(1)
    #         #            print(mac)
    #         break

    return (mac)

# License decorator
def license_required(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        # license_check()
        return func(*args, **kwargs)
    return wrapper
