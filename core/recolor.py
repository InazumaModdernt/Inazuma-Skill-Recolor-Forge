import json
import logging
from pathlib import Path
from dataclasses import dataclass
from typing import Optional, List, Tuple

from core.paths import get_output_path
from core.logging_utils import log_error, log_warning

logger = logging.getLogger(__name__)

try:
    from PIL import Image, ImageColor
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False
    logger.warning("PIL not available - recolor functionality disabled")

@dataclass
class ColorTarget:
    name: str
    original_color: Tuple[int, int, int]
    target_color: Tuple[int, int, int]
    tolerance: int = 10

@dataclass
class RecolorPreset:
    name: str
    targets: List[ColorTarget]
    description: str = ""

class RecolorEngine:
    def __init__(self, output_dir: str = None):
        if output_dir is None:
            output_dir = get_output_path()
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
    def load_image(self, path: str) -> Optional[Image.Image]:
        if not PIL_AVAILABLE:
            log_warning("RecolorEngine", "PIL not available")
            return None
            
        try:
            return Image.open(path)
        except Exception as e:
            log_error("RecolorEngine.load_image", e)
            return None
    
    def save_output(self, img: Image.Image, filename: str) -> Optional[str]:
        try:
            output_path = self.output_dir / filename
            img.save(str(output_path))
            logger.info(f"Saved recolored image to {output_path}")
            return str(output_path)
        except Exception as e:
            log_error("RecolorEngine.save_output", e)
            return None
    
    def apply_recolor(self, img: Image.Image, color_mappings: dict) -> Optional[Image.Image]:
        if not PIL_AVAILABLE:
            return None
            
        try:
            img = img.convert("RGBA")
            new_img = Image.new("RGBA", img.size)
            
            for y in range(img.height):
                for x in range(img.width):
                    pixel = img.getpixel((x, y))
                    
                    if pixel[3] < 128:
                        new_img.putpixel((x, y), pixel)
                        continue
                        
                    rgb = pixel[:3]
                    mapped = False
                    
                    for orig_hex, new_hex in color_mappings.items():
                        orig = ImageColor.getcolor(orig_hex, "RGB")
                        new = ImageColor.getcolor(new_hex, "RGB")
                        
                        if self._color_distance(rgb, orig) <= 30:
                            new_img.putpixel((x, y), (*new, pixel[3]))
                            mapped = True
                            break
                    
                    if not mapped:
                        new_img.putpixel((x, y), pixel)
                        
            return new_img
        except Exception as e:
            log_error("RecolorEngine.apply_recolor", e)
            return None
    
    def _color_distance(self, c1: Tuple[int, int, int], c2: Tuple[int, int, int]) -> int:
        return int(((c1[0] - c2[0])**2 + (c1[1] - c2[1])**2 + (c1[2] - c2[2])**2) ** 0.5)
    
    def hex_to_rgb(self, hex_color: str) -> Tuple[int, int, int]:
        return ImageColor.getcolor(hex_color, "RGB")
    
    def rgb_to_hex(self, rgb: Tuple[int, int, int]) -> str:
        return "#{:02x}{:02x}{:02x}".format(*rgb)
    
    def apply_preset(self, input_path: str, preset: RecolorPreset, output_name: str = None) -> Optional[str]:
        img = self.load_image(input_path)
        if not img:
            return None
            
        color_mappings = {}
        for target in preset.targets:
            orig_hex = self.rgb_to_hex(target.original_color)
            new_hex = self.rgb_to_hex(target.target_color)
            color_mappings[orig_hex] = new_hex
            
        recolored = self.apply_recolor(img, color_mappings)
        if not recolored:
            return None
        
        if output_name is None:
            output_name = Path(input_path).stem + "_recolored.png"
        else:
            output_name = f"{output_name}.png"
            
        return self.save_output(recolored, output_name)
    
    def batch_recolor(self, input_paths: List[str], preset: RecolorPreset) -> List[str]:
        results = []
        for path in input_paths:
            result = self.apply_preset(path, preset)
            if result:
                results.append(result)
        return results

