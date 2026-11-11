import sys
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import route_guard


class RouteGuardTests(unittest.TestCase):
    def test_real_guard_allows_only_exclusive_dev_scope(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            subprocess.run(["git", "init", "-q", "-b", "DEV", str(root)], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(root), "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "--allow-empty", "-qm", "initial"], check=True, capture_output=True)
            guard = Path(__file__).parents[4] / "devops" / "skills" / "git-branch-guard" / "check_git_branch_guard.ps1"
            allowed = route_guard.route(root, guard, scope="fabric-data-engineering-only", work_type="feature", ticket="FIN-2060", dev_branch="DEV")
            self.assertEqual(allowed["status"], "allowed")
            blocked = route_guard.route(root, guard, scope="mixed", work_type="feature", ticket="FIN-2060")
            self.assertEqual(blocked["status"], "blocked")
            for scope in ("power-bi", "other", "unknown"):
                self.assertEqual(route_guard.route(root, guard, scope=scope, work_type="feature", ticket="FIN-2060")["status"], "blocked")
            for work_type in ("bug", "story"):
                self.assertEqual(route_guard.route(root, guard, scope="fabric-data-engineering-only", work_type=work_type, ticket="FIN-2060", dev_branch="DEV")["status"], "allowed")
            subprocess.run(["git", "-C", str(root), "checkout", "-q", "-b", "feature/FIN-2060-review"], check=True, capture_output=True)
            for scope in ("power-bi", "other", "mixed", "unknown"):
                self.assertEqual(route_guard.route(root, guard, scope=scope, work_type="story", ticket="FIN-2060")["status"], "allowed")

    def test_resolved_intake_is_passed_to_existing_guard(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            guard = root / "check_git_branch_guard.ps1"
            guard.write_text("", encoding="utf-8")
            with patch.object(route_guard.subprocess, "run", return_value=SimpleNamespace(returncode=0)) as run:
                result = route_guard.route(root, guard, scope="fabric-data-engineering-only", work_type="feature", ticket="FIN-2060", dev_branch="DEV")
            self.assertEqual(result["status"], "allowed")
            command = run.call_args.args[0]
            for pair in (("-Scope", "fabric-data-engineering-only"), ("-WorkType", "feature"), ("-Ticket", "FIN-2060"), ("-DevBranch", "DEV")):
                self.assertEqual(command[command.index(pair[0]) + 1], pair[1])

    def test_incomplete_intake_stops_before_invocation(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(route_guard.subprocess, "run") as run:
            root = Path(temp)
            guard = root / "check_git_branch_guard.ps1"
            guard.write_text("", encoding="utf-8")
            for kwargs in ({"scope": "mixed", "work_type": "unknown", "ticket": "FIN-1"}, {"scope": "fabric-data-engineering-only", "work_type": "bug", "ticket": "FIN-1"}, {"scope": "other", "work_type": "feature", "ticket": "invalid"}):
                self.assertEqual(route_guard.route(root, guard, **kwargs)["status"], "blocked")
            run.assert_not_called()
