import os
import logging
from pathlib import Path
from core.paths import PROJECT_ROOT, get_path

logger = logging.getLogger(__name__)

def is_path_safe(path: str) -> bool:
    abs_path = os.path.abspath(path)
    proj_root = os.path.abspath(PROJECT_ROOT)
    
    if os.path.isabs(abs_path):
        norm_abs = os.path.normpath(abs_path)
        norm_root = os.path.normpath(proj_root)
        if not norm_abs.startswith(norm_root):
            return False
    
    return True

def safe_write(relative_path: str, data, mode: str = "w") -> bool:
    safe_path = get_path(relative_path)
    
    if not is_path_safe(safe_path):
        logger.error(f"Blocked unsafe write attempt: {safe_path}")
        return False
    
    try:
        Path(safe_path).parent.mkdir(parents=True, exist_ok=True)
        
        if isinstance(data, (dict, list)):
            import json
            with open(safe_path, mode, encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        else:
            with open(safe_path, mode, encoding="utf-8") as f:
                f.write(data)
                
        logger.info(f"Safe write completed: {safe_path}")
        return True
        
    except Exception as e:
        logger.error(f"Write failed for {safe_path}: {e}")
        return False

def safe_read(relative_path: str, mode: str = "r") -> str:
    safe_path = get_path(relative_path)
    
    if not is_path_safe(safe_path):
        logger.error(f"Blocked unsafe read attempt: {safe_path}")
        return None
    
    try:
        with open(safe_path, mode, encoding="utf-8") as f:
            return f.read()
    except Exception as e:
        logger.error(f"Read failed for {safe_path}: {e}")
        return None
