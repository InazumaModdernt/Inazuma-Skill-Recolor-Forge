import os
import sys

core_path = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, core_path)

from flask import Flask, render_template, jsonify, request, send_file
import logging
from pathlib import Path
from core.database import SkillDatabase
from core.recolor_engine import RecolorEngine, get_preset_targets, PRESET_TRANSFORMS
from core.scanner import load_config, scan_and_build_database
from core.paths import get_path, get_data_path, get_output_path
from core.logging_utils import setup_logging
from ui.skill_browser import load_skill_index, search_skills, get_skill_by_id, get_filter_options, get_browser
import io
import base64

logger = setup_logging(logging.INFO)

app = Flask(__name__, template_folder="templates", static_folder="static")

DB_PATH = get_data_path("skills.db")
db = SkillDatabase(DB_PATH)
recolor_engine = RecolorEngine(get_output_path())

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/skills")
def get_skills():
    query = request.args.get("q", "")
    category = request.args.get("type", "")
    
    if query or category:
        skills = db.search_skills(query, category if category else "")
    else:
        skills = db.get_all_skills()
    
    return jsonify(skills)

@app.route("/api/skills/<skill_id>")
def get_skill(skill_id):
    skill = db.get_skill_by_id(skill_id)
    if skill:
        return jsonify(skill)
    return jsonify({"error": "Skill not found"}), 404

@app.route("/api/skills/by-type/<effect_type>")
def get_skills_by_type(effect_type):
    skills = db.get_skills_by_type(effect_type)
    return jsonify(skills)

@app.route("/api/stats")
def get_stats():
    return jsonify(db.get_stats())

@app.route("/api/browser/index")
def browser_index():
    return jsonify(load_skill_index())

@app.route("/api/browser/search")
def browser_search():
    query = request.args.get("q", "")
    effect_type = request.args.get("effect_type", "")
    attribute = request.args.get("attribute", "")
    
    filters = {}
    if effect_type:
        filters["effect_type"] = effect_type
    if attribute:
        filters["attribute"] = attribute
    
    return jsonify(search_skills(query, filters))

@app.route("/api/browser/skill/<skill_id>")
def browser_skill(skill_id):
    skill = get_skill_by_id(skill_id)
    if skill:
        return jsonify(skill)
    return jsonify({"error": "Skill not found"}), 404

@app.route("/api/browser/filters")
def browser_filters():
    return jsonify(get_filter_options())

@app.route("/api/presets")
def get_presets():
    custom_presets = db.get_presets()
    return jsonify({
        "builtin": PRESET_TRANSFORMS,
        "custom": custom_presets
    })

@app.route("/api/scan", methods=["POST"])
def scan_game():
    data = request.json
    game_path = data.get("path", "")
    
    if not game_path or not Path(game_path).exists():
        return jsonify({"error": "Invalid game path"}), 400
    
    try:
        config = load_config()
        config.game_path = game_path
        raw_skills, semantic_skills = scan_and_build_database(game_path, config, db)
        
        db.log_scan_session(game_path, len(raw_skills), len(semantic_skills))
        
        logger.info(f"Scan completed: {len(semantic_skills)} valid skills with resolved names")
        
        return jsonify({
            "success": True,
            "files_scanned": len(raw_skills),
            "skills_found": len(semantic_skills)
        })
    except Exception as e:
        logger.error(f"Scan failed: {e}")
        return jsonify({"error": str(e)}), 500

@app.route("/api/recolor", methods=["POST"])
def recolor_skill():
    data = request.json
    skill_id = data.get("skill_id")
    preset_name = data.get("preset")
    custom_targets = data.get("targets", [])
    
    skill = db.get_skill_by_id(skill_id)
    if not skill:
        return jsonify({"error": "Skill not found"}), 404
    
    texture_files = skill.get("texture_refs", [])
    if not texture_files:
        return jsonify({"error": "No textures to recolor"}), 400
    
    targets = custom_targets if custom_targets else get_preset_targets(preset_name)
    if not targets and preset_name:
        return jsonify({"error": "Invalid preset"}), 400
    
    results = recolor_engine.batch_recolor(texture_files, targets)
    
    db.save_preset(skill_id, preset_name, {"targets": targets})
    
    return jsonify({
        "success": True,
        "output_files": results
    })

@app.route("/api/recolor/preview", methods=["POST"])
def recolor_preview():
    data = request.json
    image_path = data.get("image_path")
    preset_name = data.get("preset")
    custom_targets = data.get("targets", [])
    
    if not image_path:
        return jsonify({"error": "No image path provided"}), 400
    
    targets = custom_targets if custom_targets else get_preset_targets(preset_name)
    if not targets and preset_name:
        return jsonify({"error": "Invalid preset"}), 400
    
    img = recolor_engine.load_image(image_path)
    if not img:
        return jsonify({"error": "Failed to load image"}), 400
    
    preview = recolor_engine.get_preview(img, targets)
    if not preview:
        return jsonify({"error": "Failed to generate preview"}), 400
    
    buf = io.BytesIO()
    preview.save(buf, format='PNG')
    buf.seek(0)
    
    return send_file(buf, mimetype='image/png')

@app.route("/api/recolor/presets")
def get_recolor_presets():
    return jsonify(PRESET_TRANSFORMS)

@app.route("/api/export", methods=["POST"])
def export_recolored():
    data = request.json
    skill_ids = data.get("skill_ids", [])
    preset_name = data.get("preset")
    custom_targets = data.get("targets", [])
    
    if not skill_ids or not preset_name:
        return jsonify({"error": "Missing parameters"}), 400
    
    targets = custom_targets if custom_targets else get_preset_targets(preset_name)
    if not targets:
        return jsonify({"error": "Invalid preset"}), 400
    
    exported = []
    for skill_id in skill_ids:
        skill = db.get_skill_by_id(skill_id)
        if skill and skill.get("texture_refs"):
            results = recolor_engine.batch_recolor(skill["texture_refs"], targets)
            exported.extend(results)
    
    return jsonify({
        "success": True,
        "exported_files": exported
    })

def init_folders():
    from pathlib import Path
    Path(get_path("data")).mkdir(parents=True, exist_ok=True)
    Path(get_path("output")).mkdir(parents=True, exist_ok=True)
    Path(get_path("presets")).mkdir(parents=True, exist_ok=True)
    Path(get_path("logs")).mkdir(parents=True, exist_ok=True)
    Path(get_path("templates")).mkdir(parents=True, exist_ok=True)
    Path(get_path("static")).mkdir(parents=True, exist_ok=True)

if __name__ == "__main__":
    init_folders()
    logger.info("Starting Inazuma Skill Recolor Toolkit v2")
    app.run(debug=True, port=5000)
