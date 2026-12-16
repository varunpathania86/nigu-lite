import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
ACT_SH = REPO / "scripts/act/act.sh"

DOCKER_STUB = """#!/usr/bin/env bash
printf '%s\\n' "$*" >> "$DOCKER_LOG"
if [[ -f "$PROBE" ]]; then
    echo "probe=present" >> "$DOCKER_LOG"
else
    echo "probe=absent" >> "$DOCKER_LOG"
fi
exit 0
"""

MISE_STUB = """#!/usr/bin/env bash
exit 0
"""


class ActReportCleanupTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.work = Path(self._tmp.name)
        self.bin = self.work / "bin"
        self.bin.mkdir()
        (self.bin / "docker").write_text(DOCKER_STUB)
        (self.bin / "mise").write_text(MISE_STUB)
        (self.bin / "docker").chmod(0o755)
        (self.bin / "mise").chmod(0o755)
        act_dir = self.work / "scripts" / "act"
        act_dir.mkdir(parents=True)
        shutil.copy(ACT_SH, act_dir / "act.sh")
        self.report = self.work / "report"
        self.report.mkdir()
        self.probe = self.report / "stale.txt"
        self.probe.write_text("stale\n", encoding="utf-8")
        self.docker_log = self.work / "docker.log"

    def tearDown(self):
        self._tmp.cleanup()

    def run_act(self):
        env = {
            **os.environ,
            "PATH": f"{self.bin}{os.pathsep}{os.environ.get('PATH', '')}",
            "PROBE": str(self.probe),
            "DOCKER_LOG": str(self.docker_log),
        }
        bash = shutil.which("bash")
        return subprocess.run(  # noqa: S603
            [bash, str(self.work / "scripts" / "act" / "act.sh")],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_chowns_report_dir_before_find_cleanup(self):
        result = self.run_act()
        self.assertEqual(result.returncode, 0, result.stderr)
        log = self.docker_log.read_text() if self.docker_log.exists() else ""
        # The chown of the report dir runs before the find deletes the probe.
        self.assertIn("probe=present", log, log)
        self.assertIn(f"{self.report}:/output", log, log)
        # The find cleanup still removes stale outputs.
        self.assertFalse(self.probe.exists(), "find -delete must remove stale outputs")

    def test_absent_report_dir_skips_cleanup(self):
        self.probe.unlink()
        self.report.rmdir()
        result = self.run_act()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.docker_log.exists(), "no docker calls expected")


if __name__ == "__main__":
    unittest.main()
