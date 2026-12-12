import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.evaluation.eval_runner import run_full_evaluation


if __name__ == "__main__":
    report = run_full_evaluation()
    print(json.dumps(report, indent=2))
