"""The path from a push to a deploy: freshness gate and workflow triggers."""
import ast
import contextlib
import io
import re
import shutil
import tempfile
import unittest
from pathlib import Path

import deploy_gate

REPO = Path(__file__).resolve().parent.parent
WORKFLOWS = REPO / ".github/workflows"


def local_imports(*names):
    """Every script the given scripts import, directly or not."""
    seen, todo = set(), list(names)
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        for node in ast.walk(ast.parse((REPO / f"scripts/{name}.py").read_text(encoding="utf-8"))):
            found = ([a.name for a in node.names] if isinstance(node, ast.Import)
                     else [node.module] if isinstance(node, ast.ImportFrom) else [])
            todo += [m for m in found if m and (REPO / f"scripts/{m}.py").is_file()]
    return seen


class DeployGateTest(unittest.TestCase):
    def gate(self, root):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(deploy_gate.main(["--root", str(root)]), 0)
        return out.getvalue()

    def test_new_recording_waits_for_its_analysis(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            shutil.copytree(REPO / "data", root / "data")
            before = self.gate(root)
            path = next(p for p in sorted(root.glob("data/*/matches/*/rallies.csv"))
                        if (p.parent / "statistics.json").is_file())
            path.write_bytes(path.read_bytes() + b"\n")
            self.assertEqual(self.gate(root), "stale=true\n")
            self.assertIn(before, ("stale=false\n", "stale=true\n"))  # a recording PR is stale until it is merged


class WorkflowTest(unittest.TestCase):
    def test_every_script_of_the_build_starts_a_deploy(self):
        # recordings.yml counts too: pages.yml follows it through workflow_run.
        triggers = (WORKFLOWS / "pages.yml").read_text() + (WORKFLOWS / "recordings.yml").read_text()
        for name in sorted(local_imports("site_model", "check_site", "deploy_gate")):
            self.assertIn(f"'scripts/{name}.py'", triggers, f"{name}.py is used by the site build")

    def test_raw_data_never_starts_a_deploy_directly(self):
        self.assertNotIn("- 'data/", (WORKFLOWS / "pages.yml").read_text())

    def test_only_actions_made_by_github(self):
        # The repository allows no others. One of them stops the whole workflow before any job starts.
        for path in sorted(WORKFLOWS.glob("*.yml")):
            for action in re.findall(r"uses: *(\S+)", path.read_text()):
                self.assertRegex(action, r"^(actions|github)/", path.name)

    def test_ci_and_pages_run_the_same_build_and_checks(self):
        for name in ("ci.yml", "pages.yml"):
            text = (WORKFLOWS / name).read_text()
            build, check = (text.index(f"run: {c}") for c in ("npm run build --prefix website", "python3 scripts/check_site.py"))
            self.assertLess(build, check)
        # Both sites are published from the build that passed the check.
        for upload in ("uses: actions/upload-pages-artifact", "uses: actions/upload-artifact"):
            self.assertLess(check, text.index(upload))
        self.assertLess(text.index("uses: actions/download-artifact"), text.index("pages deploy _site"))

    def test_github_pages_gets_the_public_site_only(self):
        text = (WORKFLOWS / "pages.yml").read_text()
        uploads = re.findall(r"uses: (actions/upload-[\w-]+)@.*?path: (\S+)", text, re.S)
        self.assertEqual(uploads, [("actions/upload-pages-artifact", "_site_public"), ("actions/upload-artifact", "_site")])
        self.assertIn("pages deploy _site --", text)


if __name__ == "__main__":
    unittest.main()
