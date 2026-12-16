import json
import shutil
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path

from scripts.ci.catalog import catalog
from scripts.ci.lock import build_lock
from scripts.ci.package import MAX_PACKAGE_BYTES, package_tenant
from scripts.ci.pages import report_directory, write_index
from scripts.ci.plan import plan
from scripts.ci.report import final_status, html_report, markdown_report
from scripts.ci.retention import retention_plan
from scripts.ci.review_summary import findings, markdown
from scripts.ci.sbom_html import components
from scripts.ci.sbom_html import render as render_sbom
from scripts.ci.snapshot import create_snapshot
from scripts.manifests.validator import validate

ROOT = Path(__file__).resolve().parents[3]
GIT = shutil.which("git")
if GIT is None:
    raise RuntimeError("git executable is required")


class ManifestTests(unittest.TestCase):
    def test_repository_manifests_are_valid(self):
        self.assertEqual(validate(ROOT), [])

    def test_catalog_contains_test_tenants(self):
        result = catalog(ROOT)
        ids = {module["id"] for module in result["modules"]}
        self.assertTrue(result["valid"])
        self.assertIn("tenant-erp-test-company-a", ids)
        self.assertIn("tenant-edu-test-school-b", ids)


class PlanTests(unittest.TestCase):
    def test_docs_only_plan_has_no_modules(self):
        result = plan(catalog(ROOT), ["docs/developer/getting-started.md"])
        self.assertFalse(result["any"])
        self.assertEqual(result["modules"], [])

    def test_tenant_path_selects_only_that_package(self):
        path = "tests/tenants/erp/test-company-a/assets/logo.svg"
        result = plan(catalog(ROOT), [path])
        self.assertEqual([item["id"] for item in result["modules"]], ["tenant-erp-test-company-a"])

    def test_manual_all_selects_every_module(self):
        expected = catalog(ROOT)["modules"]
        result = plan(catalog(ROOT), [], "all")
        self.assertEqual(result["modules"], expected)


class PackageTests(unittest.TestCase):
    def test_tenant_package_is_deterministic_and_allow_listed(self):
        tenant = ROOT / "tests/tenants/erp/test-company-a"
        with tempfile.TemporaryDirectory() as temporary:
            first = Path(temporary) / "first.tar.gz"
            second = Path(temporary) / "second.tar.gz"
            one = package_tenant(tenant, first)
            two = package_tenant(tenant, second)
            self.assertEqual(one["sha256"], two["sha256"])
            self.assertLess(one["size_bytes"], MAX_PACKAGE_BYTES)
            with tarfile.open(first) as archive:
                names = archive.getnames()
            self.assertNotIn("vault.yml", names)
            self.assertIn("tenant.yml", names)

    def test_package_rejects_non_allow_listed_file(self):
        source = ROOT / "tests/tenants/edu/test-school-a"
        with tempfile.TemporaryDirectory() as temporary:
            tenant = Path(temporary) / "tenant"
            shutil.copytree(source, tenant)
            (tenant / "unexpected.txt").write_text("do not package", encoding="utf-8")
            with self.assertRaises(ValueError):
                package_tenant(tenant, Path(temporary) / "tenant.tar.gz")


class SnapshotTests(unittest.TestCase):
    def test_commit_staged_and_worktree_trees_differ(self):
        with tempfile.TemporaryDirectory() as temporary:
            repo = Path(temporary)
            subprocess.run([GIT, "init", "-q"], cwd=repo, check=True)  # noqa: S603
            subprocess.run(  # noqa: S603  # isolated test repository
                [GIT, "config", "user.email", "ci@example.invalid"], cwd=repo, check=True
            )
            subprocess.run([GIT, "config", "user.name", "CI"], cwd=repo, check=True)  # noqa: S603
            tracked = repo / "tracked.txt"
            tracked.write_text("committed\n", encoding="utf-8")
            subprocess.run([GIT, "add", "."], cwd=repo, check=True)  # noqa: S603
            subprocess.run([GIT, "commit", "-qm", "Initial"], cwd=repo, check=True)  # noqa: S603
            tracked.write_text("staged\n", encoding="utf-8")
            subprocess.run([GIT, "add", "tracked.txt"], cwd=repo, check=True)  # noqa: S603
            tracked.write_text("unstaged\n", encoding="utf-8")
            (repo / "untracked.txt").write_text("worktree\n", encoding="utf-8")

            objects_before = sorted((repo / ".git/objects").rglob("*"))
            commit = create_snapshot(repo, "commit", repo / "commit.tar")["tree"]
            staged = create_snapshot(repo, "staged", repo / "staged.tar")["tree"]
            worktree = create_snapshot(repo, "worktree", repo / "worktree.tar")["tree"]
            self.assertEqual(sorted((repo / ".git/objects").rglob("*")), objects_before)
            self.assertNotEqual(commit, staged)
            self.assertNotEqual(staged, worktree)
            staged_paths = subprocess.run(  # noqa: S603  # isolated test repository
                [GIT, "diff", "--cached", "--name-only"],
                cwd=repo,
                check=True,
                text=True,
                capture_output=True,
            ).stdout.strip()
            self.assertEqual(staged_paths, "tracked.txt")


