/**
 * Shared XSS-safe Markdown & code-block Copy renderer for Mycelium UIs (P7-01).
 *
 * Security guarantee:
 * - Constructs DOM nodes exclusively via createElement / createTextNode / textContent.
 * - Never assigns innerHTML, so literal HTML tags (<div>, <script>, etc.) in prompts
 *   or replies always render verbatim as harmless text.
 */
(function () {
    'use strict';

    const FENCE_OPEN = /^\s*(```|~~~)([A-Za-z0-9_+-]*)\s*$/;
    const HEADING_RE = /^(#{1,3})\s+(.+)$/;
    const INLINE_TOKEN_RE = /(`[^`\n]+`|\*\*[^*\n]+?\*\*|\*[^*\n]+?\*)/g;

    function appendInline(parent, text) {
        let last = 0;
        INLINE_TOKEN_RE.lastIndex = 0;
        let match;
        while ((match = INLINE_TOKEN_RE.exec(text)) !== null) {
            if (match.index > last) {
                parent.appendChild(document.createTextNode(text.slice(last, match.index)));
            }
            const token = match[0];
            if (token.startsWith('`') && token.endsWith('`')) {
                const code = document.createElement('code');
                code.className = 'md-inline-code';
                code.textContent = token.slice(1, -1);
                parent.appendChild(code);
            } else if (token.startsWith('**') && token.endsWith('**')) {
                const strong = document.createElement('strong');
                strong.textContent = token.slice(2, -2);
                parent.appendChild(strong);
            } else if (token.startsWith('*') && token.endsWith('*')) {
                const em = document.createElement('em');
                em.textContent = token.slice(1, -1);
                parent.appendChild(em);
            } else {
                parent.appendChild(document.createTextNode(token));
            }
            last = match.index + token.length;
        }
        if (last < text.length) {
            parent.appendChild(document.createTextNode(text.slice(last)));
        }
    }

    function createCodeBlock(lang, codeText) {
        const wrap = document.createElement('div');
        wrap.className = 'md-code-wrap';

        const head = document.createElement('div');
        head.className = 'md-code-head';

        const langSpan = document.createElement('span');
        langSpan.className = 'md-code-lang';
        langSpan.textContent = lang || 'code';

        const copyBtn = document.createElement('button');
        copyBtn.type = 'button';
        copyBtn.className = 'md-copy-btn';
        copyBtn.textContent = 'Copy';
        copyBtn.addEventListener('click', async () => {
            try {
                if (navigator.clipboard && navigator.clipboard.writeText) {
                    await navigator.clipboard.writeText(codeText);
                } else {
                    const ta = document.createElement('textarea');
                    ta.value = codeText;
                    ta.style.position = 'fixed';
                    ta.style.opacity = '0';
                    document.body.appendChild(ta);
                    ta.select();
                    document.execCommand('copy');
                    document.body.removeChild(ta);
                }
                copyBtn.textContent = 'Copied!';
                setTimeout(() => { copyBtn.textContent = 'Copy'; }, 1400);
            } catch {
                copyBtn.textContent = 'Copy failed';
                setTimeout(() => { copyBtn.textContent = 'Copy'; }, 1400);
            }
        });

        head.append(langSpan, copyBtn);

        const pre = document.createElement('pre');
        pre.className = 'md-code-pre';
        const code = document.createElement('code');
        code.textContent = codeText;
        pre.appendChild(code);

        wrap.append(head, pre);
        return wrap;
    }

    function flushProse(container, proseLines) {
        if (!proseLines.length) return;
        const block = proseLines.join('\n');
        proseLines.length = 0;

        const lines = block.split('\n');
        let para = null;
        for (let i = 0; i < lines.length; i++) {
            const line = lines[i];
            if (!line.trim()) {
                para = null;
                continue;
            }
            const hMatch = HEADING_RE.exec(line);
            if (hMatch) {
                para = null;
                const heading = document.createElement('div');
                heading.className = `md-h md-h${hMatch[1].length}`;
                appendInline(heading, hMatch[2]);
                container.appendChild(heading);
                continue;
            }
            if (!para) {
                para = document.createElement('div');
                para.className = 'md-p';
                container.appendChild(para);
            } else {
                para.appendChild(document.createElement('br'));
            }
            appendInline(para, line);
        }
    }

    function renderSafeMarkdown(container, rawText) {
        const text = String(rawText ?? '');
        const lines = text.split(/\r?\n/);
        const proseLines = [];
        let fenceMarker = null;
        let fenceLang = '';
        let fenceLines = [];

        for (let i = 0; i < lines.length; i++) {
            const line = lines[i];
            if (fenceMarker === null) {
                const open = FENCE_OPEN.exec(line);
                if (open) {
                    // Only treat as a code block if a matching closing fence exists ahead.
                    const marker = open[1];
                    let hasClose = false;
                    for (let j = i + 1; j < lines.length; j++) {
                        if (lines[j].trim() === marker) {
                            hasClose = true;
                            break;
                        }
                    }
                    if (hasClose) {
                        flushProse(container, proseLines);
                        fenceMarker = marker;
                        fenceLang = open[2] || '';
                        fenceLines = [];
                        continue;
                    }
                }
                proseLines.push(line);
            } else if (line.trim() === fenceMarker) {
                container.appendChild(createCodeBlock(fenceLang, fenceLines.join('\n')));
                fenceMarker = null;
                fenceLang = '';
                fenceLines = [];
            } else {
                fenceLines.push(line);
            }
        }
        flushProse(container, proseLines);
        return container;
    }

    window.renderSafeMarkdown = renderSafeMarkdown;
})();
