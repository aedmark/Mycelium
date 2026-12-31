// What an app's page needs to be a guest on the Hub's desktop (P13-02, P13-12). It does nothing when the app runs alone.
//
// "What would you like to do?" opens an app at #job=<name>, and this gets it ready. The link carries only a name from
// this list, never words, and nothing is ever sent to a model: the person still presses Send.
(() => {
    const JOBS = {
        story: () => fill('Give me three opening lines for a story set in '),
        picture: () => { fill('Write about this picture.'); document.getElementById('attach-image')?.focus(); },
        // Opens the box that asks how long; nothing starts until the person presses Begin.
        checkin: () => whenShown('start-checkin', (button) => button.click()),
        tests: () => fill('/test'),
        // Lichen's button left a scene in this tab's storage. Without one there, this link does nothing.
        scene: () => window.takeScene?.(),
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

    function takeJob() {
        const name = /^#job=([a-z]+)$/.exec(location.hash)?.[1];
        if (!name || !Object.hasOwn(JOBS, name)) return;
        // Forget the job, so a reload does not set it up again.
        history.replaceState(null, '', location.pathname);
        JOBS[name]();
    }
    takeJob();
    // The window may already be open when the next job is picked.
    window.addEventListener('hashchange', takeJob);

    // In a window the desktop is right behind, and this link would open a second Hub inside it.
    const back = document.getElementById('hub-link');
    if (back && window.top !== window) back.style.display = 'none';

    // Sent by the Hub: models changed in the Control Panel, or a chat picked from Recent.
    window.addEventListener('works98-models', () => window.loadModels?.());
    window.addEventListener('works98-chat', (event) => {
        // Core Chat locks this button while a reply is on its way; switching then would drop it.
        if (!document.getElementById('new-chat')?.disabled) window.switchChat?.(event.detail);
    });
})();
