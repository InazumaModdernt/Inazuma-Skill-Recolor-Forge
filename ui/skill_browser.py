import json
import logging
from pathlib import Path
from typing import Optional, List, Dict, Any
from dataclasses import dataclass
from datetime import datetime

from core.database import SkillDatabase
from core.paths import get_data_path
from core.logging_utils import log_error

logger = logging.getLogger(__name__)

@dataclass
class SkillIndex:
    skill_id: str
    name: str
    file_path: str
    category: str
    texture_refs: List[str]
    attributes: Dict[str, Any]
    preview_path: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "skill_id": self.skill_id,
            "name": self.name,
            "file_path": self.file_path,
            "category": self.category,
            "texture_refs": self.texture_refs,
            "attributes": self.attributes,
            "preview_path": self.preview_path
        }

class SkillBrowser:
    def __init__(self, db_path: str = None, cache_size: int = 100):
        if db_path is None:
            db_path = get_data_path("skills.db")
        self.db_path = db_path
        self._db = SkillDatabase(db_path)
        self.cache_size = cache_size
        self._cache = {}
        self._last_load = None
        
    def load_index(self) -> List[SkillIndex]:
        try:
            skills_data = self._db.get_all_skills()
            
            skills = []
            for row in skills_data:
                texture_refs = row.get("texture_refs", [])
                attributes = row.get("attributes", {})
                preview = self._find_preview(texture_refs)
                
                name = row.get("name", "UNKNOWN SKILL")
                if not name:
                    name = "UNKNOWN SKILL"
                
                skill = SkillIndex(
                    skill_id=row.get("skill_id", ""),
                    name=name,
                    file_path=row.get("file_path", ""),
                    category=row.get("category", "SHOOT"),
                    texture_refs=texture_refs,
                    attributes=attributes,
                    preview_path=preview
                )
                skills.append(skill)
            
            self._cache = {s.skill_id: s for s in skills}
            self._last_load = datetime.now()
            
            logger.info(f"Loaded {len(skills)} skills into browser index")
            return skills
            
        except Exception as e:
            log_error("SkillBrowser.load_index", e)
            return []
    
    def _find_preview(self, texture_refs: List[str]) -> Optional[str]:
        for ref in texture_refs:
            ref_path = Path(ref)
            if ref_path.exists() and ref_path.suffix.lower() in ['.png', '.jpg', '.jpeg']:
                return str(ref_path)
        return None
    
    def search(self, query: str = "", filters: Dict[str, Any] = None) -> List[SkillIndex]:
        if filters is None:
            filters = {}
            
        if not self._cache:
            self.load_index()
        
        results = []
        query_lower = query.lower() if query else ""
        
        for skill in self._cache.values():
            if query_lower:
                if (query_lower not in skill.name.lower() and 
                    query_lower not in skill.skill_id.lower() and
                    query_lower not in skill.category.lower() if skill.category else True):
                    continue
            
            if filters.get("effect_type"):
                if skill.category != filters["effect_type"]:
                    continue
                    
            if filters.get("attribute"):
                attr = filters["attribute"]
                if skill.attributes.get(attr) is None:
                    continue
            
            results.append(skill)
        
        return results
    
    def get_by_id(self, skill_id: str) -> Optional[SkillIndex]:
        if not self._cache:
            self.load_index()
        return self._cache.get(skill_id)
    
    def get_all_effect_types(self) -> List[str]:
        if not self._cache:
            self.load_index()
        
        types = set()
        for skill in self._cache.values():
            if skill.category:
                types.add(skill.category)
        return sorted(types)
    
    def get_all_attributes(self) -> List[str]:
        if not self._cache:
            self.load_index()
        
        attrs = set()
        for skill in self._cache.values():
            attrs.update(skill.attributes.keys())
        return sorted(attrs)
    
    def get_stats(self) -> Dict[str, Any]:
        if not self._cache:
            self.load_index()
        
        effect_counts = {}
        for skill in self._cache.values():
            t = skill.category or "SHOOT"
            effect_counts[t] = effect_counts.get(t, 0) + 1
        
        return {
            "total": len(self._cache),
            "by_effect_type": effect_counts
        }

_browser_instance = None

def get_browser() -> SkillBrowser:
    global _browser_instance
    if _browser_instance is None:
        _browser_instance = SkillBrowser()
    return _browser_instance

def load_skill_index() -> List[Dict[str, Any]]:
    browser = get_browser()
    skills = browser.load_index()
    return [s.to_dict() for s in skills]

def search_skills(query: str = "", filters: Dict[str, Any] = None) -> List[Dict[str, Any]]:
    browser = get_browser()
    skills = browser.search(query, filters)
    return [s.to_dict() for s in skills]

def get_skill_by_id(skill_id: str) -> Optional[Dict[str, Any]]:
    browser = get_browser()
    skill = browser.get_by_id(skill_id)
    return skill.to_dict() if skill else None

def get_filter_options() -> Dict[str, Any]:
    browser = get_browser()
    return {
        "effect_types": browser.get_all_effect_types(),
        "attributes": browser.get_all_attributes()
    }
