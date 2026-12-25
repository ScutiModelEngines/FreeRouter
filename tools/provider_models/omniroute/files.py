from pathlib import Path

ROOT = Path(__file__).resolve().parents[3] / "providers" / "omniroute"
ANALYSIS = ROOT / ".analysis"
CSV_PATH = ANALYSIS / "_omniroute_models.csv"
TEST_PATH = ANALYSIS / "_omniroute_tests.csv"
SOURCES_PATH = ANALYSIS / "_omniroute_sources.csv"
RELIABILITY_PATH = ANALYSIS / "_omniroute_reliability.csv"
