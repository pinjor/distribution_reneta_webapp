"""Print failing tests from a JUnit XML file as GitHub Actions error annotations (shown on the run page).

    python scripts/ci/junit_annotations.py test-results/backend-junit.xml
"""
import sys
import xml.etree.ElementTree as ET

path = sys.argv[1] if len(sys.argv) > 1 else "test-results/backend-junit.xml"
root = ET.parse(path).getroot()
shown = 0
for case in root.iter("testcase"):
    for problem in list(case.findall("failure")) + list(case.findall("error")):
        message = " ".join((problem.get("message") or problem.text or "").split())[:400]
        print(f"::error title={case.get('classname')}.{case.get('name')}::{message}")
        shown += 1
    if shown >= 25:
        break
print(f"{shown} failing test(s) reported")
