import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
CHECK = ROOT / "agent-plugins/skills/code-review/scripts/select_review_model.py"


def entry(slug, visibility="list", upgrade=None):
    return {"slug": slug, "visibility": visibility, "upgrade": upgrade}


class ModelCatalogNotices(unittest.TestCase):
    def run_catalog(self, models):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "catalog.json"
            path.write_text(json.dumps({"models": models}), encoding="utf-8-sig")
            return subprocess.run([sys.executable, str(CHECK), "--check-catalog", "--catalog", str(path)],
                                  capture_output=True, text=True)

    def test_numeric_generations_and_explicit_upgrades_only_alert_on_visible_candidates(self):
        models = [entry("gpt-6.2-sol", "hide", {"model": "renamed-successor"}),
                  entry("renamed-successor"), entry("renamed-successor"),
                  entry("gpt-6.10-astra"), entry("gpt-6.2-terra"), entry("gpt-7"),
                  entry("gpt-6.2-pro"), entry("gpt-6.2-astra-pro"), entry("gpt-6.1-pro"), entry("gpt-7-mini"),
                  entry("gpt-6.1-astra"), entry("gpt-9-sol", "hide"),
                  entry("gpt-6-luna", upgrade={"model": "unlisted-successor"})]
        result = self.run_catalog(models)
        self.assertEqual(result.returncode, 0, result.stderr)
        candidates = json.loads(result.stdout)["candidates"]
        self.assertEqual([x["model"] for x in candidates],
                         ["gpt-6.10-astra", "gpt-6.2-astra-pro", "gpt-6.2-pro",
                          "gpt-6.2-terra", "gpt-7", "renamed-successor"])
        self.assertIn("gpt-6.2-sol", candidates[-1]["reason"])

    def test_published_cohort_needs_no_notice(self):
        study = ROOT / "docs/experiments/compare-skill-models"
        tested = {json.loads(p.read_bytes())["model"] for p in study.glob("*/K7.json")}
        result = self.run_catalog([entry(model) for model in tested])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {"candidates": []})

    def test_invalid_or_empty_catalog_is_distinct_from_no_new_models(self):
        for models in ([], [{"slug": "gpt-7"}], [entry("gpt-7", "hide")]):
            with self.subTest(models=models):
                result = self.run_catalog(models)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")

    def test_normal_review_route_advertises_the_successor_and_keeps_tested_default(self):
        result = subprocess.run([sys.executable, str(CHECK), "--level", "balanced", "--available",
                                 "gpt-6.1-sol", "gpt-7-astra"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        route = json.loads(result.stdout)
        self.assertEqual((route["model"], route["effort"]), ("gpt-6.1-sol", "medium"))
        self.assertEqual([c["model"] for c in route["candidates"]], ["gpt-7-astra"])
