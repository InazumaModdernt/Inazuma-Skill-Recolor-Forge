let selectedSkillId = null;
let currentSkills = [];
let selectedSkillIds = [];

async function loadSkills(query = '', type = '') {
    const gallery = document.getElementById('gallery');
    gallery.innerHTML = '<div class="loading">Loading skills...</div>';
    
    try {
        const url = new URL('/api/skills', window.location);
        if (query) url.searchParams.set('q', query);
        if (type) url.searchParams.set('type', type);
        
        const response = await fetch(url);
        const skills = await response.json();
        currentSkills = skills;
        
        renderGallery(skills);
        updateStats();
    } catch (error) {
        gallery.innerHTML = '<div class="loading">Error loading skills</div>';
        console.error(error);
    }
}

function renderGallery(skills) {
    const gallery = document.getElementById('gallery');
    
    if (skills.length === 0) {
        gallery.innerHTML = '<div class="loading">No skills found. Scan game files first.</div>';
        return;
    }
    
    gallery.innerHTML = skills.map(skill => `
        <div class="skill-card" data-id="${skill.skill_id}" onclick="selectSkill('${skill.skill_id}')">
            <h4>${skill.name || 'UNKNOWN SKILL'}</h4>
            <span class="type">${skill.category || 'SHOOT'}</span>
        </div>
    `).join('');
}

async function selectSkill(skillId) {
    selectedSkillId = skillId;
    
    document.querySelectorAll('.skill-card').forEach(card => {
        card.classList.toggle('selected', card.dataset.id === skillId);
    });
    
    try {
        const response = await fetch(`/api/skills/${skillId}`);
        const skill = await response.json();
        
        document.getElementById('skillPanel').style.display = 'block';
        document.getElementById('skillName').textContent = skill.name || 'UNKNOWN SKILL';
        document.getElementById('skillId').textContent = skill.skill_id;
        document.getElementById('skillType').textContent = skill.category || 'SHOOT';
        document.getElementById('skillFile').textContent = skill.file_path || '-';
        
        const textureList = document.getElementById('textureList');
        if (skill.texture_refs && skill.texture_refs.length > 0) {
            textureList.innerHTML = skill.texture_refs.map(t => `<li>${t}</li>`).join('');
        } else {
            textureList.innerHTML = '<li>No textures found</li>';
        }
        
        loadPresets();
    } catch (error) {
        console.error('Error loading skill details:', error);
    }
}

async function updateStats() {
    try {
        const response = await fetch('/api/stats');
        const stats = await response.json();
        
        const typeCounts = Object.entries(stats.skills_by_type || {})
            .map(([type, count]) => `${type}: ${count}`)
            .join(', ');
        
        document.getElementById('stats').textContent = 
            `Total Skills: ${stats.total_skills} | ${typeCounts || 'No types detected'}`;
    } catch (error) {
        console.error('Error loading stats:', error);
    }
}

async function loadPresets() {
    try {
        const response = await fetch('/api/presets');
        const data = await response.json();
        
        const savedList = document.getElementById('savedPresets');
        if (data.custom && data.custom.length > 0) {
            savedList.innerHTML = data.custom.map(p => `
                <li onclick="applyCustomPreset('${p.id}')">${p.preset_name}</li>
            `).join('');
        } else {
            savedList.innerHTML = '<li>No custom presets saved</li>';
        }
    } catch (error) {
        console.error('Error loading presets:', error);
    }
}

async function scanGame() {
    const gamePath = document.getElementById('gamePath').value;
    if (!gamePath) {
        alert('Please enter a game directory path');
        return;
    }
    
    const btn = document.getElementById('scanBtn');
    btn.disabled = true;
    btn.textContent = 'Scanning...';
    
    try {
        const response = await fetch('/api/scan', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ path: gamePath })
        });
        
        const result = await response.json();
        
        if (result.success) {
            alert(`Scan complete! Found ${result.skills_found} skills.`);
            loadSkills();
        } else {
            alert('Scan failed: ' + result.error);
        }
    } catch (error) {
        alert('Scan error: ' + error.message);
    } finally {
        btn.disabled = false;
        btn.textContent = 'Scan Game Files';
    }
}

async function applyPreset() {
    if (!selectedSkillId) {
        alert('Please select a skill first');
        return;
    }
    
    const preset = document.getElementById('presetSelect').value;
    if (!preset) {
        alert('Please select a preset');
        return;
    }
    
    try {
        const response = await fetch('/api/recolor', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                skill_id: selectedSkillId,
                preset: preset
            })
        });
        
        const result = await response.json();
        
        if (result.success) {
            alert('Recolor applied! Output: ' + result.output_files.join(', '));
        } else {
            alert('Recolor failed: ' + result.error);
        }
    } catch (error) {
        alert('Recolor error: ' + error.message);
    }
}

async function applyCustomPreset(presetId) {
    if (!selectedSkillId) {
        alert('Please select a skill first');
        return;
    }
    
    try {
        const response = await fetch('/api/recolor', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                skill_id: selectedSkillId,
                preset: `custom_${presetId}`
            })
        });
        
        const result = await response.json();
        
        if (result.success) {
            alert('Custom preset applied!');
        }
    } catch (error) {
        console.error('Error applying custom preset:', error);
    }
}

document.getElementById('searchInput').addEventListener('input', (e) => {
    const type = document.getElementById('typeFilter').value;
    loadSkills(e.target.value, type);
});

document.getElementById('typeFilter').addEventListener('change', (e) => {
    const query = document.getElementById('searchInput').value;
    loadSkills(query, e.target.value);
});

document.getElementById('scanBtn').addEventListener('click', scanGame);
document.getElementById('applyPreset').addEventListener('click', applyPreset);

loadSkills();
updateStats();
