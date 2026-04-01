import os
import json
import logging
from pathlib import Path
from dataclasses import dataclass, asdict
from typing import Optional, List, Any
from concurrent.futures import ThreadPoolExecutor

from core.paths import get_data_path, get_path
from core.logging_utils import log_scan_result, log_error, log_warning

logger = logging.getLogger(__name__)

@dataclass
class ScanConfig:
    game_path: str = ""
    scan_extensions: list = None
    text_extensions: list = None
    texture_extensions: list = None
    parallel_workers: int = 4
    max_file_size_mb: int = 500
    database_path: str = ""
    export_path: str = ""
    log_level: str = "INFO"

    def __post_init__(self):
        if self.scan_extensions is None:
            self.scan_extensions = [".bin", ".gt4x", ".pak", ".dat", ".arc"]
        if self.text_extensions is None:
            self.text_extensions = [".txt", ".json", ".str", ".csv"]
        if self.texture_extensions is None:
            self.texture_extensions = [".png", ".dds", ".tga", ".btx", ".gtx"]
        if not self.database_path:
            self.database_path = get_data_path("skill_database.json")
        if not self.export_path:
            self.export_path = get_path("output")

@dataclass
class SkillEntry:
    skill_id: str
    name: str
    file_path: str
    effect_type: Optional[str] = None
    texture_refs: list = None
    attributes: dict = None
    raw_data: dict = None
    ref_key: Any = None

    def __post_init__(self):
        if self.texture_refs is None:
            self.texture_refs = []
        if self.attributes is None:
            self.attributes = {}

class AssetScanner:
    def __init__(self, config: ScanConfig):
        self.config = config
        self.files_scanned = 0
        self.candidate_files = 0
        self.skills_found = []
        
    def scan_game_directory(self, game_path: str = None) -> List[SkillEntry]:
        target = Path(game_path or self.config.game_path)
        
        if not target.exists():
            log_warning("AssetScanner", f"Path does not exist: {target}")
            logger.error(f"Path does not exist: {target}")
            return []
            
        logger.info(f"Scanning directory: {target}")
        files = []
        
        for ext in self.config.scan_extensions + self.config.text_extensions + self.config.texture_extensions:
            try:
                files.extend(target.rglob(f"*{ext}"))
            except Exception as e:
                log_error("AssetScanner.scan_game_directory", e)
                continue
        
        self.files_scanned = len(files)
        logger.info(f"Found {self.files_scanned} relevant files")
        
        self.candidate_files = 0
        with ThreadPoolExecutor(max_workers=self.config.parallel_workers) as executor:
            results = list(executor.map(self._analyze_file, files))
        
        self.skills_found = [r for r in results if r is not None]
        self.candidate_files = len(self.skills_found)
        
        log_scan_result(str(target), self.files_scanned, len(self.skills_found))
        
        return self.skills_found
    
    def _analyze_file(self, file_path: Path) -> Optional[SkillEntry]:
        try:
            if file_path.stat().st_size > self.config.max_file_size_mb * 1024 * 1024:
                logger.warning(f"Skipping large file: {file_path}")
                return None
                
            data = self._discovery_parse(file_path)
            if data and data.get("type"):
                entry = SkillEntry(
                    skill_id=data.get("id", str(file_path)),
                    name=data.get("name", file_path.stem),
                    file_path=str(file_path),
                    effect_type=data.get("type"),
                    texture_refs=data.get("textures", []),
                    attributes=data.get("attributes", {}),
                    raw_data=data,
                    ref_key=data.get("ref_key")
                )
                return entry
                
        except Exception as e:
            logger.debug(f"Error analyzing {file_path}: {e}")
            
        return None
    
    def _discovery_parse(self, file_path: Path) -> dict:
        result = {"id": None, "name": None, "type": None, "textures": [], "attributes": {}}
        
        try:
            with open(file_path, "rb") as f:
                header = f.read(256)
                
            if file_path.suffix == ".bin":
                result = self._parse_bin_file(header, file_path)
            elif file_path.suffix == ".gt4x":
                result = self._parse_gt4x_file(header, file_path)
            elif file_path.suffix == ".json":
                result = self._parse_json_file(file_path)
            elif file_path.suffix == ".txt":
                result = self._parse_text_file(file_path)
            elif file_path.suffix.lower() in [".png", ".dds", ".tga"]:
                result = {"id": str(file_path), "name": file_path.stem, "type": "texture"}
                
        except Exception as e:
            logger.debug(f"Parse error for {file_path}: {e}")
            
        return result
    
    def _parse_bin_file(self, header: bytes, file_path: Path) -> dict:
        result = {"id": str(file_path), "name": file_path.stem, "type": "unknown", "textures": [], "ref_key": None}
        
        header_str = header[:128].decode("utf-8", errors="ignore")
        header_hex = header[:64].hex()
        
        path_lower = str(file_path).lower()
        is_skill_path = any(kw in path_lower for kw in ["skill", "technique", "shot", "dribble", "block", "kenshin"])
        
        import struct
        if len(header) >= 20:
            try:
                ref_val = struct.unpack("<i", header[16:20])[0]
                if ref_val != 0:
                    result["ref_key"] = ref_val
            except:
                pass
        
        if b"SKIL" in header or b"skill" in header or b"TECH" in header:
            result["type"] = "skill"
            
        if b"EFFECT" in header or b"effect" in header:
            result["type"] = "effect"
            
        if header_hex.startswith("47450300") or header_hex.startswith("47450301"):
            result["type"] = "gt4_texture"
            
        if is_skill_path:
            if not result["type"] or result["type"] == "unknown":
                result["type"] = "skill"
            
        return result
    
    def _parse_gt4x_file(self, header: bytes, file_path: Path) -> dict:
        result = {"id": str(file_path), "name": file_path.stem, "type": "gt4_texture", "textures": []}
        return result
    
    def _parse_json_file(self, file_path: Path) -> dict:
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                
            result = {
                "id": data.get("id") or data.get("skill_id") or str(file_path),
                "name": data.get("name") or data.get("skill_name") or file_path.stem,
                "type": data.get("type") or "json_data",
                "textures": data.get("textures", []) or data.get("texture_refs", []),
                "attributes": data.get("attributes", {})
            }
            return result
            
        except:
            return {"id": str(file_path), "name": file_path.stem, "type": "json"}
    
    def _parse_text_file(self, file_path: Path) -> dict:
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read(4096)
                
            result = {"id": str(file_path), "name": file_path.stem, "type": "text"}
            
            if "skill" in content.lower() or " técnica" in content.lower():
                result["type"] = "skill_text"
                
            return result
            
        except:
            return {"id": str(file_path), "name": file_path.stem, "type": "text"}

