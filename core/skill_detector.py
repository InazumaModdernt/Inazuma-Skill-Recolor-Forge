import json
import logging
import struct
import re
import os
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

@dataclass
class SkillEntry:
    skill_id: int
    event_id: int
    category: str
    name: str
    text_index: int
    matched_by: str
    raw_category: int = 0
    string_ptr: int = 0

class MasterSkillDetector:
    """Use ONLY skill_config_5.00.07.00.cfg.bin as master skill table"""
    
    def __init__(self):
        self._text_strings = []
        self._config_entries = []
        self._language_used = None
        self._config_used = None
        self._stats = {
            "text_entries": 0,
            "config_entries": 0,
            "final_skills": 0,
            "fallback_used": False
        }
    
    def find_and_parse(self, game_path: str) -> List[SkillEntry]:
        """Main entry point - find master config and text file"""
        game_dir = Path(game_path)
        if not game_dir.exists():
            logger.error(f"Game path does not exist: {game_path}")
            return []
        
        text_path = self._find_text_file(game_dir)
        if not text_path:
            logger.warning("skill_text.cfg.bin NOT FOUND in data/common/text/")
            return []
        
        config_path = self._find_master_config(game_dir)
        if not config_path:
            logger.warning("skill_config_5.00.07.00.cfg.bin NOT FOUND")
            return []
        
        self._extract_strings(text_path)
        
        self._parse_master_config(config_path)
        
        skills = self._map_by_text_index_or_ptr()
        
        skills = self._filter_valid_skills(skills)
        
        final_skills = self._deduplicate_by_name(skills)
        
        logger.info(f"[INFO] Master config: {self._config_used}")
        logger.info(f"[INFO] Text language: {self._language_used}")
        logger.info(f"[INFO] Text entries: {self._stats['text_entries']}")
        logger.info(f"[INFO] Config entries: {self._stats['config_entries']}")
        logger.info(f"[INFO] Final skills: {len(final_skills)}")
        
        by_cat = {}
        for s in final_skills:
            by_cat[s.category] = by_cat.get(s.category, 0) + 1
        logger.info(f"[INFO] Categories: {by_cat}")
        
        return final_skills
    
    def _find_text_file(self, game_dir: Path) -> Optional[Path]:
        """STEP 2: Use data/common/text/es/skill_text.cfg.bin"""
        es_path = None
        en_path = None
        any_path = None
        
        search_paths = [
            "data/common/text/es/skill_text.cfg.bin",
            "data/common/text/en/skill_text.cfg.bin",
        ]
        
        for search in search_paths:
            check = game_dir / search
            if check.exists():
                if "es" in search:
                    es_path = check
                elif "en" in search:
                    en_path = check
                any_path = check
        
        if not any_path:
            for root, dirs, files in os.walk(game_dir):
                for f in files:
                    if f == "skill_text.cfg.bin":
                        full_path = Path(root) / f
                        path_str = str(full_path).lower().replace("\\", "/")
                        if "/text/es/" in path_str:
                            es_path = full_path
                        elif "/text/en/" in path_str:
                            en_path = full_path
                        any_path = full_path
                        break
        
        if es_path:
            self._language_used = "es"
            logger.info(f"FOUND text (es): {es_path}")
            return es_path
        
        if en_path:
            self._language_used = "en"
            logger.info(f"FOUND text (en): {en_path}")
            return en_path
        
        if any_path:
            self._language_used = "auto"
            logger.info(f"FOUND text (auto): {any_path}")
            return any_path
        
        return None
    
    def _find_master_config(self, game_dir: Path) -> Optional[Path]:
        """STEP 1: ONLY use skill_config_5.00.07.00.cfg.bin"""
        master_file = "skill_config_5.00.07.00.cfg.bin"
        
        search_in = [
            "data/config/",
            "config/",
            "",
        ]
        
        for search_dir in search_in:
            check = game_dir / search_dir / master_file
            if check.exists():
                self._config_used = master_file
                logger.info(f"FOUND master config: {check}")
                return check
        
        for root, dirs, files in os.walk(game_dir):
            for f in files:
                if f == master_file:
                    self._config_used = f
                    logger.info(f"FOUND master config: {Path(root) / f}")
                    return Path(root) / f
        
        return None
    
    def _extract_strings(self, path: Path):
        """STEP 3: Extract strings from text file"""
        self._text_strings = []
        
        try:
            with open(path, "rb") as f:
                data = f.read()
            
            utf8_strings = self._extract_utf8_strings(data)
            utf16_strings = self._extract_utf16le_strings(data)
            
            all_strings = utf8_strings + utf16_strings
            
            seen = set()
            for s in all_strings:
                if s not in seen and self._is_valid_string(s):
                    self._text_strings.append({"index": len(self._text_strings), "text": s})
                    seen.add(s)
            
            self._stats["text_entries"] = len(self._text_strings)
            logger.info(f"[INFO] Extracted {len(self._text_strings)} valid strings")
            
        except Exception as e:
            logger.error(f"Error extracting strings: {e}")
    
    def _extract_utf8_strings(self, data: bytes) -> List[str]:
        """Extract strings using UTF-8"""
        strings = []
        current = []
        
        for byte in data:
            if 32 <= byte < 127:
                current.append(chr(byte))
            elif byte == 0 and len(current) >= 3:
                strings.append("".join(current))
                current = []
            elif byte > 127:
                if len(current) >= 3:
                    strings.append("".join(current))
                current = []
            else:
                if len(current) >= 3:
                    strings.append("".join(current))
                current = []
        
        if len(current) >= 3:
            strings.append("".join(current))
        
        return strings
    
    def _extract_utf16le_strings(self, data: bytes) -> List[str]:
        """Extract strings using UTF-16LE"""
        strings = []
        
        try:
            text = data.decode("utf-16le", errors="ignore")
            
            for line in text.split("\x00"):
                line = line.strip()
                if 3 <= len(line) <= 64 and self._looks_like_name(line):
                    strings.append(line)
        except:
            pass
        
        return strings
    
    def _is_valid_string(self, s: str) -> bool:
        """Check if string is valid skill name"""
        if not s or len(s) < 3 or len(s) > 64:
            return False
        
        s_clean = s.strip()
        
        if not s_clean:
            return False
        
        if s_clean.isdigit():
            return False
        
        if s_clean.replace("_", "").replace("-", "").replace(" ", "").isdigit():
            return False
        
        if "/" in s_clean or "\\" in s_clean:
            return False
        
        bad_labels = ["null", "undefined", "none", "error", "debug", "trace", "log", "config", "system"]
        if s_clean.lower() in bad_labels:
            return False
        
        return self._looks_like_name(s_clean)
    
    def _looks_like_name(self, s: str) -> bool:
        """Check if string looks like a skill name"""
        if not s:
            return False
        
        letters = sum(1 for c in s if c.isalpha())
        if letters < 2:
            return False
        
        return True
    
    def _parse_master_config(self, path: Path):
        """STEP 4: Parse as binary struct array"""
        self._config_entries = []
        
        try:
            with open(path, "rb") as f:
                data = f.read()
            
            text = data.decode("utf-8", errors="ignore")
            
            if "skill_id" in text or "event_id" in text:
                self._parse_config_text(text)
            else:
                self._parse_config_binary(data)
            
            self._stats["config_entries"] = len(self._config_entries)
            logger.info(f"[INFO] Parsed {len(self._config_entries)} config entries")
            
        except Exception as e:
            logger.error(f"Error parsing config: {e}")
            self._parse_config_binary(data if 'data' in locals() else b"")
    
    def _parse_config_text(self, text: str):
        """Parse as text-based config"""
        current = {}
        entry_index = 0
        
        for line in text.split("\n"):
            line = line.strip()
            if not line:
                continue
            
            m = re.search(r'skill_id\s*=\s*(-?\d+)', line, re.IGNORECASE)
            if m:
                current["skill_id"] = int(m.group(1))
                continue
            
            m = re.search(r'event_id\s*=\s*(-?\d+)', line, re.IGNORECASE)
            if m:
                current["event_id"] = int(m.group(1))
                continue
            
            m = re.search(r'noun_id\s*=\s*(-?\d+)', line, re.IGNORECASE)
            if m:
                current["noun_id"] = int(m.group(1))
                continue
            
            m = re.search(r'(?:text_index|string_id|string_ptr|name_index)\s*=\s*(-?\d+)', line, re.IGNORECASE)
            if m:
                current["text_index"] = int(m.group(1))
                continue
            
            m = re.search(r'(?:category|skill_type|type)\s*=\s*(-?\d+)', line, re.IGNORECASE)
            if m:
                current["raw_category"] = int(m.group(1))
                continue
            
            if line == "}" or re.match(r'^skill\[', line, re.IGNORECASE):
                if "skill_id" in current or "event_id" in current:
                    current["index"] = entry_index
                    entry_index += 1
                    self._config_entries.append(current.copy())
                    current = {}
        
        if len(self._config_entries) == 0:
            for line in text.split("\n"):
                if "skill_id" in line.lower():
                    m = re.search(r'(-?\d+)', line)
                    if m and len(self._config_entries) < 2000:
                        self._config_entries.append({
                            "skill_id": int(m.group(1)),
                            "index": len(self._config_entries)
                        })
    
    def _parse_config_binary(self, data: bytes):
        """Parse as binary struct array - try common structures"""
        entry_size = 16
        num_entries = len(data) // entry_size
        
        if num_entries < 100:
            entry_size = 20
            num_entries = len(data) // entry_size
        
        if num_entries < 100:
            entry_size = 24
            num_entries = len(data) // entry_size
        
        for i in range(num_entries):
            offset = i * entry_size
            if offset + entry_size > len(data):
                break
            
            try:
                entry_data = data[offset:offset + entry_size]
                
                values = struct.unpack("<" + "i" * (entry_size // 4), entry_data)
                
                skill_id = values[0] if len(values) > 0 else i
                event_id = values[1] if len(values) > 1 else 0
                text_index = values[2] if len(values) > 2 else i
                raw_category = values[3] if len(values) > 3 else 0
                string_ptr = values[4] if len(values) > 4 else 0
                
                if -10000 <= skill_id <= 100000:
                    self._config_entries.append({
                        "skill_id": skill_id,
                        "event_id": event_id,
                        "text_index": text_index,
                        "raw_category": raw_category,
                        "string_ptr": string_ptr,
                        "index": i
                    })
            except:
                pass
        
        if len(self._config_entries) == 0:
            integers = struct.unpack(f"<{len(data)//4}i", data[:len(data)//4*4])
            
            for i in range(0, len(integers) - 2, 3):
                if -10000 <= integers[i] <= 100000:
                    self._config_entries.append({
                        "skill_id": integers[i],
                        "event_id": integers[i+1] if i+1 < len(integers) else 0,
                        "text_index": i,
                        "raw_category": 0,
                        "index": len(self._config_entries)
                    })
    
    def _map_by_text_index_or_ptr(self) -> List[SkillEntry]:
        """STEP 5: Map using text_index or string_ptr"""
        skills = []
        
        num_text = len(self._text_strings)
        num_config = len(self._config_entries)
        
        text_index_map = {}
        for entry in self._config_entries:
            text_idx = entry.get("text_index", entry.get("index", 0))
            if 0 <= text_idx < num_text:
                text_index_map[entry["index"]] = text_idx
        
        for i, config in enumerate(self._config_entries):
            skill_id = config.get("skill_id", i)
            event_id = config.get("event_id", 0)
            raw_category = config.get("raw_category", 0)
            text_idx = config.get("text_index", config.get("index", i))
            
            category = self._get_category(raw_category, event_id)
            
            matched_by = "fallback"
            name = f"skill_{skill_id}"
            
            if text_idx in text_index_map:
                txt_idx = text_index_map[text_idx]
                if 0 <= txt_idx < len(self._text_strings):
                    name = self._text_strings[txt_idx]["text"]
                    matched_by = "text_index"
            elif i < num_text:
                name = self._text_strings[i]["text"]
                matched_by = "direct_index"
            
            skills.append(SkillEntry(
                skill_id=skill_id,
                event_id=event_id,
                category=category,
                name=name,
                text_index=text_idx,
                matched_by=matched_by,
                raw_category=raw_category,
                string_ptr=config.get("string_ptr", 0)
            ))
        
        self._stats["fallback_used"] = any(s.matched_by == "fallback" for s in skills)
        
        return skills
    
    def _get_category(self, raw_category: int, event_id: int) -> str:
        """STEP 6: Get category from config or event_id"""
        cat_map = {
            1: "SHOOT",
            2: "DRIBBLE",
            3: "BLOCK",
            4: "GOALKEEP",
            5: "KENSHIN",
            10: "SHOOT",
            20: "DRIBBLE",
            30: "BLOCK",
            40: "GOALKEEP",
            50: "KENSHIN",
        }
        
        if raw_category in cat_map:
            return cat_map[raw_category]
        
        if event_id:
            if 1000 <= event_id < 2000:
                return "SHOOT"
            elif 2000 <= event_id < 3000:
                return "DRIBBLE"
            elif 3000 <= event_id < 4000:
                return "BLOCK"
            elif 4000 <= event_id < 5000:
                return "GOALKEEP"
            elif 5000 <= event_id < 6000:
                return "KENSHIN"
        
        return "SHOOT"
    
    def _filter_valid_skills(self, skills: List[SkillEntry]) -> List[SkillEntry]:
        """STEP 8: Filter valid skills"""
        filtered = []
        
        valid_cats = ["SHOOT", "DRIBBLE", "BLOCK", "GOALKEEP", "KENSHIN"]
        
        for s in skills:
            if not s.name or len(s.name) < 2:
                continue
            
            name_lower = s.name.lower()
            
            if name_lower.isdigit():
                continue
            
            if "/" in s.name or "\\" in s.name:
                continue
            
            bad_patterns = ["null", "undefined", "none", "error", "debug", "trace", "log_", "config", "system"]
            if any(name_lower == bp or name_lower.startswith(bp + "_") for bp in bad_patterns):
                continue
            
            if s.category not in valid_cats:
                s.category = "SHOOT"
            
            filtered.append(s)
        
        return filtered
    
    def _deduplicate_by_name(self, skills: List[SkillEntry]) -> List[SkillEntry]:
        """STEP 9: Remove duplicates by name"""
        seen_names = set()
        unique = []
        
        for s in skills:
            name_key = s.name.lower().strip()
            if name_key and name_key not in seen_names:
                seen_names.add(name_key)
                unique.append(s)
        
        self._stats["final_skills"] = len(unique)
        
        return unique
    
    def get_stats(self) -> Dict[str, Any]:
        stats = self._stats.copy()
        stats["language_used"] = self._language_used
        stats["config_used"] = self._config_used
        return stats

def detect_real_skills(game_path: str) -> List[Dict[str, Any]]:
    """Main function - detect skills from master config"""
    detector = MasterSkillDetector()
    skills = detector.find_and_parse(game_path)
    
    return [{
        "skill_id": s.skill_id,
        "event_id": s.event_id,
        "name": s.name,
        "category": s.category,
        "text_index": s.text_index,
        "matched_by": s.matched_by,
        "is_valid": True
    } for s in skills]