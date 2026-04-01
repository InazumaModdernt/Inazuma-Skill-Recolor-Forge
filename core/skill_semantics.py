import json
import logging
import re
import struct
from typing import Dict, List, Optional, Any, Tuple, Set
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

SKILL_CATEGORIES = {
    "SHOOT": ["shoot", "shot", "kick", "fire", "strike", "drive", "blast", "spike", "power", "curve", "rising", "heats"],
    "DRIBBLE": ["dribble", "drib", "ball", "step", "turn", "fake", "roll", "drag", "coast", "otebari", "kunai"],
    "BLOCK": ["block", "tackle", "intercept", "stop", "save", "catch", "shield", "barrier", "guard", "mushi"],
    "GOALKEEP": ["goalkeeper", "goalie", "gk", "guard", "punch", "dive", "zone"],
    "KENSHIN": ["kenshin", "avatar", "spirit", "henshin", "transform", "soul", "element", "hissatsu", "arm"]
}

EXCLUDE_PATTERNS = [
    r"^chara_?(?!skill)", r"^npc", r"^unit_", r"^model", r"^mesh",
    r"^env", r"^ui", r"^menu", r"^font", r"^texture",
    r"^particle", r"^effect_", r"^anim", r"^common", r"^system"
]

@dataclass
class ResolvedSkill:
    skill_id: str
    name: str
    category: str
    confidence: float
    source_type: str
    is_valid: bool
    name_source: str

