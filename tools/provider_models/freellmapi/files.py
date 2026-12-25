from pathlib import Path

ROOT = Path(__file__).resolve().parents[3] / "providers" / "freellmapi"
ANALYSIS = ROOT / ".analysis"
BACKUP_DIR = ANALYSIS / "backups"
CSV_PATH = ANALYSIS / "_models.csv"
TEST_PATH = ANALYSIS / "_models_tests.csv"
SOURCES_PATH = ANALYSIS / "_models_sources.csv"
RETRY_PATH = ANALYSIS / "_models_retry.csv"  # switched on only for the running test
RELIABILITY_PATH = ANALYSIS / "_models_reliability.csv"
