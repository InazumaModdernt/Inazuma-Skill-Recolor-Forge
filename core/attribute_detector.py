import logging
import re
from typing import Dict, List, Optional, Any
from dataclasses import dataclass
from collections import defaultdict

from core.paths import get_data_path
from core.logging_utils import log_warning

logger = logging.getLogger(__name__)

ATTRIBUTE_KEYWORDS = {
    "fire": [
        "fire", "flame", "burn", "炎", "ignite", "blaze", "inferno",
        "explosion", "blast", "volcano", "ember", "flaret", "heat"
    ],
    "wind": [
        "wind", "air", "gust", "storm", "tornado", "typhoon",
        "hurricane", "breeze", "aero", "tornado", "whirlwind", "空"
    ],
    "earth": [
        "earth", "ground", "rock", "stone", "metal", "steel",
        "crush", "quake", "avalanche", "boulder", "terra", "土"
    ],
    "wood": [
        "wood", "nature", "plant", "leaf", "grass", "forest",
        "vine", "rose", "thorn", "bloom", "garden", "木"
    ],
    "water": [
        "water", "aqua", "ice", "freeze", "frost", "snow",
        "ocean", "river", "rain", "wave", "hydro", "水"
    ],
    "electric": [
        "electric", "lightning", "thunder", "bolt", "spark",
        "shock", "volt", "thunder", "thunder", "電"
    ],
    "light": [
        "light", "sun", "shine", "glow", "flash", "beam",
        "ray", "holy", "divine", "shining", "光"
    ],
    "darkness": [
        "dark", "shadow", "night", "void", "evil", "demon",
        "devil", "curse", "shadow", "dark", "暗"
    ],
    "neutral": [
        "normal", "neutral", "basic", "standard", "common"
    ]
}

@dataclass
class AttributeResult:
    skill_id: str
    attribute: str
    confidence: float

class AttributeDetector:
    def __init__(self):
        self._skill_cache = {}
        self._pattern_cache = {}
        self._attribute_groups = defaultdict(list)
        
    def detect_from_name(self, name: str) -> Optional[AttributeResult]:
        if not name:
            return None
            
        name_lower = name.lower()
        
        for attribute, keywords in ATTRIBUTE_KEYWORDS.items():
            for keyword in keywords:
                if keyword in name_lower:
                    confidence = self._calculate_confidence(name_lower, keyword)
                    return AttributeResult(
                        skill_id="",
                        attribute=attribute,
                        confidence=confidence
                    )
        
        return None
    
    def _calculate_confidence(self, text: str, keyword: str) -> float:
        base_confidence = 0.5
        
        if keyword in text:
            base_confidence += 0.3
            
        if text.startswith(keyword) or text.endswith(keyword):
            base_confidence += 0.1
            
        exact_matches = len(re.findall(r'\b' + re.escape(keyword) + r'\b', text))
        if exact_matches > 1:
            base_confidence += 0.1
            
        return min(0.95, base_confidence)
    
    def detect_from_file_path(self, file_path: str) -> Optional[AttributeResult]:
        if not file_path:
            return None
            
        path_lower = file_path.lower()
        
        for attribute, keywords in ATTRIBUTE_KEYWORDS.items():
            for keyword in keywords:
                if keyword in path_lower:
                    confidence = 0.4
                    if "/fire/" in path_lower or "\\fire\\" in path_lower:
                        confidence = 0.8
                    return AttributeResult(
                        skill_id="",
                        attribute=attribute,
                        confidence=confidence
                    )
        
        return None
    
    def detect_from_attributes(self, attributes: Dict[str, Any]) -> Optional[AttributeResult]:
        if not attributes:
            return None
        
        attr_str = str(attributes).lower()
        
        for attribute, keywords in ATTRIBUTE_KEYWORDS.items():
            for keyword in keywords:
                if keyword in attr_str:
                    return AttributeResult(
                        skill_id="",
                        attribute=attribute,
                        confidence=0.6
                    )
        
        return None
    
    def detect(self, skill_data: Dict[str, Any]) -> AttributeResult:
        skill_id = skill_data.get("skill_id", "")
        
        if skill_id in self._skill_cache:
            cached = self._skill_cache[skill_id]
            if cached.skill_id:
                cached.skill_id = skill_id
            return cached
        
        result = None
        
        name = skill_data.get("name", "")
        if name:
            result = self.detect_from_name(name)
        
        if not result or result.confidence < 0.5:
            file_path = skill_data.get("file_path", "")
            result = self.detect_from_file_path(file_path)
        
        if not result or result.confidence < 0.5:
            attributes = skill_data.get("attributes", {})
            result = self.detect_from_attributes(attributes)
        
        if not result:
            result = AttributeResult(
                skill_id=skill_id,
                attribute="unknown",
                confidence=0.0
            )
        
        result.skill_id = skill_id
        self._skill_cache[skill_id] = result
        
        return result
    
    def detect_batch(self, skills: List[Dict[str, Any]]) -> List[AttributeResult]:
        results = []
        
        for skill in skills:
            result = self.detect(skill)
            results.append(result)
        
        return results
    
    def analyze_patterns(self, skills: List[Dict[str, Any]]) -> Dict[str, List[str]]:
        self._attribute_groups.clear()
        
        for skill in skills:
            result = self.detect(skill)
            self._attribute_groups[result.attribute].append(skill.get("skill_id", ""))
        
        return dict(self._attribute_groups)
    
    def get_attribute_stats(self) -> Dict[str, int]:
        return {attr: len(ids) for attr, ids in self._attribute_groups.items()}

def detect_skill_attribute(skill_data: Dict[str, Any]) -> AttributeResult:
    detector = AttributeDetector()
    return detector.detect(skill_data)

def detect_batch_attributes(skills: List[Dict[str, Any]]) -> List[AttributeResult]:
    detector = AttributeDetector()
    return detector.detect_batch(skills)

def get_common_attributes() -> List[str]:
    return list(ATTRIBUTE_KEYWORDS.keys())
