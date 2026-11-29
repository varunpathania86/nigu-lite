import json
import shutil
import subprocess
import unittest

DOCKER = shutil.which("docker")
CURL = shutil.which("curl")


def inner(*arguments):
    return subprocess.run(  # noqa: S603  # fixed commands into the dedicated simulator
        [DOCKER, "exec", "nigu-local-vps", "docker", *arguments],
        check=True,
        capture_output=True,
        text=True,
    )


class CorePlatformIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not DOCKER:
            raise unittest.SkipTest("Docker is required")
        if not CURL:
            raise unittest.SkipTest("curl is required")
        running = subprocess.run(  # noqa: S603  # fixed simulator name
            [DOCKER, "inspect", "-f", "{{.State.Running}}", "nigu-local-vps"],
            check=False,
            capture_output=True,
            text=True,
        )
        if running.returncode != 0 or running.stdout.strip() != "true":
            raise unittest.SkipTest("run make local-deploy before this suite")

    def test_core_services_are_healthy(self):
        for service in (
            "nigu-core-mariadb-1",
            "nigu-core-lldap-1",
            "nigu-core-authelia-1",
            "nigu-core-wg-portal-1",
            "nigu-core-beszel-1",
            "nigu-core-dozzle-1",
            "nigu-core-dbgate-1",
        ):
            with self.subTest(service=service):
                self.assertEqual(
                    inner("inspect", "-f", "{{.State.Health.Status}}", service).stdout.strip(),
                    "healthy",
                )

    def test_mariadb_supports_native_vectors(self):
        sql = (
            "CREATE DATABASE IF NOT EXISTS vector_smoke;"
            "CREATE TABLE IF NOT EXISTS vector_smoke.items "
            "(id INT PRIMARY KEY, embedding VECTOR(512));"
            "SHOW COLUMNS FROM vector_smoke.items LIKE 'embedding';"
        )
        output = inner(
            "exec",
            "nigu-core-mariadb-1",
            "mariadb",
            "--user=root",
            "--password=local-stage3-root-only",
            "--batch",
            f"--execute={sql}",
        ).stdout
        self.assertIn("embedding", output)

    def test_tenant_user_cannot_read_other_tenant_database(self):
        denied = subprocess.run(  # noqa: S603  # synthetic local database user and container
            [
                DOCKER,
                "exec",
                "nigu-local-vps",
                "docker",
                "exec",
                "nigu-core-mariadb-1",
                "mariadb",
                "--user=test_company_a",
                "--password=local-test-company-a",
                "--batch",
                "--execute=SELECT 1 FROM test_company_b.secret_test",
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(denied.returncode, 0)

    def test_staff_routes_enforce_network_and_identity_gates(self):
        for host, expected in (
            ("auth.nigu.localhost", "200"),
            ("beszel.nigu.localhost", "302"),
            ("vpn.nigu.localhost", "301"),
            ("dbx.nigu.localhost", "403"),
            ("logs.nigu.localhost", "403"),
        ):
            with self.subTest(host=host):
                code = subprocess.run(  # noqa: S603  # fixed loopback-only staff host matrix
                    [
                        CURL,
                        "--silent",
                        "--insecure",
                        "--output",
                        "/dev/null",
                        "--write-out",
                        "%{http_code}",
                        "--resolve",
                        f"{host}:8443:127.0.0.1",
                        f"https://{host}:8443/",
                    ],
                    check=True,
                    capture_output=True,
                    text=True,
                ).stdout
                self.assertEqual(code, expected)

    def test_synthetic_staff_users_authenticate_to_lldap(self):
        address = inner(
            "inspect",
            "-f",
            '{{index .NetworkSettings.Networks "nigu-local_data" "IPAddress"}}',
            "nigu-core-lldap-1",
        ).stdout.strip()
        for username, password in (
            ("admin", "local-stage3-admin-password"),
            ("ops", "local-stage3-ops-password"),
            ("support", "local-stage3-support-password"),
        ):
            with self.subTest(username=username):
                response = subprocess.run(  # noqa: S603  # fixed synthetic LLDAP login
                    [
                        DOCKER,
                        "exec",
                        "nigu-local-vps",
                        "curl",
                        "--fail",
                        "--silent",
                        "--show-error",
                        "-H",
                        "Content-Type: application/json",
                        "-d",
                        f'{{"username":"{username}","password":"{password}"}}',
                        f"http://{address}:17170/auth/simple/login",
                    ],
                    check=True,
                    capture_output=True,
                    text=True,
                )
                self.assertIn('"token"', response.stdout)

    def test_only_traefik_publishes_a_host_port(self):
        ports = subprocess.run(  # noqa: S603  # fixed local Compose project
            [
                DOCKER,
                "exec",
                "nigu-local-vps",
                "docker",
                "compose",
                "--project-name",
                "nigu-core",
                "--file",
                "/opt/nigu-core/compose.yml",
                "ps",
                "--format",
                "json",
            ],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        published = []
        for line in ports.splitlines():
            document = json.loads(line)
            published.extend(
                publisher["PublishedPort"]
                for publisher in document.get("Publishers", [])
                if publisher.get("PublishedPort", 0)
            )
        self.assertEqual(published, [])


if __name__ == "__main__":
    unittest.main()
