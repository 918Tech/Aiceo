"""Regression coverage for the CLI, HTML templates and subscription startup."""
import contextlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from ai_ceo import AICEO
from emergency_info_form import generate_emergency_button, generate_emergency_info_form
from founder_welcome import get_html_welcome
from subscription_manager import SubscriptionManager


class RegressionTests(unittest.TestCase):
    def test_project_command_and_task_handler_are_separate(self):
        task_manager = Mock()
        # Do not start global workers or call external services during this test.
        with patch.dict("sys.modules", {"task_manager": SimpleNamespace(task_manager=task_manager)}):
            from main import AICEOSystem

        with TemporaryDirectory() as directory:
            with patch.object(AICEOSystem, "print_welcome"), patch.object(AICEOSystem, "load_config"):
                system = AICEOSystem()
            with patch.object(system, "save_config") as save, patch.object(
                system, "_handle_tasks_command"
            ) as handle, patch("builtins.input", side_effect=["project", "set", directory, "tasks", "exit"]), contextlib.redirect_stdout(io.StringIO()):
                system.command_loop()
            self.assertEqual(system.project_path, directory)
            save.assert_called_once()
            handle.assert_called_once()
            task_manager.stop.assert_called_once()

    def test_emergency_markup_renders_literal_js_and_css(self):
        form = generate_emergency_info_form("test-user")
        button = generate_emergency_button(True, True)
        self.assertIn("function(e) {", form)
        self.assertIn("@keyframes pulse {", button)
        self.assertIn("function(e) {", button)
        self.assertNotIn("{{", form)
        self.assertNotIn("{{", button)

    def test_emergency_markup_escapes_user_fields(self):
        form = generate_emergency_info_form(
            'bad" onclick="x', {"data": {"full_name": '"><script>test</script>'}}
        )
        self.assertIn("bad&quot; onclick=&quot;x", form)
        self.assertIn("&lt;script&gt;test&lt;/script&gt;", form)
        self.assertNotIn("<script>test</script>", form)

    def test_founder_welcome_js_renders_as_literal(self):
        with patch("founder_welcome.FounderWelcome") as mock:
            mock.return_value.should_show_welcome.return_value = True
            mock.return_value.get_founder_info.return_value = {
                "name": "Fixture", "title": "Founder", "company": "Test", "location": "Test"
            }
            page = get_html_welcome("test-user")
        self.assertIn("function dismissWelcome() {", page)
        self.assertNotIn("function dismissWelcome() {{", page)

    def test_default_tier_initialization_preserves_subscriptions(self):
        with TemporaryDirectory() as directory:
            config = Path(directory) / "config.json"
            subscriptions = {"fixture": {"status": "active"}}
            config.write_text(json.dumps({"subscription": {"active_subscriptions": subscriptions}}))
            with patch("subscription_manager.CryptoPaymentHandler"), patch(
                "subscription_manager.SmartContractIntegration"
            ), patch("subscription_manager.TokenRewardsSystem"), patch.object(
                SubscriptionManager, "_load_data"
            ):
                manager = SubscriptionManager(str(config))
            self.assertEqual(manager.active_subscriptions, subscriptions)
            self.assertTrue(manager.subscription_tiers)
            saved = json.loads(config.read_text())
            self.assertEqual(saved["subscription"]["active_subscriptions"], subscriptions)

    def test_analyzer_counts_imports_by_file(self):
        with TemporaryDirectory() as directory:
            project = Path(directory)
            (project / "a.py").write_text("import os\nfrom pathlib import Path\n")
            (project / "b.js").write_text("const a = 1;\n")
            result = AICEO(directory)._analyze_assimilated_dapp({"local_path": directory})
            self.assertEqual(result["code_stats"][".py"]["imports"], 3)
            self.assertEqual(result["code_stats"][".js"]["imports"], 0)


if __name__ == "__main__":
    unittest.main()
