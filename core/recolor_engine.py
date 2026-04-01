import logging
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
import math

from core.paths import get_output_path
from core.logging_utils import log_error, log_warning

logger = logging.getLogger(__name__)

try:
    from PIL import Image, ImageEnhance
    import PIL
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False
    log_warning("RecolorEngine", "PIL not available")

@dataclass
class ColorTarget:
    hue_range: Tuple[float, float]
    hue_shift: int = 0
    saturation_scale: float = 1.0
    value_scale: float = 1.0

class RecolorEngine:
    def __init__(self, output_dir: str = None):
        if output_dir is None:
            output_dir = get_output_path()
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self._last_result = None
        
    def load_image(self, path: str) -> Optional[Image.Image]:
        if not PIL_AVAILABLE:
            log_warning("RecolorEngine", "PIL not available")
            return None
            
        try:
            img = Image.open(path)
            if img.mode != 'RGB':
                img = img.convert('RGB')
            return img
        except Exception as e:
            log_error("RecolorEngine.load_image", e)
            return None
    
    def save_output(self, img: Image.Image, filename: str) -> Optional[str]:
        try:
            output_path = self.output_dir / filename
            img.save(str(output_path))
            logger.info(f"Saved image to {output_path}")
            return str(output_path)
        except Exception as e:
            log_error("RecolorEngine.save_output", e)
            return None
    
    def rgb_to_hsv(self, r: int, g: int, b: int) -> Tuple[float, float, float]:
        r, g, b = r / 255.0, g / 255.0, b / 255.0
        max_c = max(r, g, b)
        min_c = min(r, g, b)
        diff = max_c - min_c
        
        if max_c == min_c:
            h = 0.0
        elif max_c == r:
            h = (60 * ((g - b) / diff) + 360) % 360
        elif max_c == g:
            h = (60 * ((b - r) / diff) + 120) % 360
        else:
            h = (60 * ((r - g) / diff) + 240) % 360
            
        s = 0.0 if max_c == 0 else (diff / max_c)
        v = max_c
        
        return h, s, v
    
    def hsv_to_rgb(self, h: float, s: float, v: float) -> Tuple[int, int, int]:
        c = v * s
        x = c * (1 - abs((h / 60) % 2 - 1))
        m = v - c
        
        if 0 <= h < 60:
            r, g, b = c, x, 0
        elif 60 <= h < 120:
            r, g, b = x, c, 0
        elif 120 <= h < 180:
            r, g, b = 0, c, x
        elif 180 <= h < 240:
            r, g, b = 0, x, c
        elif 240 <= h < 300:
            r, g, b = x, 0, c
        else:
            r, g, b = c, 0, x
            
        r, g, b = (r + m) * 255, (g + m) * 255, (b + m) * 255
        return int(r), int(g), int(b)
    
    def _in_hue_range(self, hue: float, target: ColorTarget) -> bool:
        min_h, max_h = target.hue_range
        if min_h <= max_h:
            return min_h <= hue <= max_h
        else:
            return hue >= min_h or hue <= max_h
    
    def selective_recolor(self, image: Image.Image, targets: List[Dict[str, Any]]) -> Optional[Image.Image]:
        if not PIL_AVAILABLE:
            return None
            
        try:
            img = image.convert('RGBA')
            pixels = img.load()
            width, height = img.size
            
            for y in range(height):
                for x in range(width):
                    pixel = pixels[x, y]
                    if pixel[3] < 128:
                        continue
                    
                    r, g, b = pixel[:3]
                    h, s, v = self.rgb_to_hsv(r, g, b)
                    
                    for target_data in targets:
                        target = ColorTarget(
                            hue_range=tuple(target_data.get("hue_range", [0, 360])),
                            hue_shift=target_data.get("hue_shift", 0),
                            saturation_scale=target_data.get("saturation_scale", 1.0),
                            value_scale=target_data.get("value_scale", 1.0)
                        )
                        
                        if self._in_hue_range(h, target):
                            new_h = (h + target.hue_shift) % 360
                            new_s = min(1.0, s * target.saturation_scale)
                            new_v = min(1.0, v * target.value_scale)
                            
                            nr, ng, nb = self.hsv_to_rgb(new_h, new_s, new_v)
                            pixels[x, y] = (nr, ng, nb, pixel[3])
                            break
            
            self._last_result = img
            return img
            
        except Exception as e:
            log_error("RecolorEngine.selective_recolor", e)
            return None
    
    def selective_recolor_fast(self, image: Image.Image, targets: List[Dict[str, Any]]) -> Optional[Image.Image]:
        if not PIL_AVAILABLE:
            return None
            
        try:
            img = image.convert('RGB')
            hsv_img = img.convert('HSV')
            hsv_data = list(hsv_img.getdata())
            
            new_hsv = []
            for i, (h, s, v) in enumerate(hsv_data):
                h = h / 255.0 * 360
                s = s / 255.0
                v = v / 255.0
                
                new_h = h
                new_s = s
                new_v = v
                
                for target_data in targets:
                    target = ColorTarget(
                        hue_range=tuple(target_data.get("hue_range", [0, 360])),
                        hue_shift=target_data.get("hue_shift", 0),
                        saturation_scale=target_data.get("saturation_scale", 1.0),
                        value_scale=target_data.get("value_scale", 1.0)
                    )
                    
                    if self._in_hue_range(h, target):
                        new_h = (h + target.hue_shift) % 360
                        new_s = min(1.0, s * target.saturation_scale)
                        new_v = min(1.0, v * target.value_scale)
                        break
                
                new_hsv.append((
                    int(new_h / 360 * 255),
                    int(new_s * 255),
                    int(new_v * 255)
                ))
            
            hsv_img.putdata(new_hsv)
            result = hsv_img.convert('RGBA')
            
            self._last_result = result
            return result
            
        except Exception as e:
            log_error("RecolorEngine.selective_recolor_fast", e)
            return None
    
    def apply_preset(self, input_path: str, targets: List[Dict[str, Any]], output_name: str = None) -> Optional[str]:
        img = self.load_image(input_path)
        if not img:
            return None
            
        recolored = self.selective_recolor_fast(img, targets)
        if not recolored:
            return None
        
        if output_name is None:
            output_name = Path(input_path).stem + "_recolored.png"
        else:
            output_name = f"{output_name}.png"
            
        return self.save_output(recolored, output_name)
    
    def get_preview(self, image: Image.Image, targets: List[Dict[str, Any]], max_size: int = 200) -> Optional[Image.Image]:
        try:
            thumb = image.copy()
            thumb.thumbnail((max_size, max_size), Image.Resampling.LANCZOS)
            return self.selective_recolor_fast(thumb, targets)
        except Exception as e:
            log_error("RecolorEngine.get_preview", e)
            return None
    
    def get_last_result(self) -> Optional[Image.Image]:
        return self._last_result
    
    def batch_recolor(self, input_paths: List[str], targets: List[Dict[str, Any]]) -> List[str]:
        results = []
        for path in input_paths:
            result = self.apply_preset(path, targets)
            if result:
                results.append(result)
        return results