class LinkedIndexResolver:
    """Resolves skill names using linked multi-file index system"""
    
    def __init__(self):
        self._name_map = {}
        self._linked_index = {}
        self._id_to_name = {}
        self._stats = {"direct": 0, "linked": 0, "fallback": 0, "unresolved": 0}
        
    def load_game_data(self, game_path: str):
        """Load all skill data sources from game directory"""
        self._name_map.clear()
        self._linked_index.clear()
        self._id_to_name.clear()
        
        search_paths = [
            Path(game_path),
            Path(game_path) / "data",
            Path(game_path) / "data" / "text",
            Path(game_path) / "romfs",
        ]
        
        for sp in search_paths:
            if not sp.exists():
                continue
                
            for f in sp.rglob("*.txt"):
                self._load_txt_names(f)
            for f in sp.rglob("*.json"):
                self._load_json_names(f)
            for f in sp.rglob("skill*.bin"):
                self._load_skill_bin(f)
            for f in sp.rglob("skill*.cfg*"):
                self._load_cfg_names(f)
            for f in sp.rglob("*index*.json"):
                self._load_index_file(f)
        
        self._build_id_lookup()
        logger.info(f"LinkedResolver: Loaded {len(self._name_map)} names, {len(self._id_to_name)} ID mappings")
    
    def _load_txt_names(self, path: Path):
        try:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#"):
                        continue
                    if ":" in line:
                        k, v = line.split(":", 1)
                        k, v = k.strip(), v.strip()
                        if k and v and len(v) > 1:
                            self._name_map[k] = v
        except: pass
    
    def _load_json_names(self, path: Path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    for k, v in data.items():
                        if isinstance(v, str) and len(v) > 1:
                            self._name_map[k] = v
                        elif isinstance(v, dict) and "name" in v:
                            self._name_map[k] = v["name"]
        except: pass
    
    def _load_cfg_names(self, path: Path):
        try:
            with open(path, "rb") as f:
                content = f.read()
                text = content.decode("utf-8", errors="ignore")
                for line in text.split("\n"):
                    line = line.strip()
                    if "=" in line and not line.startswith("#"):
                        parts = line.split("=", 1)
                        if len(parts) == 2:
                            k, v = parts[0].strip(), parts[1].strip().strip('"')
                            if k and v and len(v) > 1:
                                self._name_map[k] = v
        except: pass
    
    def _load_skill_bin(self, path: Path):
        """Load skill binary and extract ID-to-name mappings"""
        try:
            with open(path, "rb") as f:
                data = f.read()
                text = data.decode("utf-8", errors="ignore")
                
                patterns = [
                    r'(\w+)\s*=\s*"([^"]+)"',
                    r'NAME[=:](\w+)',
                    r'SKILL[_-]?(\d+)[=:](.+)',
                ]
                
                for line in text.split("\n"):
                    for pat in patterns:
                        m = re.search(pat, line, re.IGNORECASE)
                        if m:
                            groups = m.groups()
                            if len(groups) == 2:
                                k, v = groups
                                if k and v and len(v) > 1:
                                    try:
                                        kid = int(k) if k.isdigit() else k
                                        self._id_to_name[kid] = v
                                    except:
                                        self._name_map[k] = v
        except: pass
    
    def _load_index_file(self, path: Path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    self._linked_index.update(data)
                elif isinstance(data, list):
                    for item in data:
                        if isinstance(item, dict) and "id" in item and "name" in item:
                            self._id_to_name[item["id"]] = item["name"]
        except: pass
    
    def _build_id_lookup(self):
        """Build numeric ID to name lookup"""
        for k, v in list(self._name_map.items()):
            try:
                self._id_to_name[int(k)] = v
            except:
                pass
    
    def _transform_ref_key(self, ref_key: Any) -> Optional[int]:
        """Transform reference key: signed → hex → decimal if needed"""
        if ref_key is None:
            return None
            
        try:
            if isinstance(ref_key, int):
                if ref_key < 0:
                    return ref_key & 0xFFFFFFFF
                return ref_key
            elif isinstance(ref_key, str):
                s = ref_key.strip()
                if s.startswith("0x"):
                    return int(s, 16)
                if s.startswith("-"):
                    val = int(s)
                    return val & 0xFFFFFFFF
                return int(s)
        except:
            pass
        return None
    
    def resolve(self, skill_id: str, file_path: str = "", ref_key: Any = None) -> Tuple[str, float, str]:
        """Resolve skill name using linked index system"""
        
        clean_id = skill_id.replace("\\", "/").split("/")[-1]
        clean_id = re.sub(r'\.(bin|dat|arc|pak|gt4x)$', '', clean_id)
        
        if clean_id in self._name_map:
            self._stats["direct"] += 1
            return self._name_map[clean_id], 1.0, "direct"
        
        if ref_key is not None:
            transformed = self._transform_ref_key(ref_key)
            if transformed is not None:
                if transformed in self._id_to_name:
                    self._stats["linked"] += 1
                    return self._id_to_name[transformed], 1.0, "linked"
                if transformed in self._name_map:
                    self._stats["linked"] += 1
                    return self._name_map[transformed], 1.0, "linked"
        
        for key, name in self._name_map.items():
            if key in clean_id or clean_id in key:
                self._stats["fallback"] += 1
                return name, 0.6, "fallback"
        
        self._stats["unresolved"] += 1
        return "UNRESOLVED_SKILL", 0.1, "unresolved"
    
    def get_stats(self) -> Dict[str, int]:
        return self._stats.copy()

class SkillFilter:
    def __init__(self, resolver: LinkedIndexResolver):
        self.resolver = resolver
        self._stats = {
            "total_processed": 0,
            "valid_skills": 0,
            "excluded": 0,
            "by_category": {}
        }
    
    def process_skill(self, skill_data: Dict[str, Any]) -> Optional[ResolvedSkill]:
        self._stats["total_processed"] += 1
        
        skill_id = skill_data.get("skill_id", "")
        file_path = skill_data.get("file_path", "")
        effect_type = skill_data.get("effect_type", "")
        ref_key = skill_data.get("ref_key")
        
        if not skill_id:
            self._stats["excluded"] += 1
            return None
        
        path_check = f"{skill_id} {file_path}".lower()
        for pattern in EXCLUDE_PATTERNS:
            if re.search(pattern, path_check, re.IGNORECASE):
                self._stats["excluded"] += 1
                return None
        
        name, name_confidence, name_source = self.resolver.resolve(skill_id, file_path, ref_key)
        
        category = self._categorize(name, file_path)
        
        self._stats["valid_skills"] += 1
        self._stats["by_category"][category] = self._stats["by_category"].get(category, 0) + 1
        
        return ResolvedSkill(
            skill_id=skill_id,
            name=name,
            category=category,
            confidence=name_confidence,
            source_type=effect_type,
            is_valid=True,
            name_source=name_source
        )
    
    def _categorize(self, name: str, file_path: str) -> str:
        search_text = f"{name} {file_path}".lower()
        
        for category, keywords in SKILL_CATEGORIES.items():
            for kw in keywords:
                if kw in search_text:
                    return category
        
        return "SHOOT"
    
    def process_batch(self, skills: List[Dict[str, Any]]) -> List[ResolvedSkill]:
        results = []
        for skill in skills:
            result = self.process_skill(skill)
            if result:
                results.append(result)
        return results
    
    def get_stats(self) -> Dict[str, Any]:
        return self._stats.copy()

def create_semantic_index(skills: List[Dict[str, Any]], game_path: str = "") -> List[Dict[str, Any]]:
    resolver = LinkedIndexResolver()
    if game_path:
        resolver.load_game_data(game_path)
    
    filter = SkillFilter(resolver)
    filtered = filter.process_batch(skills)
    
    resolver_stats = resolver.get_stats()
    filter_stats = filter.get_stats()
    
    logger.info(f"Resolution stats: {resolver_stats}")
    logger.info(f"Filter stats: {filter_stats}")
    logger.info(f"Valid skills by category: {filter_stats.get('by_category', {})}")
    
    return [{
        "skill_id": s.skill_id,
        "name": s.name,
        "category": s.category,
        "confidence": s.confidence,
        "source_type": s.source_type,
        "is_valid": s.is_valid,
        "name_source": s.name_source
    } for s in filtered]

def get_known_skill_names() -> List[str]:
    return []
