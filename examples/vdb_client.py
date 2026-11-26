"""Small independent Python client for the experimental VDB Wire Protocol v1.

    VDB_SERVER_TOKEN=... python3 examples/vdb_client.py --port 8686

This example speaks the same protocol a future Python/JDBC/native driver will use.
"""

import argparse
import json
import os
import socket
import ssl
import struct


MAX_FRAME = 1_048_576


def encode_frame(message):
    payload = json.dumps(message, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if not 0 < len(payload) <= MAX_FRAME:
        raise ValueError("VDB frame outside 1..1048576 bytes")
    return struct.pack("!I", len(payload)) + payload


def read_exact(sock, length):
    chunks = []
    while length:
        chunk = sock.recv(length)
        if not chunk:
            raise ConnectionError("VDB connection closed in the middle of a frame")
        chunks.append(chunk)
        length -= len(chunk)
    return b"".join(chunks)


def read_frame(sock):
    (size,) = struct.unpack("!I", read_exact(sock, 4))
    if not 0 < size <= MAX_FRAME:
        raise ValueError("Invalid VDB frame length")
    return json.loads(read_exact(sock, size).decode("utf-8"))


class VDBClient:
    def __init__(self, host="127.0.0.1", port=8686, token="", timeout=30,
                 tls=False, ca_file=None):
        if ca_file is not None and not tls:
            raise ValueError("CA file requires TLS")
        raw_sock = socket.create_connection((host, port), timeout=timeout)
        try:
            self.sock = (
                ssl.create_default_context(cafile=ca_file).wrap_socket(
                    raw_sock, server_hostname=host)
                if tls else raw_sock
            )
        except Exception:
            raw_sock.close()
            raise
        self.next_id = 1
        try:
            hello = self.request("hello", version=1, token=token)
            if hello.get("type") != "hello" or hello.get("version") != 1:
                raise ConnectionError("Unsupported VDB server protocol version")
        except Exception:
            self.sock.close()
            raise

    def request(self, kind, **fields):
        if "id" in fields or "type" in fields:
            raise ValueError("VDB request id and type are reserved fields")
        request_id = self.next_id
        self.next_id += 1
        self.sock.sendall(encode_frame({"type": kind, "id": request_id, **fields}))
        response = read_frame(self.sock)
        if not isinstance(response, dict) or not isinstance(response.get("ok"), bool):
            raise ValueError("Invalid VDB server response")
        if response.get("id") != request_id:
            raise ValueError("Mismatched VDB response request ID")
        if not response.get("ok"):
            error = response.get("error", {})
            raise RuntimeError(f"{error.get('code', 'UNKNOWN')}: {error.get('message', '')}")
        return response

    def query(self, sql, params=None):
        fields = {"sql": sql}
        if params is not None:
            if not isinstance(params, (list, tuple)):
                raise TypeError("VDB query params must be a list or tuple")
            fields["params"] = list(params)
        response = self.request("query", **fields)
        if response.get("type") != "result" or not isinstance(response.get("results"), list):
            raise ValueError("Invalid VDB query response")
        return response["results"]

    def use_database(self, database):
        response = self.request("use_database", database=database)
        if response.get("type") != "database" or not isinstance(response.get("database"), str):
            raise ValueError("Invalid VDB database selection response")
        return response["database"]

    def ping(self):
        if self.request("ping").get("type") != "pong":
            raise ValueError("Invalid VDB ping response")
        return True

    def _transaction(self, action, expected_state):
        response = self.request(action)
        if response.get("type") != "transaction" or response.get("state") != expected_state:
            raise ValueError(f"Invalid VDB {action} response")
        return True

    def begin(self):
        return self._transaction("begin", "active")

    def commit(self):
        return self._transaction("commit", "committed")

    def rollback(self):
        return self._transaction("rollback", "rolled_back")

    def close(self):
        if self.sock is not None:
            try:
                self.request("close")
            except (OSError, RuntimeError, ValueError):
                # The peer may already have closed a failed connection.
                pass
            finally:
                self.sock.close()
                self.sock = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Connect to a development VDB server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8686)
    parser.add_argument("--timeout", type=int, default=30, help="Socket timeout in seconds (1–300)")
    parser.add_argument("--database", help="Select a database for subsequent queries")
    parser.add_argument("--sql", default="SHOW DATABASES;")
    parser.add_argument("--tls", action="store_true", help="Verify the TLS certificate and hostname")
    parser.add_argument("--ca-file", help="Custom trusted CA certificate (requires --tls)")
    args = parser.parse_args()
    if not 1 <= args.timeout <= 300:
        parser.error("--timeout must be between 1 and 300 seconds")
    token = os.environ.get("VDB_SERVER_TOKEN", "")
    if not token:
        parser.error("Set VDB_SERVER_TOKEN to the token printed at server startup")
    with VDBClient(args.host, args.port, token, timeout=args.timeout, tls=args.tls, ca_file=args.ca_file) as client:
        if args.database:
            client.use_database(args.database)
        print(json.dumps(client.query(args.sql), ensure_ascii=False, indent=2))
