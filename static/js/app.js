/**
 * app.js — IPL Analytics Platform v5
 *
 * Table-based free XI selection:
 *   - Sortable columns (Matches, Runs, Wickets, SR, Economy, Bat ⭐)
 *   - Role filter buttons (All, Batter, WK-Batter, All Rounder, Bowler, Spinner, Fast Bowler)
 *   - Search by player name
 *   - Player profile popup on name click
 *   - Franchise browse via dropdown
 *   - Team composition validation
 *   - Professional IPL team brand colors per franchise
 *   - Season history for every player
 */

// ── IPL Team Brand Colors ───────────────────────────────────────
const TEAM_COLORS = {
  CSK:  { c1: '#F5C518', c2: '#00498C', glow: 'rgba(245,197,24,0.25)'  },
  MI:   { c1: '#004B8D', c2: '#A2BFDE', glow: 'rgba(0,75,141,0.30)'    },
  RCB:  { c1: '#C8102E', c2: '#FFD700', glow: 'rgba(200,16,46,0.28)'   },
  KKR:  { c1: '#3A225D', c2: '#F5C518', glow: 'rgba(58,34,93,0.38)'    },
  DC:   { c1: '#0078BC', c2: '#EF1C25', glow: 'rgba(0,120,188,0.28)'   },
  DC2:  { c1: '#F47920', c2: '#002D62', glow: 'rgba(244,121,32,0.28)'  },  // Deccan Chargers
  SRH:  { c1: '#F26522', c2: '#F9A61A', glow: 'rgba(242,101,34,0.28)'  },
  RR:   { c1: '#E91E8C', c2: '#254AA5', glow: 'rgba(233,30,140,0.26)'  },
  PBKS: { c1: '#ED1B24', c2: '#A7A9AC', glow: 'rgba(237,27,36,0.26)'   },
  GT:   { c1: '#1B5BA8', c2: '#B5985A', glow: 'rgba(27,91,168,0.28)'   },
  LSG:  { c1: '#00B5DA', c2: '#A72056', glow: 'rgba(0,181,218,0.26)'   },
  GL:   { c1: '#E87722', c2: '#00538B', glow: 'rgba(232,119,34,0.26)'  },  // Gujarat Lions
  KTK:  { c1: '#D71920', c2: '#FECC00', glow: 'rgba(215,25,32,0.26)'   },  // Kochi Tuskers
  RPS:  { c1: '#6A2C91', c2: '#F7A721', glow: 'rgba(106,44,145,0.28)'  },  // Rising Pune
  PW:   { c1: '#2CB5E8', c2: '#74C9E5', glow: 'rgba(44,181,232,0.26)'  },  // Pune Warriors
};

function getTeamColors(shortName) {
  return TEAM_COLORS[shortName?.toUpperCase()] || { c1: '#FF6B35', c2: '#FFD700', glow: 'rgba(255,107,53,0.20)' };
}

function applyTeamColors(teamNum, shortName) {
  const tc = getTeamColors(shortName);
  const prefix = teamNum === 1 ? '--t1' : '--t2';
  document.documentElement.style.setProperty(`${prefix}-color`,  tc.c1);
  document.documentElement.style.setProperty(`${prefix}-color2`, tc.c2);
  document.documentElement.style.setProperty(`${prefix}-glow`,   tc.glow);
}

// ── Role → CSS colour class ────────────────────────────────────────────────
function roleClass(ipl_role) {
  if (!ipl_role) return 'role-tag-other';
  const r = ipl_role.toLowerCase();
  if (r.includes('wicket'))             return 'role-tag-wk';
  if (r === 'batting allrounder')       return 'role-tag-ar';
  if (r.includes('bowling allrounder')) return 'role-tag-bowl-ar';
  if (r === 'batter')                   return 'role-tag-bat';
  if (r === 'fast bowler')              return 'role-tag-fast';
  if (r === 'spinner')                  return 'role-tag-spin';
  return 'role-tag-other';
}

// ── Global state ───────────────────────────────────────────────────────────
const selectedPlayers    = { 1: [], 2: [] };
const MAX_XI             = 11;
const TEAM_PLAYERS_CACHE = {};

// ── Modal state ────────────────────────────────────────────────────────────
let modalTeamNum    = null;
let modalQuery      = '';
let modalTeamId     = null;
let modalRoleFilter = 'all';
let modalSortCol    = 'batting_rating';
let modalSortDir    = -1;           // -1 = descending, 1 = ascending

// ══════════════════════════════════════════════════════════════════════════
// DATA LOADING
// ══════════════════════════════════════════════════════════════════════════

async function loadTeamPlayers(teamId) {
  if (TEAM_PLAYERS_CACHE[teamId]) return TEAM_PLAYERS_CACHE[teamId];
  try {
    const res  = await fetch(`/api/players?team_id=${teamId}`);
    const data = await res.json();
    const seen = new Set();
    TEAM_PLAYERS_CACHE[teamId] = data.filter(p => {
      if (seen.has(p.player_id)) return false;
      seen.add(p.player_id);
      return true;
    });
    return TEAM_PLAYERS_CACHE[teamId];
  } catch (e) {
    console.error('[IPL] loadTeamPlayers error:', e);
    return (TEAM_PLAYERS_CACHE[teamId] = []);
  }
}

// ══════════════════════════════════════════════════════════════════════════
// SQUAD SELECTION MODAL — BUILD DOM
// ══════════════════════════════════════════════════════════════════════════