class ReportTests(unittest.TestCase):
    def test_report_records_failures_and_is_self_contained(self):
        fragments = [
            {"job": "lint", "status": "success", "duration_seconds": 2},
            {"job": "scan", "status": "failure", "duration_seconds": 3},
        ]
        markdown = markdown_report("Build", fragments)
        self.assertEqual(final_status(fragments), "failure")
        self.assertIn("**Final status:** failure", markdown)
        self.assertIn("<style>", html_report("Build", markdown))
        self.assertNotIn("https://", html_report("Build", markdown))

    def test_review_summary_reports_clean_tools(self):
        with tempfile.TemporaryDirectory() as temporary:
            clean = Path(temporary) / "clean.sarif"
            clean.write_text(json.dumps({"runs": [{"results": []}]}), encoding="utf-8")
            summary = markdown(findings(clean), findings(clean), "https://github.invalid/run/1")
        self.assertEqual(summary.count("No findings"), 2)
        self.assertIn("<!-- nigu-reviewdog-summary -->", summary)
        self.assertIn("https://github.invalid/run/1", summary)

    def test_review_summary_counts_sarif_levels(self):
        with tempfile.TemporaryDirectory() as temporary:
            sarif = Path(temporary) / "results.sarif"
            sarif.write_text(
                json.dumps(
                    {
                        "runs": [
                            {
                                "results": [
                                    {"level": "warning"},
                                    {"level": "error"},
                                    {"level": "warning"},
                                ]
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            self.assertEqual(findings(sarif), {"warning": 2, "error": 1})


class LockTests(unittest.TestCase):
    def test_lock_rejects_unverified_signatures(self):
        artifact = {
            "kind": "image",
            "name": "fixture",
            "digest": "sha256:1234",
            "signature": {"verified": False},
            "sbom": "fixture.cdx.json",
        }
        with self.assertRaises(ValueError):
            build_lock("vps-01", "commit", [artifact])

    def test_lock_accepts_verified_digest(self):
        artifact = {
            "kind": "tenant",
            "name": "test-company-a",
            "digest": "sha256:1234",
            "signature": {"verified": True},
            "sbom": "package.json",
        }
        lock = build_lock("vps-01", "commit", [artifact])
        self.assertEqual(lock["artifacts"], [artifact])


class RetentionTests(unittest.TestCase):
    def test_retention_preserves_recent_and_versioned_artifacts(self):
        metadata = [
            {"package": "app", "digest": "sha256:1", "created_at": "2026-01-01", "tags": ["sha-1"]},
            {"package": "app", "digest": "sha256:2", "created_at": "2026-01-02", "tags": ["sha-2"]},
            {
                "package": "app",
                "digest": "sha256:3",
                "created_at": "2025-01-01",
                "tags": ["sha-3", "v1.0.0"],
            },
        ]
        result = retention_plan(metadata, keep=1)
        self.assertEqual({item["digest"] for item in result["retain"]}, {"sha256:2", "sha256:3"})
        self.assertEqual([item["digest"] for item in result["candidates"]], ["sha256:1"])


class PagesTests(unittest.TestCase):
    def test_only_main_and_tags_are_publishable(self):
        self.assertEqual(report_directory("refs/heads/main", "main"), "main")
        self.assertEqual(report_directory("refs/tags/v1.2.3", "v1.2.3"), "tags/v1.2.3")
        with self.assertRaises(ValueError):
            report_directory("refs/heads/feature/test", "feature/test")

    def test_landing_page_links_to_all_reports(self):
        with tempfile.TemporaryDirectory() as temporary:
            public = Path(temporary) / "public"
            write_index(public)
            page = (public / "index.html").read_text(encoding="utf-8")
            self.assertIn("allure/", page)
            self.assertIn("sbom/", page)
            self.assertIn("security/", page)

    def test_sbom_explorer_lists_packages_without_vulnerabilities(self):
        document = {
            "components": [
                {
                    "type": "library",
                    "group": "example",
                    "name": "demo",
                    "version": "1.2.3",
                    "purl": "pkg:pypi/example/demo@1.2.3",
                    "licenses": [{"license": {"id": "Apache-2.0"}}],
                }
            ]
        }
        self.assertEqual(components(document)[0]["licenses"], "Apache-2.0")
        page = render_sbom(document)
        self.assertIn("demo", page)
        self.assertIn("sbom.cdx.json", page)


class ScanContractTests(unittest.TestCase):
    """Every Trivy filesystem scan must skip the git metadata and the ephemeral cache.

    The `.cache/` tree holds auto-generated, gitignored local-simulator SSH keys and
    transient Build Container run dirs; Trivy's `fs` scanner ignores `.gitignore`, so
    skipping it is explicit to keep secret scans focused on committed source.
    Trivy's `--skip-dirs` is a multi-value flag, so each value uses `=` syntax to
    avoid consuming the positional scan target.
    """

    def _assert_scan_contract(self, text: str) -> None:
        tokens = text.replace("\\\n", " ").split()
        for required in ("--skip-dirs=.git", "--skip-dirs=.cache"):
            self.assertIn(required, tokens, f"missing {required} in scan directives")

    def test_pre_commit_trivy_secret_skips_cache(self):
        self._assert_scan_contract((ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8"))

    def test_makefile_trivy_scans_skip_cache(self):
        self._assert_scan_contract((ROOT / "Makefile").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