PRESET_TRANSFORMS = {
    "fire": [
        {"hue_range": (0, 60), "hue_shift": 0, "saturation_scale": 1.2, "value_scale": 1.1},
        {"hue_range": (60, 120), "hue_shift": -20, "saturation_scale": 1.1, "value_scale": 1.0},
        {"hue_range": (120, 180), "hue_shift": -60, "saturation_scale": 0.8, "value_scale": 0.9}
    ],
    "ice": [
        {"hue_range": (0, 60), "hue_shift": 180, "saturation_scale": 0.8, "value_scale": 1.2},
        {"hue_range": (180, 240), "hue_shift": 0, "saturation_scale": 1.0, "value_scale": 1.1},
        {"hue_range": (240, 300), "hue_shift": -30, "saturation_scale": 0.9, "value_scale": 1.0}
    ],
    "wind": [
        {"hue_range": (60, 120), "hue_shift": 0, "saturation_scale": 0.7, "value_scale": 1.3},
        {"hue_range": (0, 60), "hue_shift": 30, "saturation_scale": 0.5, "value_scale": 1.2}
    ],
    "darkness": [
        {"hue_range": (0, 360), "hue_shift": 0, "saturation_scale": 1.5, "value_scale": 0.6}
    ],
    "light": [
        {"hue_range": (0, 360), "hue_shift": 0, "saturation_scale": 0.7, "value_scale": 1.5}
    ],
    "nature": [
        {"hue_range": (60, 150), "hue_shift": 0, "saturation_scale": 1.2, "value_scale": 1.0},
        {"hue_range": (150, 210), "hue_shift": -30, "saturation_scale": 1.1, "value_scale": 1.0}
    ],
    "electric": [
        {"hue_range": (0, 60), "hue_shift": 30, "saturation_scale": 1.5, "value_scale": 1.3},
        {"hue_range": (240, 300), "hue_shift": -60, "saturation_scale": 1.3, "value_scale": 1.2}
    ]
}

def get_preset_targets(preset_name: str) -> List[Dict[str, Any]]:
    return PRESET_TRANSFORMS.get(preset_name, [])

def create_custom_targets(hue_ranges: List[Tuple[float, float]], shifts: List[int] = None, 
                          sat_scales: List[float] = None, val_scales: List[float] = None) -> List[Dict[str, Any]]:
    targets = []
    shifts = shifts or [0] * len(hue_ranges)
    sat_scales = sat_scales or [1.0] * len(hue_ranges)
    val_scales = val_scales or [1.0] * len(hue_ranges)
    
    for i, (min_h, max_h) in enumerate(hue_ranges):
        targets.append({
            "hue_range": (min_h, max_h),
            "hue_shift": shifts[i] if i < len(shifts) else 0,
            "saturation_scale": sat_scales[i] if i < len(sat_scales) else 1.0,
            "value_scale": val_scales[i] if i < len(val_scales) else 1.0
        })
    
    return targets
