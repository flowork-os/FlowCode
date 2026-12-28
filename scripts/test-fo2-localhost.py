#!/usr/bin/env python3
"""Exercise the FlowCode-only localhost server with multiple clients and timeout."""
import os
import select
import socket
import subprocess
import tempfile
import time

FLOW_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
FLOWC = os.environ.get("FLOWC", os.path.join(FLOW_DIR, "bin", "flowc"))
SERVER = os.path.join(FLOW_DIR, "examples", "floworkos", "localhost_server.flow")
CLIENT = os.path.join(FLOW_DIR, "examples", "floworkos", "localhost_client.flow")
BINARY_CLIENT = os.path.join(FLOW_DIR, "examples", "floworkos", "localhost_binary_client.flow")
NON_UTF8_CLIENT = os.path.join(FLOW_DIR, "examples", "floworkos", "localhost_non_utf8_client.flow")
NON_UTF8_SERVER = os.path.join(FLOW_DIR, "examples", "floworkos", "localhost_non_utf8_server.flow")
ENV = {
    "PATH": "/usr/bin:/bin",
    "FLOW_BIN_DIR": os.path.join(FLOW_DIR, "bin"),
    "LC_ALL": "C",
}


def build(source, output):
    result = subprocess.run(
        [FLOWC, "build", source, "-o", output, "--native"],
        cwd=FLOW_DIR,
        env=ENV,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, f"build failed: {result.stdout}{result.stderr}"


def ready_port(process):
    readable, _, _ = select.select([process.stdout], [], [], 5)
    assert readable, "server did not publish its ephemeral port"
    line = process.stdout.readline().strip()
    assert line.isdigit(), f"expected server port, got {line!r}"
    port = int(line)
    assert 0 < port <= 65535, f"invalid ephemeral port {port}"
    return port


def stop_if_running(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.communicate(timeout=2)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate(timeout=2)


def run_multi_client(server_bin, client_bin):
    server = subprocess.Popen(
        [server_bin, "2"],
        cwd=FLOW_DIR,
        env=ENV,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    clients = []
    try:
        port = ready_port(server)
        clients = [
            subprocess.Popen(
                [client_bin, str(port), message],
                cwd=FLOW_DIR,
                env=ENV,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            for message in ("client-alpha", "Café-😀")
        ]
        client_results = [client.communicate(timeout=6) for client in clients]
        for message, client, (stdout, stderr) in zip(("client-alpha", "Café-😀"), clients, client_results):
            assert client.returncode == 0, f"client failed: rc={client.returncode} out={stdout!r} err={stderr!r}"
            assert stdout == f"FO2_CLIENT_OK:{message}\n", f"unexpected client output {stdout!r}"
        stdout, stderr = server.communicate(timeout=6)
        assert server.returncode == 0, f"server failed: rc={server.returncode} out={stdout!r} err={stderr!r}"
        assert "FO2_SERVER_CLIENTS_OK\n" in stdout, f"missing server completion marker: {stdout!r}"
    finally:
        for client in clients:
            stop_if_running(client)
        stop_if_running(server)


def run_accept_timeout(server_bin):
    server = subprocess.Popen(
        [server_bin, "0"],
        cwd=FLOW_DIR,
        env=ENV,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        ready_port(server)
        started = time.monotonic()
        stdout, stderr = server.communicate(timeout=6)
        elapsed = time.monotonic() - started
        assert server.returncode == 0, f"timeout server failed: rc={server.returncode} out={stdout!r} err={stderr!r}"
        assert "FO2_ACCEPT_TIMEOUT_OK\n" in stdout, f"server did not report timeout: {stdout!r}"
        assert 1.5 <= elapsed <= 5.0, f"accept timeout outside expected bound: {elapsed:.3f}s"
    finally:
        stop_if_running(server)


def run_embedded_nul(server_bin, binary_client_bin, temp_dir):
    payload_path = os.path.join(temp_dir, "nul-message.bin")
    with open(payload_path, "wb") as payload_file:
        payload_file.write(b"left\x00right")

    server = subprocess.Popen(
        [server_bin, "1"],
        cwd=FLOW_DIR,
        env=ENV,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        port = ready_port(server)
        client = subprocess.run(
            [binary_client_bin, str(port), "nul-message.bin"],
            cwd=temp_dir,
            env=ENV,
            capture_output=True,
            text=True,
            timeout=6,
        )
        assert client.returncode == 0, f"binary client failed: rc={client.returncode} out={client.stdout!r} err={client.stderr!r}"
        assert client.stdout == "FO2_BINARY_CLIENT_NUL_OK\n", f"unexpected binary-client output {client.stdout!r}"
        stdout, stderr = server.communicate(timeout=6)
        assert server.returncode == 0, f"NUL echo server failed: rc={server.returncode} out={stdout!r} err={stderr!r}"
        assert "FO2_SERVER_CLIENTS_OK\n" in stdout, f"missing NUL-server completion marker: {stdout!r}"
    finally:
        stop_if_running(server)


def run_non_utf8_send_rejection(server_bin, non_utf8_client_bin):
    server = subprocess.Popen(
        [server_bin, "1"],
        cwd=FLOW_DIR,
        env=ENV,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        port = ready_port(server)
        client = subprocess.run(
            [non_utf8_client_bin, str(port)],
            cwd=FLOW_DIR,
            env=ENV,
            capture_output=True,
            text=True,
            timeout=6,
        )
        assert client.returncode == 0, f"non-UTF-8 client failed: rc={client.returncode} out={client.stdout!r} err={client.stderr!r}"
        assert client.stdout == "FO2_NON_UTF8_SEND_REJECTED_OK\n", f"unexpected non-UTF-8 send output {client.stdout!r}"
        stdout, stderr = server.communicate(timeout=6)
        assert server.returncode == 0, f"server after rejected send failed: rc={server.returncode} out={stdout!r} err={stderr!r}"
        assert "FO2_SERVER_CLIENTS_OK\n" in stdout, f"missing rejected-send server completion marker: {stdout!r}"
    finally:
        stop_if_running(server)


def run_non_utf8_receive_rejection(non_utf8_server_bin):
    server = subprocess.Popen(
        [non_utf8_server_bin],
        cwd=FLOW_DIR,
        env=ENV,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        tcp_port = ready_port(server)
        udp_line = server.stdout.readline().strip()
        assert udp_line.isdigit(), f"expected UDP port, got {udp_line!r}"
        udp_port = int(udp_line)
        assert 0 < udp_port <= 65535, f"invalid UDP port {udp_port}"

        with socket.create_connection(("127.0.0.1", tcp_port), timeout=3) as tcp_peer:
            tcp_peer.sendall(b"\xff\xfeA")
            tcp_peer.shutdown(socket.SHUT_WR)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp_peer:
            udp_peer.sendto(b"\xff\xfeA", ("127.0.0.1", udp_port))

        stdout, stderr = server.communicate(timeout=6)
        assert server.returncode == 0, f"invalid receive was not rejected: rc={server.returncode} out={stdout!r} err={stderr!r}"
        assert "FO2_NON_UTF8_RECEIVE_REJECTED_OK\n" in stdout, f"missing invalid-receive completion marker: {stdout!r}"
    finally:
        stop_if_running(server)


def run_invalid_port(client_bin):
    result = subprocess.run(
        [client_bin, "0", "unused"],
        cwd=FLOW_DIR,
        env=ENV,
        capture_output=True,
        text=True,
        timeout=5,
    )
    assert result.returncode == 0, f"invalid-port check failed: {result.stdout!r} {result.stderr!r}"
    assert result.stdout == "FO2_CLIENT_INVALID_PORT_REJECTED\n", f"unexpected invalid-port output {result.stdout!r}"


def main():
    with tempfile.TemporaryDirectory(prefix="flowcode_fo2_") as temp_dir:
        server_bin = os.path.join(temp_dir, "fo2-server")
        client_bin = os.path.join(temp_dir, "fo2-client")
        binary_client_bin = os.path.join(temp_dir, "fo2-binary-client")
        non_utf8_client_bin = os.path.join(temp_dir, "fo2-non-utf8-client")
        non_utf8_server_bin = os.path.join(temp_dir, "fo2-non-utf8-server")
        build(SERVER, server_bin)
        build(CLIENT, client_bin)
        build(BINARY_CLIENT, binary_client_bin)
        build(NON_UTF8_CLIENT, non_utf8_client_bin)
        build(NON_UTF8_SERVER, non_utf8_server_bin)
        run_multi_client(server_bin, client_bin)
        run_embedded_nul(server_bin, binary_client_bin, temp_dir)
        run_non_utf8_send_rejection(server_bin, non_utf8_client_bin)
        run_non_utf8_receive_rejection(non_utf8_server_bin)
        run_accept_timeout(server_bin)
        run_invalid_port(client_bin)
    print("FO2_LOCALHOST_MULTI_CLIENT=PASS clients=2 embedded_nul=roundtrip non_utf8=tcp_udp_send_recv_rejected accept_timeout=bounded invalid_port=denied")


if __name__ == "__main__":
    main()
