"""Makes the data, cleans it, analyses it, checks it against the answers and writes the report."""
import subprocess
import sys

for step in ("make_data.py", "clean.py", "analyse.py", "check.py", "build_report.py"):
    print(f"\n{step}")
    subprocess.run([sys.executable, step], check=True)