function ensureSquadModal() {
  if (document.getElementById('squadModal')) return;
  const el = document.createElement('div');
  el.id        = 'squadModal';
  el.className = 'pm-overlay';
  el.innerHTML = `
  <div class="pm-box" id="smBox">

    <!-- Header -->
    <div class="pm-header">
      <div class="pm-header-left">
        <span class="pm-slot-icon" id="smTeamIcon">🏏</span>
        <div>
          <div class="pm-title"    id="smTitle">Select Your Playing XI</div>
          <div class="pm-subtitle" id="smSubtitle">Choose exactly 11 players</div>
        </div>
      </div>
      <div style="display:flex;align-items:center;gap:0.75rem;">
        <span class="sm-xi-badge" id="smXiBadge">0 / 11</span>
        <button class="pm-close" onclick="closeSquadModal()">✕</button>
      </div>
    </div>

    <!-- Search + Franchise Filter -->
    <div class="pm-controls">
      <div class="pm-search-wrap">
        <span class="pm-search-icon">🔍</span>
        <input type="text" id="smSearch" class="pm-search-input"
               placeholder="Search player name…"
               oninput="onSmSearch(this.value)" autocomplete="off">
      </div>
      <select class="sm-team-filter" id="smTeamFilter"
              onchange="onSmTeamFilter(this.value)">
        <option value="">🏠 My Franchise</option>
      </select>
    </div>

    <!-- Role Filter Buttons -->
    <div class="pm-role-filters" id="smRoleFilters">
      <button class="pm-role-btn active" data-role="all"               onclick="setRoleFilter('all')">👥 All</button>
      <button class="pm-role-btn"        data-role="Batter"            onclick="setRoleFilter('Batter')">🏏 Batter</button>
      <button class="pm-role-btn"        data-role="Wicket Keeper"     onclick="setRoleFilter('Wicket Keeper')">🧤 WK-Batter</button>
      <button class="pm-role-btn"        data-role="Batting Allrounder" onclick="setRoleFilter('Batting Allrounder')">🌟 All Rounder</button>
      <button class="pm-role-btn"        data-role="Fast Bowler"       onclick="setRoleFilter('Fast Bowler')">⚡ Fast Bowler</button>
      <button class="pm-role-btn"        data-role="Spinner"           onclick="setRoleFilter('Spinner')">🌀 Spinner</button>
      <button class="pm-role-btn"        data-role="bowling"           onclick="setRoleFilter('bowling')">🎳 All Bowlers</button>
    </div>

    <!-- Count row -->
    <div class="pm-count-row">
      <span id="smCountNote" class="pm-count-label">Loading…</span>
      <span class="pm-taken-note">Click ✓ to add · Click name for player profile</span>
    </div>

    <!-- Scrollable Table Wrapper -->
    <div class="sm-table-wrap" id="smTableWrap">
      <table class="squad-table" id="smTable">
        <thead>
          <tr>
            <th class="col-select">Pick</th>
            <th class="col-name">Player</th>
            <th class="col-role">Role</th>
            <th class="col-seasons">Seasons With Club</th>
            <th class="col-num sortable" onclick="setSort('matches')">
              M <span class="sort-icon" id="sort-matches">↕</span>
            </th>
            <th class="col-num sortable" onclick="setSort('runs')">
              Runs <span class="sort-icon" id="sort-runs">↕</span>
            </th>
            <th class="col-num sortable" onclick="setSort('wickets')">
              Wkts <span class="sort-icon" id="sort-wickets">↕</span>
            </th>
            <th class="col-num sortable" onclick="setSort('strike_rate')">
              SR <span class="sort-icon" id="sort-strike_rate">↕</span>
            </th>
            <th class="col-num sortable" onclick="setSort('economy')">
              Eco <span class="sort-icon" id="sort-economy">↕</span>
            </th>
            <th class="col-num sortable" onclick="setSort('batting_rating')">
              Bat⭐ <span class="sort-icon" id="sort-batting_rating">↓</span>
            </th>
          </tr>
        </thead>
        <tbody id="smTableBody">
          <tr><td colspan="10" class="sm-loading-row">
            <div class="spinner" style="width:28px;height:28px;border-width:2px;margin:0 auto 0.5rem;"></div>
            Loading squad…
          </td></tr>
        </tbody>
      </table>
    </div>

    <!-- Footer -->
    <div class="sm-footer">
      <div class="sm-footer-info">
        <span id="smFooterCount" class="sm-footer-count">0 / 11 selected</span>
        <span class="sm-validation" id="smValidation"></span>
      </div>
      <button class="sm-confirm-btn" id="smConfirmBtn" onclick="confirmSquad()" disabled>
        ✅ Confirm XI
      </button>
    </div>

  </div>`;

  el.addEventListener('click', ev => { if (ev.target === el) closeSquadModal(); });
  document.body.appendChild(el);
}

// ══════════════════════════════════════════════════════════════════════════
// MODAL OPEN / CLOSE
// ══════════════════════════════════════════════════════════════════════════

async function openSquadModal(teamNum) {
  ensureSquadModal();

  const teamSel  = document.getElementById(`team${teamNum}`);
  const teamId   = teamSel?.value;
  const teamName = teamSel?.selectedOptions[0]?.textContent?.trim() || `Team ${teamNum}`;

  modalTeamNum    = teamNum;
  modalQuery      = '';
  modalTeamId     = teamId;
  modalRoleFilter = 'all';
  modalSortCol    = 'batting_rating';
  modalSortDir    = -1;

  document.getElementById('smTeamIcon').textContent  = teamNum === 1 ? '🔵' : '🟣';
  document.getElementById('smTitle').textContent     = `${teamName} — Select Playing XI`;
  document.getElementById('smSubtitle').textContent  = `Pick any 11 · browse other franchises via the dropdown`;
  document.getElementById('smSearch').value          = '';

  // Reset role filter
  document.querySelectorAll('#smRoleFilters .pm-role-btn').forEach(b =>
    b.classList.toggle('active', b.dataset.role === 'all'));

  populateSmTeamFilter(teamNum, teamId);
  updateSmBadge();
  updateConfirmBtn();
  updateSortIcons();

  const overlay = document.getElementById('squadModal');
  overlay.classList.add('open');
  document.body.style.overflow = 'hidden';

  setTimeout(() => document.getElementById('smSearch')?.focus(), 80);
  await renderSmTable();
}

function closeSquadModal() {
  const overlay = document.getElementById('squadModal');
  if (overlay) { overlay.classList.remove('open'); document.body.style.overflow = ''; }
  modalTeamNum = null;
}

