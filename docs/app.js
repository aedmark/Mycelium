document.addEventListener('DOMContentLoaded', () => {
    const prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    function escapeHtml(text) {
        return String(text)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;');
    }

    /* =========================================
       VITALS MONITOR (Metabolism)
       ========================================= */
    let atp = 100;
    let cort = 0.10;
    let drag = 0.60;

    const atpBar = document.getElementById('atp-bar');
    const atpVal = document.getElementById('atp-val');
    const cortBar = document.getElementById('cort-bar');
    const cortVal = document.getElementById('cort-val');
    const dragVal = document.getElementById('drag-val');

    let lastScroll = window.scrollY;
    let lastMove = Date.now();

    function updateVitals() {
        atp = Math.max(0, Math.min(100, atp));
        atpBar.style.width = atp + '%';
        atpVal.textContent = Math.round(atp) + '%';
        if (atp <= 20) {
            atpBar.className = 'bar-fill critical';
        } else if (atp <= 45) {
            atpBar.className = 'bar-fill warning';
        } else {
            atpBar.className = 'bar-fill';
        }

        cort = Math.max(0.05, Math.min(1.0, cort));
        cortBar.style.width = (cort * 100) + '%';
        cortVal.textContent = cort.toFixed(2);

        drag = Math.max(0.60, Math.min(3.00, drag));
        dragVal.textContent = drag.toFixed(2);

        if (cort > 0.8) {
            document.body.classList.add('high-cortisol');
        } else {
            document.body.classList.remove('high-cortisol');
        }
    }

    window.addEventListener('scroll', () => {
        const currentScroll = window.scrollY;
        const delta = Math.abs(currentScroll - lastScroll);
        lastScroll = currentScroll;
        lastMove = Date.now();

        atp -= delta * 0.04;
        drag = Math.min(2.2, drag + delta * 0.001);
        updateVitals();
    });

    setInterval(() => {
        if (Date.now() - lastMove > 1500) {
            atp += 2.0;
            cort -= 0.02;
            drag = Math.max(0.60, drag - 0.03);
            updateVitals();
        }
    }, 500);

    /* =========================================
       /REST OVERLAY
       ========================================= */
    const btnRest = document.getElementById('btn-rest');
    const btnResume = document.getElementById('btn-resume');
    const restOverlay = document.getElementById('rest-overlay');
    const restLog = document.getElementById('rest-log');

    btnRest.addEventListener('click', () => {
        restOverlay.classList.remove('hidden');
        if (cort > 0.6) {
            restLog.textContent = 'Cortisol elevated. Settling tension, restoring ATP pool, and resetting drag to 0.60...';
            restLog.style.color = 'var(--blood)';
        } else {
            restLog.textContent = 'Restoring the stamina pool... Baseline drag 0.60 regulated.';
            restLog.style.color = 'var(--bio)';
        }
        atp = 100;
        cort = 0.10;
        drag = 0.60;
        updateVitals();
    });

    function closeRestOverlay() {
        restOverlay.classList.add('hidden');
    }

    btnResume.addEventListener('click', closeRestOverlay);
    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape' && !restOverlay.classList.contains('hidden')) {
            closeRestOverlay();
        }
    });

    /* =========================================
       01. SEMANTIC PHYSICS & COMPOSER
       ========================================= */
    const vials = document.querySelectorAll('.vial');
    const composerPreview = document.getElementById('composer-preview');

    const physicsStates = {
        baseline: {
            atp: 100,
            cort: 0.10,
            drag: 0.60,
            text: `[BIOLOGY] Stamina: 100.0 | Cortisol: 0.10
[PHYSICS] Drag: 0.60

Active self_claims.yaml:
- I am alert and highly responsive.

Pacing: Baseline metabolism. Standard reply budget.`
        },
        heavy: {
            atp: 72,
            cort: 0.52,
            drag: 1.50,
            text: `[BIOLOGY] Stamina: 72.0 | Cortisol: 0.52
[PHYSICS] Drag: 1.50

Active self_claims.yaml:
- (none: stamina 72.0, cortisol > 0.40 suppresses alert claim)

Pacing: Heavy lexical drag + tension. ATP cost 3.0 per turn.`
        },
        kinetic: {
            atp: 88,
            cort: 0.05,
            drag: 0.60,
            text: `[BIOLOGY] Stamina: 88.0 | Cortisol: 0.05
[PHYSICS] Drag: 0.60

Active self_claims.yaml:
- I am alert and highly responsive.

Pacing: Kinetic flow boosts voltage and lowers cortisol.`
        },
        fatigued: {
            atp: 24,
            cort: 0.35,
            drag: 1.10,
            text: `[BIOLOGY] Stamina: 24.0 | Cortisol: 0.35
[PHYSICS] Drag: 1.10

Active self_claims.yaml:
- I am feeling fatigued. I should keep it brief.

Pacing: Below 30 ATP — brevity instruction appended; 0 ATP refuses turn.`
        }
    };

    let scrambleTimer = null;

    function renderComposerState(targetText) {
        if (scrambleTimer) {
            clearInterval(scrambleTimer);
            scrambleTimer = null;
        }
        if (prefersReducedMotion) {
            composerPreview.textContent = targetText;
            return;
        }
        const chars = 'ACTG01#%*+-';
        let iterations = 0;
        const maxLen = targetText.length;

        scrambleTimer = setInterval(() => {
            composerPreview.textContent = targetText
                .split('')
                .map((char, index) => {
                    if (char === '\n' || index < iterations) return char;
                    return chars[Math.floor(Math.random() * chars.length)];
                })
                .join('');

            if (iterations >= maxLen) {
                clearInterval(scrambleTimer);
                scrambleTimer = null;
                composerPreview.textContent = targetText;
            }
            iterations += 6;
        }, 20);
    }

    vials.forEach((vial) => {
        vial.addEventListener('click', () => {
            vials.forEach((v) => v.classList.remove('active'));
            vial.classList.add('active');
            const state = physicsStates[vial.dataset.state];
            if (!state) return;
            atp = state.atp;
            cort = state.cort;
            drag = state.drag;
            updateVitals();
            renderComposerState(state.text);
        });
    });

    /* =========================================
       02. FRUITING BODY INSPECTOR
       ========================================= */
    const bodyCards = document.querySelectorAll('.body-card');
    const bodyDetail = document.getElementById('body-detail');

    const fruitingBodies = {
        core: {
            app: 'Core Chat (mycelium/ · /chat/)',
            does: 'Talk. Chats are kept and listed beside the conversation. The Card File holds the facts you save, for one chat or for all, and each reply shows which cards went with it. A private check-in is a short talk on a notepad that is not saved unless you keep it. Reveal Codes (F8) shows the exact words the model was sent.',
            model: 'Any local model you choose; change it from the status bar',
            mechanics: 'SomaticBudget + PartnerState, closing-question cooldown, fixed-line crisis guard, credential intake, 0 ms inline repair + soft-crime salvage, word-stem + ordvec recall, Lichen scenes, /api/diag.',
            launch: 'mycelium core'
        },
        lichen: {
            app: 'Lichen, adventure (lichen/ · /lichen/)',
            does: 'Play a picture adventure. Click what is in the scene, a place on the map or a thing in your pockets, or type. Text Adventure is a mapped world to explore; Free Adventure grows one from your own idea. A Journal keeps what was quoted, word for word, and a scene can be sent to Core Chat to talk over.',
            model: 'Any local model you choose; change it from the status bar',
            mechanics: 'Shared Stamina/Cortisol/Dopamine pacing, single-custody containers, hidden Core-6 inline tags, story-safe puzzle passwords, bookkeeping settled from the story, second reading + /review, Halcyon checkpoints, /api/diag.',
            launch: 'mycelium lichen'
        },
        muscaria: {
            app: 'Muscaria, writing (muscaria/ · /muscaria/)',
            does: 'Write in a word processor with a Muse. Riff, Tighten, Darker and Sensory restyle a reply in one click. Images your model keeps falling back into get a wavy underline, and you can tell it to avoid them. Drop or paste up to four pictures. Reveal Codes works here too.',
            model: 'Any local model you choose; pictures need one with vision, such as gemma4:12b',
            mechanics: 'Exploratory vs. directive posture, micro-tags ([!r], [!k], [!l], [!s]), cliché forecasting with a per-model memory (/wells), soft-crime salvage, Halcyon persistence, /api/diag.',
            launch: 'mycelium muscaria'
        },
        spore: {
            app: 'Spore, code (spore/ · /spore/)',
            does: 'Work on a project folder. Open files, find words and run tests with buttons. Ask for a change and read it line by line; nothing is written until you press Apply, and a change that fails its checks is taken back whole. A dangerous request asks first, with Cancel as the default.',
            model: 'Any local model you choose; change it from the status bar',
            mechanics: 'Jailed workspace (no traversal, keys, .env or databases), allowlisted /test runner, staged multi-file /patch with rollback and one repair pass, POINT_OF_NO_RETURN /confirm gate, prose-only code firewall, Halcyon persistence, /api/diag.',
            launch: 'mycelium spore --workspace .'
        }
    };

    function selectBody(key) {
        const data = fruitingBodies[key];
        if (!data) return;

        bodyCards.forEach((card) => {
            const isSelected = card.dataset.body === key;
            card.classList.toggle('active', isSelected);
            card.classList.toggle('speaking', isSelected);
            card.querySelector('.node-state').textContent = isSelected ? 'Selected' : 'Inspect';
        });

        bodyDetail.innerHTML = [
            `<div class="t-line"><span class="t-speaker">APP</span> ${escapeHtml(data.app)}</div>`,
            `<div class="t-line"><span class="t-speaker">DOES</span> ${escapeHtml(data.does)}</div>`,
            `<div class="t-line"><span class="t-speaker">MODEL</span> ${escapeHtml(data.model)}</div>`,
            `<div class="t-line"><span class="t-speaker">UNDER IT</span> ${escapeHtml(data.mechanics)}</div>`,
            `<div class="t-line"><span class="t-speaker">LAUNCH</span> <code>${escapeHtml(data.launch)}</code></div>`
        ].join('');
    }

    bodyCards.forEach((card) => {
        card.addEventListener('click', () => selectBody(card.dataset.body));
    });
    selectBody('core');

    /* =========================================
       03. PROSE-AWARE LEXICAL FIREWALL
       ========================================= */
    const firewallInput = document.getElementById('firewall-input');
    const immuneLed = document.getElementById('immune-status');
    const immuneText = document.getElementById('immune-text');
    const pathogenLog = document.getElementById('pathogen-log');

    const FENCE_LINE = /^\s*(?:```|~~~)/;
    const INLINE_CODE = /`[^`\n]+`/g;
    const BANNED_REGEX = /\b(as an ai|i am a language model|synergy|delve|tapestry)\b/gi;
    const SOFT_CRIME_REGEX = /(\*(?:sighs?|exhales?|nods?|pauses?|leans? [^*\n]{1,24})\*|\((?:sighs?|pauses?|quietly)\)|\b(?:that['’]s a heavy (?:burden|weight|word|place)|gut punch|that['’]s a lot to carry)\b)/gi;

    // Ported from mycelium/composer.py: only complete fences are masked.
    function proseOnly(text) {
        const lines = text.split(/\r?\n/);
        const masked = new Array(lines.length).fill(false);
        let opened = null;

        for (let i = 0; i < lines.length; i++) {
            if (FENCE_LINE.test(lines[i])) {
                if (opened === null) {
                    opened = i;
                } else {
                    for (let inside = opened; inside <= i; inside++) {
                        masked[inside] = true;
                    }
                    opened = null;
                }
            }
        }

        return lines
            .map((line, i) => (masked[i] ? '' : line.replace(INLINE_CODE, ' ')))
            .join('\n');
    }

    function findMatches(text, regex = BANNED_REGEX) {
        const matches = [];
        regex.lastIndex = 0;
        let m;
        while ((m = regex.exec(text)) !== null) {
            const phrase = m[1].toLowerCase();
            if (!matches.includes(phrase)) matches.push(phrase);
        }
        return matches;
    }

    firewallInput.addEventListener('input', () => {
        const raw = firewallInput.value;
        const prose = proseOnly(raw);
        const proseHits = findMatches(prose, BANNED_REGEX);
        const softHits = findMatches(prose, SOFT_CRIME_REGEX);
        const rawHits = findMatches(raw, BANNED_REGEX);
        const maskedOnlyHits = rawHits.filter((h) => !proseHits.includes(h));

        if (proseHits.length > 0 || softHits.length > 0) {
            immuneLed.className = 'led red';
            immuneText.textContent = proseHits.length > 0 ? 'Lexical Firewall Violation' : 'Soft Style Crime (Salvageable)';
            immuneText.style.color = 'var(--blood)';
            const lines = [
                ...proseHits.map((h) => `Rejected in prose: <span class="pathogen-hl">${escapeHtml(h)}</span>`),
                ...softHits.map((h) => `Soft crime (salvage / retry): <span class="pathogen-hl">${escapeHtml(h)}</span>`),
            ];
            if (maskedOnlyHits.length > 0) {
                lines.push(`<span class="code-note">Masked in code block (ignored): ${maskedOnlyHits.map(escapeHtml).join(', ')}</span>`);
            }
            pathogenLog.innerHTML = lines.join('<br>');
            cort = Math.min(1.0, cort + 0.05);
            updateVitals();
        } else {
            immuneLed.className = 'led green';
            immuneText.textContent = 'Pathogen Free';
            immuneText.style.color = 'var(--bio)';
            if (maskedOnlyHits.length > 0) {
                pathogenLog.innerHTML = `<span class="code-note">Masked in code block (ignored): ${maskedOnlyHits.map(escapeHtml).join(', ')}</span>`;
            } else {
                pathogenLog.innerHTML = '';
            }
        }
    });

    /* =========================================
       04. MYCELIAL SUBSTRATE CANVAS
       ========================================= */
    const canvas = document.getElementById('hyphae-dish');
    const ctx = canvas.getContext('2d');
    const btnSeed = document.getElementById('btn-seed');
    const inputSeed = document.getElementById('spore-seed');
    const dishOverlay = document.getElementById('dish-overlay');

    let incubating = false;
    let branches = [];
    let grown = 0;
    let mx = -1;
    let my = -1;
    let lastMx = -1;
    let lastMy = -1;

    canvas.addEventListener('mousemove', (e) => {
        mx = e.clientX;
        my = e.clientY;
    });

    function drawFruitingNodes() {
        const nodes = [
            { x: 110, y: 65, label: 'CORE', color: '#55ff55' },
            { x: 490, y: 65, label: 'LICHEN', color: '#55ffff' },
            { x: 110, y: 215, label: 'MUSCARIA', color: '#ff55ff' },
            { x: 490, y: 215, label: 'SPORE', color: '#ffff55' }
        ];
        ctx.font = 'bold 11px monospace';
        ctx.textAlign = 'center';
        nodes.forEach((n) => {
            ctx.fillStyle = n.color;
            ctx.beginPath();
            ctx.arc(n.x, n.y, 5, 0, Math.PI * 2);
            ctx.fill();
            ctx.fillText(n.label, n.x, n.y - 10);
        });
    }

    btnSeed.addEventListener('click', () => {
        if (!inputSeed.value.trim()) {
            inputSeed.value = 'halcyon-substrate';
        }
        ctx.clearRect(0, 0, canvas.width, canvas.height);
        incubating = true;
        dishOverlay.style.opacity = 0;
        lastMx = mx;
        lastMy = my;

        branches = [
            {
                x: canvas.width / 2,
                y: canvas.height / 2,
                angle: Math.random() * Math.PI * 2,
                width: 2,
                length: 0,
                maxLen: 12 + Math.random() * 18
            }
        ];
        grown = 1;

        if (prefersReducedMotion) {
            drawFruitingNodes();
            dishOverlay.textContent = 'Colony Fruited (4 Nodes Active).';
            dishOverlay.style.color = 'var(--bio)';
            dishOverlay.style.opacity = 1;
            incubating = false;
            atp = Math.min(100, atp + 20);
            updateVitals();
            return;
        }

        requestAnimationFrame(growMycelium);
    });

    function growMycelium() {
        if (!incubating) return;

        if (Math.abs(mx - lastMx) > 3 || Math.abs(my - lastMy) > 3) {
            ctx.fillStyle = 'rgba(170, 0, 0, 0.35)';
            ctx.fillRect(0, 0, canvas.width, canvas.height);
            dishOverlay.textContent = 'Agitation Detected. Hyphae Shattered.';
            dishOverlay.style.color = 'var(--blood)';
            dishOverlay.style.opacity = 1;
            incubating = false;
            cort = Math.min(1.0, cort + 0.3);
            updateVitals();
            return;
        }

        ctx.strokeStyle = 'rgba(85, 255, 85, 0.85)';
        const newBranches = [];

        branches.forEach((b) => {
            if (b.length < b.maxLen) {
                ctx.beginPath();
                ctx.moveTo(b.x, b.y);
                b.x += Math.cos(b.angle) * 2;
                b.y += Math.sin(b.angle) * 2;
                ctx.lineTo(b.x, b.y);
                ctx.lineWidth = b.width;
                ctx.stroke();
                b.length++;
            }

            if (b.length >= b.maxLen) {
                if (grown < 450) {
                    newBranches.push({
                        x: b.x,
                        y: b.y,
                        angle: b.angle - 0.5 + Math.random(),
                        width: Math.max(0.6, b.width * 0.8),
                        length: 0,
                        maxLen: 6 + Math.random() * 14
                    });
                    newBranches.push({
                        x: b.x,
                        y: b.y,
                        angle: b.angle + 0.5 - Math.random(),
                        width: Math.max(0.6, b.width * 0.8),
                        length: 0,
                        maxLen: 6 + Math.random() * 14
                    });
                    grown += 2;
                }
                b.done = true;
            }
        });

        branches = branches.concat(newBranches).filter((b) => !b.done);

        if (branches.length > 0) {
            requestAnimationFrame(growMycelium);
        } else {
            drawFruitingNodes();
            dishOverlay.textContent = 'Colony Fruited (4 Nodes Active).';
            dishOverlay.style.color = 'var(--bio)';
            dishOverlay.style.opacity = 1;
            incubating = false;
            atp = Math.min(100, atp + 20);
            updateVitals();
        }
    }
});
