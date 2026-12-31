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
        shutdown: `
            ................
            .......kk.......
            .......kk.......
            ...kk..kk..kk...
            ..krk..kk..krk..
            .krk...kk...krk.
            .krk...kk...krk.
            krk....kk....krk
            krk..........krk
            krk..........krk
            .krk........krk.
            .krk........krk.
            ..krrk....krrk..
            ...kkrrrrrrkk...
            .....kkkkkk.....
            ................`,
        // Toolbar drawings.
        picture: `
            ................
            kkkkkkkkkkkkkkkk
            kbbbbbbbbbbbbbbk
            kbbbbbbbbbbyybbk
            kbbbbbbbbbbyybbk
            kbbbbbbbbbbbbbbk
            kbbbbgbbbbbbbbbk
            kbbbgggbbbbbbbbk
            kbbgggggbbbgbbbk
            kbgggggggbgggbbk
            kggggggggggggggk
            kGGGGGGGGGGGGGGk
            kGGGGGGGGGGGGGGk
            kkkkkkkkkkkkkkkk
            ................
            ................`,
        page: `
            ................
            ..kkkkkkkkk.....
            ..kwwwwwwwkk....
            ..kwwwwwwwkwk...
            ..kwwwwwwwkkkk..
            ..kwwwwwwwwwwk..
            ..kwwwwwwwwwwk..
            ..kwwwwwwwwwwk..
            ..kwwwwwwwwwwk..
            ..kwwwwwwwwwwk..
            ..kwwwwwwwwwwk..
            ..kwwwwwwwwwwk..
            ..kwwwwwwwwwwk..
            ..kwwwwwwwwwwk..
            ..kkkkkkkkkkkk..
            ................`,
        clear: `
            ................
            ..kkkkkkkkk.....
            ..kwwwwwwwkk....
            ..kwwwwwwwkwk...
            ..kwwwwwwwkkkk..
            ..kwwwwwwwwwwk..
            ..kwrrwwwwrrwk..
            ..kwwrrwwrrwwk..
            ..kwwwrrrrwwwk..
            ..kwwwwrrwwwwk..
            ..kwwwrrrrwwwk..
            ..kwwrrwwrrwwk..
            ..kwrrwwwwrrwk..
            ..kwwwwwwwwwwk..
            ..kkkkkkkkkkkk..
            ................`,
        codes: `
            ................
            ................
            .kkk........kkk.
            .kk..........kk.
            .kk..........kk.
            .kk..........kk.
            .kk..rrrrrr..kk.
            .kk..rrrrrr..kk.
            .kk..........kk.
            .kk..bbbb....kk.
            .kk..bbbb....kk.
            .kk..........kk.
            .kk..........kk.
            .kkk........kkk.
            ................
            ................`,
        clock: `
            .....kkkkkk.....
            ...kkwwwwwwkk...
            ..kwwwwBwwwwwk..
            .kwwwwwBwwwwwwk.
            .kwwwwwBwwwwwwk.
            kwwwwwwBwwwwwwwk
            kwwwwwwBwwwwwwwk
            kwwwwwwBBBBBwwwk
            kwwwwwwwwwwwwwwk
            kwwwwwwwwwwwwwwk
            .kwwwwwwwwwwwwk.
            .kwwwwwwwwwwwwk.
            ..kwwwwwwwwwwk..
            ...kkwwwwwwkk...
            .....kkkkkk.....
            ................`,
        folder: `
            ................
            ................
            ..kkkkk.........
            .kyyyyyk........
            .kyyyyyykkkkkk..
            .kwwwwwwwwwwwwk.
            .kwyyyyyyyyyyok.
            .kwyyyyyyyyyyok.
            .kwyyyyyyyyyyok.
            .kwyyyyyyyyyyok.
            .kwyyyyyyyyyyok.
            .kwyyyyyyyyyyok.
            .kooooooooooook.
            ..kkkkkkkkkkkk..
            ................
            ................`,
        run: `
            ................
            ...kk...........
            ...kgkk.........
            ...kgggkk.......
            ...kgggggkk.....
            ...kgggggggkk...
            ...kgggggggggkk.
            ...kggggggggggGk
            ...kgggggggggGk.
            ...kgggggggGkk..
            ...kgggggGkk....
            ...kgggGkk......
            ...kgGkk........
            ...kkk..........
            ................
            ................`,
        find: `
            ................
            ....kkkkk.......
            ...kwwwwwk......
            ..kwwbbbbwk.....
            .kwwbbbbbbwk....
            .kwbbbbbbbbk....
            .kwbbbbbbbbk....
            .kwbbbbbbbbk....
            .kwwbbbbbbwk....
            ..kwwbbbbwk.....
            ...kwwwwwkkk....
            ....kkkkkknnk...
            .........knnnk..
            ..........knnnk.
            ...........knnk.
            ............kk..`,
        wrench: `
            ................
            ..........kkk...
            .........kssk...
            ........kssk..k.
            ........ksk..ksk
            ........kssk.ssk
            ........kssssssk
            .......ksssssSk.
            ......ksssSSSk..
            .....ksssSkkk...
            ....ksssSk......
            ...ksssSk.......
            ..ksssSk........
            ..kssSk.........
            ..kkSk..........
            ...kk...........`,
        tick: `
            ................
            ................
            .............kk.
            ............kggk
            ...........kgggk
            ..........kgggk.
            .kk......kgggk..
            kggk....kgggk...
            kgggk..kgggk....
            .kgggkkgggk.....
            ..kggggggk......
            ...kgggGk.......
            ....kgGk........
            .....kk.........
            ................
            ................`,
        cross: `
            ................
            ..kk........kk..
            .krrk......krrk.
            .krrrk....krrrk.
            ..krrrk..krrrk..
            ...krrrkkrrrk...
            ....krrrrrrk....
            .....krrrrk.....
            .....krrrrk.....
            ....krrrrrrk....
            ...krrrkkrrRk...
            ..krrrk..krrRk..
            .krrrk....krrRk.
            .krrk......krRk.
            ..kk........kk..
            ................`,
        riff: `
            .......kkkkkk...
            ......kyyyyk....
            ......kyyyk.....
            .....kyyyk......
            .....kyyyk......
            ....kyyykkkk....
            ....kyyyyyyk....
            ....kkkkyyk.....
            .......kyyk.....
            ......kyyk......
            ......kyk.......
            .....kyyk.......
            .....kyk........
            ....kyk.........
            ....kk..........
            ................`,
        tighten: `
            ................
            ................
            ................
            ..G..........G..
            ..GG........GG..
            ..GGG......GGG..
            GGGGGG....GGGGGG
            GGGGGGG..GGGGGGG
            GGGGGG....GGGGGG
            ..GGG......GGG..
            ..GG........GG..
            ..G..........G..
            ................
            ................
            ................
            ................`,
        darker: `
            ................
            .....kkkkk......
            ...kkPPPk.......
            ..kPPPPk........
            ..kPPPk.........
            .kPPPPk.........
            .kPPPPk.........
            .kPPPPk.........
            .kPPPPPk........
            .kPPPPPPk....kk.
            .kPPPPPPPkkkkPk.
            ..kPPPPPPPPPPk..
            ..kPPPPPPPPPPk..
            ...kkPPPPPPkk...
            .....kkkkkk.....
            ................`,
        sensory: `
            ................
            ................
            ................
            ....kkkkkkkk....
            ..kkwwwwwwwwkk..
            .kwwwwkggkwwwwk.
            kwwwwkggggkwwwwk
            kwwwwkgkkgkwwwwk
            kwwwwkgkkgkwwwwk
            kwwwwkggggkwwwwk
            .kwwwwkggkwwwwk.
            ..kkwwwwwwwwkk..
            ....kkkkkkkk....
            ................
            ................
            ................`,
    };
    const PROGRAMS = {
        core: {title: 'Core Chat', path: 'chat/'},
        lichen: {title: 'Lichen', path: 'lichen/'},
        muscaria: {title: 'Muscaria', path: 'muscaria/'},
        spore: {title: 'Spore', path: 'spore/'},
    };
    // Below this width a window fills the screen and the taskbar switches between them: nothing to drag with a thumb.
    const SMALL = '(max-width: 760px)';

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

    function pixels(drawing, props) {
        const rows = drawing.trim().split(/\s+/), wide = rows[0].length;
        const art = svg('svg', {viewBox: `0 0 ${wide} ${rows.length}`, width: wide, height: rows.length, class: 'px', 'aria-hidden': 'true', ...props});
        rows.forEach((row, y) => {
            for (const run of row.matchAll(/([^.])\1*/g)) {
                art.append(svg('rect', {x: run.index, y, width: run[0].length, height: 1, fill: INK[run[1]]}));
            }
        });
        return art;
    }

    const icon = (name, size = 16) => pixels(ICONS[name], {width: size, height: size});

    /** Morrie the Morel, 18 by 22. He is on screen only while he is asking something. */
    const morel = () => pixels(`
        .......kkkk.......
        .....kknNnnkk.....
        ....knNNnnNNnk....
        ...knnNnnnNNnnk...
        ...kNnnnNNnnnNk...
        ..knNNnnNNnnNNnk..
        ..knNnnnnnnnnNnk..
        ..kNnnNNnnNNnnNk..
        ..knnnNNnnNNnnnk..
        ..knNnnnNnnnnNnk..
        ...kNNnnNNnnNNk...
        ...kkkkkkkkkkkk...
        ....kcwwccwwck....
        ....kcwkcckwck....
        ....kccccccccCk...
        ....kccckkcccCk...
        ....kccccccccCk...
        ...kcccccccccCk...
        ...kcccccccccCCk..
        ..kkCCCCCCCCCCkk..
        ..kkkk......kkkk..
        ..................`, {width: 72, height: 88});

    // Drawn, not typed: a font's own × and □ never line up, and look different on every computer.
    const GLYPHS = {
        minimize: `
            kkkkkkkk
            kkkkkkkk`,
        maximize: `
            kkkkkkkkkkk
            kkkkkkkkkkk
            k.........k
            k.........k
            k.........k
            k.........k
            k.........k
            k.........k
            k.........k
            k.........k
            kkkkkkkkkkk`,
        restore: `
            ...kkkkkkkk
            ...kkkkkkkk
            ...k......k
            kkkkkkkk..k
            kkkkkkkk..k
            k......k..k
            k......kkkk
            k......k...
            k......k...
            k......k...
            kkkkkkkk...`,
        close: `
            kkk....kkk
            .kkk..kkk.
            ..kkkkkk..
            ...kkkk...
            ...kkkk...
            ..kkkkkk..
            .kkk..kkk.
            kkk....kkk`,
    };
    const glyph = (name) => pixels(GLYPHS[name], {class: `px glyph ${name}`});
    const control = (name, label, props) => el('button', {type: 'button', className: name, 'aria-label': label, title: label, ...props}, glyph(name));

    /** Give the browser's own tab a drawing, for a page that is not in a window. */
    const tabIcon = (name) => document.head.append(el('link', {
        rel: 'icon', href: `data:image/svg+xml,${encodeURIComponent(new XMLSerializer().serializeToString(icon(name, 32)))}`,
    }));

    /**
     * GET a path, or POST it when there is a body. Fails with words fit to show a person, and with the server's `code`
     * and `vitals` when it gave them. The code is "no_answer" when nothing came back, so the work may still have been done.
     */
    async function call(path, body, {wait} = {}) {
        const fail = (words, more) => { throw Object.assign(new Error(words), more); };
        const lost = () => fail('Mycelium did not answer. Check that it is still running.', {code: 'no_answer'});
        const response = await fetch(path, {
            ...(body && {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)}),
            ...(wait && {signal: AbortSignal.timeout(wait)}),
        }).catch(lost);
        const data = await response.json().catch(() => (response.ok ? lost() : {}));
        if (response.ok) return data;
        const {error} = data;
        fail(error?.message ?? error ?? 'The request failed. Reload the page to see where things stand.', {code: error?.code, vitals: data.vitals});
    }

    /** Copy text, by the older way where the browser keeps its clipboard from pages. */
    async function copy(text) {
        try { await navigator.clipboard.writeText(text); return true; } catch { /* try the older way */ }
        const before = document.activeElement, hold = el('textarea', {value: text, style: 'position:fixed; opacity:0'});
        document.body.append(hold);
        hold.select();
        const copied = document.execCommand('copy');
        hold.remove();
        before?.focus();
        if (!copied) await message('Not copied', 'The browser blocked copying. Select the words and press Ctrl+C.', {pic: 'warn'});
        return copied;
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
        // A press on the desktop, or in another program, is not seen here but takes the focus away.
        window.addEventListener('blur', close);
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
    function message(title, text, {pic = 'works', yes = '', no = 'Cancel'} = {}) {
        return new Promise((resolve) => {
            let agreed = false;
            const safe = el('button', {type: 'button', className: 'btn default', 'data-close': '', textContent: yes ? no : 'OK'});
            const foot = el('div', {className: 'dfoot'});
            const titleBar = el('div', {className: 'title'}, el('span', {id: 'w98-message-title', textContent: title}),
                el('div', {className: 'controls'}, control('close', 'Close', {'data-close': ''})));
            const box = el('dialog', {id: 'w98-message', 'aria-labelledby': 'w98-message-title'}, titleBar,
                el('div', {className: 'dbody'}, icon(pic, 40), el('p', {textContent: text})), foot);
            if (yes) foot.append(el('button', {type: 'button', className: 'btn', textContent: yes, onclick: () => { agreed = true; box.close(); }}));
            foot.append(safe);
            box.addEventListener('close', () => { box.remove(); resolve(agreed); });
            document.body.append(box);
            box.showModal();
            drag(titleBar, {
                start: () => box.getBoundingClientRect(),
                move(from, dx, dy) {
                    box.style.margin = '0';
                    box.style.left = `${clamp(from.left + dx, 60 - from.width, innerWidth - 60)}px`;
                    box.style.top = `${clamp(from.top + dy, 0, innerHeight - 40)}px`;
                },
            });
            safe.focus();
        });
    }

    const clamp = (value, low, high) => Math.max(low, Math.min(high, value));

    /** Follow a pointer from press to release. `start` returns what `move` needs, or nothing to refuse. */
    function drag(handle, {start, move, end}) {
        handle.addEventListener('pointerdown', (press) => {
            if (press.button || press.target.closest('button, .sheet')) return;
            const from = start(press);
            if (!from) return;
            const follow = (event) => move(from, event.clientX - press.clientX, event.clientY - press.clientY);
            handle.setPointerCapture(press.pointerId);
            // Pages inside windows would swallow the pointer as it passes over them.
            document.body.classList.add('dragging');
            handle.addEventListener('pointermove', follow);
            handle.addEventListener('lostpointercapture', () => {
                handle.removeEventListener('pointermove', follow);
                document.body.classList.remove('dragging');
                end?.();
            }, {once: true});
        });
    }

    /**
     * The window manager (P13-12). `area` is the desktop and `tasks` the taskbar's list of windows.
     *
     * A window is raised with z-index and hidden with visibility, never moved in the document or taken off it:
     * either would reload the program inside and lose a half-typed message or a running reply.
     */
    function desktop(area, tasks) {
        const PLACES = 'works98-places';
        const GRIP = 160, BAR = 34, LEAST_WIDTH = 260, LEAST_HEIGHT = 150;
        const small = matchMedia(SMALL);
        const all = new Map();
        let places = {}, height = 1, active = null;
        try { places = JSON.parse(localStorage.getItem(PLACES)) || {}; } catch { /* start with the usual places */ }

        const shown = (win) => win.open && !win.min;
        const front = () => [...all.values()].filter(shown).sort((a, b) => b.node.style.zIndex - a.node.style.zIndex)[0] ?? null;

        function remember(win) {
            places[win.key] = {...win.at, max: win.max};
            try { localStorage.setItem(PLACES, JSON.stringify(places)); } catch { /* it just forgets */ }
        }

        /** Draw a window where it was put, kept within reach. The wish is kept, so a bigger browser brings it back. */
        function fit(win) {
            const {node, at} = win, style = node.style, full = win.max || small.matches;
            node.classList.toggle('full', full);
            if (full) {
                style.left = style.top = style.width = style.height = style.maxHeight = '';
                return;
            }
            const wide = area.clientWidth, tall = area.clientHeight;
            const width = clamp(at.w, Math.min(LEAST_WIDTH, wide), wide);
            style.width = `${width}px`;
            style.height = at.h ? `${clamp(at.h, Math.min(LEAST_HEIGHT, tall), tall)}px` : '';
            style.maxHeight = `${tall}px`;
            // Enough of the title bar stays on the desktop to take hold of it again.
            style.left = `${clamp(at.x, Math.min(0, GRIP - width), Math.max(0, wide - GRIP))}px`;
            style.top = `${clamp(at.y, 0, Math.max(0, tall - BAR))}px`;
        }

        function drawTask(win) {
            win.task.hidden = !win.open;
            win.task.setAttribute('aria-pressed', String(win === active));
            win.node.toggleAttribute('data-active', win === active);
            win.node.classList.toggle('away', !shown(win));
            win.node.inert = !shown(win);
        }

        function raise(win) {
            const before = active;
            active = win;
            if (win) {
                win.min = false;
                win.node.style.zIndex = ++height;
            }
            for (const other of all.values()) drawTask(other);
            if (win && win !== before) win.onfocus?.();
        }

        /** Bring a window forward and put the keyboard in it, back where it was if it has been there before. */
        function focus(win) {
            raise(win);
            if (!win) return;
            if (win.frame) win.frame.focus();
            else if (win.last?.isConnected && !win.last.disabled) win.last.focus();
            else win.node.focus();
        }

        function hide(win) {
            win.node.querySelector(':scope > .sheet').hidden = true;
            if (win === active) focus(front());
            else drawTask(win);
        }

        const minimize = (win) => { win.min = true; hide(win); };

        function maximize(win, on) {
            win.max = on;
            win.sized.replaceChildren(glyph(on ? 'restore' : 'maximize'));
            win.sized.title = on ? 'Restore' : 'Maximize';
            win.sized.setAttribute('aria-label', win.sized.title);
            fit(win);
        }

        const toggleMax = (win) => { maximize(win, !win.max); remember(win); };

        function close(key) {
            const win = all.get(key);
            if (!win?.open) return;
            win.open = win.min = false;
            win.last = null;
            // Emptying the frame stops the program; its saved work is on the server.
            if (win.frame) { win.frame.remove(); win.frame = null; }
            hide(win);
            win.onclose?.();
            rename(win, '');
            changed();
        }

        /** "Muscaria - A metaphor for time", on the title bar and the taskbar. */
        function rename(win, work) {
            win.title = work ? `${win.name} - ${work}` : win.name;
            win.words.textContent = win.task.title = win.task.lastChild.textContent = win.title;
            win.task.setAttribute('aria-label', win.title);
        }

        // A program in a window may name it or close it, and only its own, or open another program at a job: see `host`.
        window.addEventListener('works98-window', ({detail}) => {
            const win = [...all.values()].find((one) => one.frame && one.frame.contentWindow === detail.from);
            if (!win) return;
            if (detail.work !== undefined) rename(win, detail.work);
            if (detail.close) close(win.key);
            if (all.get(detail.open)?.url) open(detail.open, {hash: `#job=${detail.job}`});
        });

        const listeners = [];
        const changed = () => listeners.forEach((tell) => tell([...all.values()].filter((win) => win.open).map((win) => win.key)));

        /** Move or size by keyboard, as the menu on the title bar's icon offers. Enter keeps it, Escape puts it back. */
        function byKeys(win, act) {
            const from = {...win.at, h: act === 'size' ? win.node.offsetHeight : win.at.h}, before = {...win.at};
            win.at = {...from};
            win.node.focus();
            win.words.textContent = `Arrow keys ${act} it, then Enter`;
            const finish = () => {
                win.words.textContent = win.title;
                win.node.removeEventListener('keydown', keys, true);
                win.node.removeEventListener('focusout', finish);
                remember(win);
            };
            function keys(event) {
                const [x, y] = {ArrowLeft: [-16, 0], ArrowRight: [16, 0], ArrowUp: [0, -16], ArrowDown: [0, 16]}[event.key] ?? [];
                if (x !== undefined) {
                    // Start from what is on screen, so no press is spent on a place out of reach.
                    const node = win.node;
                    if (act === 'move') Object.assign(win.at, {x: node.offsetLeft + x, y: node.offsetTop + y});
                    else Object.assign(win.at, {w: Math.max(LEAST_WIDTH, node.offsetWidth + x), h: Math.max(LEAST_HEIGHT, node.offsetHeight + y)});
                    fit(win);
                } else if (event.key === 'Escape') {
                    win.at = before;
                    fit(win);
                    finish();
                } else if (event.key === 'Enter') {
                    finish();
                } else return;
                event.preventDefault();
                event.stopPropagation();
            }
            win.node.addEventListener('keydown', keys, true);
            win.node.addEventListener('focusout', finish);
        }

        function windowMenu(win, opener) {
            const menu = el('div', {className: 'sheet', role: 'menu', 'aria-label': `${win.title} window`, hidden: true});
            const shut = (back) => { menu.hidden = true; opener.setAttribute('aria-expanded', 'false'); if (back) opener.focus(); };
            const acts = {
                Move: () => byKeys(win, 'move'), Size: () => byKeys(win, 'size'),
                Minimize: () => minimize(win), 'Maximize or restore': () => toggleMax(win), Close: () => close(win.key),
            };
            for (const [name, act] of Object.entries(acts)) {
                menu.append(el('button', {type: 'button', role: 'menuitem', tabIndex: -1, textContent: name, onclick: () => { shut(true); act(); }}));
            }
            opener.addEventListener('click', () => {
                if (!menu.hidden) return shut();
                const fixed = win.max || small.matches;
                [...menu.children].forEach((item, i) => { item.disabled = i < 2 ? fixed : i === 3 && small.matches; });
                menu.hidden = false;
                opener.setAttribute('aria-expanded', 'true');
                menu.querySelector('button:enabled').focus();
            });
            menu.addEventListener('keydown', (event) => {
                event.stopPropagation();
                walk(event, [...menu.querySelectorAll('button:enabled')], () => shut(true));
                if (event.key === 'Tab') shut();
            });
            document.addEventListener('pointerdown', (event) => { if (!menu.contains(event.target) && !opener.contains(event.target)) shut(); });
            return menu;
        }

        /**
         * Tell the desktop about a window; `open` shows it. Give `node`, a <section> already on the page, or `url`, a
         * program to load in a frame each time it is opened. Without `height` a window is as tall as what is in it.
         * `tool` windows close on Escape.
         */
        function add({key, title, icon: pic, node, url, width = 560, height: tall = 0, tool = false, onfocus, onclose}) {
            node ??= area.appendChild(el('section', {}));
            const win = {key, title, name: title, node, url, tool, onfocus, onclose, open: false, min: false, max: false, home: {w: width, h: tall}};
            win.words = el('span', {id: `win-${key}`, textContent: title});
            const opener = el('button', {type: 'button', className: 'sys', 'aria-label': `${title} window menu`, 'aria-haspopup': 'true', 'aria-expanded': 'false'}, icon(pic, 16));
            win.sized = control('maximize', 'Maximize', {onclick: () => toggleMax(win)});
            const bar = el('div', {className: 'title'}, opener, win.words,
                el('div', {className: 'controls'}, control('minimize', 'Minimize', {onclick: () => minimize(win)}), win.sized,
                    control('close', 'Close', {onclick: () => close(key)})));
            node.classList.add('window', 'win');
            for (const [name, value] of Object.entries({role: 'dialog', 'aria-labelledby': win.words.id, tabindex: '-1', ...(url ? {'data-view': key} : {})})) node.setAttribute(name, value);
            node.hidden = false;
            node.prepend(bar);
            node.append(windowMenu(win, opener));

            win.task = el('button', {type: 'button', className: 'btn', hidden: true, title, 'aria-label': title, onclick: () => (win === active ? minimize(win) : focus(win))},
                icon(pic, 16), el('span', {textContent: title}));
            all.set(key, win);

            const free = () => (win.max || small.matches ? null : {x: node.offsetLeft, y: node.offsetTop, w: node.offsetWidth, h: node.offsetHeight});
            drag(bar, {
                start: free,
                move(from, dx, dy) { Object.assign(win.at, {x: from.x + dx, y: from.y + dy}); fit(win); },
                end: () => remember(win),
            });
            bar.addEventListener('dblclick', (event) => { if (!event.target.closest('button') && !small.matches) toggleMax(win); });
            for (const edge of ['n', 'e', 's', 'w', 'ne', 'nw', 'se', 'sw']) {
                const handle = el('div', {className: `edge ${edge}`});
                node.append(handle);
                drag(handle, {
                    start: free,
                    move(from, dx, dy) {
                        const at = {...win.at};
                        if (edge.includes('e')) at.w = clamp(from.w + dx, LEAST_WIDTH, area.clientWidth - from.x);
                        if (edge.includes('s')) at.h = clamp(from.h + dy, LEAST_HEIGHT, area.clientHeight - from.y);
                        // From the left or top, the far side must stay where it is.
                        if (edge.includes('w')) { at.w = clamp(from.w - dx, LEAST_WIDTH, from.x + from.w); at.x = from.x + from.w - at.w; }
                        if (edge.includes('n')) { at.h = clamp(from.h - dy, LEAST_HEIGHT, from.y + from.h); at.y = from.y + from.h - at.h; }
                        win.at = at;
                        fit(win);
                    },
                    end: () => remember(win),
                });
            }
            node.addEventListener('pointerdown', () => { if (win !== active) raise(win); }, true);
            node.addEventListener('focusin', (event) => {
                if (event.target !== node && event.target !== win.frame) win.last = event.target;
                if (win !== active && shown(win)) raise(win);
            });
            node.addEventListener('keydown', (event) => {
                if (tool && event.key === 'Escape' && !event.defaultPrevented) close(key);
            });
            node.addEventListener('click', (event) => { if (event.target.closest('[data-close]')) close(key); });
            // A window that grows, as a wizard's pages do, moves up rather than hide its buttons below the desktop.
            new ResizeObserver(() => {
                if (!shown(win) || win.at?.h || node.classList.contains('full') || document.body.classList.contains('dragging')) return;
                const over = node.offsetTop + node.offsetHeight - area.clientHeight;
                if (over > 0) { win.at.y = Math.max(0, node.offsetTop - over); fit(win); }
            }).observe(node);
            drawTask(win);
        }

        function load(win, hash) {
            const frame = el('iframe', {title: win.title, src: win.url + hash});
            frame.addEventListener('load', () => {
                // Presses inside a frame never reach this page, so the frame's own page reports them.
                frame.contentWindow.addEventListener('pointerdown', () => { if (win !== active) raise(win); }, true);
                frame.contentWindow.addEventListener('focus', () => { if (win !== active && shown(win)) raise(win); });
            });
            win.frame = frame;
            win.node.querySelector(':scope > .title').after(frame);
        }

        function open(key, {hash = ''} = {}) {
            const win = all.get(key);
            if (!win.open) {
                const others = [...all.values()].filter((other) => other.open).length;
                const kept = places[key], number = (name, usual) => (Number.isFinite(kept?.[name]) ? kept[name] : usual);
                win.open = true;
                tasks.append(win.task);
                if (win.url) load(win, hash);
                win.at = {w: number('w', win.home.w), h: number('h', win.home.h), x: 0, y: 0};
                maximize(win, kept?.max === true);
                // The usual place: right of the desktop's icons, each new window a step down from the last.
                const step = 28 * (others % 6), node = win.node;
                win.at.x = number('x', clamp((area.clientWidth - node.offsetWidth) / 2 + step, 0, Math.max(0, area.clientWidth - node.offsetWidth)));
                win.at.y = number('y', clamp(20 + step, 0, Math.max(0, area.clientHeight - node.offsetHeight)));
                fit(win);
                changed();
            } else if (hash && win.frame) {
                // Spelled out in full: a bare #hash would be read from this page and load the desktop inside itself.
                const {location} = win.frame.contentWindow;
                location.replace(new URL(hash, location.href));
            }
            focus(win);
        }

        const refit = () => all.forEach((win) => { if (win.open) fit(win); });
        new ResizeObserver(refit).observe(area);
        small.addEventListener('change', refit);

        return {
            add, open, close,
            isOpen: (key) => Boolean(all.get(key)?.open),
            /** The page inside an open program, or null. */
            page: (key) => all.get(key)?.frame?.contentWindow ?? null,
            /** Called with the open windows' keys whenever one opens or closes. */
            onchange: (tell) => listeners.push(tell),
        };
    }

    /**
     * Fill <footer id="taskbar">. `items` are the Start menu's entries, {title, icon, run} or {title, icon, href, run},
     * with null for a line between them. An entry with an href is a link, so it can also be opened in a new tab.
     * Returns the list for `desktop` to keep, `add` for more entries, and `status`, which sets the lamp and its words.
     */
    function taskbar(entries) {
        const bar = document.getElementById('taskbar');
        const start = el('button', {id: 'start', type: 'button', className: 'btn', 'aria-haspopup': 'true', 'aria-expanded': 'false', 'aria-controls': 'startmenu'}, icon('works', 20), 'Start');
        const items = el('div', {className: 'items', role: 'menu', 'aria-label': 'Start'});
        const menu = el('div', {id: 'startmenu', hidden: true},
            el('div', {className: 'spine', 'aria-hidden': 'true'}, el('b', {textContent: 'Mycelium'}), ' Works 98'), items);
        const tasks = el('nav', {id: 'tasks', 'aria-label': 'Open windows'});
        const lamp = el('span', {className: 'lamp'});
        const words = el('span', {className: 'words'});
        const clock = el('time');
        const tray = el('div', {className: 'tray'}, lamp, words, clock);
        const toggle = (on) => {
            menu.hidden = !on;
            start.setAttribute('aria-expanded', String(on));
            if (on) items.firstElementChild?.focus();
        };
        const add = (...more) => items.append(...more.map((entry) => entry === null ? el('hr') : el(entry.href ? 'a' : 'button', {
            role: 'menuitem', tabIndex: -1, ...(entry.href ? {href: entry.href} : {type: 'button'}),
            onclick: (event) => { toggle(false); entry.run(event); },
        }, icon(entry.icon, 24), entry.title)));
        add(...entries);

        start.addEventListener('click', () => toggle(menu.hidden));
        menu.addEventListener('keydown', (event) => {
            walk(event, [...items.querySelectorAll('a, button')], () => { toggle(false); start.focus(); });
            if (event.key === 'Tab') toggle(false);
        });
        document.addEventListener('pointerdown', (event) => { if (!event.target.closest('#start, #startmenu')) toggle(false); });
        // A press inside a program's frame is not seen here, but it takes the focus away.
        window.addEventListener('blur', () => toggle(false));

        const tick = () => { clock.textContent = new Date().toLocaleTimeString([], {hour: 'numeric', minute: '2-digit'}); };
        tick();
        setInterval(tick, 10_000);
        bar.replaceChildren(start, menu, tasks, tray);
        return {
            tasks, add,
            status(ok, text) {
                lamp.className = `lamp ${ok ? 'on' : 'off'}`;
                words.textContent = text;
                tray.title = text;
            },
        };
    }

    /** The desktop a program is open on, from the program's side. `there` is false in a browser tab of its own. */
    const host = {
        get there() {
            // Another site's page may frame this one, and then its window is not ours to read.
            try { return window.parent !== window && Boolean(window.parent.Works98); } catch { return false; }
        },
        tell(what) {
            if (this.there) window.parent.dispatchEvent(new CustomEvent('works98-window', {detail: {from: window, ...what}}));
        },
    };

    /**
     * Started with its own window, Mycelium stops when its last page closes (D-029). It knows from a line each browser
     * holds open. One page holds it for all of that browser's, since a browser opens only six lines to a place; when that
     * page closes, another takes over.
     */
    const life = {
        stops: false,
        /** Resolves true when this Mycelium stops with its window. A page inside a window leaves it to the desktop. */
        async join() {
            if (window.top !== window) return false;
            this.stops = Boolean((await call('/api/hub/window').catch(() => ({}))).stops);
            if (!this.stops) return false;
            const hold = async () => {
                while (this.stops) {
                    try {
                        const line = await fetch('/api/hub/window/line');
                        if (line.status === 404) return;
                        const words = line.body.getReader();
                        while (!(await words.read()).done);
                    } catch { /* the line broke; it is tried again */ }
                    await new Promise((resolve) => setTimeout(resolve, 1500));
                }
            };
            // Browsers share locks only on this computer's own address or over https.
            void (navigator.locks ? navigator.locks.request('mycelium-window', hold) : hold());
            return true;
        },
        /** Have the browser ask before the last window takes something unfinished with it. */
        guard(unfinished) {
            window.addEventListener('beforeunload', (event) => {
                if ((host.there ? window.parent.Works98.life : this).stops && unfinished()) event.preventDefault();
            });
        },
        async stop() {
            await call('/api/hub/window/stop', {});
            this.stops = false;
            window.close();
            // Still here: this page is a tab the person opened, and only they may close it.
            setTimeout(() => document.body.replaceChildren(el('p', {className: 'goodnight', textContent: 'Mycelium has stopped. You can close this window.'})), 400);
        },
    };

    /** The three vitals as small meters for a status bar, and the drag. `set` takes stamina 0-100, dopamine and cortisol 0-1. */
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
            meters[key] = el('span', {className: key === 'stamina' ? 'meter battery' : 'meter', role: 'meter', 'aria-label': name, 'aria-valuemin': 0, 'aria-valuemax': 100}, fill);
            bar.append(el('div', {className: key === 'stamina' ? '' : 'wide', title: help}, name, meters[key]));
        }
        const drag = el('span');
        bar.append(el('div', {className: 'wide', title: 'Narrative drag: how heavy the last message was to answer'}, 'Drag', drag));
        return {
            set(now) {
                drag.textContent = now.drag.toFixed(2);
                for (const [key, meter] of Object.entries(meters)) {
                    const percent = Math.round(Math.min(100, Math.max(0, Number(now[key]) * about[key][3])) || 0);
                    meter.firstChild.style.width = `${percent}%`;
                    meter.setAttribute('aria-valuenow', percent);
                    meter.parentElement.title = `${about[key][0]} ${percent}%. ${about[key][1]}.`;
                }
            },
        };
    }

    /**
     * The model picker: a dialog, and the model's name at the end of the status bar, which opens it.
     * `label` says what the model does here. The ids are the ones reasoning_switch.js looks for.
     */
    function modelBox(bar, label, changed) {
        const pick = el('select', {className: 'field', id: 'model-select'});
        const state = el('div', {id: 'model-status', role: 'status', className: 'quiet'});
        const name = el('button', {type: 'button', id: 'model-name', title: 'Change the model', textContent: '...', onclick: () => open()});
        const box = el('dialog', {id: 'model-box', 'aria-labelledby': 'model-title'},
            el('div', {className: 'title'}, el('span', {id: 'model-title', textContent: 'Model'})),
            el('div', {className: 'dbody'}, el('label', {htmlFor: 'model-select', textContent: label}), pick, state),
            el('div', {className: 'dfoot'}, el('button', {type: 'button', className: 'btn default', 'data-close': '', textContent: 'OK'})));
        document.body.append(box);
        bar.append(el('div', {className: 'wide'}, name));

        function show(current) {
            if (name.textContent === current) return;
            name.textContent = current;
            changed?.();
        }
        async function load() {
            try {
                const data = await call('api/models');
                pick.replaceChildren(...data.available.map((one) => new Option(one, one, false, one === data.current)));
                state.textContent = data.ollama_ok ? '' : 'The model server is not answering.';
                show(data.current || 'No model chosen');
            } catch (error) { state.textContent = error.message; }
        }
        pick.addEventListener('change', async () => {
            state.textContent = 'Switching...';
            try {
                const {current} = await call('api/model', {model: pick.value});
                // The reasoning switch waits for "Active:" before it asks about the new model.
                state.textContent = `Active: ${current}`;
                show(current);
            } catch (error) {
                await load();
                state.textContent = error.message;
            }
        });
        function open() { void load(); box.showModal(); }
        // Global, because the Hub's Control Panel has the open program read its models again (works98_guest.js).
        window.loadModels = load;
        void load();
        return {open, get name() { return name.textContent; }};
    }

    // What a line in the paper trail can say, as mycelium/paper_trail.py records it (P14-01).
    const GAVE = {person: 'You', approved: 'Suggested, and you said yes', allowed: 'Allowed in your settings', engine: 'Mycelium, by itself'};
    const ENDED = {done: 'Done', refused: 'Not done', failed: 'Failed', unfinished: 'Never finished', running: 'Running now'};
    const BECAME = {saved: 'Saved', noted: 'Noted from the chat', cued: 'Changed its words', moved: 'Moved', forgot: 'Forgot'};

    /**
     * The paper trail: a dialog with every command, newest first. `ask(before)` fetches the ones before that number.
     * Each time it opens it checks that the log is as Mycelium wrote it (P14-01b). A page that finds it is not says so
     * once, and then only when something more is wrong.
     */
    function trail(ask) {
        const lines = el('div', {className: 'pane trail', tabIndex: 0, role: 'region', 'aria-labelledby': 'trail-title'});
        const state = el('p', {role: 'status'}), wrong = el('div', {className: 'warnbox', role: 'alert', hidden: true});
        const older = el('button', {type: 'button', className: 'btn', textContent: 'Older', onclick: () => void more()});
        const box = el('dialog', {id: 'trail-box', 'aria-labelledby': 'trail-title'},
            el('div', {className: 'title'}, el('span', {id: 'trail-title', textContent: 'Paper trail'})),
            el('div', {className: 'dbody'}, state, wrong, lines),
            el('div', {className: 'dfoot'}, older, el('button', {type: 'button', className: 'btn default', 'data-close': '', textContent: 'Close'})));
        document.body.append(box);
        let last = null, day = '', visit = 0, sound = '';

        function told({did, words, hidden, everywhere}) {
            const cues = did === 'cued' ? ` (${words?.cues?.join(', ') || 'none'})` : '';
            const where = did === 'moved' ? (everywhere ? ', to every chat' : ', to one chat') : '';
            return words ? el('li', {}, `${BECAME[did]}${where}: `, el('q', {textContent: words.fact}), cues)
                : el('li', {className: 'quiet', textContent: `${BECAME[did]}${where}: ${hidden ? 'a fact that belongs to another chat' : did === 'forgot' ? 'a fact, and its words' : 'a fact you have since forgotten'}`});
        }
        // The number a check names. A command's outcome is nearly always the next one, so these go up in twos.
        const number = ({n}) => el('small', {textContent: n, title: `Line ${n}`});
        function line(entry) {
            if (entry.kind === 'unreadable') return el('article', {}, el('header', {}, number(entry), el('b', {className: 'bad', textContent: 'Something wrote over this line, and it cannot be read.'})));
            const at = new Date(entry.at * 1000);
            const time = el('time', {dateTime: at.toISOString(), textContent: at.toLocaleTimeString([], {hour: 'numeric', minute: '2-digit'})});
            if (entry.kind !== 'start') {
                const words = entry.kind === 'mismatch' ? entry.expected === null ? 'The checksum kept outside the database was missing when this line was added, so lines may have been cut from the end before it.'
                    : `Something other than Mycelium changed this log. It had ${entry.expected} lines when Mycelium last wrote to it, and ${entry.found} when this one was added.`
                    : entry.kind === 'reset' ? `Factory reset. The log starts again here. What was saved before it is in backup ${entry.backup}.`
                    : `Brought back from backup ${entry.backup}.${entry.before ? ` What was here until then is in backup ${entry.before}.` : ''}`;
                return el('article', {}, el('header', {}, number(entry), time, el('b', {className: entry.kind === 'mismatch' ? 'bad' : '', textContent: words})));
            }
            return el('article', {},
                el('header', {}, number(entry), time, el('b', {textContent: entry.command}), el('code', {textContent: entry.asked}),
                    el('span', {className: entry.result === 'failed' || entry.result === 'unfinished' ? 'end bad' : 'end', textContent: ENDED[entry.result]})),
                el('p', {textContent: [`${GAVE[entry.by]}${entry.elsewhere ? ', in another chat' : ''}.`, entry.note].filter(Boolean).join(' ')}),
                ...(entry.facts.length ? [el('ul', {}, ...entry.facts.map(told))] : []));
        }
        async function more() {
            const mine = ++visit;
            older.disabled = true;
            try {
                const {entries, more: rest} = await ask(last);
                if (mine !== visit) return;
                for (const entry of entries) {
                    const on = entry.kind === 'unreadable' ? day : new Date(entry.at * 1000).toLocaleDateString([], {weekday: 'long', day: 'numeric', month: 'long', year: 'numeric'});
                    if (on !== day) lines.append(el('h3', {textContent: day = on}));
                    lines.append(line(entry));
                    last = entry.n;
                }
                older.hidden = !rest;
                lines.hidden = !lines.childElementCount;
                state.textContent = lines.hidden ? 'No commands yet. Each one you give is listed here, and stays.'
                    : 'Every command, who gave it and how it ended. Each takes two lines, one before it runs and one when it ends. Lines are never changed. Forgetting a fact takes its words out of them.';
                if (sound) state.textContent += ` ${sound}`;
            } catch (error) { if (mine === visit) state.textContent = error.message; }
            older.disabled = false;
        }
        async function check() {
            const {lines: count, problems} = await call('api/log/check');
            wrong.hidden = !problems.length;
            wrong.replaceChildren(el('b', {textContent: 'This log is not as Mycelium wrote it.'}), ...problems.map((text) => el('div', {textContent: text})));
            sound = count && !problems.length ? `Checked just now: all ${count} lines are as they were written.` : '';
            return problems;
        }
        async function look() {
            const problems = await check(), key = `works98-trail.${location.pathname}`, said = JSON.stringify(problems);
            if (!problems.length) localStorage.removeItem(key);
            if (!problems.length || localStorage.getItem(key) === said) return;
            localStorage.setItem(key, said);
            if (await message('Paper trail', `The log of your commands is not as Mycelium wrote it.\n\n${problems.join('\n')}\n\nNothing was repaired.`, {pic: 'warn', yes: 'Show the log', no: 'Not now'})) open();
        }
        void look().catch(() => {});

        function open() {
            last = null;
            day = '';
            lines.replaceChildren();
            lines.hidden = older.hidden = true;
            state.textContent = 'Reading...';
            sound = '';
            wrong.hidden = true;
            box.showModal();
            // Not being able to check is said too, or it would look like a log with nothing wrong.
            void check().catch((error) => { sound = `It could not be checked: ${error.message}`; }).then(more);
        }
        return {open};
    }

    // Every part a prompt can have, as mycelium/reveal_codes.py labels it. True marks what the person or the model's
    // own habits put there, which is what anyone opening this is looking for.
    const CODES = {
        rules: ['How to behave'],
        vitals: ['Stamina and strain'],
        guidance: ['Limits for this reply'],
        facts: ['Saved facts', true],
        recalled: ['Older turns it looked up'],
        history: ['The chat so far'],
        lichen: ['Lichen scene'],
        style: ['Style', true],
        motifs: ['Images to avoid', true],
        picture: ['New picture'],
        retry: ['Why the last draft was refused'],
        message: ['Your message'],
        reminder: ['Reminder', true],
        answered: ['Answered by the program', true],
        tired: ['Low stamina'],
    };

    /**
     * Reveal Codes: a pane above `below` with the words the model was sent for the last reply. `ask` fetches them.
     * The labels are drawn by the style sheet, so the text in the pane is the prompt and nothing else, also when copied.
     */
    function codes(below, ask) {
        const how = el('p'), text = el('pre', {tabIndex: 0, role: 'region', 'aria-label': 'The words that were sent'});
        const jumps = el('div', {className: 'jumps'});
        const button = (textContent, onclick) => el('button', {type: 'button', className: 'btn', textContent, onclick});
        const copyAll = button('Copy', async () => {
            if (!await copy(text.textContent)) return;
            copyAll.textContent = 'Copied';
            setTimeout(() => { copyAll.textContent = 'Copy'; }, 2000);
        });
        const pane = el('section', {className: 'codes', hidden: true, 'aria-label': 'Reveal Codes'},
            el('header', {}, el('b', {textContent: 'Reveal Codes'}), jumps, copyAll), how, text);
        below.before(pane);
        let shown = '', visit = 0;

        function draw({parts, let_go: letGo, model, temperature, prompt_tokens: tokens, drafts, pictures}) {
            how.textContent = parts.length ? [
                `Sent to ${model || 'the model'} for the last reply`,
                temperature == null ? '' : `temperature ${temperature.toFixed(2)}`,
                tokens == null ? '' : `${tokens.toLocaleString()} tokens`,
                pictures ? `${pictures === 1 ? 'a picture' : `${pictures} pictures`} went with it` : '',
                drafts > 1 ? `draft ${drafts}, after ${drafts === 2 ? 'one was' : `${drafts - 1} were`} turned down` : '',
            ].filter(Boolean).join(', ') + '.'
                : letGo ? 'A saved fact in it has since been changed, moved or forgotten, so these words were let go.'
                    : 'Nothing to show. The words sent for the last reply are kept only while Mycelium runs, and never saved.';
            const spans = parts.map(([kind, words]) => el('span', {className: CODES[kind]?.[1] ? 'code marked' : 'code', 'data-name': CODES[kind]?.[0] ?? kind}, words));
            text.replaceChildren(...spans);
            text.hidden = copyAll.hidden = !parts.length;
            jumps.replaceChildren(...spans.filter((_, i) => CODES[parts[i][0]]?.[1] || parts[i][0] === 'message').map((span) => button(span.dataset.name, () => {
                text.scrollTop += span.getClientRects()[0].top - text.getBoundingClientRect().top - 8;
            })));
            text.scrollTop = 0;
        }

        async function refresh() {
            if (pane.hidden) return;
            const mine = ++visit;
            let now, problem = '';
            try { now = await ask(); } catch (error) { problem = error.message; }
            if (mine !== visit) return;
            // Drawing the same words again would lose the reader's place.
            const key = problem || JSON.stringify(now);
            if (key === shown) return;
            shown = key;
            draw(now ?? {parts: []});
            if (problem) how.textContent = problem;
        }
        return {
            refresh,
            get open() { return !pane.hidden; },
            toggle() { pane.hidden = !pane.hidden; void refresh(); },
        };
    }

    /**
     * Dress a page as a program: icons, menus, and its own title bar and way back when no desktop draws them.
     * Needs #own-title with #work and #hub-link in it, #menubar, and an Exit marked data-act="exit".
     */
    function program(key) {
        const {title, path} = PROGRAMS[key];
        paintIcons();
        tabIcon(key);
        document.getElementById('own-title').hidden = host.there;
        const underHub = location.pathname.startsWith(`/${path}`);
        document.getElementById('hub-link').hidden = !underHub;
        if (!underHub) document.querySelectorAll('[data-act=exit], hr:has(+ [data-act=exit])').forEach((node) => node.remove());
        menus(document.getElementById('menubar'));
        if (underHub) void life.join();
        return {
            /** Say what is open, in every title that shows it. */
            name(work) {
                host.tell({work});
                document.title = document.getElementById('work').textContent = work ? `${title} - ${work}` : title;
            },
            exit() { if (host.there) host.tell({close: true}); else location.href = '../'; },
            /** Whether the other programs are here too. One started by itself has no neighbors. */
            hub: underHub,
            /**
             * Open another program at one of its jobs (works98_guest.js): in its window on the desktop, or in a new tab.
             * True for a new tab, which has its own copy of this one's session storage.
             */
            visit(other, job) {
                if (host.there) { host.tell({open: other, job}); return false; }
                const url = `../${PROGRAMS[other].path}#job=${job}`;
                if (window.open(url)) return true;
                location.assign(url);
                return false;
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

    window.Works98 = {PROGRAMS, el, icon, morel, tabIcon, paintIcons, call, copy, host, life, menus, tabs, message, desktop, taskbar, vitals, modelBox, trail, codes, program, wallpaper};
})();
