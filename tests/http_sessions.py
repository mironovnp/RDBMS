"""Run two independent clients against a disposable RDBMS HTTP server."""

import argparse
import http.client
import json
import re
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier


class Session:
    def __init__(self, port):
        self.port = port
        self.session_id = None

    def query(self, sql):
        body = {"sql": sql}
        if self.session_id:
            body["session_id"] = self.session_id
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            connection.request("POST", "/query", json.dumps(body), {"Content-Type": "application/json"})
            response = connection.getresponse()
            result = json.load(response)
        finally:
            connection.close()
        if response.status != 200 or not result.get("success"):
            raise RuntimeError(f"{sql.split()[0]} failed: HTTP {response.status}, {result.get('message')}")
        received_id = result.get("session_id")
        if not received_id or (self.session_id and received_id != self.session_id):
            raise RuntimeError("The server did not preserve the client session ID")
        self.session_id = received_id
        return result


def wait_for_port(server, log_path):
    deadline = time.monotonic() + 15
    while server.poll() is None and time.monotonic() < deadline:
        log = log_path.read_text(encoding="utf-8", errors="replace")
        match = re.search(r"Server listening on 127\.0\.0\.1:(\d+)", log)
        if match:
            return int(match.group(1))
        time.sleep(0.05)
    raise RuntimeError("The database server failed to announce its listening port")


def prepare_database(client, name, database, label):
    # These accounts and this password exist only in the temporary test directory.
    registration = client.query(f"REGISTER {name} PASSWORD 'temporary_demo_password';")
    if registration.get("current_user") != name:
        raise RuntimeError(f"Unexpected user after registration of {name}")
    client.query(f"CREATE DATABASE {database};")
    client.query(f"USE {database};")
    client.query("CREATE TABLE items (id INT PRIMARY KEY, label VARCHAR(32));")
    client.query(f"INSERT INTO items (id, label) VALUES (1, '{label}');")


def verify_reads(client, database, label, turn):
    for _ in range(20):
        turn.wait()
        result = client.query("SELECT label FROM items WHERE id = 1;")
        if result.get("current_db") != database or result.get("rows") != [[label]]:
            raise RuntimeError(f"Expected {database} to return {label}: {result}")
    return f"{database}: {label} (20 consecutive reads)"


def run(server_path):
    with tempfile.TemporaryDirectory(prefix="rdbms-http-") as temporary:
        root = Path(temporary)
        log_path = root / "server.log"
        with log_path.open("wb") as log:
            server = subprocess.Popen(
                [str(server_path.resolve()), "--host", "127.0.0.1", "--port", "0", "--data-dir", str(root / "data")],
                stdout=log,
                stderr=subprocess.STDOUT,
            )
            try:
                port = wait_for_port(server, log_path)
                clients = [(Session(port), "north", "north_demo", "north-item"),
                           (Session(port), "south", "south_demo", "south-item")]
                for args in clients:
                    prepare_database(*args)
                if clients[0][0].session_id == clients[1][0].session_id:
                    raise RuntimeError("Independent clients received the same session ID")
                turn = Barrier(2, timeout=5)
                with ThreadPoolExecutor(max_workers=2) as pool:
                    futures = [pool.submit(verify_reads, client, database, label, turn)
                               for client, _, database, label in clients]
                    for future in futures:
                        print(future.result())
            except Exception:
                print(log_path.read_text(encoding="utf-8", errors="replace"))
                raise
            finally:
                if server.poll() is None:
                    server.terminate()
                    try:
                        server.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        server.kill()
                        server.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("server", type=Path, help="Path to dbserver or dbserver.exe")
    run(parser.parse_args().server)
