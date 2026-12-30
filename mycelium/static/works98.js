// Mycelium Works 98: the shell every app shares (P13-01). Look and markup rules are in works98.css.
// It knows nothing about any one app: each page hands it a list of programs. Words are always set as text,
// never as markup, because titles and errors can carry a person's or a model's words.
(() => {
    const SVG = 'http://www.w3.org/2000/svg';
    const INK = {k: '#1b1a17', r: '#cf3a26', R: '#8f1f14', w: '#fffef9', c: '#efe3c4', C: '#cbb88c', g: '#6fa455', G: '#2f6138', y: '#edc94c', b: '#4f86c6', B: '#1f3f78', s: '#cdc8ba', S: '#857f70', o: '#dd8a35', n: '#7a5230', N: '#4f331c', p: '#7f6bb3', P: '#473a78'};
    // 16 by 16, one letter a pixel, drawn here so nothing is borrowed.
    const ICONS = {
        muscaria: `
            ................
            .....kkkkkk.....
            ...kkrrrrrrkk...
            ..krrwwrrrrrrk..
            .krrrwwrrrwwrrk.
            .krrrrrrrrwwrrk.
            krwwrrrrrrrrrrrk
            krwwrrrwwrrrwwrk
            krrrrrrwwrrrwwrk
            kRRRRRRRRRRRRRRk
            .kkkkccccccckkk.
            ....kcccccCk....
            ....kcccccCk....
            ....kcccccCk....
            ...kccccccCCk...
            ...kkkkkkkkkk...`,
        core: `
            ................
            .kkkkkkkkkkk....
            kwwwwwwwwwwwk...
            kwGGGwGGwGGwk...
            kwwwwwwwwwwwk...
            kwGGwGGGGwwwkkk.
            kwwwwwwwwwwwkggk
            kwGGGGwwwwwwkggk
            .kkwwkkkkkkkgggk
            ..kwkggggggggggk
            ..kkgggwgwgwgggk
            ...kggggggggggk.
            ....kkkkkkkggk..
            ..........kgk...
            ..........kk....
            ................`,
        lichen: `
            ................
            kkkk.kkkkk.kkkkk
            kccckcccccksccck
            kcgccccCcccccrck
            kcggcccCccccrrrk
            kcgggccCcccccrck
            kccggccCccCCccck
            kcccccCCCCCcccck
            kccoccCccccggcck
            kcoooCCcccgggcck
            kccocCccccccggck
            kcccCCccBBcccgck
            kccCccccBbBcccck
            kcCckkcccBckkcck
            kkkk..kkkkk..kkk
            ................`,
        spore: `
            ................
            .kkkkkkkkkkkkkk.
            .kSSSSSSSSSSSSk.
            .kSkkkkkkkkkkSk.
            .kSkgkkkkkkkkSk.
            .kSkkgkkkkkkkSk.
            .kSkgkkgggkkkSk.
            .kSkkkkkkkkkkSk.
            .kSkkpkkkkpkkSk.
            .kSkkkkpkkkkkSk.
            .kSSSSSSSSSSSSk.
            .kkkkkkkkkkkkkk.
            .....kssssk.....
            ..kkkksssskkkk..
            ..ksssssssssgk..
            ..kkkkkkkkkkkk..`,
        panel: `
            ................
            .kkkkkkkkkkkkkk.
            .kssssssssssssk.
            .ksSssskssSsssk.
            .ksSssskssSsssk.
            .kkkkssksskkkkk.
            .krrkssksskyyyk.
            .kkkkskkkskkkkk.
            .ksSsskbksSsssk.
            .ksSsskkksSsssk.
            .ksSssskssSsssk.
            .ksSssskssSsssk.
            .kssssssssssssk.
            .kkkkkkkkkkkkkk.
            ................
            ................`,
        floppy: `
            ................
            .kkkkkkkkkkkkk..
            .kBkssssssskBBk.
            .kBksssskkskBBk.
            .kBksssskkskBBk.
            .kBksssskkskBBk.
            .kBkkkkkkkkkBBk.
            .kBBBBBBBBBBBBk.
            .kBkkkkkkkkkkBk.
            .kBkwwwwwwwwkBk.
            .kBkwrrrrrrwkBk.
            .kBkwwwwwwwwkBk.
            .kBkwSSSSSwwkBk.
            .kBkwwwwwwwwkBk.
            .kkkkkkkkkkkkkk.
            ................`,
        monitor: `
            ................
            .kkkkkkkkkkkkkk.
            .kwwwwwwwwwwwwk.
            .kwwwwwrwwwwwwk.
            .kwwwwwrwwwwwwk.
            .kwwwwrwrwwwwwk.
            .krrwwrwrwwrrrk.
            .kwwrwrwwrwrwwk.
            .kwwwrwwwwrwwwk.
            .kwwwwwwwwwwwwk.
            .kkkkkkkkkkkkkk.
            ......kssk......
            ....kksssskk....
            ....kkkkkkkk....
            ................
            ................`,
        card: `
            ................
            ................
            ..kkkkkkkkkkkk..
            ..kwwwwwwwwwwk..
            .kkkkkkkkkkkkkk.
            .kwwwwwwwwwwwwk.
            .krrrrrrrrrrrrk.
            .kwwwwwwwwwwwwk.
            .kwbbbbbbbbwwwk.
            .kwwwwwwwwwwwwk.
            .kwbbbbbbwwwwwk.
            .kwwwwwwwwwwwwk.
            .kkkkkkkkkkkkkk.
            ................
            ................
            ................`,
        warn: `
            ................
            .......kk.......
            ......kyyk......
            ......kyyk......
            .....kyyyyk.....
            .....kykkyk.....
            ....kyykkyyk....
            ....kyykkyyk....
            ...kyyykkyyyk...
            ...kyyykkyyyk...
            ..kyyyyyyyyyyk..
            ..kyyyykkyyyyk..
            .kyyyyykkyyyyyk.
            .kyyyyyyyyyyyyk.
            .kkkkkkkkkkkkkk.
            ................`,
        works: `
            ................
            .......kk.......
            .....kkrrkk.....
            ....krwrrwrk....
            ...krrrrrrrrk...
            ...kRRwRRwRRk...
            ....kkkcckkk....
            ......kcCk......
            ......kcCk......
            ..GG..kcCk..GG..
            .GggGGkcCkGGggG.
            ..GG.GGccGG.GG..
            ....GG.GG.GG....
            ..GGG.GG.GG.GG..
            .GG...G...G..GG.
            ................`,
    };
    const PROGRAMS = {
        core: {title: 'Core Chat', path: 'chat/'},
        lichen: {title: 'Lichen', path: 'lichen/'},
        muscaria: {title: 'Muscaria', path: 'muscaria/'},
        spore: {title: 'Spore', path: 'spore/'},
    };
    const OPEN_KEY = 'works98-open';

    /** Make an element: properties, then children. Strings become text, so nothing here can inject markup. */
    function el(tag, props = {}, ...children) {
        const node = document.createElement(tag);
        for (const [key, value] of Object.entries(props)) {
            if (key in node && !key.includes('-')) node[key] = value;
            else node.setAttribute(key, value);
        }
        node.append(...children);
        return node;
    }

    function svg(tag, attributes) {
        const node = document.createElementNS(SVG, tag);
        for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
        return node;
    }

    function icon(name, size = 16) {
        const art = svg('svg', {viewBox: '0 0 16 16', width: size, height: size, class: 'px', 'aria-hidden': 'true'});
        ICONS[name].trim().split(/\s+/).forEach((row, y) => {
            for (const run of row.matchAll(/([^.])\1*/g)) {
                art.append(svg('rect', {x: run.index, y, width: run[0].length, height: 1, fill: INK[run[1]]}));
            }
        });
        return art;
    }

    /** Swap every <i data-icon="name" data-size="16"> for its drawing. */
    function paintIcons(root = document) {
        for (const spot of root.querySelectorAll('[data-icon]')) spot.replaceWith(icon(spot.dataset.icon, spot.dataset.size));
    }

    /** Arrow keys, Home, End and Escape inside a menu. */
    function walk(event, items, escape) {
        const at = items.indexOf(document.activeElement);
        const to = {ArrowDown: at + 1, ArrowUp: at < 0 ? -1 : at - 1, Home: 0, End: items.length - 1}[event.key];
        if (to !== undefined && items.length) {
            event.preventDefault();
            items[(to + items.length) % items.length].focus();
        } else if (event.key === 'Escape') {
            event.preventDefault();
            escape();
        }
    }

    /** A bar of <div class="menu"><button>File</button><ul class="sheet" hidden>…</ul></div>. */
    function menus(bar) {
        const heads = [...bar.querySelectorAll('.menu > button')];
        const isOpen = (head) => head.getAttribute('aria-expanded') === 'true';
        const items = (head) => [...head.nextElementSibling.querySelectorAll('button:not(:disabled)')];
        const close = () => heads.forEach((head) => {
            head.setAttribute('aria-expanded', 'false');
            head.nextElementSibling.hidden = true;
        });
        const open = (head, focus) => {
            close();
            head.setAttribute('aria-expanded', 'true');
            head.nextElementSibling.hidden = false;
            if (focus) items(head)[0]?.focus();
        };
        bar.setAttribute('role', 'menubar');
        heads.forEach((head, i) => {
            head.setAttribute('role', 'menuitem');
            head.setAttribute('aria-haspopup', 'true');
            // One stop for Tab; the arrows move along the bar.
            head.tabIndex = i ? -1 : 0;
            head.nextElementSibling.setAttribute('role', 'menu');
            for (const item of head.nextElementSibling.querySelectorAll('button')) {
                item.tabIndex = -1;
                if (!item.hasAttribute('role')) item.setAttribute('role', item.hasAttribute('aria-checked') ? 'menuitemcheckbox' : 'menuitem');
            }
            head.addEventListener('click', () => (isOpen(head) ? close() : open(head)));
            head.addEventListener('mouseenter', () => { if (heads.some(isOpen)) open(head); });
            head.nextElementSibling.addEventListener('click', (event) => {
                if (event.target.closest('button')) { close(); head.focus(); }
            });
            head.parentElement.addEventListener('keydown', (event) => {
                const step = {ArrowRight: 1, ArrowLeft: -1}[event.key];
                if (step) {
                    event.preventDefault();
                    const next = heads[(i + step + heads.length) % heads.length];
                    const wasOpen = isOpen(head);
                    heads.forEach((other) => { other.tabIndex = other === next ? 0 : -1; });
                    next.focus();
                    if (wasOpen) open(next, true);
                } else if (isOpen(head)) {
                    walk(event, items(head), () => { close(); head.focus(); });
                    if (event.key === 'Tab') close();
                } else if (event.key === 'ArrowDown') {
                    event.preventDefault();
                    open(head, true);
                }
            });
        });
        document.addEventListener('click', (event) => { if (!bar.contains(event.target)) close(); });
        close();
    }

    function tabs(list) {
        const all = [...list.querySelectorAll('[role=tab]')];
        const pick = (tab) => all.forEach((other) => {
            other.setAttribute('aria-selected', String(other === tab));
            other.tabIndex = other === tab ? 0 : -1;
            document.getElementById(other.getAttribute('aria-controls')).hidden = other !== tab;
        });
        all.forEach((tab, i) => {
            tab.addEventListener('click', () => pick(tab));
            tab.addEventListener('keydown', (event) => {
                const to = {ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: all.length - 1}[event.key];
                if (to === undefined) return;
                event.preventDefault();
                const next = all[(to + all.length) % all.length];
                pick(next);
                next.focus();
            });
        });
        pick(all.find((tab) => tab.getAttribute('aria-selected') === 'true') ?? all[0]);
    }

    /** Close buttons inside any <dialog>. The browser itself keeps focus inside and closes on Escape. */
    document.addEventListener('click', (event) => {
        if (event.target.closest('[data-close]')) event.target.closest('dialog')?.close();
    });

    /**
     * A message box. With `yes` it asks, and resolves true only when that button is pressed.
     * Focus starts on the safe answer, so Enter alone never agrees to anything.
     */
    function message(title, text, {pic = 'works', yes = ''} = {}) {
        return new Promise((resolve) => {
            let agreed = false;
            const safe = el('button', {type: 'button', className: 'btn default', 'data-close': '', textContent: yes ? 'Cancel' : 'OK'});
            const foot = el('div', {className: 'dfoot'});
            const box = el('dialog', {id: 'w98-message', 'aria-labelledby': 'w98-message-title'},
                el('div', {className: 'title'}, el('span', {id: 'w98-message-title', textContent: title}),
                    el('button', {type: 'button', 'data-close': '', 'aria-label': 'Close', textContent: '×'})),
                el('div', {className: 'dbody'}, icon(pic, 40), el('p', {textContent: text})), foot);
            if (yes) foot.append(el('button', {type: 'button', className: 'btn', textContent: yes, onclick: () => { agreed = true; box.close(); }}));
            foot.append(safe);
            box.addEventListener('close', () => { box.remove(); resolve(agreed); });
            document.body.append(box);
            box.showModal();
            safe.focus();
        });
    }

    function openPrograms() {
        try {
            const kept = JSON.parse(sessionStorage.getItem(OPEN_KEY));
            return Array.isArray(kept) ? kept.filter((key) => Object.hasOwn(PROGRAMS, key)) : [];
        } catch {
            return [];
        }
    }
    const keepOpen = (keys) => { try { sessionStorage.setItem(OPEN_KEY, JSON.stringify(keys)); } catch { /* private browsing: the taskbar just forgets */ } };
    const opened = (key) => keepOpen([...new Set([...openPrograms(), key])]);
    const closed = (key) => keepOpen(openPrograms().filter((other) => other !== key));

    /**
     * Fill <footer id="taskbar">. `root` is the way back to the Hub ('./' on the Hub, '../' in a mounted app);
     * null means the app is running alone, so only `extras` go in its Start menu.
     * `extras` are {title, icon, run}. Returns {status}, which sets the lamp and its words.
     */
    function taskbar({here, root = null, extras = []}) {
        const bar = document.getElementById('taskbar');
        const start = el('button', {id: 'start', type: 'button', className: 'btn', 'aria-haspopup': 'true', 'aria-expanded': 'false', 'aria-controls': 'startmenu'}, icon('works', 20), 'Start');
        const items = el('div', {className: 'items', role: 'menu', 'aria-label': 'Start'});
        const menu = el('div', {id: 'startmenu', hidden: true},
            el('div', {className: 'spine', 'aria-hidden': 'true'}, el('b', {textContent: 'Mycelium'}), ' Works 98'), items);
        const tasks = el('nav', {id: 'tasks', 'aria-label': 'Open programs'});
        const lamp = el('span', {className: 'lamp'});
        const words = el('span', {className: 'words'});
        const clock = el('time');
        const tray = el('div', {className: 'tray'}, lamp, words, clock);
        const toggle = (on) => {
            menu.hidden = !on;
            start.setAttribute('aria-expanded', String(on));
            if (on) items.firstElementChild?.focus();
        };
        const link = (key) => ({href: root + PROGRAMS[key].path, onclick: () => opened(key)});

        if (root !== null) {
            for (const [key, program] of Object.entries(PROGRAMS)) {
                items.append(el('a', {role: 'menuitem', tabIndex: -1, 'data-program': key, ...link(key)}, icon(key, 24), program.title));
            }
            if (extras.length) items.append(el('hr'));
        }
        for (const extra of extras) {
            items.append(el('button', {type: 'button', role: 'menuitem', tabIndex: -1, onclick: () => { toggle(false); extra.run(); }}, icon(extra.icon, 24), extra.title));
        }

        if (here !== 'hub') opened(here);
        const button = (key, title, pic, props) => {
            const task = el('a', {className: 'btn', title, 'aria-label': title, ...props}, icon(pic, 16), el('span', {textContent: title}));
            if (key === here) task.setAttribute('aria-current', 'page');
            return task;
        };
        const drawTasks = () => {
            const shown = root === null ? [here] : openPrograms();
            tasks.replaceChildren(
                ...(root === null ? [] : [button('hub', 'Works', 'works', {href: root})]),
                ...shown.map((key) => button(key, PROGRAMS[key].title, key, root === null ? {href: './'} : link(key))));
        };
        drawTasks();
        // The browser may bring this page back from memory, after other programs were opened or closed.
        window.addEventListener('pageshow', drawTasks);

        start.addEventListener('click', () => toggle(menu.hidden));
        menu.addEventListener('keydown', (event) => {
            walk(event, [...items.querySelectorAll('a, button')], () => { toggle(false); start.focus(); });
            if (event.key === 'Tab') toggle(false);
        });
        document.addEventListener('click', (event) => { if (!event.target.closest('#start, #startmenu')) toggle(false); });

        const tick = () => { clock.textContent = new Date().toLocaleTimeString([], {hour: 'numeric', minute: '2-digit'}); };
        tick();
        setInterval(tick, 10_000);
        bar.replaceChildren(start, menu, tasks, tray);
        return {
            status(ok, text) {
                lamp.className = `lamp ${ok ? 'on' : 'off'}`;
                words.textContent = text;
                tray.title = text;
            },
        };
    }

    /** The three vitals as small meters for a status bar. `set` takes stamina 0-100, dopamine and cortisol 0-1. */
    function vitals(bar) {
        const about = {
            stamina: ['Stamina', 'How much the model has left before it needs a rest', '#39803f', 1],
            dopamine: ['Dopamine', 'How adventurous it feels', '#c79a1c', 100],
            cortisol: ['Cortisol', 'How strained it is', '#b3301f', 100],
        };
        const meters = {};
        for (const [key, [name, help, color]] of Object.entries(about)) {
            const fill = el('i');
            fill.style.background = color;
            meters[key] = el('span', {className: 'meter', role: 'meter', 'aria-label': name, 'aria-valuemin': 0, 'aria-valuemax': 100}, fill);
            bar.append(el('div', {className: key === 'stamina' ? '' : 'wide', title: help}, name, meters[key]));
        }
        return {
            set(now) {
                for (const [key, meter] of Object.entries(meters)) {
                    const percent = Math.round(Math.min(100, Math.max(0, Number(now[key]) * about[key][3])) || 0);
                    meter.firstChild.style.width = `${percent}%`;
                    meter.setAttribute('aria-valuenow', percent);
                }
            },
        };
    }

    /** Desktop wallpaper: threads that branch from the corner, the same every time. */
    function wallpaper(canvas) {
        let seed = 7;
        const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
        const group = svg('g', {fill: 'none', stroke: '#4d7d69', 'stroke-linecap': 'round'});
        (function grow(x, y, angle, depth) {
            if (depth > 7) return;
            const length = 170 - depth * 14;
            const toX = x + Math.cos(angle) * length, toY = y + Math.sin(angle) * length;
            const bendX = x + Math.cos(angle + 0.5) * length / 2, bendY = y + Math.sin(angle + 0.5) * length / 2;
            group.append(svg('path', {d: `M${x} ${y}Q${bendX} ${bendY} ${toX} ${toY}`, 'stroke-width': Math.max(1, 5 - depth * 0.7)}));
            grow(toX, toY, angle + 0.22 + random() * 0.35, depth + 1);
            grow(toX, toY, angle - 0.22 - random() * 0.35, depth + 1);
        })(1440, 920, Math.PI * 1.19, 0);
        canvas.setAttribute('viewBox', '0 0 1440 900');
        canvas.setAttribute('preserveAspectRatio', 'xMaxYMax slice');
        canvas.append(group);
    }

    window.Works98 = {PROGRAMS, el, icon, paintIcons, menus, tabs, message, taskbar, vitals, wallpaper, opened, closed};
})();
