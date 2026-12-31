// Lichen's pictures (P13-07). lichen/stage.py decides what may be shown; this only knows how each thing looks.
// Everything is a list of [x, y, width, height, color], drawn here so nothing is borrowed. A picture never adds an
// object of its own: a backdrop is walls, ground and sky, and an exit is an arrow, because the story may not say "door".
(() => {
    const K = '#1b1a17', PALE = '#fffef9', BRASS = '#c79a1c', GLOW = '#edc94c', WOOD = '#6e4a28', OAK = '#93683a', DEEP = '#463320',
        IRON = '#54626b', STEEL = '#a9b2b5', RED = '#a83224', PAPER = '#efe3c4', LINE = '#857f70', GLASS = '#27406a';

    // Small enough to carry: 16 by 16. In a scene they are drawn at half size.
    const SMALL = {
        key: [[2, 5, 6, 6, BRASS], [4, 7, 2, 2, K], [8, 7, 6, 2, BRASS], [11, 9, 1, 2, BRASS], [13, 9, 1, 3, BRASS]],
        letter: [[1, 4, 14, 9, K], [2, 5, 12, 7, PAPER], [3, 6, 2, 1, LINE], [5, 7, 2, 1, LINE], [9, 7, 2, 1, LINE], [11, 6, 2, 1, LINE], [7, 8, 2, 2, RED]],
        paper: [[3, 1, 10, 14, K], [4, 2, 8, 12, PALE], [5, 4, 6, 1, LINE], [5, 6, 6, 1, LINE], [5, 8, 6, 1, LINE], [5, 10, 4, 1, LINE]],
        book: [[2, 2, 12, 12, K], [3, 3, 10, 10, RED], [4, 12, 9, 1, PALE], [5, 3, 1, 9, '#7d1710'], [7, 5, 4, 2, BRASS]],
        flask: [[6, 1, 4, 2, K], [5, 3, 6, 2, LINE], [3, 5, 10, 10, LINE], [5, 7, 2, 6, '#cdc8ba']],
        bottle: [[6, 1, 4, 2, OAK], [6, 3, 4, 4, '#4c7a55'], [4, 7, 8, 8, '#4c7a55'], [5, 8, 1, 5, '#a8cdae']],
        compass: [[4, 2, 8, 12, BRASS], [2, 4, 12, 8, BRASS], [4, 4, 8, 8, PALE], [7, 4, 2, 4, '#cf3a26'], [7, 8, 2, 4, '#1f3f78']],
        coin: [[5, 3, 6, 10, BRASS], [3, 5, 10, 6, BRASS], [6, 5, 4, 6, GLOW]],
        knife: [[2, 7, 8, 2, STEEL], [3, 9, 6, 1, IRON], [10, 6, 1, 4, K], [11, 7, 4, 2, WOOD]],
        sword: [[1, 7, 10, 2, STEEL], [2, 9, 8, 1, IRON], [11, 4, 1, 8, BRASS], [12, 7, 3, 2, WOOD]],
        rope: [[3, 4, 10, 2, OAK], [2, 6, 2, 5, OAK], [12, 6, 2, 5, OAK], [3, 11, 10, 2, OAK], [5, 7, 6, 1, WOOD], [5, 9, 6, 1, WOOD]],
        candle: [[7, 3, 1, 2, K], [6, 5, 4, 8, PALE], [3, 13, 10, 2, BRASS]],
        cup: [[3, 4, 8, 10, LINE], [4, 5, 6, 1, K], [11, 6, 2, 1, LINE], [12, 7, 1, 4, LINE], [11, 11, 2, 1, LINE]],
        bag: [[5, 1, 6, 1, DEEP], [4, 2, 1, 4, DEEP], [11, 2, 1, 4, DEEP], [2, 5, 12, 10, WOOD], [2, 5, 12, 4, OAK], [7, 8, 2, 2, BRASS]],
        ring: [[6, 2, 4, 3, '#4f86c6'], [5, 5, 6, 2, BRASS], [3, 7, 2, 5, BRASS], [11, 7, 2, 5, BRASS], [5, 12, 6, 2, BRASS]],
        gem: [[4, 4, 8, 2, '#8fb8e6'], [2, 6, 12, 2, '#4f86c6'], [4, 8, 8, 2, '#4f86c6'], [6, 10, 4, 2, '#1f3f78'], [7, 12, 2, 1, '#1f3f78']],
        bell: [[7, 1, 2, 2, K], [5, 3, 6, 8, BRASS], [6, 4, 1, 6, GLOW], [3, 11, 10, 2, BRASS], [7, 13, 2, 2, K]],
        hammer: [[3, 2, 10, 4, IRON], [3, 2, 10, 1, STEEL], [7, 6, 2, 9, OAK]],
    };

    // Too big to carry: [width, height, rects]. Those on the wall hang; the rest stand on the ground.
    const WALL = {
        window: [16, 18, [[0, 1, 16, 16, K], [1, 2, 6, 14, GLASS], [9, 2, 6, 14, GLASS], [1, 8, 14, 1, K], [0, 17, 16, 1, OAK]]],
        door: [14, 25, [[0, 0, 14, 25, K], [1, 1, 12, 24, WOOD], [3, 3, 8, 8, DEEP], [3, 14, 8, 8, DEEP], [11, 12, 1, 2, BRASS]]],
        shelf: [20, 16, [[0, 0, 20, 16, DEEP], [1, 1, 18, 6, K], [1, 9, 18, 6, K], [0, 7, 20, 2, WOOD]]],
        frame: [12, 11, [[0, 0, 12, 11, BRASS], [1, 1, 10, 9, PAPER], [3, 3, 6, 1, LINE], [3, 6, 6, 1, LINE]]],
        clock: [9, 9, [[2, 0, 5, 9, K], [0, 2, 9, 5, K], [2, 1, 5, 7, PALE], [1, 2, 7, 5, PALE], [4, 2, 1, 3, K], [4, 4, 3, 1, K]]],
        stairs: [22, 25, [[0, 0, 22, 25, '#0f1716'], [2, 21, 18, 4, '#7c8a92'], [4, 17, 14, 4, '#66737b'], [6, 13, 10, 4, IRON], [8, 9, 6, 4, '#3d4a52']]],
    };
    const FLOOR = {
        table: [30, 13, [[0, 0, 30, 3, OAK], [2, 3, 3, 10, WOOD], [25, 3, 3, 10, WOOD]]],
        chair: [9, 15, [[0, 0, 2, 15, WOOD], [0, 7, 9, 2, OAK], [7, 9, 2, 6, WOOD]]],
        crate: [15, 11, [[0, 0, 15, 11, DEEP], [1, 1, 13, 4, OAK], [1, 6, 13, 4, OAK], [6, 4, 3, 3, BRASS]]],
        barrel: [11, 14, [[1, 0, 9, 14, WOOD], [0, 3, 11, 8, WOOD], [0, 3, 11, 1, K], [0, 10, 11, 1, K], [4, 1, 1, 12, OAK]]],
        statue: [11, 24, [[4, 0, 4, 5, STEEL], [2, 5, 8, 10, STEEL], [3, 15, 6, 4, IRON], [0, 19, 11, 5, IRON]]],
        bed: [32, 11, [[0, 0, 2, 11, WOOD], [2, 4, 30, 4, RED], [2, 2, 8, 3, PALE], [30, 4, 2, 7, WOOD]]],
        // Unlit, like the lantern and the candle: a hearth on record may well be cold.
        hearth: [22, 18, [[0, 0, 22, 18, IRON], [0, 0, 22, 2, STEEL], [3, 5, 16, 13, K], [6, 15, 10, 2, WOOD]]],
        fire: [14, 10, [[2, 4, 10, 4, '#dd8a35'], [4, 1, 5, 6, GLOW], [0, 8, 14, 2, WOOD]]],
        lever: [6, 16, [[2, 3, 2, 11, STEEL], [1, 0, 4, 4, '#cf3a26'], [0, 14, 6, 2, IRON]]],
        tree: [22, 32, [[4, 0, 14, 18, '#2f6138'], [0, 5, 22, 9, '#2f6138'], [5, 3, 7, 5, '#467c4b'], [9, 18, 4, 14, WOOD]]],
        well: [18, 12, [[0, 0, 18, 3, STEEL], [1, 3, 16, 9, IRON], [4, 1, 10, 1, K]]],
        lantern: [8, 14, [[3, 0, 2, 2, K], [0, 3, 8, 2, WOOD], [1, 5, 6, 7, PAPER], [4, 5, 1, 7, LINE], [0, 12, 8, 2, WOOD]]],
        // Nobody's face, clothes or build is drawn, because the story may say otherwise: a figure in outline.
        person: [11, 29, [[3, 0, 5, 7, '#2a2f38'], [1, 8, 9, 12, '#3b4350'], [0, 9, 11, 8, '#3b4350'], [2, 20, 3, 9, '#2a2f38'], [6, 20, 3, 9, '#2a2f38']]],
    };

    const across = (y, h, color) => [0, y, 160, h, color];
    const BACKDROPS = {
        indoors: {ground: 40, floor: 53, rects: [across(0, 40, '#5c5341'), across(0, 3, '#463e30'), across(36, 4, '#463e30'), across(40, 16, '#5a4329'), across(45, 1, DEEP), across(50, 1, DEEP)]},
        stone: {ground: 40, floor: 53, rects: [across(0, 40, '#3a3d42'), across(0, 5, '#24262a'), [12, 11, 14, 1, '#2d3034'], [58, 17, 18, 1, '#2d3034'], [108, 10, 16, 1, '#2d3034'], [30, 28, 16, 1, '#2d3034'], [128, 26, 15, 1, '#2d3034'], across(40, 16, '#2b2d31')]},
        outdoors: {ground: 36, floor: 52, sky: [0, 36], rects: [across(36, 20, '#7c7355'), across(36, 1, '#5f5840')]},
        woods: {ground: 36, floor: 52, sky: [0, 22], rects: [across(18, 18, '#23452c'), across(24, 12, '#1b3723'), across(36, 20, '#4d4a2c'), across(36, 1, '#38371f')]},
        water: {ground: 40, floor: 53, sky: [0, 28], rects: [across(28, 12, '#35607a'), [20, 31, 14, 1, '#6c94ab'], [70, 34, 18, 1, '#6c94ab'], [120, 30, 12, 1, '#6c94ab'], across(40, 16, '#8a7d5c')]},
    };

    const NS = 'http://www.w3.org/2000/svg';
    const shape = (tag, props, ...inside) => {
        const node = document.createElementNS(NS, tag);
        for (const [key, value] of Object.entries(props)) node.setAttribute(key, value);
        node.append(...inside);
        return node;
    };
    const paint = (rects, x = 0, y = 0, scale = 1) => rects.map(([left, top, width, height, fill]) =>
        shape('rect', {x: x + left * scale, y: y + top * scale, width: width * scale, height: height * scale, fill}));

    /** The drawing of a carried thing, or nothing when it has none. */
    const itemArt = (name, size) => (SMALL[name] ?? null) && shape('svg', {viewBox: '0 0 16 16', width: size, height: size, class: 'px', 'aria-hidden': 'true'}, ...paint(SMALL[name]));

    const ARROW = {
        EAST: [[0, 3, 5, 2], [5, 1, 1, 6], [6, 2, 1, 4], [7, 3, 1, 2]], WEST: [[3, 3, 5, 2], [2, 1, 1, 6], [1, 2, 1, 4], [0, 3, 1, 2]],
        SOUTH: [[3, 0, 2, 5], [1, 5, 6, 1], [2, 6, 4, 1], [3, 7, 2, 1]], NORTH: [[3, 3, 2, 5], [1, 2, 6, 1], [2, 1, 4, 1], [3, 0, 2, 1]],
    };
    // Where each way out is marked, and which way its arrow points. South sits to the right, clear of what stands on the ground.
    const EDGE = {
        NORTH: [76, 2, 'NORTH'], SOUTH: [138, 46, 'SOUTH'], EAST: [150, 24, 'EAST'], WEST: [2, 24, 'WEST'],
        NORTHEAST: [150, 2, 'NORTH'], NORTHWEST: [2, 2, 'NORTH'], SOUTHEAST: [150, 46, 'SOUTH'], SOUTHWEST: [2, 46, 'SOUTH'],
        UP: [62, 2, 'NORTH'], DOWN: [126, 46, 'SOUTH'], IN: [90, 2, 'NORTH'], OUT: [114, 46, 'SOUTH'],
    };
    const arrow = (way) => {
        const [x, y, points] = EDGE[way];
        return [shape('rect', {x: x - 1, y: y - 1, width: 10, height: 10, fill: K, class: 'hot'}), ...paint(ARROW[points].map((rect) => [...rect, GLOW]), x, y)];
    };

    /** Put things side by side, centered in the room left between two edges, and leave out what does not fit. */
    function row(things, sizes, from, to, gap) {
        const fits = [];
        let wide = -gap;
        for (const thing of things) {
            const [width] = sizes(thing);
            if (wide + gap + width > to - from) continue;
            fits.push([thing, wide + gap]);
            wide += gap + width;
        }
        const start = from + Math.floor((to - from - wide) / 2);
        return fits.map(([thing, x]) => [thing, start + x]);
    }

    /**
     * Draw a scene into `svg`. `act(thing)` is called with the thing or exit that was clicked. Returns the names of
     * the things that were drawn, for the picture's description.
     */
    function draw(svg, stage, act) {
        const seen = [];
        svg.replaceChildren();
        const put = (...nodes) => svg.append(...nodes);
        // The same commands stand below the picture as real buttons, so these are for the pointer alone.
        const hot = (thing, nodes) => {
            const group = shape('g', {class: 'spot'}, shape('title', {}, thing.do), ...nodes);
            group.addEventListener('click', () => act(thing));
            put(group);
            if (thing.kind) seen.push(thing.name);
        };
        const backdrop = BACKDROPS[stage.setting];
        const art = new Set(stage.things.filter((thing) => thing.art));
        const claim = (name) => {
            const thing = [...art].find((one) => one.name.toLowerCase() === name);
            art.delete(thing);
            return thing;
        };
        const ways = new Map(stage.ways.map((way) => [way.way, way]));
        let floor = 53, wall = 36, wallRoom = [16, 144], groundRoom = [14, 146], surface = null, clear = 146;

        if (stage.drawn === 'lantern_station') {
            // Rain on a glass roof, over a waystation nobody keeps.
            put(...paint([across(0, 13, '#22303f'), across(13, 1, K), across(14, 27, '#33483f'), across(35, 6, '#22332c'), across(41, 15, '#5a4329'), across(46, 1, DEEP), across(51, 1, DEEP)]));
            for (let x = 4; x < 154; x += 9) put(...paint([[x, (x * 7) % 9, 1, 3, '#7f9bb5'], [x + 4, (x * 5) % 8 + 1, 1, 3, '#5d7a96']]));
            for (let x = 0; x < 160; x += 20) put(...paint([[x, 0, 1, 13, K]]));
            const counter = claim('counter'), shutter = claim('ticket window'), key = [...art].find((one) => one.art === 'key' && one.at === 'on the counter');
            if (shutter) {
                const lamp = stage.lamp ? [shape('rect', {x: 58, y: 15, width: 19, height: 18, fill: GLOW, opacity: '.2'}), ...paint([[66, 16, 3, 1, K], [64, 18, 7, 1, WOOD], [65, 19, 5, 6, GLOW], [67, 20, 1, 4, PALE], [64, 25, 7, 1, WOOD]])] : [];
                hot(shutter, [...paint([[34, 16, 24, 16, K], [36, 18, 20, 12, WOOD], [36, 21, 20, 1, DEEP], [36, 24, 20, 1, DEEP], [36, 27, 20, 1, DEEP]]), ...lamp]);
            }
            if (counter) hot(counter, paint([[24, 34, 54, 3, OAK], [26, 37, 50, 11, WOOD], [26, 42, 50, 1, DEEP]]));
            if (key && counter) { art.delete(key); hot(key, [shape('rect', {x: 41, y: 27, width: 12, height: 8, fill: 'transparent'}), ...paint(SMALL.key, 43, 28.5, 0.5)]); }
            if (ways.has('EAST')) {
                hot(ways.get('EAST'), [...paint([[118, 17, 32, 31, '#0f1716'], [120, 23, 28, 4, '#7c8a92'], [122, 29, 24, 4, '#66737b'], [124, 35, 20, 4, IRON], [126, 41, 16, 4, '#3d4a52']]), ...arrow('EAST')]);
                ways.delete('EAST');
            }
            wallRoom = [82, 114]; groundRoom = [80, 116]; wall = 34;
        } else if (stage.drawn === 'lower_platform') {
            // Below the station: a platform's edge, the tracks, and rainwater coming down the stairwell.
            put(...paint([across(0, 38, '#26313a'), across(0, 4, '#161d23'), across(12, 1, '#1d262d'), across(22, 1, '#1d262d'), across(32, 1, '#1d262d'), across(38, 7, '#5b5648'), across(38, 1, '#d9b94a'), across(45, 11, '#15181a'), across(48, 1, STEEL), across(53, 1, STEEL)]));
            for (let x = 6; x < 160; x += 14) put(...paint([[x, 49, 6, 4, DEEP]]));
            if (ways.has('WEST')) {
                hot(ways.get('WEST'), [...paint([[12, 8, 32, 31, '#0b0f12'], [14, 34, 28, 4, '#7c8a92'], [16, 28, 24, 4, '#66737b'], [18, 22, 20, 4, IRON], [20, 16, 16, 4, '#3d4a52']]), ...arrow('WEST')]);
                ways.delete('WEST');
            }
            put(...paint([[26, 40, 1, 3, '#7f9bb5'], [33, 43, 1, 4, '#7f9bb5'], [38, 49, 1, 3, '#7f9bb5'], [30, 52, 3, 1, '#7f9bb5'], [36, 55, 4, 1, '#7f9bb5']]));
            floor = 43; wall = 34; wallRoom = [50, 144]; groundRoom = [50, 146];
        } else if (backdrop) {
            if (backdrop.sky) put(...paint([across(backdrop.sky[0], backdrop.sky[1], stage.night ? '#141c33' : stage.rain ? '#73808a' : '#9dbccb')]));
            put(...paint(backdrop.rects));
            if (stage.rain && backdrop.sky) for (let x = 3; x < 160; x += 8) put(...paint([[x, (x * 11) % 40, 1, 4, '#c3d2dc']]));
            floor = backdrop.floor; wall = backdrop.ground;
        } else {
            // Nothing here says what the place looks like, so the picture does not pretend to know.
            const words = stage.name.length > 34 ? `${stage.name.slice(0, 33)}…` : stage.name;
            put(...paint([across(0, 56, '#2a2318'), [18, 9, 124, 38, BRASS], [19, 10, 122, 36, '#2a2318']]),
                shape('text', {x: 80, y: 31, 'text-anchor': 'middle', class: 'card-name', 'font-size': Math.min(9, 190 / words.length)}, words));
            art.clear();
        }

        const marked = ['SOUTH', 'DOWN', 'OUT'].filter((way) => ways.has(way)).map((way) => EDGE[way][0] - 3);
        groundRoom[1] = Math.min(groundRoom[1], ...marked);
        const kinds = (group) => [...art].filter((thing) => thing.art in group);
        // A wall is needed to hang something on; out of doors there may be none.
        if (stage.drawn || !backdrop?.sky) {
            for (const [thing, x] of row(kinds(WALL), ({art: name}) => WALL[name], ...wallRoom, 6)) {
                const [, height, rects] = WALL[thing.art];
                const y = ['door', 'stairs'].includes(thing.art) ? wall - height : 14;
                hot(thing, paint(rects, x, y));
            }
        }
        const people = [...art].filter((thing) => thing.kind === 'person'), standing = kinds(FLOOR).filter((thing) => thing.kind !== 'person');
        const size = ({art: name}) => FLOOR[name];
        for (const [thing, x] of row([...standing, ...people], size, ...groundRoom, 5)) {
            const [width, height, rects] = FLOOR[thing.art];
            const y = floor - height - (thing.kind === 'person' ? 1 : 3);
            hot(thing, paint(rects, x, y));
            // Small things lie clear of anybody's feet.
            if (thing.kind === 'person') clear = Math.min(clear, x - 2);
            if (thing.art === 'table') surface ??= {x, y, width, words: thing.name.toLowerCase().split(' ').at(-1)};
        }
        // A small thing lies on the table only when the story put it there.
        const small = kinds(SMALL), onTable = surface ? small.filter((thing) => new RegExp(`\\bon\\b.*\\b${surface.words}\\b`, 'i').test(thing.at ?? '')) : [];
        const lay = (things, from, to, bottom) => {
            for (const [thing, x] of row(things, () => [9], from, to, 1)) {
                hot(thing, [shape('rect', {x, y: bottom - 9, width: 9, height: 9, fill: 'transparent'}), ...paint(SMALL[thing.art], x + 0.5, bottom - 8, 0.5)]);
            }
        };
        if (surface) lay(onTable, surface.x, surface.x + surface.width, surface.y);
        lay(small.filter((thing) => !onTable.includes(thing)), groundRoom[0], Math.min(groundRoom[1], clear), floor + 3);
        for (const way of ways.values()) if (EDGE[way.way]) hot(way, arrow(way.way));
        return seen;
    }

    window.LichenScenes = {draw, itemArt};
})();
