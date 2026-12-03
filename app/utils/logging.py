import logging
from pathlib import Path


def setup_logging() -> logging.Logger:
    Path("logs").mkdir(exist_ok=True)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        handlers=[logging.StreamHandler(), logging.FileHandler("logs/xau_scalelab.log", encoding="utf-8")],
    )
    return logging.getLogger("xau_scalelab")
