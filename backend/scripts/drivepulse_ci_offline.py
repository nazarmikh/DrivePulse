"""Pytest-only outbound socket guard. Explicit model setup runs before pytest."""
import ipaddress
import socket
import pytest


def local_address(address):
    if isinstance(address, str):  # local Unix sockets
        return True
    host = address[0]
    if host == 'localhost':
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


@pytest.fixture(autouse=True)
def offline_backend(monkeypatch):
    connect = socket.socket.connect
    connect_ex = socket.socket.connect_ex

    def guard(original):
        def checked(sock, address):
            if not local_address(address):
                pytest.fail('Outbound network disabled during offline backend checks', pytrace=False)
            return original(sock, address)
        return checked

    monkeypatch.setattr(socket.socket, 'connect', guard(connect))
    monkeypatch.setattr(socket.socket, 'connect_ex', guard(connect_ex))
