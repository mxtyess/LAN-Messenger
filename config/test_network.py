from unittest import TestCase
from unittest.mock import patch
from .network import access_urls, is_lan_ipv4, local_lan_ipv4


class NetworkStartupTests(TestCase):
    def test_only_rfc1918_addresses_are_lan_candidates(self):
        for address in ('10.72.231.249', '172.16.1.2', '192.168.1.4'):
            self.assertTrue(is_lan_ipv4(address))
        for address in ('26.53.132.131', '8.8.8.8', '127.0.0.1', '169.254.2.3', '::1', 'bad'):
            self.assertFalse(is_lan_ipv4(address))

    def test_discovery_filters_vpn_public_and_prioritizes_route(self):
        with patch('config.network.socket.socket') as factory, patch('config.network.socket.getaddrinfo') as resolver:
            factory.return_value.__enter__.return_value.getsockname.return_value = ('10.72.231.249', 12345)
            resolver.return_value = [(None,None,None,None,(address,0)) for address in ('192.168.1.2','26.53.132.131','10.72.231.249')]
            self.assertEqual(local_lan_ipv4(), ['10.72.231.249','192.168.1.2'])

    def test_no_network_still_provides_localhost_url(self):
        with patch('config.network.socket.socket', side_effect=OSError), patch('config.network.socket.getaddrinfo',side_effect=OSError):
            self.assertEqual(local_lan_ipv4(), [])
            self.assertEqual(access_urls('0.0.0.0',8000), ['http://127.0.0.1:8000'])

    def test_urls_do_not_tell_browsers_to_visit_wildcard_bind_address(self):
        with patch('config.network.local_lan_ipv4',return_value=['10.72.231.249']):
            self.assertEqual(access_urls('0.0.0.0',8000), ['http://10.72.231.249:8000','http://127.0.0.1:8000'])
        self.assertEqual(access_urls('127.0.0.1',8001),['http://127.0.0.1:8001'])