def load_config(config_path: str = None) -> ScanConfig:
    if config_path is None:
        config_path = get_path("config.json")
    try:
        with open(config_path, "r") as f:
            data = json.load(f)
        return ScanConfig(**data)
    except Exception as e:
        logger.warning(f"Could not load config: {e}, using defaults")
        return ScanConfig()

def scan_and_build_database(game_path: str, config: ScanConfig = None, db=None) -> tuple:
    """Returns (raw_skills, semantic_skills)"""
    if config is None:
        config = load_config()
    if game_path:
        config.game_path = game_path
        
    scanner = AssetScanner(config)
    skills = scanner.scan_game_directory(game_path)
    
    logger.info(f"Scan complete: {len(skills)} raw entries found")
    
    # Use real skill detector - parse skill_text.cfg.bin + skill_config*.cfg.bin
    from core.skill_detector import detect_real_skills
    real_skills = detect_real_skills(game_path)
    logger.info(f"Real skill detection: {len(real_skills)} resolved skills")
    
    # Save JSON backup
    Path(config.database_path).parent.mkdir(parents=True, exist_ok=True)
    with open(config.database_path, "w", encoding="utf-8") as f:
        json.dump(real_skills, f, indent=2, ensure_ascii=False)
    logger.info(f"JSON database saved to: {config.database_path}")
    
    # Insert into SQLite if database provided
    if db is not None:
        db.clear_skills()
        
        skills_for_db = []
        for s in real_skills:
            skills_for_db.append({
                "skill_id": s["skill_id"],
                "name": s["name"],
                "file_path": str(s.get("event_id", "")),
                "category": s["category"],
                "texture_refs": [],
                "attributes": {"noun_id": s.get("noun_id", 0), "matched_by": s.get("matched_by", "unknown")},
                "event_id": s.get("event_id", "")
            })
        
        db.add_skills_batch(skills_for_db)
        logger.info(f"SQLite database populated with {len(real_skills)} resolved skills")
    
    return skills, real_skills

if __name__ == "__main__":
    config = load_config()
    if config.game_path:
        raw, valid = scan_and_build_database(config.game_path, config)
        logger.info(f"Total: {len(raw)} raw, {len(valid)} valid skills")
    else:
        logger.info("No game path configured. Edit config.json to set game_path.")
