"""Offline framing checks and TCP integration tests for the VDB v1 server."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "examples"))
from vdb_client import MAX_FRAME, VDBClient, encode_frame, read_frame  # noqa: E402


TOKEN = "a" * 64


class FragmentedSocket:
    def __init__(self, payload):
        self.parts = [payload[i : i + 1] for i in range(len(payload))]

    def recv(self, length):
        return self.parts.pop(0) if self.parts else b""


class ScriptedSocket:
    """Exercise the Python client contract without opening a network socket."""

    def __init__(self, *responses):
        self.incoming = b"".join(encode_frame(response) for response in responses)
        self.outgoing = bytearray()
        self.closed = False

    def sendall(self, data):
        self.outgoing.extend(data)

    def recv(self, length):
        data = self.incoming[:min(length, 3)]
        self.incoming = self.incoming[len(data):]
        return data

    def close(self):
        self.closed = True


def offline():
    for timeout in ("0", "999", "300001", "NaN", "-1000", "1000.5"):
        invalid = subprocess.run(
            [str(ROOT / "vdb"), "server", "--client-timeout-ms", timeout,
             "--allow-insecure-listen"], cwd=ROOT, capture_output=True, text=True,
            check=False,
        )
        assert invalid.returncode == 2, (timeout, invalid.stdout, invalid.stderr)

    with tempfile.TemporaryDirectory(prefix="vdb-tls-options-") as directory:
        cert = Path(directory) / "cert.pem"
        seed = Path(directory) / "seed.bin"
        cert.write_text("fixture")
        seed.write_bytes(bytes(32))
        for flags in (
            [],
            ["--tls-cert", str(cert)],
            ["--tls-key", str(seed)],
            ["--tls-cert", str(cert), "--tls-key", str(seed), "--allow-insecure-listen"],
            ["--tls-cert", str(cert), "--tls-key", str(cert)],
        ):
            invalid = subprocess.run([str(ROOT / "vdb"), "server", *flags], cwd=ROOT,
                                     capture_output=True, text=True, check=False)
            assert invalid.returncode == 2, (flags, invalid.stdout, invalid.stderr)

    message = {"type": "query", "id": 4, "sql": "SELECT 'Trà';"}
    frame = encode_frame(message)
    assert struct.unpack("!I", frame[:4])[0] == len(frame) - 4
    assert read_frame(FragmentedSocket(frame)) == message
    try:
        encode_frame({"sql": "a" * MAX_FRAME})
    except ValueError:
        pass
    else:
        raise AssertionError("Oversized outgoing frame was accepted")
    try:
        read_frame(FragmentedSocket(b"\x00\x00"))
    except ConnectionError:
        pass
    else:
        raise AssertionError("Truncated frame header was accepted")
    for length in (0, MAX_FRAME + 1, 0xffffffff):
        try:
            read_frame(FragmentedSocket(struct.pack("!I", length)))
        except ValueError:
            pass
        else:
            raise AssertionError("Unexpected acceptance of invalid frame length")
    try:
        read_frame(FragmentedSocket(b"\x00\x00\x00\x05abc"))
    except ConnectionError:
        pass
    else:
        raise AssertionError("Truncated frame was accepted")
    try:
        read_frame(FragmentedSocket(struct.pack("!I", 2) + b"\xc3\x28"))
    except UnicodeDecodeError:
        pass
    else:
        raise AssertionError("Invalid UTF-8 JSON was accepted")

    hello = {"type": "hello", "id": 1, "ok": True, "version": 1}
    selected = {"type": "database", "id": 2, "ok": True, "database": "DEMO_2"}
    pong = {"type": "pong", "id": 3, "ok": True}
    result = {"type": "result", "id": 4, "ok": True, "results": [{"rows": [["Trà"]]}]}
    result_params = {"type": "result", "id": 5, "ok": True, "results": [{"rows": [["O'Reilly"]]}]}
    close = {"type": "close", "id": 6, "ok": True}
    peer = ScriptedSocket(hello, selected, pong, result, result_params, close)
    with patch("vdb_client.socket.create_connection", return_value=peer):
        with VDBClient(token=TOKEN) as client:
            assert client.use_database("demo_2") == "DEMO_2"
            assert client.ping() is True
            assert client.query("SELECT 'Trà';") == result["results"]
            assert client.query("SELECT ?;", ["O'Reilly"]) == result_params["results"]
            try:
                client.query("SELECT ?;", {"bad": "mapping"})
            except TypeError:
                pass
            else:
                raise AssertionError("Invalid parameter collection was accepted")
            try:
                client.request("query", id=999)
            except ValueError:
                pass
            else:
                raise AssertionError("Reserved request id was overwritten")
    assert peer.closed
    outgoing = FragmentedSocket(peer.outgoing)
    assert read_frame(outgoing)["type"] == "hello"
    request = read_frame(outgoing)
    assert request["type"] == "use_database" and request["database"] == "demo_2", request
    assert read_frame(outgoing)["type"] == "ping"
    assert read_frame(outgoing)["type"] == "query"
    bound_request = read_frame(outgoing)
    assert bound_request["type"] == "query" and bound_request["params"] == ["O'Reilly"]
    assert read_frame(outgoing)["type"] == "close"

    transaction_peer = ScriptedSocket(
        hello,
        {"type": "transaction", "id": 2, "ok": True, "state": "active"},
        {"type": "transaction", "id": 3, "ok": True, "state": "rolled_back"},
        {"type": "transaction", "id": 4, "ok": True, "state": "active"},
        {"type": "transaction", "id": 5, "ok": True, "state": "committed"},
        {"type": "close", "id": 6, "ok": True},
    )
    with patch("vdb_client.socket.create_connection", return_value=transaction_peer):
        with VDBClient(token=TOKEN) as client:
            assert client.begin()
            assert client.rollback()
            assert client.begin()
            assert client.commit()
    outgoing = FragmentedSocket(transaction_peer.outgoing)
    assert [read_frame(outgoing)["type"] for _ in range(6)] == [
        "hello", "begin", "rollback", "begin", "commit", "close",
    ]
    assert transaction_peer.closed

    tls_peer = ScriptedSocket(
        hello, {"type": "pong", "id": 2, "ok": True},
        {"type": "close", "id": 3, "ok": True},
    )
    with patch("vdb_client.socket.create_connection", return_value=tls_peer), \
         patch("vdb_client.ssl.create_default_context") as create_context:
        create_context.return_value.wrap_socket.return_value = tls_peer
        with VDBClient(host="db.example.test", token=TOKEN, tls=True,
                       ca_file="/tmp/test-ca.pem") as client:
            assert client.ping()
        create_context.assert_called_once_with(cafile="/tmp/test-ca.pem")
        create_context.return_value.wrap_socket.assert_called_once_with(
            tls_peer, server_hostname="db.example.test")
    assert tls_peer.closed
    try:
        VDBClient(token=TOKEN, ca_file="/tmp/test-ca.pem")
    except ValueError as exc:
        assert "TLS" in str(exc)
    else:
        raise AssertionError("CA file accepted without TLS")

    invalid_tx_peer = ScriptedSocket(
        hello,
        {"type": "result", "id": 2, "ok": True, "state": "active"},
        {"type": "close", "id": 3, "ok": True},
    )
    with patch("vdb_client.socket.create_connection", return_value=invalid_tx_peer):
        with VDBClient(token=TOKEN) as client:
            try:
                client.begin()
            except ValueError as exc:
                assert "begin" in str(exc)
            else:
                raise AssertionError("Invalid transaction response was accepted")
    assert invalid_tx_peer.closed

    peer = ScriptedSocket(hello, {"type": "result", "id": 2, "ok": True},
                          {"type": "close", "id": 3, "ok": True})
    with patch("vdb_client.socket.create_connection", return_value=peer):
        with VDBClient(token=TOKEN) as client:
            try:
                client.ping()
            except ValueError as exc:
                assert "ping" in str(exc)
            else:
                raise AssertionError("Invalid ping response was accepted")
    assert peer.closed

    peer = ScriptedSocket(hello, {"type": "database", "id": 2, "ok": True},
                          {"type": "close", "id": 3, "ok": True})
    with patch("vdb_client.socket.create_connection", return_value=peer):
        with VDBClient(token=TOKEN) as client:
            try:
                client.use_database("demo")
            except ValueError as exc:
                assert "database" in str(exc)
            else:
                raise AssertionError("Invalid database selection response was accepted")
    assert peer.closed

    for invalid in (
        {"type": "hello", "id": 1, "ok": True, "version": 2},
        {"type": "hello", "id": 99, "ok": True, "version": 1},
        {"type": "hello", "id": 1, "version": 1},
    ):
        peer = ScriptedSocket(invalid)
        with patch("vdb_client.socket.create_connection", return_value=peer):
            try:
                VDBClient(token=TOKEN)
            except (ValueError, ConnectionError):
                pass
            else:
                raise AssertionError("Invalid server hello was accepted")
        assert peer.closed
    print("VDB protocol offline framing: PASS")


def send(sock, payload):
    sock.sendall(encode_frame(payload))
    return read_frame(sock)


def connect(port):
    return socket.create_connection(("127.0.0.1", port), timeout=10)


def tls_test_identity(directory):
    """Generate a directly signed Ed25519 server certificate and raw seed."""
    key = directory / "tls-key.pem"
    cert = directory / "tls-cert.pem"
    ca_key = directory / "tls-ca-key.pem"
    ca = directory / "tls-ca.pem"
    csr = directory / "tls.csr"
    extensions = directory / "tls.ext"
    extensions.write_text(
        "basicConstraints=critical,CA:FALSE\n"
        "keyUsage=critical,digitalSignature\n"
        "extendedKeyUsage=serverAuth\n"
        "subjectAltName=DNS:localhost\n"
    )
    def openssl(*args):
        subprocess.run(["openssl", *map(str, args)], check=True,
                       capture_output=True, text=True)
    openssl("genpkey", "-algorithm", "ed25519", "-out", ca_key)
    openssl("req", "-new", "-x509", "-key", ca_key, "-days", "2",
            "-subj", "/CN=VDB Test CA", "-out", ca,
            "-addext", "basicConstraints=critical,CA:TRUE,pathlen:0",
            "-addext", "keyUsage=critical,keyCertSign,cRLSign")
    openssl("genpkey", "-algorithm", "ed25519", "-out", key)
    openssl("req", "-new", "-key", key, "-subj", "/CN=localhost", "-out", csr)
    openssl("x509", "-req", "-in", csr, "-CA", ca, "-CAkey", ca_key,
            "-CAcreateserial", "-days", "1", "-extfile", extensions, "-out", cert)
    der = subprocess.check_output(["openssl", "pkey", "-in", str(key), "-outform", "DER"])
    prefix = bytes.fromhex("302e020100300506032b657004220420")
    assert der.startswith(prefix) and len(der) == len(prefix) + 32
    seed = directory / "tls-seed.bin"
    seed.touch(mode=0o600)
    seed.write_bytes(der[len(prefix):])
    return cert, ca, seed


@contextmanager
def native_tls_endpoint(catalog, directory):
    cert, ca, seed = tls_test_identity(directory)
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    logfile = directory / "native-tls.log"
    command = [str(ROOT / "vdb"), "server", "--db", str(catalog),
               "--port", str(port), "--tls-cert", str(cert),
               "--tls-key", str(seed), "--client-timeout-ms", "300000"]
    with logfile.open("wb") as log:
        proc = subprocess.Popen(command, cwd=ROOT, env=dict(os.environ, VDB_SERVER_TOKEN=TOKEN),
                                stdout=log, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + 180
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    raise AssertionError(f"Native TLS server exited: {logfile.read_text()}")
                try:
                    with connect(port) as sock:
                        sock.sendall(bytes.fromhex("1603030001ff"))
                    break
                except OSError:
                    time.sleep(.1)
            else:
                raise AssertionError(f"Native TLS server startup timeout: {logfile.read_text()}")
            yield port, str(ca)
            assert TOKEN not in logfile.read_text(), "Configured token leaked to TLS server log"
        except Exception:
            print(logfile.read_text(), file=sys.stderr)
            raise
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


def native_tls_integration():
    with tempfile.TemporaryDirectory(prefix="vdb-native-tls-") as temporary:
        directory = Path(temporary)
        catalog = directory / "catalog.json"
        with native_tls_endpoint(catalog, directory) as (port, ca):
            with VDBClient(host="localhost", port=port, token=TOKEN,
                           timeout=300, tls=True, ca_file=ca) as client:
                assert client.ping()
                client.query("CREATE DATABASE demo; USE demo; "
                             "CREATE TABLE names (id INT PRIMARY KEY, label TEXT); "
                             "CREATE TABLE flags (id INT PRIMARY KEY);")
                assert client.use_database("demo") == "DEMO"
                assert client.begin()
                client.query("INSERT INTO names VALUES (?, ?);", [1, "Trà 🚀"])
                assert client.query("SELECT label FROM names WHERE id = 1;")[0]["rows"] == [["Trà 🚀"]]
                assert client.rollback()
                assert client.query("SELECT label FROM names WHERE id = 1;")[0]["rows"] == []
                assert client.begin()
                client.query("INSERT INTO names VALUES (?, ?);", [2, "TLS commit"])
                assert client.commit()
                assert client.query("SELECT label FROM names WHERE id = 2;")[0]["rows"] == [["TLS commit"]]
            print("VDB native TLS server with Python client: PASS", flush=True)
            hosts = directory / "hosts"
            hosts.write_text("127.0.0.1 localhost\n")
            env = dict(os.environ, VDB_SERVER_TOKEN=TOKEN, VDB_TLS_CA_FILE=ca,
                       VPP_DNS_VI_HOSTS_FILE=str(hosts), VDBC_URL=f"vdbc:vdb+tls://localhost:{port}/demo",
                       VDBC_TIMEOUT_MS="300000")
            result = subprocess.run([str(ROOT / "build" / "vdbc-application")], cwd=ROOT,
                                    env=env, capture_output=True, text=True, timeout=900)
            assert result.returncode == 0, result.stderr
            assert json.loads(result.stdout)["tables"] == ["NAMES", "FLAGS"], result.stdout
            print("VDB native TLS server with native VDBC: PASS", flush=True)
            for host, ca_file in (("localhost", None), ("127.0.0.1", ca)):
                try:
                    with VDBClient(host=host, port=port, token=TOKEN,
                                   timeout=300, tls=True, ca_file=ca_file):
                        raise AssertionError("Invalid TLS certificate or hostname was accepted")
                except ssl.SSLCertVerificationError:
                    pass
            for rejected_env in (
                dict(env, VDB_TLS_CA_FILE=""),
                dict(env, VDB_TLS_CA_FILE=str(directory / "tls-cert.pem")),
                dict(env, VDBC_URL=f"vdbc:vdb+tls://127.0.0.1:{port}/demo"),
            ):
                rejected = subprocess.run(
                    [str(ROOT / "build" / "vdbc-application")], cwd=ROOT,
                    env=rejected_env, capture_output=True, text=True, timeout=900,
                )
                assert rejected.returncode != 0 and "TLS_ERROR" in rejected.stderr, (
                    rejected.stdout, rejected.stderr,
                )
            print("VDB native TLS certificate and hostname rejection: PASS", flush=True)
        assert list(directory.glob(".vdb-tx.*")) == []



def integration():
    with tempfile.TemporaryDirectory(prefix="vdb-protocol-test-") as directory:
        catalog = Path(directory) / "catalog.json"
        logfile = Path(directory) / "server.log"
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        env = dict(os.environ, VDB_SERVER_TOKEN=TOKEN)
        with logfile.open("wb") as log:
            proc = subprocess.Popen(
                [str(ROOT / "vdb"), "server", "--db", str(catalog), "--port", str(port),
                 "--client-timeout-ms", "1000", "--allow-insecure-listen"], cwd=ROOT, env=env,
                stdout=log, stderr=subprocess.STDOUT,
            )
            try:
                for _ in range(300):
                    if proc.poll() is not None:
                        raise AssertionError(f"Server exited {proc.returncode}: {logfile.read_text()}")
                    try:
                        sock = connect(port)
                    except OSError:
                        time.sleep(.1)
                    else:
                        sock.close()
                        break
                else:
                    raise AssertionError(f"Server startup timeout: {logfile.read_text()}")

                with connect(port) as sock:
                    reply = send(sock, {"type": "hello", "id": 12, "version": 9, "token": TOKEN})
                    assert reply["id"] == 12 and reply["error"]["code"] == "HANDSHAKE_FAILED", reply
                    assert sock.recv(1) == b""
                with connect(port) as sock:
                    reply = send(sock, {"type": "hello", "id": 14, "version": 1, "token": "invalid"})
                    assert reply["error"]["code"] == "HANDSHAKE_FAILED", reply

                with VDBClient(port=port, token=TOKEN) as client:
                    assert client.ping() is True
                    records = client.query("SHOW DATABASES;")
                    assert isinstance(records, list) and records, records
                    records = client.query(
                        "CREATE DATABASE demo; USE demo; "
                        "CREATE TABLE names (id INT PRIMARY KEY, label TEXT); "
                        "INSERT INTO names VALUES (1, 'Trà Thái Nguyên'); "
                        "SELECT label FROM names WHERE id = 1;"
                    )
                    assert "Trà Thái Nguyên" in json.dumps(records, ensure_ascii=False), records
                    assert "Trà Thái Nguyên" in json.dumps(
                        client.query("USE demo; SELECT label FROM names;"), ensure_ascii=False
                    )
                    assert client.use_database("demo") == "DEMO"
                    selected_records = client.query("SELECT label FROM names;")
                    assert "Trà Thái Nguyên" in json.dumps(
                        selected_records, ensure_ascii=False), selected_records
                    assert len(selected_records) == 1, selected_records
                    quoted = "O'Reilly'); DROP TABLE names; -- 🚀"
                    client.query("INSERT INTO names VALUES (?, ?);", [2, quoted])
                    exact = client.query("SELECT label FROM names WHERE id = ?;", [2])
                    assert quoted in json.dumps(exact, ensure_ascii=False), exact
                    assert client.query("SELECT label FROM names WHERE id = ?;", [1])
                    assert client.query("SELECT label FROM names WHERE id = ?; -- ?", [2])
                    empty_rows = client.query("SELECT label FROM names WHERE id = ?;", [999])
                    assert client.query("SELECT label FROM names WHERE label = '?'; -- ?") == empty_rows
                    for params in ([], [1, 2], [{"bad": 1}], [[1, 2]]):
                        try:
                            client.query("SELECT label FROM names WHERE id = ?;", params)
                        except RuntimeError as exc:
                            assert "INVALID_REQUEST" in str(exc), exc
                        else:
                            raise AssertionError("Invalid bind arguments were accepted")
                    assert client.query("SELECT label FROM names WHERE id = ?;", [2])
                    selected_records = client.query("SELECT label FROM names;")
                    assert quoted in json.dumps(selected_records, ensure_ascii=False)
                    client.query("CREATE TABLE flags (id INT, active BOOLEAN);")
                    client.query("INSERT INTO flags VALUES (?, ?);", [1, True])
                    client.query("INSERT INTO flags VALUES (?, ?);", [2, False])
                    enabled = client.query("SELECT id FROM flags WHERE active = ?;", [True])
                    disabled = client.query("SELECT id FROM flags WHERE active = ?;", [False])
                    assert enabled == client.query("SELECT id FROM flags WHERE active = TRUE;")
                    assert disabled == client.query("SELECT id FROM flags WHERE active = FALSE;")
                    assert enabled != disabled, (enabled, disabled)
                    for invalid_database, expected_code in (
                        ("demo; DROP DATABASE demo;", "INVALID_REQUEST"),
                        ("123bad", "INVALID_REQUEST"),
                        (42, "INVALID_REQUEST"),
                        ("missing_db", "DATABASE_ERROR"),
                    ):
                        try:
                            client.use_database(invalid_database)
                        except RuntimeError as exc:
                            assert expected_code in str(exc), exc
                        else:
                            raise AssertionError("Invalid database selection was accepted")
                        assert client.query("SELECT label FROM names;") == selected_records
                    assert client.use_database("default") == "DEFAULT"
                    try:
                        client.query("SELECT label FROM names;")
                    except RuntimeError as exc:
                        assert "QUERY_ERROR" in str(exc), exc
                    else:
                        raise AssertionError("Database selection did not switch back to DEFAULT")
                    assert client.ping() is True
                    try:
                        client.query("THIS IS NOT SQL;")
                    except RuntimeError as exc:
                        assert "QUERY_ERROR" in str(exc), exc
                    else:
                        raise AssertionError("Invalid SQL was accepted")
                    try:
                        client.request("invalid")
                    except RuntimeError as exc:
                        assert "UNKNOWN_REQUEST" in str(exc), exc
                    else:
                        raise AssertionError("Unknown request type was accepted")

                # DBeaver keeps its SQL connection open while opening metadata.
                # An incomplete request must not block another authenticated session.
                with VDBClient(port=port, token=TOKEN) as client:
                    assert client.use_database("demo") == "DEMO"
                    with VDBClient(port=port, token=TOKEN, timeout=5) as metadata:
                        assert metadata.ping()
                        assert metadata.query("SHOW DATABASES;")
                        assert metadata.use_database("demo") == "DEMO"
                        assert metadata.query("SHOW TABLES;")
                        assert client.begin()
                        client.query("INSERT INTO names VALUES (709, 'private');")
                        assert metadata.query("SELECT label FROM names WHERE id = 709;")[0]["rows"] == []
                        assert client.rollback()
                    assert client.ping()
                with connect(port) as partial:
                    partial.sendall(b"\x00\x00")
                    with VDBClient(port=port, token=TOKEN, timeout=5) as metadata:
                        assert metadata.ping()

                # Each connection has one transaction with read-your-writes.
                # The staged copy must stay invisible to ordinary CLI readers.
                with VDBClient(port=port, token=TOKEN) as client:
                    assert client.use_database("demo") == "DEMO"
                    try:
                        client.commit()
                    except RuntimeError as exc:
                        assert "TRANSACTION_ERROR" in str(exc), exc
                    else:
                        raise AssertionError("Commit without begin succeeded")
                    assert client.begin()
                    try:
                        client.begin()
                    except RuntimeError as exc:
                        assert "TRANSACTION_ERROR" in str(exc), exc
                    else:
                        raise AssertionError("Nested begin succeeded")
                    client.query("INSERT INTO names VALUES (?, ?);", [710, "Chờ rollback"])
                    staged = client.query("SELECT label FROM names WHERE id = 710;")
                    assert staged[0]["rows"] == [["Chờ rollback"]], staged
                    cli_read = subprocess.run(
                        [str(ROOT / "vdb"), "--db", str(catalog), "--existing", "-e",
                         "USE demo; SELECT label FROM names WHERE id = 710;"],
                        cwd=ROOT, capture_output=True, text=True, check=False,
                    )
                    assert cli_read.returncode == 0, (cli_read.stdout, cli_read.stderr)
                    assert "Chờ rollback" not in cli_read.stdout, cli_read.stdout
                    try:
                        client.query("COMMIT;")
                    except RuntimeError as exc:
                        assert "QUERY_ERROR" in str(exc), exc
                    else:
                        raise AssertionError("SQL COMMIT bypassed the wire transaction")
                    assert client.rollback()
                    assert client.query("SELECT label FROM names WHERE id = 710;")[0]["rows"] == []
                    assert client.begin()
                    client.query("INSERT INTO names VALUES (?, ?);", [712, "Đã commit"])
                    assert client.commit()
                    committed = client.query("SELECT label FROM names WHERE id = 712;")
                    assert committed[0]["rows"] == [["Đã commit"]], committed

                    assert client.begin()
                    client.query("INSERT INTO names VALUES (713, 'stale');")
                    external = subprocess.run(
                        [str(ROOT / "vdb"), "--db", str(catalog), "--existing", "-e",
                         "USE demo; INSERT INTO names VALUES (714, 'external');"],
                        cwd=ROOT, capture_output=True, text=True, check=False,
                    )
                    assert external.returncode == 0, (external.stdout, external.stderr)
                    try:
                        client.commit()
                    except RuntimeError as exc:
                        assert "TRANSACTION_CONFLICT" in str(exc), exc
                    else:
                        raise AssertionError("Conflicting commit overwrote another writer")
                    assert client.query("SELECT label FROM names WHERE id = 713;")[0]["rows"] == []
                    assert client.query("SELECT label FROM names WHERE id = 714;")[0]["rows"] == [["external"]]
                    assert client.ping() and client.begin() and client.rollback()

                # Closing without commit and abrupt socket EOF must discard
                # the temporary staged catalog and release the client slot.
                with VDBClient(port=port, token=TOKEN) as client:
                    client.use_database("demo")
                    client.begin()
                    client.query("INSERT INTO names VALUES (715, 'abandoned close');")
                with VDBClient(port=port, token=TOKEN) as client:
                    client.use_database("demo")
                    assert client.query("SELECT label FROM names WHERE id = 715;")[0]["rows"] == []
                    client.begin()
                    client.query("INSERT INTO names VALUES (716, 'abandoned EOF');")
                    client.sock.shutdown(socket.SHUT_RDWR)
                    client.sock.close()
                    client.sock = None
                with VDBClient(port=port, token=TOKEN) as client:
                    client.use_database("demo")
                    assert client.query("SELECT label FROM names WHERE id = 716;")[0]["rows"] == []
                assert list(catalog.parent.glob(".vdb-tx.*")) == [], "Transaction staging leaked"

                # Exercise the native V++ client and handshake rejection.
                client_env = dict(env, VDB_HOST="127.0.0.1", VDB_PORT=str(port))
                native = subprocess.run(
                    [str(ROOT / "build" / "vdb-native-client-example")],
                    cwd=ROOT, env=client_env, capture_output=True, text=True,
                    timeout=30, check=False,
                )
                assert native.returncode == 0, (native.stdout, native.stderr)
                assert json.loads(native.stdout.strip()), native.stdout
                rejected = subprocess.run(
                    [str(ROOT / "build" / "vdb-native-client-example")],
                    cwd=ROOT, env=dict(client_env, VDB_SERVER_TOKEN="b" * 64),
                    capture_output=True, text=True, timeout=30, check=False,
                )
                assert rejected.returncode != 0, (rejected.stdout, rejected.stderr)
                assert "HANDSHAKE_FAILED" in rejected.stderr, rejected.stderr

                native_params = subprocess.run(
                    [str(ROOT / "build" / "vdb-native-params-test")],
                    cwd=ROOT, env=client_env, capture_output=True, text=True,
                    timeout=30, check=False,
                )
                assert native_params.returncode == 0, (native_params.stdout, native_params.stderr)
                native_values = json.loads(native_params.stdout.strip())
                assert native_values == {
                    "quoted": exact, "enabled": enabled, "disabled": disabled,
                }, native_values

                # VDBC is the public native V++ driver layered on the wire client.
                vdbc_native = subprocess.run(
                    [str(ROOT / "build" / "vdbc-integration")],
                    cwd=ROOT, env=client_env, capture_output=True, text=True,
                    timeout=30, check=False,
                )
                assert vdbc_native.returncode == 0, (vdbc_native.stdout, vdbc_native.stderr)
                vdbc_values = json.loads(vdbc_native.stdout.strip())
                assert vdbc_values["first"] == exact, vdbc_values
                assert "Trà Thái Nguyên" in json.dumps(
                    vdbc_values["second"], ensure_ascii=False,
                ), vdbc_values

                vdbc_url = f"vdbc:vdb://127.0.0.1:{port}/demo"
                vdbc_app = subprocess.run(
                    [str(ROOT / "build" / "vdbc-application")],
                    cwd=ROOT, env=dict(client_env, VDBC_URL=vdbc_url),
                    capture_output=True, text=True, timeout=30, check=False,
                )
                assert vdbc_app.returncode == 0, (vdbc_app.stdout, vdbc_app.stderr)
                assert json.loads(vdbc_app.stdout.strip()), vdbc_app.stdout

                for failing_env, expected_error in (
                    (dict(client_env, VDBC_URL=vdbc_url,
                          VDB_SERVER_TOKEN="b" * 64), "HANDSHAKE_FAILED"),
                    (dict(client_env, VDBC_URL=f"vdbc:vdb://127.0.0.1:{port}/missing_db"),
                     "DATABASE_ERROR"),
                ):
                    rejected_vdbc = subprocess.run(
                        [str(ROOT / "build" / "vdbc-application")],
                        cwd=ROOT, env=failing_env, capture_output=True,
                        text=True, timeout=30, check=False,
                    )
                    assert rejected_vdbc.returncode != 0, (
                        rejected_vdbc.stdout, rejected_vdbc.stderr,
                    )
                    assert expected_error in rejected_vdbc.stderr, rejected_vdbc.stderr

                with connect(port) as sock:
                    hello = encode_frame({"type": "hello", "id": 1, "version": 1, "token": TOKEN})
                    for item in hello:
                        sock.sendall(bytes([item]))
                    hello_reply = read_frame(sock)
                    assert hello_reply["ok"] is True and "ping" in hello_reply["capabilities"]
                    # Two complete requests may arrive in one TCP read.
                    sock.sendall(encode_frame({"type": "ping", "id": 22}) +
                                 encode_frame({"type": "query", "id": 23, "sql": "SHOW DATABASES;"}) +
                                 encode_frame({"type": "query", "id": 24, "sql": "SHOW DATABASES;"}))
                    assert read_frame(sock) == {"id": 22, "ok": True, "type": "pong"}
                    assert read_frame(sock)["id"] == 23
                    assert read_frame(sock)["id"] == 24
                    # Invalid requests must not terminate an authenticated connection.
                    sock.sendall(struct.pack("!I", 4) + b"{bad")
                    bad = read_frame(sock)
                    assert bad["id"] == 0 and bad["error"]["code"] == "INVALID_REQUEST", bad
                    bad = send(sock, {"type": "query", "id": "wrong", "sql": "SHOW DATABASES;"})
                    assert bad["id"] == 0 and bad["error"]["code"] == "INVALID_REQUEST", bad
                    bad = send(sock, {"type": "query", "id": 27, "sql": ["SHOW DATABASES;"]})
                    assert bad["id"] == 27 and bad["error"]["code"] == "INVALID_REQUEST", bad
                    bad = send(sock, {"type": "use_database", "id": 31, "database": "bad name"})
                    assert bad["id"] == 31 and bad["error"]["code"] == "INVALID_REQUEST", bad
                    ok = send(sock, {"type": "use_database", "id": 32, "database": "demo"})
                    assert ok == {"type": "database", "id": 32, "ok": True, "database": "DEMO"}, ok
                    utf8_query = encode_frame({"type": "query", "id": 28,
                                               "sql": "SELECT label FROM names WHERE label = 'Trà Thái Nguyên';"})
                    for byte in utf8_query:
                        sock.sendall(bytes([byte]))
                    reply = read_frame(sock)
                    assert reply["id"] == 28 and "Trà Thái Nguyên" in json.dumps(
                        reply["results"], ensure_ascii=False), reply
                    bad = send(sock, {"type": "unknown", "id": 25})
                    assert bad["id"] == 25 and bad["error"]["code"] == "UNKNOWN_REQUEST", bad
                    assert send(sock, {"type": "close", "id": 26})["ok"] is True

                with connect(port) as sock:
                    sock.sendall(b"\x00\x00")  # Disconnect during the frame header.
                with connect(port) as sock:
                    sock.sendall(struct.pack("!I", 6) + b"abc")  # Truncated payload.
                # Idle and partially sent frames must time out, release the
                # client slot, and allow the next client to connect.
                with connect(port) as sock:
                    sock.settimeout(6)
                    sock.sendall(b"\x00\x00")
                    assert sock.recv(1) == b"", "Idle partial header was not closed"
                with connect(port) as sock:
                    sock.settimeout(6)
                    sock.sendall(struct.pack("!I", 8) + b"abc")
                    assert sock.recv(1) == b"", "Idle partial payload was not closed"
                with connect(port) as sock:
                    sock.settimeout(6)
                    assert send(sock, {"type": "hello", "id": 30,
                                       "version": 1, "token": TOKEN})["ok"] is True
                    assert sock.recv(1) == b"", "Idle authenticated client was not closed"
                for header in (b"\x00\x00\x00\x00", struct.pack("!I", MAX_FRAME + 1)):
                    with connect(port) as sock:
                        sock.sendall(header)
                        assert sock.recv(1) == b""
                with VDBClient(port=port, token=TOKEN) as client:
                    assert client.ping() is True
                    assert client.query("SHOW DATABASES;")
                assert TOKEN not in logfile.read_text(), "Configured token leaked to server log"
                print("VDB server protocol TCP integration: PASS")
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()


if __name__ == "__main__":
    offline()
    if "--native-tls" in sys.argv:
        native_tls_integration()
    elif "--offline" not in sys.argv:
        integration()
        if "--tcp-only" not in sys.argv:
            native_tls_integration()
