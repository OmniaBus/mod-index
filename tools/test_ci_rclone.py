"""publish.yml installs the pinned rclone (tools/install_rclone.sh) and hands the CDN credentials
only to the steps that run rclone.

The apt rclone of the runners (1.60.1) asks R2 for the version it has just uploaded, which R2
answers with 501. No network: `curl`, `sudo` and `unzip` are stubs.
"""

import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "install_rclone.sh"
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))
INSTALL = "run: tools/install_rclone.sh"
RCLONE = re.compile(r"\brclone (?!version\b)[a-z]+")
SECRET = re.compile(r"\$\{\{\s*secrets\.CDN_(ACCESS_KEY_ID|SECRET_ACCESS_KEY)\s*\}\}")


def _code(text: str) -> str:
    return "".join(line for line in text.splitlines(True) if not line.lstrip().startswith("#"))


def jobs():
    for path in WORKFLOWS:
        body = _code(path.read_text(encoding="utf-8")).split("\njobs:\n", 1)[1]
        parts = re.split(r"^  ([\w-]+):\n", body, flags=re.M)
        for name, job in zip(parts[1::2], parts[2::2]):
            yield f"{path.name}:{name}", job


def steps(job: str) -> tuple[str, list[str]]:
    """(job header up to `steps:`, the steps)."""
    head, _, rest = job.partition("\n    steps:\n")
    return head, re.split(r"^      - ", rest, flags=re.M)[1:]


class PinnedRclone(unittest.TestCase):
    def test_every_job_that_uses_rclone_installs_the_pinned_one_first(self):
        users = {name: job for name, job in jobs() if RCLONE.search(job)}
        self.assertIn("publish.yml:publish", users)
        for name, job in users.items():
            self.assertIn(INSTALL, job, name)
            self.assertLess(job.index(INSTALL), RCLONE.search(job).start(), name)

    def test_no_workflow_installs_rclone_any_other_way(self):
        for path in WORKFLOWS:
            self.assertIsNone(re.search(r"(apt|apt-get|snap|brew) .*install.*\brclone\b|rclone\.org/install",
                                        path.read_text(encoding="utf-8")), path.name)

    def test_credentials_only_on_the_steps_that_run_rclone(self):
        seen = 0
        for name, job in jobs():
            head, job_steps = steps(job)
            self.assertIsNone(SECRET.search(head), f"{name}: credentials at job level")
            for step in job_steps:
                if SECRET.search(step):
                    seen += 1
                    self.assertRegex(step, RCLONE, f"{name}: credentials on a step without rclone")
                    self.assertNotIn("omnia_index.py", step, f"{name}: credentials next to package handling")
                    self.assertNotIn(INSTALL, step, name)
                elif RCLONE.search(step):
                    self.fail(f"{name}: a step runs rclone without the credentials")
        self.assertEqual(seen, 4, "list, upload archives, delete withdrawn, upload index")

    def test_no_credentials_at_workflow_level(self):
        for path in WORKFLOWS:
            top = _code(path.read_text(encoding="utf-8")).split("\njobs:\n", 1)[0]
            self.assertIsNone(SECRET.search(top), f"{path.name}: credentials in the workflow-level env")

    def test_the_bucket_is_never_created(self):
        text = (ROOT / ".github" / "workflows" / "publish.yml").read_text(encoding="utf-8")
        self.assertIn('RCLONE_CONFIG_CDN_NO_CHECK_BUCKET: "true"', text)

    def test_a_download_with_the_wrong_hash_is_not_installed(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            bin_dir = tmp / "bin"
            bin_dir.mkdir()
            called = tmp / "called"
            stubs = {
                "curl": 'while [ $# -gt 0 ]; do [ "$1" = -o ] && echo tampered > "$2"; shift; done\n',
                "unzip": f"echo unzip >> {called}\n",
                "sudo": f"echo sudo >> {called}\n",
            }
            for name, body in stubs.items():
                (bin_dir / name).write_text("#!/bin/sh\n" + body)
                (bin_dir / name).chmod(0o755)
            env = dict(os.environ, PATH=f"{bin_dir}:{os.environ['PATH']}", TMPDIR=str(tmp), LC_ALL="C")
            r = subprocess.run([str(SCRIPT)], env=env, capture_output=True, text=True, timeout=60)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("FAILED", r.stdout + r.stderr)
            self.assertFalse(called.exists(), "nothing may be unpacked or installed")


if __name__ == "__main__":
    unittest.main()
