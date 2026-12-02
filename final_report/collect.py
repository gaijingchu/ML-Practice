"""Copy the numbers, table rows and photos that the analyses write into this folder, so the report compiles on its own.

Run the analyses first (see the repository README), then:  python collect.py && pdflatex final_report && pdflatex final_report
"""
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
COPY = {
    "report_ml/generated/numbers.tex": "generated/ml_numbers.tex",
    "report_ml/generated/scorecard_rows.tex": "generated/ml_scorecard_rows.tex",
    "report_field/generated/numbers.tex": "generated/field_numbers.tex",
    "report_field/generated/selection_rows.tex": "generated/field_selection_rows.tex",
    "report_field/generated/comparison_rows.tex": "generated/field_comparison_rows.tex",
    "report_field/generated/scenario_rows.tex": "generated/field_scenario_rows.tex",
    "report_field/generated/pilot_head.tex": "generated/field_pilot_head.tex",
    "report_field/generated/pilot_rows.tex": "generated/field_pilot_rows.tex",
    "report_field/figures/pilot_fish_curry.jpg": "figures/pilot_fish_curry.jpg",
    "report_field/figures/pilot_general_tso.jpg": "figures/pilot_general_tso.jpg",
}
for src, dst in COPY.items():
    (HERE / dst).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / src, HERE / dst)
print(f"copied {len(COPY)} files")
