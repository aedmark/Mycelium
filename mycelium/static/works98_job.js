// "What would you like to do?" (P13-02): the Hub opens an app at #job=<name>, and this gets it ready.
// The link carries only a name from this list, never words, and nothing is ever sent: the person still presses Send.
(() => {
    const JOBS = {
        story: () => fill('Give me three opening lines for a story set in '),
        picture: () => { fill('Write about this picture.'); document.getElementById('attach-image')?.focus(); },
        checkin: () => fill('/checkin 6'),
        tests: () => fill('/test'),
        // Lichen shows its opening choices by itself unless an adventure is under way; then its own dialog asks first.
        adventure: () => whenShown('new-adventure', (button) => button.click()),
    };

    function fill(text) {
        const box = document.getElementById('inp');
        if (!box || box.value) return;
        box.value = text;
        box.focus();
    }

    function whenShown(id, act, tries = 20) {
        const button = document.getElementById(id);
        if (button && !button.hidden && !button.disabled) act(button);
        else if (tries) setTimeout(() => whenShown(id, act, tries - 1), 150);
    }

    const name = /^#job=([a-z]+)$/.exec(location.hash)?.[1];
    if (!name || !Object.hasOwn(JOBS, name)) return;
    // Forget the job, so a reload does not set it up again.
    history.replaceState(null, '', location.pathname);
    JOBS[name]();
})();
