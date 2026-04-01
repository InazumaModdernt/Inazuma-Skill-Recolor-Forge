import json
import logging
import struct
import re
from typing import Dict, List, Optional, Any, Tuple, Set
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

@dataclass
class RealSkill:
    skill_id: int
    event_id: int
    noun_id: int
    name: str
    category: str
    confidence: float

class RealSkillMapper:
    """Maps raw entries to real skills using skill_config + NOUN_INFO linkage"""
    
    def __init__(self):
        self._noun_info = {}
        self._skill_configs = {}
        self._resolved_skills = {}
        self._stats = {
            "raw_entries": 0,
            "noun_entries": 0,
            "config_entries": 0,
            "resolved": 0,
            "unresolved": 0,
            "duplicates": 0
        }
    
    def load_game_data(self, game_path: str):
        """Load skill_text and skill_config files"""
        self._noun_info.clear()
        self._skill_configs.clear()
        
        search_paths = [
            Path(game_path),
            Path(game_path) / "data",
            Path(game_path) / "romfs",
        ]
        
        for sp in search_paths:
            if not sp.exists():
                continue
            
            for f in sp.rglob("*.bin"):
                if "skill" in f.name.lower():
                    self._parse_skill_bin(f)
            
            for f in sp.rglob("*.txt"):
                if "skill" in f.name.lower() or "text" in f.name.lower():
                    self._parse_text_file(f)
        
        self._stats["noun_entries"] = len(self._noun_info)
        self._stats["config_entries"] = len(self._skill_configs)
        logger.info(f"Loaded: {self._stats['noun_entries']} noun entries, {self._stats['config_entries']} config entries")
    
    def _parse_skill_bin(self, path: Path):
        """Parse skill binary file for noun_id and skill data"""
        try:
            with open(path, "rb") as f:
                data = f.read()
            
            text = data.decode("utf-8", errors="ignore")
            
            for line in text.split("\n"):
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                
                patterns = [
                    r'NOUN_INFO\[(\d+)\]\.Value\[0\]\s*=\s*(\d+)',
                    r'noun_id\s*=\s*(-?\d+)',
                    r'(\d+)\s*=\s*"([^"]+)"',
                ]
                
                for pat in patterns:
                    m = re.match(pat, line)
                    if m:
                        groups = m.groups()
                        if len(groups) >= 2:
                            try:
                                noun_id = int(groups[0])
                                name = groups[1] if len(groups) > 1 else ""
                                if name and len(name) > 1:
                                    self._noun_info[noun_id] = {"name": name}
                            except:
                                pass
        except Exception as e:
            logger.debug(f"Could not parse {path.name}: {e}")
    
    def _parse_text_file(self, path: Path):
        """Parse text files for skill names"""
        try:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#"):
                        continue
                    
                    if "NOUN_INFO" in line or "noun" in line.lower():
                        parts = line.replace("NOUN_INFO", "").replace("noun", "").split("=")
                        if len(parts) == 2:
                            try:
                                key_part = parts[0].strip()
                                val_part = parts[1].strip().strip('"')
                                
                                noun_id = int(key_part) if key_part.isdigit() else 0
                                if noun_id >= 0 and val_part and len(val_part) > 1:
                                    self._noun_info[noun_id] = {"name": val_part}
                            except:
                                pass
        except Exception as e:
            logger.debug(f"Could not parse {path.name}: {e}")
    
    def process_raw_entries(self, entries: List[Dict[str, Any]]) -> List[RealSkill]:
        """Process raw entries and link to real skill names"""
        self._stats["raw_entries"] = len(entries)
        self._resolved_skills.clear()
        seen = set()
        
        for entry in entries:
            skill_id = self._extract_skill_id(entry)
            event_id = self._extract_event_id(entry)
            noun_id = self._extract_noun_id(entry)
            
            if skill_id is None and event_id is None and noun_id is None:
                continue
            
            skill_key = (skill_id, event_id)
            if skill_key in seen:
                self._stats["duplicates"] += 1
                continue
            
            resolved_name = None
            confidence = 0.0
            
            if noun_id is not None:
                lookup_id = self._fix_negative_id(noun_id)
                
                if lookup_id in self._noun_info:
                    resolved_name = self._noun_info[lookup_id].get("name", "")
                    confidence = 100.0
                elif noun_id in self._noun_info:
                    resolved_name = self._noun_info[noun_id].get("name", "")
                    confidence = 100.0
            
            if not resolved_name:
                self._stats["unresolved"] += 1
                continue
            
            category = self._categorize_by_event(event_id, resolved_name)
            
            if skill_key not in seen:
                seen.add(skill_key)
                self._resolved_skills[skill_key] = RealSkill(
                    skill_id=skill_id or 0,
                    event_id=event_id or 0,
                    noun_id=noun_id or 0,
                    name=resolved_name,
                    category=category,
                    confidence=confidence
                )
                self._stats["resolved"] += 1
        
        result = list(self._resolved_skills.values())
        
        by_cat = {}
        for s in result:
            by_cat[s.category] = by_cat.get(s.category, 0) + 1
        
        logger.info(f"Resolved: {self._stats['resolved']} skills")
        logger.info(f"By category: {by_cat}")
        
        return result
    
    def _extract_skill_id(self, entry: Dict) -> Optional[int]:
        """Extract skill_id from entry"""
        skill_id = entry.get("skill_id", "")
        
        if isinstance(skill_id, int):
            return skill_id
        
        if skill_id:
            match = re.search(r'(\d+)', str(skill_id))
            if match:
                return int(match.group(1))
        
        return None
    
    def _extract_event_id(self, entry: Dict) -> Optional[int]:
        """Extract event_id from entry"""
        raw = entry.get("raw_data", {})
        if not raw:
            raw = entry.get("attributes", {})
        
        for key in ["event_id", "eventId", "event", "id"]:
            if key in raw:
                val = raw[key]
                if isinstance(val, int):
                    return val
        
        ref_key = entry.get("ref_key")
        if ref_key and isinstance(ref_key, int):
            return ref_key
        
        return None
    
    def _extract_noun_id(self, entry: Dict) -> Optional[int]:
        """Extract noun_id from entry"""
        raw = entry.get("raw_data", {})
        if not raw:
            raw = entry.get("attributes", {})
        
        for key in ["noun_id", "nounId", "noun", "text_id", "textId"]:
            if key in raw:
                val = raw[key]
                if isinstance(val, int):
                    return val
        
        return None
    
    def _fix_negative_id(self, val: int) -> int:
        """Fix negative noun_id: signed int to unsigned"""
        if val < 0:
            return val & 0xFFFFFFFF
        return val
    
    def _categorize_by_event(self, event_id: Optional[int], name: str) -> str:
        """Assign category based on event_id ranges or name patterns"""
        search = f"{name}".lower()
        
        shoot_kw = ["shoot", "shot", "kick", "fire", "drive", "blast", "spike", "power", "curve", "heat", "strike"]
        dribble_kw = ["dribble", "drib", "turn", "step", "fake", "roll", "coast"]
        block_kw = ["block", "tackle", "intercept", "stop", "guard", "barrier"]
        gk_kw = ["goalkeeper", "goalie", "dive", "punch", "catch", "save"]
        kenshin_kw = ["kenshin", "hissatsu", "spirit", "avatar", "transform", "soul"]
        
        for kw in shoot_kw:
            if kw in search:
                return "SHOOT"
        for kw in dribble_kw:
            if kw in search:
                return "DRIBBLE"
        for kw in block_kw:
            if kw in search:
                return "BLOCK"
        for kw in gk_kw:
            if kw in search:
                return "GOALKEEP"
        for kw in kenshin_kw:
            if kw in search:
                return "KENSHIN"
        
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
    
    def get_stats(self) -> Dict[str, int]:
        return self._stats.copy()

def create_real_skill_index(raw_entries: List[Dict[str, Any]], game_path: str = "") -> List[Dict[str, Any]]:
    """Main entry point - creates clean skill index from raw entries"""
    mapper = RealSkillMapper()
    
    if game_path:
        mapper.load_game_data(game_path)
    
    resolved_skills = mapper.process_raw_entries(raw_entries)
    
    logger.info(f"RealSkillMapper stats: {mapper.get_stats()}")
    
    return [{
        "skill_id": s.skill_id,
        "event_id": s.event_id,
        "noun_id": s.noun_id,
        "name": s.name,
        "category": s.category,
        "confidence": s.confidence,
        "is_valid": True,
        "name_source": "linked"
    } for s in resolved_skills]