// ── Franchise dropdown ────────────────────────────────
function populateSmTeamFilter(teamNum, myTeamId) {
  const sel = document.getElementById('smTeamFilter');
  if (!sel) return;
  const opts = document.getElementById('team1')?.querySelectorAll('option') || [];
  sel.innerHTML = `<option value="">🏠 My Franchise</option>`;
  opts.forEach(opt => {
    if (!opt.value) return;
    const o       = document.createElement('option');
    o.value       = opt.value;
    o.textContent = (opt.value === myTeamId ? '★ ' : '') + opt.textContent.trim();
    sel.appendChild(o);
  });
  sel.value = '';
}

async function onSmTeamFilter(val) {
  const myTeamId = document.getElementById(`team${modalTeamNum}`)?.value;
  modalTeamId    = val || myTeamId;
  modalQuery     = '';
  document.getElementById('smSearch').value = '';
  await renderSmTable();
}

// ── Role filter ───────────────────────────────────────
function setRoleFilter(role) {
  modalRoleFilter = role;
  document.querySelectorAll('#smRoleFilters .pm-role-btn').forEach(b =>
    b.classList.toggle('active', b.dataset.role === role));
  renderSmTable();
}

// ── Sort columns ──────────────────────────────────────
function setSort(col) {
  if (modalSortCol === col) {
    modalSortDir = -modalSortDir;
  } else {
    modalSortCol = col;
    modalSortDir = -1;
  }
  updateSortIcons();
  renderSmTable();
}

function updateSortIcons() {
  const cols = ['matches','runs','wickets','strike_rate','economy','batting_rating'];
  cols.forEach(c => {
    const el = document.getElementById(`sort-${c}`);
    if (!el) return;
    if (c === modalSortCol) {
      el.textContent = modalSortDir === -1 ? '↓' : '↑';
      el.className   = 'sort-icon sort-active';
    } else {
      el.textContent = '↕';
      el.className   = 'sort-icon';
    }
  });
}

// ── Search ────────────────────────────────────────────
async function onSmSearch(val) {
  modalQuery = val.toLowerCase().trim();
  await renderSmTable();
}

// ══════════════════════════════════════════════════════════════════════════
// RENDER SQUAD TABLE
// ══════════════════════════════════════════════════════════════════════════

async function renderSmTable() {
  const tbody = document.getElementById('smTableBody');
  if (!tbody || modalTeamNum === null) return;

  tbody.innerHTML = `<tr><td colspan="10" class="sm-loading-row">
    <div class="spinner" style="width:28px;height:28px;border-width:2px;margin:0 auto 0.5rem;"></div>
    Loading squad…
  </td></tr>`;

  const players  = modalTeamId ? await loadTeamPlayers(modalTeamId) : [];
  const selIds   = new Set(selectedPlayers[modalTeamNum].map(p => String(p.player_id)));
  const myTeamId = document.getElementById(`team${modalTeamNum}`)?.value;

  // ── 1. Name search ───────────────────────────────────
  let pool = modalQuery
    ? players.filter(p => p.player_name.toLowerCase().includes(modalQuery))
    : [...players];

  // ── 2. Role filter ───────────────────────────────────
  if (modalRoleFilter !== 'all') {
    pool = pool.filter(p => {
      const r = (p.ipl_role || '').toLowerCase();
      switch (modalRoleFilter) {
        case 'Batter':             return r === 'batter';
        case 'Wicket Keeper':      return r.includes('wicket');
        case 'Batting Allrounder': return r === 'batting allrounder';
        case 'Fast Bowler':        return r === 'fast bowler' || (r.includes('bowling allrounder') && !r.includes('spin'));
        case 'Spinner':            return r === 'spinner' || r.includes('bowling allrounder (spin)');
        case 'bowling':            return r.includes('fast bowler') || r.includes('spinner') || r.includes('bowling allrounder');
        default:                   return r === modalRoleFilter.toLowerCase();
      }
    });
  }

  // ── 3. Sort ──────────────────────────────────────────
  pool.sort((a, b) => {
    const aSel = selIds.has(String(a.player_id));
    const bSel = selIds.has(String(b.player_id));
    // Selected always float to top
    if (aSel !== bSel) return aSel ? -1 : 1;
    const av = parseFloat(a[modalSortCol] || 0);
    const bv = parseFloat(b[modalSortCol] || 0);
    return (av - bv) * modalSortDir;
  });

  const totalCount = pool.length;
  document.getElementById('smCountNote').textContent =
    `${totalCount} player${totalCount !== 1 ? 's' : ''} shown`;

  if (!pool.length) {
    tbody.innerHTML = `<tr><td colspan="10" class="pm-empty-row">
      <div style="font-size:2rem;margin-bottom:0.5rem;">🔍</div>
      No players found${modalQuery ? ` for "<strong>${modalQuery}</strong>"` : ''}.
    </td></tr>`;
    return;
  }

  const xiFull = selectedPlayers[modalTeamNum].length >= MAX_XI;

  // Escape helper
  const esc = s => String(s || '').replace(/\\/g, '\\\\').replace(/'/g, "\\'").replace(/"/g, '&quot;');

  tbody.innerHTML = pool.map(p => {
    const pid      = String(p.player_id);
    const isSel    = selIds.has(pid);
    const isLocked = xiFull && !isSel;
    const showTeam = p.short_name && String(modalTeamId) !== String(myTeamId);

    const sr  = p.strike_rate ? Number(p.strike_rate).toFixed(1) : '—';
    const eco = p.economy     ? Number(p.economy).toFixed(1)     : '—';
    const br  = p.batting_rating ? Number(p.batting_rating).toFixed(1) : '—';

    // Season history pills
    let seasonHtml = '—';
    if (p.seasons && p.seasons.length) {
      const sorted = [...p.seasons].sort();
      // Compress consecutive seasons into ranges e.g. 2008-2011, 2013
      const ranges = [];
      let start = sorted[0], end = sorted[0];
      for (let i = 1; i < sorted.length; i++) {
        if (parseInt(sorted[i]) === parseInt(end) + 1) {
          end = sorted[i];
        } else {
          ranges.push(start === end ? start : `${start}–${end}`);
          start = end = sorted[i];
        }
      }
      ranges.push(start === end ? start : `${start}–${end}`);
      seasonHtml = `<div class="seasons-chip">${ranges.map(r => `<span class="season-pill">${r}</span>`).join('')}</div>`;
    }

    const checkBtn = isSel
      ? `<button class="sq-check sq-check-on"  onclick="smTogglePlayer('${pid}','${esc(p.player_name)}','${esc(p.ipl_role)}')">✓</button>`
      : isLocked
        ? `<button class="sq-check sq-check-lock" disabled title="XI is full">Full</button>`
        : `<button class="sq-check sq-check-off" onclick="smTogglePlayer('${pid}','${esc(p.player_name)}','${esc(p.ipl_role)}')">✚</button>`;

    const teamTag  = showTeam ? `<span class="sq-team-tag">${p.short_name}</span>` : '';
    const rowClass = ['sq-row', isSel ? 'sq-row-selected' : '', isLocked ? 'sq-row-locked' : ''].filter(Boolean).join(' ');
    const jsonData = encodeURIComponent(JSON.stringify(p));

    return `<tr class="${rowClass}">
      <td class="col-select">${checkBtn}</td>
      <td class="col-name">
        <span class="sq-player-name" onclick="openProfilePopup('${jsonData}')" title="View ${p.player_name}'s profile">${p.player_name}</span>
        ${teamTag}
      </td>
      <td class="col-role"><span class="pc-role-badge ${roleClass(p.ipl_role)}">${p.ipl_role || p.role || '—'}</span></td>
      <td class="col-seasons">${seasonHtml}</td>
      <td class="col-num">${p.matches || '—'}</td>
      <td class="col-num">${p.runs !== undefined && p.runs !== null ? p.runs : '—'}</td>
      <td class="col-num">${p.wickets !== undefined && p.wickets !== null ? p.wickets : '—'}</td>
      <td class="col-num">${sr}</td>
      <td class="col-num">${eco}</td>
      <td class="col-num sq-rating-cell">${br}</td>
    </tr>`;
  }).join('');
}

