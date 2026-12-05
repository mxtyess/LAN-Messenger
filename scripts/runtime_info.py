"""Machine-readable launcher configuration and local readiness probe (no secrets)."""
import http.client
import json
import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config.environment import APP_DATA_DIR, SERVER_HOST, SERVER_PORT
from config.network import access_urls


def main():
    if '--urls' in sys.argv:
        print('\n'.join(access_urls(SERVER_HOST, SERVER_PORT)))
        return 0
    if '--ready' in sys.argv:
        host = '127.0.0.1' if SERVER_HOST == '0.0.0.0' else '::1' if SERVER_HOST == '::' else SERVER_HOST
        connection = http.client.HTTPConnection(host, SERVER_PORT, timeout=1)
        try:
            connection.request('GET', '/accounts/login/')
            response = connection.getresponse()
            return 0 if response.status in (200, 301, 302) else 1
        except OSError:
            return 1
        finally:
            connection.close()
    if '--validate-bind' in sys.argv:
        try:
            addresses = socket.getaddrinfo(SERVER_HOST, 0, type=socket.SOCK_STREAM)
            last_error = None
            for family, kind, protocol, _, address in addresses:
                try:
                    with socket.socket(family, kind, protocol) as probe:
                        probe.bind(address)
                    return 0
                except OSError as error:
                    last_error = error
            raise last_error or OSError('No local address resolved')
        except OSError:
            print(f'SERVER_HOST={SERVER_HOST} is not a usable local address.', file=sys.stderr)
            print(f'Edit SERVER_HOST and ALLOWED_HOSTS in {APP_DATA_DIR / ".env"}.', file=sys.stderr)
            print('Run Get-NetIPAddress -AddressFamily IPv4 to find the current LAN IP.', file=sys.stderr)
            return 1
    urls = access_urls(SERVER_HOST, SERVER_PORT)
    print(json.dumps({'data_dir': str(APP_DATA_DIR), 'host': SERVER_HOST,
                      'port': SERVER_PORT, 'url': urls[0], 'urls': urls}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
