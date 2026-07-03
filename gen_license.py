#!/usr/bin/env python3
from Crypto.Cipher import AES
from binascii import b2a_hex

from api import settings
from api.utils import get_base_config, validate_url

settings.init_settings()

res = get_base_config("license")
mac = validate_url("mac", res)
expiration_date = validate_url("date", res)
file_path = res.get("file_path")

def encrypt(content):
    # content length must be a multiple of 16.
    while len(content) % 16:
        content += ' '

    content = content.encode('utf-8')

    # Encrypt content.
    aes = AES.new(b'2025032020240520', AES.MODE_CBC, b'2025032020240520')

    encrypted_content = aes.encrypt(content)

    return (b2a_hex(encrypted_content))


def gen_license_file(mac, date, license_file: str = None):
    if license_file == None or license_file == "":
        license_file = "./conf/License.dat"
    print(f'Generate license file {license_file}')

    with open(license_file, 'w') as LF:
        LF.write(f'MAC : {mac}\n')

        LF.write(f'Date : {date}\n')

        sign = encrypt(f'{mac}#{date}')

        LF.write('Sign : ' + str(sign.decode('utf-8')) + '\n')


if __name__ == '__main__':

    gen_license_file(mac, expiration_date, file_path)