// ══════════════════════════════════════════════════════════════════════════
// PLAYER PROFILE POPUP
// ══════════════════════════════════════════════════════════════════════════

function openProfilePopup(encodedJson) {
  const p = JSON.parse(decodeURIComponent(encodedJson));

  let el = document.getElementById('profileModal');
  if (!el) {
    el = document.createElement('div');
    el.id        = 'profileModal';
    el.className = 'profile-overlay';
    el.addEventListener('click', ev => { if (ev.target === el) closeProfilePopup(); });
    document.body.appendChild(el);
  }

  const roleEmoji = {
    'Batter':                     '🏏',
    'Batting Allrounder':         '🌟',
    'Bowling Allrounder':         '🌟',
    'Bowling Allrounder (Spin)':  '🌀',
    'Wicket Keeper':              '🧤',
    'Fast Bowler':                '⚡',
    'Spinner':                    '🌀',
  }[p.ipl_role] || '🏏';

  const batRat  = p.batting_rating  ? parseFloat(p.batting_rating).toFixed(1)  : '—';
  const bowlRat = p.bowling_rating  ? parseFloat(p.bowling_rating).toFixed(1)  : '—';
  const fldRat  = p.fielding_rating ? parseFloat(p.fielding_rating).toFixed(1) : '—';
  const sr      = p.strike_rate ? parseFloat(p.strike_rate).toFixed(1) : '—';
  const eco     = p.economy     ? parseFloat(p.economy).toFixed(1)     : '—';
  const avg     = p.average     ? parseFloat(p.average).toFixed(1)     : '—';

  const batPct  = Math.min(parseFloat(p.batting_rating  || 0) * 10, 100).toFixed(0);
  const bowlPct = Math.min(parseFloat(p.bowling_rating  || 0) * 10, 100).toFixed(0);
  const fldPct  = Math.min(parseFloat(p.fielding_rating || 0) * 10, 100).toFixed(0);

  // Check if this player is already in the current team's XI
  const inXI = modalTeamNum !== null &&
    selectedPlayers[modalTeamNum]?.some(x => String(x.player_id) === String(p.player_id));

  const esc = s => String(s || '').replace(/\\/g, '\\\\').replace(/'/g, "\\'");
  const encodedForToggle = encodeURIComponent(JSON.stringify(p));

  el.innerHTML = `
  <div class="profile-box">
    <button class="profile-close" onclick="closeProfilePopup()">✕</button>

    <div class="profile-hero">
      <div class="profile-avatar">${roleEmoji}</div>
      <div class="profile-identity">
        <div class="profile-name">${p.player_name}</div>
        <span class="pc-role-badge ${roleClass(p.ipl_role)} profile-role-badge">${p.ipl_role || p.role || '—'}</span>
        ${p.country ? `<div class="profile-country">🌍 ${p.country}</div>` : ''}
        ${p.team_name ? `<div class="profile-country">🏏 ${p.team_name}</div>` : ''}
      </div>
    </div>

    <div class="profile-stats-grid">
      <div class="profile-stat">
        <div class="pstat-val">${p.matches || 0}</div>
        <div class="pstat-lbl">Matches</div>
      </div>
      <div class="profile-stat">
        <div class="pstat-val">${p.runs !== undefined && p.runs !== null ? p.runs : 0}</div>
        <div class="pstat-lbl">Runs</div>
      </div>
      <div class="profile-stat">
        <div class="pstat-val">${p.wickets !== undefined && p.wickets !== null ? p.wickets : 0}</div>
        <div class="pstat-lbl">Wickets</div>
      </div>
      <div class="profile-stat">
        <div class="pstat-val">${avg}</div>
        <div class="pstat-lbl">Avg</div>
      </div>
      <div class="profile-stat">
        <div class="pstat-val">${sr}</div>
        <div class="pstat-lbl">Strike Rate</div>
      </div>
      <div class="profile-stat">
        <div class="pstat-val">${eco}</div>
        <div class="pstat-lbl">Economy</div>
      </div>
    </div>

    <div class="profile-ratings">
      <div class="profile-rating-label">Player Ratings (out of 10)</div>
      <div class="profile-bar-row">
        <span class="pbar-lbl">🏏 Batting</span>
        <div class="pbar-track">
          <div class="pbar-fill" style="width:${batPct}%;background:linear-gradient(90deg,var(--gold),var(--amber))"></div>
        </div>
        <span class="pbar-val">${batRat}</span>
      </div>
      <div class="profile-bar-row">
        <span class="pbar-lbl">🎳 Bowling</span>
        <div class="pbar-track">
          <div class="pbar-fill" style="width:${bowlPct}%;background:linear-gradient(90deg,var(--navy),#2E5090)"></div>
        </div>
        <span class="pbar-val">${bowlRat}</span>
      </div>
      <div class="profile-bar-row">
        <span class="pbar-lbl">🤸 Fielding</span>
        <div class="pbar-track">
          <div class="pbar-fill" style="width:${fldPct}%;background:linear-gradient(90deg,var(--light-green),#66bb6a)"></div>
        </div>
        <span class="pbar-val">${fldRat}</span>
      </div>
    </div>

    ${modalTeamNum !== null ? `
    <div style="text-align:center;margin-top:1.25rem;">
      <button class="profile-add-btn ${inXI ? 'profile-remove-btn' : ''}"
              onclick="smTogglePlayerFromProfile('${encodedForToggle}')">
        ${inXI ? '✕ Remove from XI' : '+ Add to Playing XI'}
      </button>
    </div>` : ''}
  </div>`;

  el.classList.add('open');
}

function smTogglePlayerFromProfile(encodedJson) {
  const p = JSON.parse(decodeURIComponent(encodedJson));
  smTogglePlayer(String(p.player_id), p.player_name, p.ipl_role || p.role);
  // Refresh profile
  openProfilePopup(encodedJson);
}

function closeProfilePopup() {
  const el = document.getElementById('profileModal');
  if (el) el.classList.remove('open');
}

// ══════════════════════════════════════════════════════════════════════════
// TOGGLE PLAYER IN/OUT OF XI
// ══════════════════════════════════════════════════════════════════════════

function smTogglePlayer(pid, pname, prole) {
  if (modalTeamNum === null) return;
  const list = selectedPlayers[modalTeamNum];
  const idx  = list.findIndex(p => String(p.player_id) === String(pid));

  if (idx >= 0) {
    list.splice(idx, 1);
  } else {
    if (list.length >= MAX_XI) return;
    const cache = TEAM_PLAYERS_CACHE[modalTeamId] || [];
    const pData = cache.find(p => String(p.player_id) === String(pid));
    list.push(pData || { player_id: pid, player_name: pname, ipl_role: prole, role: prole });
  }

  updateSmBadge();
  updateConfirmBtn();
  renderSmTable();
  renderSelectedXI(modalTeamNum);
  updateCount(modalTeamNum);
  syncHiddenInputs(modalTeamNum);
}

// ── Badge ─────────────────────────────────────────────
function updateSmBadge() {
  if (modalTeamNum === null) return;
  const n  = selectedPlayers[modalTeamNum].length;
  const el = document.getElementById('smXiBadge');
  if (!el) return;
  el.textContent   = `${n} / ${MAX_XI}`;
  el.style.background  = n === MAX_XI ? 'rgba(165,214,167,0.25)' : 'rgba(220,238,255,0.60)';
  el.style.color       = n === MAX_XI ? '#2e7d32'               : 'var(--navy)';
  el.style.borderColor = n === MAX_XI ? 'rgba(165,214,167,0.6)'  : 'rgba(31,58,95,0.25)';
}

// ── Confirm button + validation hint ─────────────────
function updateConfirmBtn() {
  if (modalTeamNum === null) return;
  const list  = selectedPlayers[modalTeamNum];
  const n     = list.length;
  const btn   = document.getElementById('smConfirmBtn');
  const note  = document.getElementById('smFooterCount');
  const valEl = document.getElementById('smValidation');

  if (note) note.textContent = `${n} / ${MAX_XI} selected`;
  if (btn)  btn.disabled     = n !== MAX_XI;

  if (valEl) {
    const roles    = list.map(p => (p.ipl_role || p.role || '').toLowerCase());
    const hasWK   = roles.some(r => r.includes('wicket'));
    const bowlCnt = roles.filter(r =>
      r.includes('fast bowler') || r.includes('spinner') || r.includes('bowling allrounder')
    ).length;
    const hints = [];
    if (!hasWK)      hints.push('Need ≥1 WK');
    if (bowlCnt < 3) hints.push(`Need ${3 - bowlCnt} more bowler${3 - bowlCnt > 1 ? 's' : ''}`);
    valEl.textContent = hints.join(' · ');
    valEl.style.color = hints.length ? '#8a4c00' : '#2e7d32';
  }
}

// ── Confirm & close modal ─────────────────────────────
function confirmSquad() {
  if (modalTeamNum === null) return;
  const n = selectedPlayers[modalTeamNum].length;
  if (n !== MAX_XI) {
    showToast(`Select ${MAX_XI - n} more player${MAX_XI - n > 1 ? 's' : ''} first.`, 'warn');
    return;
  }
  const tn = modalTeamNum;
  closeSquadModal();
  renderSelectedXI(tn);
  updateCount(tn);
  syncHiddenInputs(tn);
  showToast(`✅ Team ${tn} Playing XI confirmed!`, 'success');
}

// ── ESC key closes modals ─────────────────────────────
document.addEventListener('keydown', e => {
  if (e.key === 'Escape') {
    const profile = document.getElementById('profileModal');
    if (profile?.classList.contains('open')) { closeProfilePopup(); return; }
    const squad = document.getElementById('squadModal');
    if (squad?.classList.contains('open')) closeSquadModal();
  }
});

// ══════════════════════════════════════════════════════════════════════════
// SELECTED XI — RENDER IN PANEL
// ══════════════════════════════════════════════════════════════════════════

function renderSelectedXI(teamNum) {
  const container = document.getElementById(`squad${teamNum}Roles`);
  if (!container) return;

  const list = selectedPlayers[teamNum];

  if (!list.length) {
    container.innerHTML = `
      <div class="xi-empty-hint">
        <span class="xi-empty-icon">👆</span>
        <span>Click <strong style="color:var(--navy)">Select Players</strong> above to build your XI</span>
      </div>`;
    return;
  }

  // Role summary pills
  const roleCounts = {};
  list.forEach(p => {
    const r = p.ipl_role || p.role || 'Other';
    roleCounts[r] = (roleCounts[r] || 0) + 1;
  });
  const pills = Object.entries(roleCounts)
    .map(([role, n]) => `<span class="role-summary-pill ${roleClass(role)}">${role}: ${n}</span>`)
    .join('');

  const rows = list.map((p, i) => {
    const pid  = String(p.player_id);
    const role = p.ipl_role || p.role || '—';
    const isBowl = ['Fast Bowler','Spinner','Bowling Allrounder','Bowling Allrounder (Spin)'].includes(role);
    const stat    = isBowl
      ? (p.economy     ? `Eco: ${Number(p.economy).toFixed(1)}`    : '')
      : (p.strike_rate ? `SR: ${Number(p.strike_rate).toFixed(1)}` : '');
    const teamTag = p.short_name ? `<span class="xi-team-tag">${p.short_name}</span>` : '';

    return `
    <div class="xi-row" id="xirow_t${teamNum}_${pid}">
      <div class="xi-num">${i + 1}</div>
      <div class="xi-body">
        <div class="xi-name">${p.player_name}${teamTag}</div>
        <div class="xi-meta">
          <span class="xi-role ${roleClass(role)}">${role}</span>
          ${stat ? `<span class="xi-stat">${stat}</span>` : ''}
        </div>
      </div>
      <button type="button" class="xi-remove"
              onclick="removeFromXI(${teamNum},'${pid}')" title="Remove player">✕</button>
    </div>`;
  }).join('');

  // Status banner
  const done     = list.length === MAX_XI;
  const roles    = list.map(p => (p.ipl_role || p.role || '').toLowerCase());
  const hasWK    = roles.some(r => r.includes('wicket'));
  const bowlCnt  = roles.filter(r =>
    r.includes('fast bowler') || r.includes('spinner') || r.includes('bowling allrounder')
  ).length;
  const valid = done && hasWK && bowlCnt >= 3;

  const statusBanner = done
    ? `<div class="xi-status-banner ${valid ? 'xi-status-ok' : 'xi-status-warn'}">
        ${valid
          ? '✅ Valid Playing XI — ready to predict!'
          : `⚠️ Check: ${!hasWK ? 'Need ≥1 Wicket Keeper · ' : ''}${bowlCnt < 3 ? `Need ${3-bowlCnt} more bowler(s)` : ''}`}
      </div>`
    : `<div class="xi-status-banner xi-status-pending">
        🏏 ${list.length} / ${MAX_XI} players selected
      </div>`;

  container.innerHTML = `
    ${statusBanner}
    <div class="role-summary-bar">${pills}</div>
    <div class="xi-list">${rows}</div>`;
}

// ── Remove player from XI ─────────────────────────────
function removeFromXI(teamNum, pid) {
  const list = selectedPlayers[teamNum];
  const idx  = list.findIndex(p => String(p.player_id) === String(pid));
  if (idx >= 0) list.splice(idx, 1);

  renderSelectedXI(teamNum);
  updateCount(teamNum);
  syncHiddenInputs(teamNum);

  if (modalTeamNum === teamNum) {
    updateSmBadge();
    updateConfirmBtn();
    renderSmTable();
  }
}

// ── Toss sync ────────────────────────────────────────────────────
function syncToss() {
  const t1 = document.getElementById('team1');
  const t2 = document.getElementById('team2');
  const tw = document.getElementById('toss_winner');
  if (!tw) return;
  const prev = tw.value;
  tw.innerHTML = '<option value="">Select Winner</option>';
  [t1, t2].forEach(sel => {
    if (!sel?.value) return;
    const opt = document.createElement('option');
    opt.value       = sel.value;
    opt.textContent = sel.selectedOptions[0]?.textContent?.trim() || '';
    if (prev === sel.value) opt.selected = true;
    tw.appendChild(opt);
  });
}

// ── Venue change ────────────────────────────────────────────────
const SUPPORT_LEVEL = { Low: 1, Medium: 2, High: 3 };
const LEVEL_LABEL   = { 1: 'Low', 2: 'Medium', 3: 'High' };
const LEVEL_CLASS   = { Low: 'vf-low', Medium: 'vf-med', High: 'vf-high' };

function onVenueChange(sel) {
  const opt    = sel.selectedOptions[0];
  const panel  = document.getElementById('venueInfoPanel');
  if (!opt || !opt.value) {
    if (panel) panel.style.display = 'none';
    return;
  }

  const pitch    = opt.dataset.pitch    || 'Balanced';
  const avgScore = opt.dataset.avgscore || '160';
  const spin     = opt.dataset.spin     || 'Medium';
  const pace     = opt.dataset.pace     || 'Medium';
  const boundary = opt.dataset.boundary || 'Medium';
  const city     = opt.dataset.city     || '';
  const name     = opt.textContent.split('—')[0].trim();

  // Show panel
  if (panel) panel.style.display = 'block';

  // Header
  const titleEl = document.getElementById('venueInfoTitle');
  const cityEl  = document.getElementById('venueInfoCity');
  const badgeEl = document.getElementById('venuePitchBadge');
  if (titleEl) titleEl.textContent = name;
  if (cityEl)  cityEl.textContent  = city || '';
  if (badgeEl) {
    badgeEl.textContent  = pitch;
    badgeEl.className    = `venue-info-badge vib-${pitch.toLowerCase()}`;
  }

  // Feature cards
  const setVF = (idVal, value, cls) => {
    const el = document.getElementById(idVal);
    if (el) {
      el.textContent = value;
      el.className   = `vf-value ${cls || ''}`;
    }
  };
  setVF('vfAvgScoreVal', avgScore + ' runs', 'vf-med');
  setVF('vfSpinVal',     spin,  LEVEL_CLASS[spin]  || 'vf-med');
  setVF('vfPaceVal',     pace,  LEVEL_CLASS[pace]  || 'vf-med');
  setVF('vfBoundaryVal', boundary, boundary === 'Small' ? 'vf-high' : boundary === 'Large' ? 'vf-low' : 'vf-med');

  // Colour-code venue feature cards
  const cards = {
    vfAvgScore: true,
    vfSpin: spin === 'High',
    vfPace: pace === 'High',
    vfBoundary: boundary === 'Small',
  };
  Object.entries(cards).forEach(([id, highlight]) => {
    const c = document.getElementById(id);
    if (c) c.classList.toggle('vf-card-hot', highlight);
  });

  // Advice box
  const advBox = document.getElementById('venueAdviceBox');
  if (advBox) {
    const msgs = [];
    if (pitch === 'Batting') msgs.push('🏏 Batting-friendly surface — expect high scores and batter dominance.');
    else if (pitch === 'Spin')  msgs.push('🌀 Spin-friendly pitch — teams with quality spinners have a major advantage.');
    else if (pitch === 'Pace')  msgs.push('⚡ Pace-friendly pitch — new ball bowlers will extract movement early.');
    else                        msgs.push('⚖️ Balanced conditions — no dominant factor, both teams on equal footing.');
    if (spin === 'High' && pace === 'High') msgs.push('🎯 Both spin & pace conditions are active — all-rounders will be key.');
    else if (spin === 'High') msgs.push('🌀 High spin support: include quality spinners in your squad pick.');
    else if (pace === 'High') msgs.push('⚡ High pace support: fast bowlers will be game changers today.');
    if (boundary === 'Small') msgs.push('🏙️ Small boundary: expect maximum sixes — power hitters and big-hitters in demand.');
    if (boundary === 'Large') msgs.push('🏙️ Large boundary: bowlers gain the upper hand — dot balls and run restrictions expected.');

    // Adjust weight sliders automatically based on venue
    if (pitch === 'Batting' || boundary === 'Small') {
      const wb = document.getElementById('w_batting');
      if (wb) { wb.value = 8; updateWeightDisplay('batting', 8); }
    }
    if (spin === 'High' || pace === 'High') {
      const wbl = document.getElementById('w_bowling');
      if (wbl) { wbl.value = 8; updateWeightDisplay('bowling', 8); }
    }
    if (pitch === 'Spin' || pitch === 'Pace') {
      const wv = document.getElementById('w_venue');
      if (wv) { wv.value = 7; updateWeightDisplay('venue', 7); }
    }

    advBox.innerHTML  = msgs.map(m => `<span class="venue-advice-msg">💡 ${m}</span>`).join('');
    advBox.style.display = msgs.length ? 'flex' : 'none';
  }
}

// ── Weight slider display update ─────────────────────────────────────────
function updateWeightDisplay(name, val) {
  const el = document.getElementById(`wv_${name}`);
  if (el) el.textContent = val;
  // Colour the value based on level
  if (el) {
    el.style.color = val >= 8 ? '#22c55e' : val >= 5 ? '#ff6b35' : 'var(--text-dim)';
  }
}

// ── Hidden form inputs ────────────────────────────────
function syncHiddenInputs(teamNum) {
  document.querySelectorAll(`input[name="t${teamNum}_players[]"]`).forEach(el => el.remove());
  const form = document.getElementById('predictForm');
  if (!form) return;
  selectedPlayers[teamNum].forEach(p => {
    const inp   = document.createElement('input');
    inp.type    = 'hidden';
    inp.name    = `t${teamNum}_players[]`;
    inp.value   = p.player_id;
    form.appendChild(inp);
  });
}

// ── Count badge on panel header ───────────────────────
function updateCount(teamNum) {
  const n     = selectedPlayers[teamNum].length;
  const badge = document.getElementById(`count${teamNum}`);
  if (!badge) return;
  badge.textContent       = `${n} / ${MAX_XI}`;
  const done = n === MAX_XI;
  badge.style.background  = done ? 'rgba(34,197,94,0.15)' : 'rgba(255,107,53,0.12)';
  badge.style.color       = done ? '#22c55e'              : 'var(--orange)';
  badge.style.borderColor = done ? 'rgba(34,197,94,0.3)'  : 'rgba(255,107,53,0.25)';
}

// ══════════════════════════════════════════════════════════════════════════
// TEAM DROPDOWN CHANGE
// ══════════════════════════════════════════════════════════════════════════

async function onTeamChange(teamNum) {
  const teamSel  = document.getElementById(`team${teamNum}`);
  const teamId   = teamSel?.value;
  const option   = teamSel?.selectedOptions[0];
  const teamName = option?.textContent?.trim() || `Team ${teamNum}`;
  const short    = option?.getAttribute('data-short') || teamName.slice(0, 3).toUpperCase();

  // Apply professional franchise colors
  applyTeamColors(teamNum, short);

  const badgeEl = document.getElementById(`badge${teamNum}`);
  if (badgeEl) badgeEl.textContent = short;

  const titleEl = document.getElementById(`squadTitle${teamNum}`);
  const subEl   = document.getElementById(`squadSub${teamNum}`);
  if (titleEl) titleEl.textContent = `${teamName} Playing XI`;
  if (subEl)   subEl.textContent   = `Select your 11 players from the full squad`;

  const sec = document.getElementById('squadSection');
  if (sec) sec.style.display = 'block';

  syncToss();

  selectedPlayers[teamNum] = [];
  syncHiddenInputs(teamNum);

  const rolesDiv  = document.getElementById(`squad${teamNum}Roles`);
  const selectBtn = document.getElementById(`selectBtn${teamNum}`);
  if (selectBtn) selectBtn.style.display = teamId ? 'flex' : 'none';

  if (!teamId) {
    if (rolesDiv) rolesDiv.innerHTML = `
      <div class="xi-empty-hint">
        <span class="xi-empty-icon">←</span>
        <span>Select a team above to get started</span>
      </div>`;
    updateCount(teamNum);
    return;
  }

  if (rolesDiv) rolesDiv.innerHTML = `
    <div style="text-align:center;padding:2.5rem;color:var(--text-muted);">
      <div class="spinner" style="margin:0 auto;width:30px;height:30px;border-width:2px;"></div>
      <div style="margin-top:0.85rem;font-size:0.82rem;">
        Loading <strong style="color:var(--navy)">${teamName}</strong> squad…
      </div>
    </div>`;

  await loadTeamPlayers(teamId);

  if (rolesDiv) rolesDiv.innerHTML = `
    <div class="xi-empty-hint">
      <span class="xi-empty-icon">👆</span>
      <span>Click <strong style="color:var(--navy)">Select Players</strong> above to build your XI</span>
    </div>`;

  updateCount(teamNum);
}

// ══════════════════════════════════════════════════════════════════════════
// TOAST NOTIFICATIONS
// ══════════════════════════════════════════════════════════════════════════

function showToast(msg, type = 'warn') {
  let t = document.getElementById('toast');
  if (!t) {
    t = document.createElement('div');
    t.id = 'toast';
    t.style.cssText = `
      position:fixed;bottom:2rem;left:50%;transform:translateX(-50%) translateY(20px);
      padding:0.75rem 1.5rem;border-radius:12px;font-size:0.88rem;font-weight:600;
      z-index:99999;opacity:0;transition:all 0.3s;pointer-events:none;
      box-shadow:0 4px 16px rgba(31,58,95,0.15);max-width:90vw;text-align:center;font-family:inherit;`;
    document.body.appendChild(t);
  }
  const styles = {
    error:   { bg:'#fff0f0', bdr:'rgba(239,154,154,0.6)', col:'#c62828' },
    success: { bg:'#f0fff4', bdr:'rgba(165,214,167,0.6)', col:'#2e7d32' },
    warn:    { bg:'#fffde7', bdr:'rgba(255,213,79,0.5)',  col:'#7a5500' },
  };
  const s = styles[type] || styles.warn;
  t.style.background = s.bg;
  t.style.border     = `1px solid ${s.bdr}`;
  t.style.color      = s.col;
  t.textContent      = msg;
  t.style.opacity    = '1';
  t.style.transform  = 'translateX(-50%) translateY(0)';
  clearTimeout(t._timer);
  t._timer = setTimeout(() => {
    t.style.opacity   = '0';
    t.style.transform = 'translateX(-50%) translateY(20px)';
  }, 3500);
}

// ══════════════════════════════════════════════════════════════════════════
// FORM SUBMIT VALIDATION
// ══════════════════════════════════════════════════════════════════════════

function handleSubmit(e) {
  const t1Val = document.getElementById('team1')?.value;
  const t2Val = document.getElementById('team2')?.value;

  if (t1Val && t2Val && t1Val === t2Val) {
    e.preventDefault();
    showToast('⚠️ Team 1 and Team 2 cannot be the same!', 'error');
    return;
  }

  for (const teamNum of [1, 2]) {
    const list = selectedPlayers[teamNum];

    if (list.length < MAX_XI) {
      e.preventDefault();
      const miss = MAX_XI - list.length;
      showToast(
        `⚠️ Team ${teamNum}: select ${miss} more player${miss > 1 ? 's' : ''} (${list.length}/${MAX_XI})`,
        'error'
      );
      document.getElementById(`squad${teamNum}Panel`)
              ?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      return;
    }

    const roles = list.map(p => (p.ipl_role || p.role || '').toLowerCase());

    const hasWK = roles.some(r => r.includes('wicket'));
    if (!hasWK) {
      e.preventDefault();
      showToast(`⚠️ Team ${teamNum}: must include at least 1 Wicket Keeper!`, 'error');
      document.getElementById(`squad${teamNum}Panel`)
              ?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      return;
    }

    const bowlCount = roles.filter(r =>
      r.includes('fast bowler') || r.includes('spinner') || r.includes('bowling allrounder')
    ).length;
    if (bowlCount < 3) {
      e.preventDefault();
      showToast(`⚠️ Team ${teamNum}: need at least 3 bowling players (have ${bowlCount})`, 'error');
      document.getElementById(`squad${teamNum}Panel`)
              ?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      return;
    }
  }

  const overlay = document.getElementById('loadingOverlay');
  if (overlay) overlay.classList.add('active');
}

// ══════════════════════════════════════════════════════════════════════════
// INIT
// ══════════════════════════════════════════════════════════════════════════

function initAnimations() {
  const io = new IntersectionObserver(
    entries => entries.forEach(en => {
      if (en.isIntersecting) {
        en.target.style.opacity   = '1';
        en.target.style.transform = 'translateY(0)';
      }
    }),
    { threshold: 0.07 }
  );
  document.querySelectorAll('.animate-in').forEach(el => {
    el.style.opacity    = '0';
    el.style.transform  = 'translateY(18px)';
    el.style.transition = 'opacity 0.5s ease, transform 0.5s ease';
    io.observe(el);
  });
}

document.addEventListener('DOMContentLoaded', () => {
  syncToss();
  initAnimations();
  const overlay = document.getElementById('loadingOverlay');
  if (overlay) overlay.classList.remove('active');
});
