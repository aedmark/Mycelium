// P10-07: a three-way reasoning switch (Model decides / On / Off) under each app's model picker.
// Shared by Core Chat, Lichen, Muscaria and Spore; it reads and writes the same /api/models and /api/model routes.
(function () {
    const modelSelect = document.getElementById('model-select');
    const modelStatus = document.getElementById('model-status');
    if (!modelSelect || document.getElementById('reasoning-select')) return;

    const label = document.createElement('label');
    label.htmlFor = 'reasoning-select';
    label.textContent = 'Reasoning';
    label.style.cssText = 'display:block; margin:10px 0 6px;';
    const select = document.createElement('select');
    select.id = 'reasoning-select';
    select.setAttribute('aria-label', 'Reasoning');
    select.style.cssText = modelSelect.style.cssText;
    select.className = modelSelect.className;
    for (const [value, text] of [['model', 'Model decides'], ['on', 'On'], ['off', 'Off']]) {
        select.add(new Option(text, value));
    }
    const note = document.createElement('div');
    note.style.cssText = 'margin-top:6px; font-size:0.78em; opacity:0.8;';
    modelSelect.after(label, select, note);

    async function refresh() {
        try {
            const res = await fetch('api/models');
            if (!res.ok) return;
            const data = await res.json();
            select.value = data.reasoning || 'model';
            const none = data.supports_reasoning === false;
            // "On" cannot be honoured by a model with no reasoning mode; the engine would skip it and say so.
            select.options[1].disabled = none && select.value !== 'on';
            note.textContent = none
                ? 'This model has no reasoning mode.'
                : (data.reasoning === 'model' && data.supports_reasoning ? 'This model reasons unless set to Off.' : '');
        } catch {
            note.textContent = '';
        }
    }

    select.addEventListener('change', async () => {
        if (modelStatus) modelStatus.textContent = 'Saving reasoning...';
        try {
            const res = await fetch('api/model', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({model: modelSelect.value, reasoning: select.value}),
            });
            const data = await res.json();
            if (modelStatus) {
                modelStatus.textContent = res.ok
                    ? `Reasoning: ${select.options[select.selectedIndex].text}`
                    : (data.error || 'Switch failed');
            }
        } catch {
            if (modelStatus) modelStatus.textContent = 'Switch failed';
        }
        void refresh();
    });

    // The app's own handler switches the model and then writes "Active: <model>"; read the new model's state then.
    if (modelStatus) {
        new MutationObserver(() => {
            if (modelStatus.textContent.startsWith('Active:')) void refresh();
        }).observe(modelStatus, {childList: true, characterData: true, subtree: true});
    }
    window.addEventListener('works98-models', () => void refresh());
    void refresh();
})();
