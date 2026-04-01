let browserSkills = [];
let browserFilters = { effect_types: [], attributes: [] };
let selectedBrowserSkill = null;

async function openBrowser() {
    document.getElementById('browserModal').style.display = 'flex';
    await loadBrowserFilters();
    await loadBrowserIndex();
}

function closeBrowser() {
    document.getElementById('browserModal').style.display = 'none';
}

async function loadBrowserFilters() {
    try {
        const response = await fetch('/api/browser/filters');
        browserFilters = await response.json();
        
        const effectSelect = document.getElementById('browserEffectFilter');
        const attrSelect = document.getElementById('browserAttrFilter');
        
        effectSelect.innerHTML = '<option value="">All Effect Types</option>';
        browserFilters.effect_types.forEach(type => {
            effectSelect.innerHTML += `<option value="${type}">${type}</option>`;
        });
        
        attrSelect.innerHTML = '<option value="">All Attributes</option>';
        browserFilters.attributes.forEach(attr => {
            attrSelect.innerHTML += `<option value="${attr}">${attr}</option>`;
        });
    } catch (error) {
        console.error('Failed to load filters:', error);
    }
}

async function loadBrowserIndex() {
    const grid = document.getElementById('browserGrid');
    grid.innerHTML = '<div class="loading">Loading skills...</div>';
    
    try {
        const query = document.getElementById('browserSearch').value;
        const effectType = document.getElementById('browserEffectFilter').value;
        const attr = document.getElementById('browserAttrFilter').value;
        
        const params = new URLSearchParams();
        if (query) params.set('q', query);
        if (effectType) params.set('effect_type', effectType);
        if (attr) params.set('attribute', attr);
        
        const response = await fetch(`/api/browser/search?${params}`);
        browserSkills = await response.json();
        
        renderBrowserGrid();
        updateBrowserStats();
    } catch (error) {
        console.error('Failed to load skills:', error);
        grid.innerHTML = '<div class="loading">Error loading skills</div>';
    }
}

function renderBrowserGrid() {
    const grid = document.getElementById('browserGrid');
    
    if (browserSkills.length === 0) {
        grid.innerHTML = '<div class="loading">No skills found. Scan game files first.</div>';
        return;
    }
    
    grid.innerHTML = browserSkills.map(skill => {
        const previewHtml = skill.preview_path 
            ? `<img src="file://${skill.preview_path}" alt="preview" onerror="this.parentElement.innerHTML='<span class=\\'preview-placeholder\\'>No Preview</span>'" />`
            : `<span class="preview-placeholder">No Preview</span>`;
        
        const attrHtml = Object.keys(skill.attributes || {}).length > 0
            ? Object.entries(skill.attributes).slice(0, 3).map(([k, v]) => `${k}: ${v}`).join(', ')
            : 'No attributes';
        
        return `
            <div class="browser-card" data-id="${skill.skill_id}" onclick="selectBrowserSkill('${skill.skill_id}')">
                <div class="preview">${previewHtml}</div>
                <h4>${skill.name || 'UNKNOWN SKILL'}</h4>
                <p class="skill-id">${skill.skill_id}</p>
                <span class="effect-type">${skill.category || 'SHOOT'}</span>
                <p class="attributes">${attrHtml}</p>
            </div>
        `;
    }).join('');
}

function updateBrowserStats() {
    const stats = document.getElementById('browserStats');
    const total = browserSkills.length;
    const types = {};
    
    browserSkills.forEach(s => {
        const t = s.category || 'SHOOT';
        types[t] = (types[t] || 0) + 1;
    });
    
    const typeSummary = Object.entries(types).map(([t, c]) => `${t}: ${c}`).join(', ');
    stats.textContent = `Total: ${total} skills | ${typeSummary}`;
}

function selectBrowserSkill(skillId) {
    selectedBrowserSkill = skillId;
    
    document.querySelectorAll('.browser-card').forEach(card => {
        card.classList.toggle('selected', card.dataset.id === skillId);
    });
    
    const skill = browserSkills.find(s => s.skill_id === skillId);
    if (skill) {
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
        
        closeBrowser();
    }
}

document.getElementById('browserSearch').addEventListener('input', debounce(loadBrowserIndex, 300));
document.getElementById('browserEffectFilter').addEventListener('change', loadBrowserIndex);
document.getElementById('browserConfidenceFilter').addEventListener('change', loadBrowserIndex);
document.getElementById('browserAttrFilter').addEventListener('change', loadBrowserIndex);

function debounce(func, wait) {
    let timeout;
    return function(...args) {
        clearTimeout(timeout);
        timeout = setTimeout(() => func.apply(this, args), wait);
    };
}

document.addEventListener('keydown', function(e) {
    if (e.key === 'Escape') {
        closeBrowser();
    }
});
