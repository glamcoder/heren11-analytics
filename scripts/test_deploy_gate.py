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
            self.assertIn(before, ("stale=false\n", "stale=true\n"))


class WorkflowTest(unittest.TestCase):
    def test_pages_public_only_triggers_actions_and_compose_guards(self):
        pages = (WORKFLOWS / "pages.yml").read_text()
        triggers = pages + (WORKFLOWS / "recordings.yml").read_text()
        for name in sorted(local_imports("site_model", "check_site", "deploy_gate")):
            self.assertIn(f"'scripts/{name}.py'", triggers, f"{name}.py is used by the site build")
        self.assertNotIn("- 'data/", pages)
        for path in sorted(WORKFLOWS.glob("*.yml")):
            for action in re.findall(r"uses: *(\S+)", path.read_text()):
                self.assertRegex(action, r"^(actions|github)/", path.name)
        uploads = re.findall(r"uses: (actions/upload-[\w-]+)@.*?path: (\S+)", pages, re.S)
        self.assertEqual(uploads, [("actions/upload-pages-artifact", "_site_public"), ("actions/upload-artifact", "_site")])
        self.assertIn("pages deploy _site --", pages)

        compose = (REPO / "apps/deploy/compose.yaml").read_text(encoding="utf-8")
        self.assertIn("depends_on: [tagger, roster]", compose)
        self.assertNotIn("ports:", compose)
        self.assertIn("ROSTER_WRITERS: ${ROSTER_WRITERS:-}", compose)


if __name__ == "__main__":
    unittest.main()
