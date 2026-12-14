"""Frontend precision-editor regressions (Node is optional)."""
import json
import os
import shutil
import subprocess
import unittest


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_JS = os.path.join(ROOT, "mihome_pc", "static", "app.js")
NODE = shutil.which("node.cmd") or shutil.which("node.exe") or shutil.which("node")


@unittest.skipUnless(NODE, "node not available")
class FrontendPrecisionCase(unittest.TestCase):
    def test_blank_display_is_invalid_but_numbers_still_normalise(self):
        with open(APP_JS, encoding="utf-8") as handle:
            source = handle.read()
        start = source.index("  function normalizeDisplay(spec, display) {")
        end = source.index("\n  function buildPrecisionEditor", start)
        function_source = source[start:end]
        script = """
const source = %s;
eval(source);
const spec = {min: 16, max: 31, step: 0.5};
const cases = [
  [null, null], [undefined, null], ["", null], ["   ", null],
  ["20.2", 20], ["15", 16], ["32", 31], ["20.5", 20.5]
];
for (const [input, expected] of cases) {
  const actual = normalizeDisplay(spec, input);
  if (actual !== expected) {
    throw new Error(JSON.stringify({input, expected, actual}));
  }
}
""" % json.dumps(function_source, ensure_ascii=False)
        result = subprocess.run(
            [NODE, "-e", script], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)


if __name__ == "__main__":
    unittest.main()