class TextureParser:
    def __init__(self):
        self.supported_formats = [".png", ".dds", ".tga", ".btx", ".gtx"]
        
    def is_texture_file(self, path: str) -> bool:
        return Path(path).suffix.lower() in self.supported_formats
    
    def parse_gt4x(self, path: str) -> Optional[dict]:
        try:
            import struct
            with open(path, "rb") as f:
                header = f.read(64)
                
            magic = header[:4]
            
            if magic == b"GT4X":
                return {
                    "format": "gt4x",
                    "version": header[4:8].hex(),
                    "width": struct.unpack("<I", header[8:12])[0] if len(header) >= 12 else 0,
                    "height": struct.unpack("<I", header[12:16])[0] if len(header) >= 16 else 0,
                }
                
        except Exception as e:
            logger.debug(f"Failed to parse gt4x {path}: {e}")
            
        return None
    
    def parse_dds(self, path: str) -> Optional[dict]:
        try:
            import struct
            with open(path, "rb") as f:
                header = f.read(148)
                
            if header[:4] == b"DDS ":
                return {
                    "format": "dds",
                    "height": struct.unpack("<I", header[8:12])[0],
                    "width": struct.unpack("<I", header[12:16])[0],
                }
                
        except Exception as e:
            logger.debug(f"Failed to parse dds {path}: {e}")
            
        return None

def create_fire_preset() -> RecolorPreset:
    return RecolorPreset(
        name="Fire",
        description="Warm red/orange/yellow fire colors",
        targets=[
            ColorTarget("primary_fire", (255, 0, 0), (255, 80, 0)),
            ColorTarget("secondary_fire", (255, 128, 0), (255, 200, 0)),
            ColorTarget("accent", (255, 255, 0), (255, 255, 200)),
        ]
    )

def create_ice_preset() -> RecolorPreset:
    return RecolorPreset(
        name="Ice",
        description="Cool blue/cyan/white ice colors",
        targets=[
            ColorTarget("primary_ice", (255, 0, 0), (0, 128, 255)),
            ColorTarget("secondary_ice", (255, 128, 0), (128, 255, 255)),
            ColorTarget("accent", (255, 255, 0), (200, 240, 255)),
        ]
    )

def create_wind_preset() -> RecolorPreset:
    return RecolorPreset(
        name="Wind",
        description="Light green/white wind colors",
        targets=[
            ColorTarget("primary_wind", (255, 0, 0), (180, 255, 180)),
            ColorTarget("secondary_wind", (255, 128, 0), (220, 255, 220)),
            ColorTarget("accent", (255, 255, 0), (255, 255, 255)),
        ]
    )

def create_darkness_preset() -> RecolorPreset:
    return RecolorPreset(
        name="Darkness",
        description="Deep purple/black darkness colors",
        targets=[
            ColorTarget("primary_dark", (255, 0, 0), (80, 0, 120)),
            ColorTarget("secondary_dark", (255, 128, 0), (40, 0, 80)),
            ColorTarget("accent", (255, 255, 0), (60, 20, 100)),
        ]
    )

BUILTIN_PRESETS = {
    "fire": create_fire_preset(),
    "ice": create_ice_preset(),
    "wind": create_wind_preset(),
    "darkness": create_darkness_preset(),
}

def load_custom_preset(path: str) -> Optional[RecolorPreset]:
    try:
        with open(path, "r") as f:
            data = json.load(f)
            
        targets = []
        for t in data.get("targets", []):
            targets.append(ColorTarget(
                name=t["name"],
                original_color=tuple(t["original"]),
                target_color=tuple(t["target"]),
                tolerance=t.get("tolerance", 10)
            ))
            
        return RecolorPreset(
            name=data["name"],
            description=data.get("description", ""),
            targets=targets
        )
        
    except Exception as e:
        log_error("load_custom_preset", e)
        return None
