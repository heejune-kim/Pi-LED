"""local/remote.json 을 읽어 OpenSSH 인자 배열을 만든다. SSH 설정 파일은 바꾸지 않는다."""
import json
import os
import re
from pathlib import Path

KEYS = {'host', 'user', 'port', 'identity_file', 'host_key_alias', 'connect_timeout'}
_NAME = re.compile(r'[A-Za-z0-9_][A-Za-z0-9_.-]*')
_ALIAS = re.compile(r'[A-Za-z0-9_.\-\[\]:]+')


def load(path):
    path = Path(path)
    if not path.is_file():
        return {}
    cfg = json.loads(path.read_text(encoding='utf-8'))
    unknown = set(cfg) - KEYS
    if unknown:
        raise ValueError('unknown remote settings: ' + ', '.join(sorted(unknown)))
    return cfg


def ssh_command(cfg):
    host = cfg.get('host') or ''
    if not _NAME.fullmatch(host):
        raise ValueError('host is missing or invalid')
    args = ['ssh', '-T', '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes',
            '-o', 'ClearAllForwardings=yes',
            '-o', 'ConnectTimeout=%d' % int(cfg.get('connect_timeout') or 8)]
    if cfg.get('user'):
        if not _NAME.fullmatch(cfg['user']):
            raise ValueError('invalid user')
        args += ['-l', cfg['user']]
    if cfg.get('port'):
        port = int(cfg['port'])
        if not 0 < port < 65536:
            raise ValueError('invalid port')
        args += ['-p', str(port)]
    if cfg.get('identity_file'):
        args += ['-i', os.path.expanduser(cfg['identity_file'])]
    if cfg.get('host_key_alias'):
        if not _ALIAS.fullmatch(cfg['host_key_alias']):
            raise ValueError('invalid host_key_alias')
        args += ['-o', 'HostKeyAlias=' + cfg['host_key_alias']]
    return args + [host]
