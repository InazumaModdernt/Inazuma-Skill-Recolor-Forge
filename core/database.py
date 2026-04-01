import os
import json
import sqlite3
import logging
from pathlib import Path
from dataclasses import dataclass
from typing import Optional, List
from datetime import datetime

from core.paths import get_data_path
from core.logging_utils import log_database_write, log_error

logger = logging.getLogger(__name__)

SCHEMA_VERSION = 2

class SkillDatabase:
    def __init__(self, db_path: str = None):
        if db_path is None:
            db_path = get_data_path("skills.db")
        self.db_path = db_path
        self._init_database()
        self._ensure_migration()
        
    def _init_database(self):
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS skills (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                skill_id TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL,
                file_path TEXT NOT NULL,
                category TEXT,
                texture_refs TEXT,
                attributes TEXT,
                event_id TEXT,
                created_at TEXT NOT NULL,
                modified_at TEXT NOT NULL
            )
        """)
        
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS meta (
                key TEXT PRIMARY KEY,
                value TEXT
            )
        """)
        
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS recolor_presets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                skill_id TEXT NOT NULL,
                preset_name TEXT NOT NULL,
                colors TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (skill_id) REFERENCES skills(skill_id)
            )
        """)
        
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS scan_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_path TEXT NOT NULL,
                files_scanned INTEGER DEFAULT 0,
                skills_found INTEGER DEFAULT 0,
                scan_time TEXT NOT NULL
            )
        """)
        
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_skill_name ON skills(name)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_skill_category ON skills(category)")
        
        conn.commit()
        conn.close()
        
    def _get_schema_version(self) -> int:
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute("SELECT value FROM meta WHERE key = 'schema_version'")
            row = cursor.fetchone()
            conn.close()
            if row:
                return int(row[0])
            return 0
        except:
            return 0
    
    def _set_schema_version(self, version: int):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('schema_version', ?)", (str(version),))
        conn.commit()
        conn.close()
    
    def _get_table_columns(self, table_name: str) -> set:
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute(f"PRAGMA table_info({table_name})")
            columns = {row[1] for row in cursor.fetchall()}
            conn.close()
            return columns
        except:
            return set()
    
    def _ensure_migration(self):
        current_version = self._get_schema_version()
        
        if current_version < SCHEMA_VERSION:
            logger.info(f"Migration: upgrading schema from v{current_version} to v{SCHEMA_VERSION}")
            
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            skills_columns = self._get_table_columns("skills")
            
            if "category" not in skills_columns:
                try:
                    cursor.execute("ALTER TABLE skills ADD COLUMN category TEXT")
                    logger.info("Migration: added category column")
                except Exception as e:
                    logger.warning(f"Migration: could not add category column: {e}")
            
            if "event_id" not in skills_columns:
                try:
                    cursor.execute("ALTER TABLE skills ADD COLUMN event_id TEXT")
                    logger.info("Migration: added event_id column")
                except Exception as e:
                    logger.warning(f"Migration: could not add event_id column: {e}")
            
            cursor.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('schema_version', ?)", (str(SCHEMA_VERSION),))
            
            conn.commit()
            conn.close()
            
            logger.info("Migration completed successfully")
    
    def validate_schema(self) -> bool:
        required_columns = {"id", "skill_id", "name", "category"}
        skills_columns = self._get_table_columns("skills")
        
        missing = required_columns - skills_columns
        if missing:
            logger.warning(f"Schema validation: missing columns {missing}, triggering migration")
            self._ensure_migration()
            skills_columns = self._get_table_columns("skills")
            missing = required_columns - skills_columns
            return len(missing) == 0
        
        return True
    
    def add_skill(self, skill_data: dict):
        if not self.validate_schema():
            logger.error("Schema validation failed, cannot add skill")
            return
            
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT OR REPLACE INTO skills 
            (skill_id, name, file_path, category, texture_refs, attributes, event_id, created_at, modified_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            skill_data.get("skill_id", ""),
            skill_data.get("name", ""),
            skill_data.get("file_path", ""),
            skill_data.get("category", "SHOOT"),
            json.dumps(skill_data.get("texture_refs", [])),
            json.dumps(skill_data.get("attributes", {})),
            skill_data.get("event_id", ""),
            skill_data.get("created_at", datetime.now().isoformat()),
            skill_data.get("modified_at", datetime.now().isoformat())
        ))
        
        conn.commit()
        conn.close()
        
    def add_skills_batch(self, skills: List[dict]):
        if not self.validate_schema():
            logger.error("Schema validation failed, cannot add skills")
            return
            
        if not skills:
            return
            
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        now = datetime.now().isoformat()
        skills_data = []
        for s in skills:
            skills_data.append((
                s.get("skill_id", ""),
                s.get("name", ""),
                s.get("file_path", ""),
                s.get("category", "SHOOT"),
                json.dumps(s.get("texture_refs", [])),
                json.dumps(s.get("attributes", {})),
                s.get("event_id", ""),
                now,
                now
            ))
        
        cursor.executemany("""
            INSERT OR REPLACE INTO skills 
            (skill_id, name, file_path, category, texture_refs, attributes, event_id, created_at, modified_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, skills_data)
        
        conn.commit()
        conn.close()
        
    def get_all_skills(self) -> List[dict]:
        if not self.validate_schema():
            return []
            
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM skills ORDER BY name")
        rows = cursor.fetchall()
        conn.close()
        
        return self._rows_to_skills(rows)
    
    def search_skills(self, query: str, category: str = None) -> List[dict]:
        if not self.validate_schema():
            return []
            
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        if category:
            cursor.execute("""
                SELECT * FROM skills 
                WHERE (name LIKE ? OR skill_id LIKE ?) AND category = ?
                ORDER BY name
            """, (f"%{query}%", f"%{query}%", category))
        else:
            cursor.execute("""
                SELECT * FROM skills 
                WHERE name LIKE ? OR skill_id LIKE ?
                ORDER BY name
            """, (f"%{query}%", f"%{query}%"))
            
        rows = cursor.fetchall()
        conn.close()
        
        return self._rows_to_skills(rows)
    
    def get_skill_by_id(self, skill_id: str) -> Optional[dict]:
        if not self.validate_schema():
            return None
            
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM skills WHERE skill_id = ?", (skill_id,))
        row = cursor.fetchone()
        conn.close()
        
        if row:
            skills = self._rows_to_skills([row])
            return skills[0] if skills else None
        return None
    
    def get_skills_by_type(self, category: str) -> List[dict]:
        if not self.validate_schema():
            return []
            
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM skills WHERE category = ? ORDER BY name", (category,))
        rows = cursor.fetchall()
        conn.close()
        
        return self._rows_to_skills(rows)
    
    def _rows_to_skills(self, rows: list) -> List[dict]:
        skills = []
        for row in rows:
            if len(row) < 9:
                continue
                
            name = row[2] if row[2] else ""
            
            is_valid_name = self._is_valid_skill_name(name)
            if not is_valid_name:
                name = "UNKNOWN SKILL"
            
            skills.append({
                "id": row[0],
                "skill_id": row[1],
                "name": name,
                "file_path": row[3],
                "category": row[4] if row[4] else "SHOOT",
                "texture_refs": json.loads(row[5]) if row[5] else [],
                "attributes": json.loads(row[6]) if row[6] else {},
                "event_id": row[7] if len(row) > 7 else "",
                "created_at": row[8] if len(row) > 8 else "",
                "modified_at": row[9] if len(row) > 9 else ""
            })
        return skills
    
    def _is_valid_skill_name(self, name: str) -> bool:
        if not name or len(name) < 2:
            return False
        
        name_clean = name.strip().lower()
        
        if name_clean.isdigit():
            return False
        
        if name_clean.startswith("skill_") and len(name_clean) > 6 and name_clean[6:].isdigit():
            return False
        
        bad_patterns = ["null", "undefined", "none", "error", "debug", "trace"]
        if name_clean in bad_patterns:
            return False
        
        return True
    
    def save_preset(self, skill_id: str, preset_name: str, colors: dict):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO recolor_presets (skill_id, preset_name, colors, created_at)
            VALUES (?, ?, ?, ?)
        """, (skill_id, preset_name, json.dumps(colors), datetime.now().isoformat()))
        
        conn.commit()
        conn.close()
        log_database_write("preset", f"Saved preset {preset_name} for {skill_id}")
        
    def get_presets(self, skill_id: str = None) -> List[dict]:
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        if skill_id:
            cursor.execute("SELECT * FROM recolor_presets WHERE skill_id = ?", (skill_id,))
        else:
            cursor.execute("SELECT * FROM recolor_presets")
            
        rows = cursor.fetchall()
        conn.close()
        
        presets = []
        for row in rows:
            presets.append({
                "id": row[0],
                "skill_id": row[1],
                "preset_name": row[2],
                "colors": json.loads(row[3]),
                "created_at": row[4]
            })
        return presets
    
    def log_scan_session(self, game_path: str, files_scanned: int, skills_found: int):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO scan_sessions (game_path, files_scanned, skills_found, scan_time)
            VALUES (?, ?, ?, ?)
        """, (game_path, files_scanned, skills_found, datetime.now().isoformat()))
        
        conn.commit()
        conn.close()
        log_database_write("session", f"Scan logged: {files_scanned} files, {skills_found} skills")
        
    def get_stats(self) -> dict:
        if not self.validate_schema():
            return {"total_skills": 0, "skills_by_type": {}, "total__presets": 0}
            
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("SELECT COUNT(*) FROM skills")
        total_skills = cursor.fetchone()[0]
        
        cursor.execute("SELECT category, COUNT(*) FROM skills WHERE category IS NOT NULL GROUP BY category")
        type_counts = dict(cursor.fetchall())
        
        cursor.execute("SELECT COUNT(*) FROM recolor_presets")
        total_presets = cursor.fetchone()[0]
        
        conn.close()
        
        return {
            "total_skills": total_skills,
            "skills_by_type": type_counts,
            "total_presets": total_presets
        }
    
    def clear_skills(self):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("DELETE FROM skills")
        conn.commit()
        conn.close()
        logger.info("Cleared all skills from database")

def import_from_json(json_path: str, db_path: str = None):
    db = SkillDatabase(db_path)
    
    with open(json_path, "r", encoding="utf-8") as f:
        skills_data = json.load(f)
    
    imported = 0
    for entry in skills_data:
        skill_data = {
            "skill_id": entry.get("skill_id", entry.get("id", "")),
            "name": entry.get("name", ""),
            "file_path": entry.get("file_path", ""),
            "category": entry.get("category", "SHOOT"),
            "texture_refs": entry.get("texture_refs", []),
            "attributes": entry.get("attributes", {}),
            "event_id": entry.get("event_id", "")
        }
        db.add_skill(skill_data)
        imported += 1
        
    log_database_write("import", f"Imported {imported} skills from {json_path}")
    return imported