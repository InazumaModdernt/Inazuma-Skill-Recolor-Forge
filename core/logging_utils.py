import os
import logging
from pathlib import Path
from datetime import datetime
from core.paths import get_logs_path, PROJECT_ROOT

LOG_FILE = get_logs_path("runtime.log")

def setup_logging(level: int = logging.INFO):
    Path(LOG_FILE).parent.mkdir(parents=True, exist_ok=True)
    
    logging.basicConfig(
        level=level,
        format='[%(asctime)s] [%(levelname)s] %(message)s',
        handlers=[
            logging.FileHandler(LOG_FILE, encoding="utf-8"),
            logging.StreamHandler()
        ]
    )
    
    return logging.getLogger(__name__)

def log_scan_result(game_path: str, files_scanned: int, skills_found: int):
    logger = logging.getLogger(__name__)
    logger.info(f"SCAN RESULT | Path: {game_path} | Files: {files_scanned} | Skills: {skills_found}")

def log_database_write(operation: str, details: str = ""):
    logger = logging.getLogger(__name__)
    logger.info(f"DATABASE | {operation} | {details}")

def log_error(context: str, error: Exception):
    logger = logging.getLogger(__name__)
    logger.error(f"ERROR in {context}: {type(error).__name__}: {error}")

def log_warning(context: str, message: str):
    logger = logging.getLogger(__name__)
    logger.warning(f"WARNING in {context}: {message}")

def get_logger(name: str = __name__):
    return logging.getLogger(name)
