from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
CONFIG_PATH = DATA / "config.json"
COUPONS = DATA / "coupons"
MATCHES = DATA / "matches"
LEARNING = DATA / "learning"
RAG_DIR = DATA / "rag"
RAG_INDEX = RAG_DIR / "index.json"
RAG_VECTORS = RAG_DIR / "vectors.npz"
USAGE_DIR = DATA / "usage"
USAGE_SUMMARY = USAGE_DIR / "summary.json"
PLAYBOOK = LEARNING / "playbook.json"
LEDGER = LEARNING / "ledger.json"
CALIBRATION = LEARNING / "calibration.json"
TEAMS = LEARNING / "teams.json"
TRAIN_RUNS = LEARNING / "train_runs"
SCHEMA_DIR = ROOT / "schemas"
