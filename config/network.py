"""Discover this computer's private IPv4 addresses without changing networking."""
import ipaddress
import socket

LAN_NETWORKS = tuple(ipaddress.ip_network(network) for network in
                     ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16'))


def is_lan_ipv4(value):
    try:
        address = ipaddress.ip_address(value)
        return address.version == 4 and any(address in network for network in LAN_NETWORKS)
    except ValueError:
        return False


def local_lan_ipv4():
    addresses = set()
    preferred = None
    try:
        # UDP connect only asks the OS which local address its route would use.
        # No packet is sent; this does not contact the documentation-only address.
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(('192.0.2.1', 9))
            preferred = probe.getsockname()[0]
            addresses.add(preferred)
    except OSError:
        pass
    try:
        addresses.update(info[4][0] for info in socket.getaddrinfo(
            socket.gethostname(), None, socket.AF_INET, socket.SOCK_STREAM))
    except OSError:
        pass
    return sorted((address for address in addresses if is_lan_ipv4(address)),
                  key=lambda address: (address != preferred, ipaddress.ip_address(address)))


def access_urls(host, port):
    if host == '0.0.0.0':
        return [f'http://{address}:{port}' for address in local_lan_ipv4()] + [f'http://127.0.0.1:{port}']
    if host == '::':
        return [f'http://[::1]:{port}']
    display_host = f'[{host}]' if ':' in host else host
    return [f'http://{display_host}:{port}']
