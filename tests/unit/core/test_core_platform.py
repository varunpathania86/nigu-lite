import base64
import json
import unittest
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader, StrictUndefined
from markupsafe import Markup

from scripts.ci.catalog import build_catalog

ROOT = Path(__file__).resolve().parents[3]
ROLE = ROOT / "core/ansible/roles/platform"
TEMPLATES = ROLE / "templates"


class CoreTemplateTests(unittest.TestCase):
    def setUp(self):
        self.values = yaml.safe_load((ROOT / "local/ansible/group_vars/local.yml").read_text(encoding="utf-8"))
        self.environment = Environment(
            loader=FileSystemLoader(TEMPLATES),
            undefined=StrictUndefined,
            autoescape=True,
        )
        self.environment.filters["b64decode"] = lambda value: base64.b64decode(value).decode()
        self.render_values = {
            **self.values,
            "core_oidc_private_key": {"content": base64.b64encode(b"test-key").decode()},
        }

    def test_core_services_are_pinned_limited_and_healthy(self):
        rendered = self.environment.get_template("compose.yml.j2").render(**self.render_values)
        document = yaml.safe_load(rendered)
        services = document["services"]
        expected = {
            "mariadb",
            "lldap",
            "authelia",
            "wg-portal",
            "beszel",
            "dozzle",
            "dbgate",
        }
        self.assertEqual(set(services), expected)
        for service in services.values():
            self.assertIn("@sha256:", service["image"])
            self.assertIn("healthcheck", service)
            self.assertIn("mem_limit", service)
            self.assertIn("cpus", service)
            self.assertNotIn("ports", service)

    def test_staff_routes_keep_required_protection_order(self):
        rendered = self.environment.get_template("staff-routes.yml.j2").render(**self.render_values)
        document = yaml.safe_load(rendered)
        for route in ("dbx", "logs"):
            self.assertEqual(
                document["http"]["routers"][route]["middlewares"],
                ["vpn-only", "authelia", "dbx-trusted-auth", "secure-headers"],
            )
        self.assertEqual(document["http"]["routers"]["vpn"]["middlewares"], ["secure-headers"])
        self.assertEqual(
            document["http"]["middlewares"]["vpn-only"]["ipAllowList"]["sourceRange"],
            ["10.10.0.0/24"],
        )
        self.assertNotIn("ports", document)

    def test_tenant_databases_have_separate_users(self):
        rendered = self.environment.get_template("init-tenants.sql.j2").render(**self.render_values)
        self.assertIn("CREATE DATABASE IF NOT EXISTS `test_company_a`", rendered)
        self.assertIn(
            "GRANT ALL PRIVILEGES ON `test_company_b`.* TO 'test_company_b'@'%'",
            rendered,
        )

    def test_authelia_default_denies_and_limits_oidc_groups(self):
        rendered = self.environment.get_template("authelia.yml.j2").render(**self.render_values)
        document = yaml.safe_load(rendered)
        self.assertEqual(document["access_control"]["default_policy"], "deny")
        policy = document["identity_providers"]["oidc"]["authorization_policies"]["vpn_admin_ops"]
        self.assertEqual(policy["rules"][0]["subject"], ["group:admin", "group:ops"])
        self.assertNotIn("group:support", policy["rules"][0]["subject"])

    def test_image_pins_match_versions_file(self):
        pins = yaml.safe_load((ROOT / "versions.yml").read_text(encoding="utf-8"))["images"]
        image_variables = {
            "mariadb": "mariadb_image",
            "lldap": "lldap_image",
            "authelia": "authelia_image",
            "wg_portal": "wg_portal_image",
            "beszel": "beszel_image",
            "dozzle": "dozzle_image",
            "dbgate": "dbgate_image",
            "restic": "restic_image",
        }
        for image, variable in image_variables.items():
            self.assertTrue(self.values[variable].endswith(pins[image]["digest"]))


class CoreCatalogTests(unittest.TestCase):
    def test_core_roles_are_catalogued(self):
        modules = {module["id"] for module in build_catalog(ROOT)["modules"]}
        self.assertIn("role-core-platform", modules)
        self.assertIn("role-core-cloudflare", modules)

    def test_cloudflare_render_is_check_only(self):
        values = yaml.safe_load((ROOT / "local/ansible/group_vars/local.yml").read_text(encoding="utf-8"))
        environment = Environment(
            loader=FileSystemLoader(ROOT / "core/ansible/roles/cloudflare/templates"),
            undefined=StrictUndefined,
            autoescape=True,
        )
        environment.filters["to_json"] = lambda value: Markup(  # noqa: S704  # fixed offline JSON values
            json.dumps(value)
        )
        rendered = environment.get_template("plan.json.j2").render(**values)
        plan = json.loads(rendered)
        self.assertEqual(plan["mode"], "check-only")
        self.assertFalse(next(record for record in plan["records"] if record["name"].startswith("vpn"))["proxied"])

    def test_host_network_changes_are_tagged_for_local_skip(self):
        tasks = yaml.safe_load((ROLE / "tasks/main.yml").read_text(encoding="utf-8"))
        for task in tasks[:4]:
            self.assertIn("host_kernel", task.get("tags", []))

    def test_staff_groups_match_access_policy(self):
        values = yaml.safe_load((ROOT / "local/ansible/group_vars/local.yml").read_text(encoding="utf-8"))
        self.assertEqual(values["core_staff_groups"], ["admin", "ops", "support"])
        memberships = {user["id"]: user["groups"] for user in values["core_staff_users"]}
        self.assertEqual(memberships, {"admin": ["admin"], "ops": ["ops"], "support": ["support"]})


if __name__ == "__main__":
    unittest.main()
