import ipaddress
import socket
from urllib.parse import urlsplit, urlunsplit

from fastapi import HTTPException


class UnsafeURL(ValueError):
    pass


def normalize_website(value):
    value = value.strip()
    if "://" not in value:
        value = "https://" + value
    try:
        if any(ord(char) < 32 for char in value) or "\\" in value:
            raise ValueError
        url = urlsplit(value)
        host = (url.hostname or "").rstrip(".").encode("idna").decode().lower()
        if url.scheme not in {"http", "https"} or url.username is not None or url.password is not None:
            raise ValueError
        if not host or "." not in host or len(host) > 253 or host.endswith((".localhost", ".local", ".internal", ".onion")):
            raise ValueError
        host_labels = host.split(".")
        if any(not label or len(label) > 63 or label.startswith("-") or label.endswith("-")
               or any(not (c.isalnum() or c == "-") for c in label) for label in host_labels):
            raise ValueError
        if url.port not in {None, 443 if url.scheme == "https" else 80}:
            raise ValueError
        try:
            literal = ipaddress.ip_address(host)
        except ValueError:
            literal = None
        if literal is not None and not public_address(literal):
            raise ValueError
        return urlunsplit((url.scheme, host, url.path or "/", url.query, ""))
    except (UnicodeError, ValueError):
        raise UnsafeURL("Enter an HTTP or HTTPS URL on a public website.") from None


def public_address(address):
    return address.is_global and not (address.is_multicast or address.is_reserved or getattr(address, "ipv4_mapped", None))


def resolve_public(host, port):
    try:
        addresses = list(dict.fromkeys(item[4][0] for item in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)))
    except (OSError, UnicodeError):
        raise UnsafeURL("This hostname could not be resolved.") from None
    if not addresses or any(not public_address(ipaddress.ip_address(value)) for value in addresses):
        raise UnsafeURL("This website resolves to a restricted network.")
    return addresses[0]


def validated_website(value):
    try:
        return normalize_website(value)
    except UnsafeURL as error:
        raise HTTPException(422, str(error)) from None


def site_host(value):
    return (urlsplit(value).hostname or "").removeprefix("www.")
