"""Contrôles LP1-04 avec des données synthétiques et un projet Compose dédié."""

import argparse
import json
import re
import subprocess
from urllib.request import urlopen

COMPOSE = (
    "docker",
    "compose",
    "--profile",
    "redis",
    "--profile",
    "n8n",
    "--profile",
    "minio",
)
PRIVATE_NETWORKS = {
    "postgres": "data",
    "redis": "cache",
    "minio": "data",
    "n8n": "automation",
}
DIGEST = re.compile(r"@sha256:[0-9a-f]{64}$")


def compose(*args):
    return subprocess.check_output((*COMPOSE, *args), text=True).strip()


def check_config():
    config = json.loads(compose("config", "--format", "json"))
    services = config["services"]
    networks = config["networks"]
    assert set(services["web"]["networks"]) == {"frontend"}
    assert set(services["api"]["networks"]) == {"frontend", "data", "automation"}
    for service, network in PRIVATE_NETWORKS.items():
        assert set(services[service]["networks"]) == {network}, service
        assert networks[network]["internal"], network
        assert not services[service].get("ports"), service
        assert DIGEST.search(services[service]["image"]), service
    for service in ("web", "api"):
        assert [p["host_ip"] for p in services[service]["ports"]] == ["127.0.0.1"]

    automation = services["n8n"]["environment"]
    assert automation["DB_TYPE"] == "sqlite"
    assert not any(
        key.startswith(("DB_POSTGRESDB_", "POSTGRES_")) for key in automation
    )
    assert {"SECRET_KEY", "JWT_SECRET", "DATABASE_URL"}.isdisjoint(automation)
    print("Configuration Compose privée vérifiée")


def container_network_info(service):
    container = compose("ps", "-q", service)
    template = "{{json .HostConfig.PortBindings}} {{json .NetworkSettings.Networks}}"
    output = subprocess.check_output(
        ("docker", "inspect", "-f", template, container),
        text=True,
    )
    bindings, networks = output.split(" ", 1)
    return json.loads(bindings), json.loads(networks)


def check_running():
    # L'API répond après les migrations et le Web la joint par son nom interne.
    bindings, database_networks = container_network_info("postgres")
    assert not bindings
    (database_network,) = database_networks.values()
    database_ip = database_network["IPAddress"]
    assert database_ip

    for service, port, path in (("web", "3000", "/login"), ("api", "8000", "/health")):
        endpoint = compose("port", service, port)
        assert endpoint.startswith("127.0.0.1:"), service
        with urlopen(f"http://{endpoint}{path}", timeout=5) as response:
            assert response.status == 200, service

    for service, unreachable in (
        ("web", ["postgres", "redis", "minio", "n8n"]),
        ("n8n", ["postgres", "redis", "minio", "web"]),
    ):
        compose(
            "exec",
            "-T",
            service,
            "node",
            "-e",
            """
            const assert = require("node:assert/strict");
            const dns = require("node:dns/promises");
            const net = require("node:net");
            async function check() {
              const response = await fetch("http://api:8000/health", {
                signal: AbortSignal.timeout(5000),
              });
              assert.equal(response.status, 200);
              const [databaseIp, ...hosts] = process.argv.slice(1);
              for (const host of hosts) {
                await assert.rejects(dns.lookup(host),
                  error => ["ENOTFOUND", "EAI_AGAIN"].includes(error.code));
              }
              const socket = net.connect({ host: databaseIp, port: 5432 });
              try {
                await assert.rejects(new Promise((resolve, reject) => {
                  socket.on("connect", resolve);
                  socket.on("error", reject);
                  socket.setTimeout(1500, () => reject(new Error("TCP inaccessible")));
                }));
              } finally {
                socket.destroy();
              }
            }
            check().catch(error => { console.error(error); process.exitCode = 1; });
            """,
            database_ip,
            *unreachable,
        )

    compose("exec", "-T", "n8n", "test", "-s", "/home/node/.n8n/database.sqlite")
    assert compose("exec", "-T", "redis", "redis-cli", "ping") == "PONG"
    unauthenticated = compose(
        "exec", "-T", "redis", "env", "-u", "REDISCLI_AUTH", "redis-cli", "ping"
    )
    assert unauthenticated.startswith("NOAUTH")
    for service in ("redis", "n8n"):
        bindings, _ = container_network_info(service)
        assert not bindings, service
    print(
        "Accès API, isolement DNS/TCP, publications Docker et authentification Redis vérifiés"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--running", action="store_true", help="Vérifier aussi les conteneurs"
    )
    args = parser.parse_args()
    check_config()
    if args.running:
        check_running()
