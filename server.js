#!/usr/bin/env node
import express from 'express';
import { WebSocketServer } from 'ws';
import http from 'http';
import WebSocket from 'ws';
import { fileURLToPath } from 'url';
import { dirname, join } from 'path';
import { spawn } from 'child_process';
import net from 'net';
import os from 'os';

const __dirname = dirname(fileURLToPath(import.meta.url));

const PORTS = [9000, 9001, 9002, 9003];
const DISCOVERY_INTERVAL = 10000;
const POLL_INTERVAL = 1000;

// ─────────────────────────────────────────────────────────────
// App Launcher Config
// ─────────────────────────────────────────────────────────────
const SCRIPTS_DIR = join(os.homedir(), '.local', 'share', 'antigravity');

const LAUNCHER_APPS = {
    'gravity-on-the-go': {
        name: '🚀 Gravity on the Go',
        port: 3000,
        script: null, // special: just open browser
        url: 'http://localhost:3000',
    },
    'pdp-optimizer': {
        name: '📦 PDP Optimizer',
        port: 5003,
        script: 'launch-pdp-optimizer.command',
        url: 'http://localhost:5003',
    },
    'copy-studio': {
        name: '✍️ Hill\'s Copy Studio',
        port: 5002,
        script: 'launch-copy-studio.command',
        url: 'http://localhost:5002',
    },
    'compliance-checker': {
        name: '⚖️ Compliance Checker',
        port: 5001,
        script: 'launch-compliance.command',
        url: 'http://localhost:5001',
    },
};

// Probe whether a TCP port is listening
function isPortOpen(port) {
    return new Promise((resolve) => {
        const s = net.createConnection({ host: '127.0.0.1', port });
        s.setTimeout(800);
        s.on('connect', () => { s.destroy(); resolve(true); });
        s.on('error', () => resolve(false));
        s.on('timeout', () => { s.destroy(); resolve(false); });
    });
}

// Application State
let cascades = new Map(); // Map<cascadeId, { id, cdp: { ws, contexts, rootContextId }, metadata, snapshot, snapshotHash }>
let wss = null;

// --- Helpers ---

// Simple hash function
function hashString(str) {
    let hash = 0;
    for (let i = 0; i < str.length; i++) {
        const char = str.charCodeAt(i);
        hash = ((hash << 5) - hash) + char;
        hash = hash & hash;
    }
    return hash.toString(36);
}

// HTTP GET JSON
function getJson(url) {
    return new Promise((resolve, reject) => {
        const req = http.get(url, (res) => {
            let data = '';
            res.on('data', chunk => data += chunk);
            res.on('end', () => {
                try { resolve(JSON.parse(data)); } catch (e) { resolve([]); } // return empty on parse error
            });
        });
        req.on('error', () => resolve([])); // return empty on network error
        req.setTimeout(2000, () => {
            req.destroy();
            resolve([]);
        });
    });
}

// --- CDP Logic ---

async function connectCDP(url) {
    const ws = new WebSocket(url);
    await new Promise((resolve, reject) => {
        ws.on('open', resolve);
        ws.on('error', reject);
    });

    let idCounter = 1;
    const call = (method, params) => new Promise((resolve, reject) => {
        const id = idCounter++;
        const handler = (msg) => {
            const data = JSON.parse(msg);
            if (data.id === id) {
                ws.off('message', handler);
                if (data.error) reject(data.error);
                else resolve(data.result);
            }
        };
        ws.on('message', handler);
        ws.send(JSON.stringify({ id, method, params }));
    });

    const contexts = [];
    ws.on('message', (msg) => {
        try {
            const data = JSON.parse(msg);
            if (data.method === 'Runtime.executionContextCreated') {
                contexts.push(data.params.context);
            } else if (data.method === 'Runtime.executionContextDestroyed') {
                const idx = contexts.findIndex(c => c.id === data.params.executionContextId);
                if (idx !== -1) contexts.splice(idx, 1);
            }
        } catch (e) { }
    });

    await call("Runtime.enable", {});
    await new Promise(r => setTimeout(r, 500)); // give time for contexts to load

    return { ws, call, contexts, rootContextId: null };
}

async function extractMetadata(cdp) {
    const SCRIPT = `(() => {
        const cascade = document.getElementById('conversation');
        if (!cascade) return { found: false };
        
        let chatTitle = null;
        const possibleTitleSelectors = ['h1', 'h2', 'header', '[class*="title"]'];
        for (const sel of possibleTitleSelectors) {
            const el = document.querySelector(sel);
            if (el && el.textContent.length > 2 && el.textContent.length < 50) {
                chatTitle = el.textContent.trim();
                break;
            }
        }
        
        return {
            found: true,
            chatTitle: chatTitle || document.title || 'Agent',
            isActive: document.hasFocus()
        };
    })()`;

    // Try finding context first if not known
    if (cdp.rootContextId) {
        try {
            const res = await cdp.call("Runtime.evaluate", { expression: SCRIPT, returnByValue: true, contextId: cdp.rootContextId });
            if (res.result?.value?.found) return { ...res.result.value, contextId: cdp.rootContextId };
        } catch (e) { cdp.rootContextId = null; } // reset if stale
    }

    // Search all contexts
    for (const ctx of cdp.contexts) {
        try {
            const result = await cdp.call("Runtime.evaluate", { expression: SCRIPT, returnByValue: true, contextId: ctx.id });
            if (result.result?.value?.found) {
                return { ...result.result.value, contextId: ctx.id };
            }
        } catch (e) { }
    }
    return null;
}

async function captureCSS(cdp) {
    const SCRIPT = `(() => {
        // Gather CSS and namespace it basic way to prevent leaks
        let css = '';
        for (const sheet of document.styleSheets) {
            try { 
                for (const rule of sheet.cssRules) {
                    let text = rule.cssText;
                    // Naive scoping: replace body/html with #cascade locator
                    // This prevents the monitored app's global backgrounds from overriding our monitor's body
                    text = text.replace(/(^|[\\s,}])body(?=[\\s,{])/gi, '$1#cascade');
                    text = text.replace(/(^|[\\s,}])html(?=[\\s,{])/gi, '$1#cascade');
                    css += text + '\\n'; 
                }
            } catch (e) { }
        }
        return { css };
    })()`;

    const contextId = cdp.rootContextId;
    if (!contextId) return null;

    try {
        const result = await cdp.call("Runtime.evaluate", {
            expression: SCRIPT,
            returnByValue: true,
            contextId: contextId
        });
        return result.result?.value?.css || '';
    } catch (e) { return ''; }
}

async function captureHTML(cdp) {
    const SCRIPT = `(() => {
        const cascade = document.getElementById('conversation');
        if (!cascade) return { error: 'conversation not found' };
        
        const clone = cascade.cloneNode(true);
        // Remove input box to keep snapshot clean
        const input = clone.querySelector('[contenteditable="true"]')?.closest('div[id^="cascade"] > div');
        if (input) input.remove();
        
        const bodyStyles = window.getComputedStyle(document.body);

        return {
            html: clone.outerHTML,
            bodyBg: bodyStyles.backgroundColor,
            bodyColor: bodyStyles.color
        };
    })()`;

    const contextId = cdp.rootContextId;
    if (!contextId) return null;

    try {
        const result = await cdp.call("Runtime.evaluate", {
            expression: SCRIPT,
            returnByValue: true,
            contextId: contextId
        });
        if (result.result?.value && !result.result.value.error) {
            return result.result.value;
        }
    } catch (e) { }
    return null;
}

// --- Main App Logic ---

async function discover() {
    // 1. Find all targets
    const allTargets = [];
    await Promise.all(PORTS.map(async (port) => {
        const list = await getJson(`http://127.0.0.1:${port}/json/list`);
        const workbenches = list.filter(t => t.url?.includes('workbench.html') || t.title?.includes('workbench'));
        workbenches.forEach(t => allTargets.push({ ...t, port }));
    }));

    const newCascades = new Map();

    // 2. Connect/Refresh
    for (const target of allTargets) {
        const id = hashString(target.webSocketDebuggerUrl);

        // Reuse existing
        if (cascades.has(id)) {
            const existing = cascades.get(id);
            if (existing.cdp.ws.readyState === WebSocket.OPEN) {
                // Refresh metadata
                const meta = await extractMetadata(existing.cdp);
                if (meta) {
                    existing.metadata = { ...existing.metadata, ...meta };
                    if (meta.contextId) existing.cdp.rootContextId = meta.contextId; // Update optimization
                    newCascades.set(id, existing);
                    continue;
                }
            }
        }

        // New connection
        try {
            console.log(`🔌 Connecting to ${target.title}`);
            const cdp = await connectCDP(target.webSocketDebuggerUrl);
            const meta = await extractMetadata(cdp);

            if (meta) {
                if (meta.contextId) cdp.rootContextId = meta.contextId;
                const cascade = {
                    id,
                    cdp,
                    metadata: {
                        windowTitle: target.title,
                        chatTitle: meta.chatTitle,
                        isActive: meta.isActive
                    },
                    snapshot: null,
                    css: await captureCSS(cdp), //only on init bc its huge
                    snapshotHash: null
                };
                newCascades.set(id, cascade);
                console.log(`✨ Added cascade: ${meta.chatTitle}`);
            } else {
                cdp.ws.close();
            }
        } catch (e) {
            // console.error(`Failed to connect to ${target.title}: ${e.message}`);
        }
    }

    // 3. Cleanup old
    for (const [id, c] of cascades.entries()) {
        if (!newCascades.has(id)) {
            console.log(`👋 Removing cascade: ${c.metadata.chatTitle}`);
            try { c.cdp.ws.close(); } catch (e) { }
        }
    }

    const changed = cascades.size !== newCascades.size; // Simple check, could be more granular
    cascades = newCascades;

    if (changed) broadcastCascadeList();
}

async function updateSnapshots() {
    // Parallel updates
    await Promise.all(Array.from(cascades.values()).map(async (c) => {
        try {
            const snap = await captureHTML(c.cdp); // Only capture HTML
            if (snap) {
                const hash = hashString(snap.html);
                if (hash !== c.snapshotHash) {
                    c.snapshot = snap;
                    c.snapshotHash = hash;
                    broadcast({ type: 'snapshot_update', cascadeId: c.id });
                    // console.log(`📸 Updated ${c.metadata.chatTitle}`);
                }
            }
        } catch (e) { }
    }));
}

function broadcast(msg) {
    if (!wss) return;
    wss.clients.forEach(c => {
        if (c.readyState === WebSocket.OPEN) c.send(JSON.stringify(msg));
    });
}

function broadcastCascadeList() {
    const list = Array.from(cascades.values()).map(c => ({
        id: c.id,
        title: c.metadata.chatTitle,
        window: c.metadata.windowTitle,
        active: c.metadata.isActive
    }));
    broadcast({ type: 'cascade_list', cascades: list });
}

// --- Server Setup ---

async function main() {
    const app = express();
    const server = http.createServer(app);
    wss = new WebSocketServer({ server });

    app.use(express.json());
    app.use(express.static(join(__dirname, 'public')));

    // API Routes
    app.get('/cascades', (req, res) => {
        res.json(Array.from(cascades.values()).map(c => ({
            id: c.id,
            title: c.metadata.chatTitle,
            active: c.metadata.isActive
        })));
    });

    app.get('/snapshot/:id', (req, res) => {
        const c = cascades.get(req.params.id);
        if (!c || !c.snapshot) return res.status(404).json({ error: 'Not found' });
        res.json(c.snapshot);
    });

    app.get('/styles/:id', (req, res) => {
        const c = cascades.get(req.params.id);
        if (!c) return res.status(404).json({ error: 'Not found' });
        res.json({ css: c.css || '' });
    });

    // Alias for simple single-view clients (returns first active or first available)
    app.get('/snapshot', (req, res) => {
        const active = Array.from(cascades.values()).find(c => c.metadata.isActive) || cascades.values().next().value;
        if (!active || !active.snapshot) return res.status(503).json({ error: 'No snapshot' });
        res.json(active.snapshot);
    });

    // Health / status endpoint — polled by menu bar and mobile UI
    const startedAt = Date.now();
    app.get('/status', (req, res) => {
        // Find LAN IP for mobile access
        const ifaces = os.networkInterfaces();
        let lanIp = null;
        for (const name of Object.keys(ifaces)) {
            for (const iface of ifaces[name]) {
                if (iface.family === 'IPv4' && !iface.internal) { lanIp = iface.address; break; }
            }
            if (lanIp) break;
        }
        const PORT = process.env.PORT || 3000;
        res.json({
            running: true,
            cascades: cascades.size,
            uptime: Math.floor((Date.now() - startedAt) / 1000),
            cdp_ports: PORTS,
            phoneUrl: lanIp ? `http://${lanIp}:${PORT}` : null,
        });
    });

    // App status — probe which launcher ports are listening
    app.get('/app-status', async (req, res) => {
        const results = {};
        await Promise.all(Object.entries(LAUNCHER_APPS).map(async ([id, cfg]) => {
            results[id] = { name: cfg.name, port: cfg.port, running: await isPortOpen(cfg.port) };
        }));
        res.json(results);
    });

    // Launch an app
    app.post('/launch/:appId', async (req, res) => {
        const appId = req.params.appId;
        const cfg = LAUNCHER_APPS[appId];
        if (!cfg) return res.status(404).json({ error: 'Unknown app' });

        // Gravity on the Go: just open its URL in default browser
        if (!cfg.script) {
            spawn('open', [cfg.url], { detached: true, stdio: 'ignore' }).unref();
            return res.json({ ok: true, app: cfg.name, note: 'Opened in browser' });
        }

        const scriptPath = join(SCRIPTS_DIR, cfg.script);
        console.log(`🚀 Launching ${cfg.name} via ${scriptPath}`);
        const child = spawn('open', [scriptPath], { detached: true, stdio: 'ignore' });
        child.unref();
        res.json({ ok: true, app: cfg.name });
    });

    app.post('/send/:id', async (req, res) => {
        const c = cascades.get(req.params.id);
        if (!c) return res.status(404).json({ error: 'Cascade not found' });

        const result = await injectMessage(c.cdp, req.body.message);
        if (result.ok) res.json({ success: true });
        else res.status(500).json(result);
    });

    // ── Conversation / Workspace Management ────────────────────────────────

    // Read recently opened workspaces from Antigravity's SQLite state.vscdb
    app.get('/workspaces', async (req, res) => {
        const dbPath = join(os.homedir(), 'Library', 'Application Support', 'Antigravity',
            'User', 'globalStorage', 'state.vscdb');
        try {
            const { execSync } = await import('child_process');
            const raw = execSync(
                `sqlite3 "${dbPath}" "SELECT value FROM ItemTable WHERE key='history.recentlyOpenedPathsList';"`,
                { encoding: 'utf8', timeout: 3000 }
            ).trim();
            const data = JSON.parse(raw);
            const workspaces = (data.entries || [])
                .filter(e => e.folderUri)
                .map(e => {
                    const uri = e.folderUri.replace('file://', '');
                    const decoded = decodeURIComponent(uri);
                    const name = decoded.split('/').filter(Boolean).pop();
                    return { name, path: decoded, uri: e.folderUri };
                });
            res.json(workspaces);
        } catch (e) {
            res.status(500).json({ error: e.message });
        }
    });

    // Open a workspace folder in Antigravity
    app.post('/open-workspace', (req, res) => {
        const { path: folderPath } = req.body;
        if (!folderPath) return res.status(400).json({ error: 'path required' });
        const antigravityApp = join(os.homedir(), 'Documents', 'Antigravity.app');
        const child = spawn('open', ['-a', antigravityApp, folderPath], {
            detached: true, stdio: 'ignore'
        });
        child.unref();
        res.json({ ok: true, path: folderPath });
    });

    // Open a fresh Antigravity window (new conversation in current workspace)
    app.post('/new-conversation', (req, res) => {
        const antigravityApp = join(os.homedir(), 'Documents', 'Antigravity.app');
        const child = spawn('open', ['-n', '-a', antigravityApp], {
            detached: true, stdio: 'ignore'
        });
        child.unref();
        res.json({ ok: true });
    });


    wss.on('connection', (ws) => {
        broadcastCascadeList(); // Send list on connect
    });

    const PORT = process.env.PORT || 3000;
    server.listen(PORT, '0.0.0.0', () => {
        console.log(`🚀 Server running on port ${PORT}`);
    });

    // Start Loops
    discover();
    setInterval(discover, DISCOVERY_INTERVAL);
    setInterval(updateSnapshots, POLL_INTERVAL);
}

// Injection Helper — Lexical-compatible
async function injectMessage(cdp, text) {
    // Escape text safely for embedding in template literal
    const escaped = text
        .replace(/\\/g, '\\\\')
        .replace(/`/g, '\\`')
        .replace(/\$/g, '\\$');

    const SCRIPT = `(async () => {
        // There are 2 Lexical editors: title + message input. Pick the LAST one (message box).
        const editors = Array.from(document.querySelectorAll('[data-lexical-editor="true"]'));
        const editor = editors[editors.length - 1] || document.querySelector('[contenteditable="true"]');
        if (!editor) return { ok: false, reason: 'no editor found' };

        // Clear any existing content first
        editor.focus();
        await new Promise(r => setTimeout(r, 80));

        // Select all + delete existing content
        document.execCommand('selectAll', false, null);
        document.execCommand('delete', false, null);
        await new Promise(r => setTimeout(r, 50));

        // Insert text — Lexical intercepts execCommand('insertText') via its own plugin
        const success = document.execCommand('insertText', false, \`${escaped}\`);
        await new Promise(r => setTimeout(r, 150));

        const afterText = editor.textContent;
        if (!afterText.trim()) {
            return { ok: false, reason: 'insertText did not land', execSuccess: success };
        }

        // Re-query buttons AFTER text lands so dynamic send button is visible
        // The send arrow button only appears once the editor has content.
        // Filter: enabled, has SVG (it's an icon button), positioned to the right of editor
        const edRect = editor.getBoundingClientRect();
        const allBtns = Array.from(document.querySelectorAll('button'));

        // Strategy 1: find enabled button to the right of or below the editor with an SVG icon
        const sendBtn = allBtns.find(b => {
            if (b.disabled) return false;
            const r = b.getBoundingClientRect();
            const rightOfEditor = r.left >= edRect.right - 10;
            const nearEditorVertically = Math.abs((r.top + r.height / 2) - (edRect.top + edRect.height / 2)) < 40;
            return rightOfEditor && nearEditorVertically && b.querySelector('svg');
        // Strategy 2: purely by aria-label
        }) || allBtns.find(b => !b.disabled && /send|submit/i.test(b.getAttribute('aria-label') || ''))
        // Strategy 3: enabled button with text Submit/Send, NOT the tool-approval one (those are far from editor)
        || allBtns.find(b => {
            if (b.disabled) return false;
            const r = b.getBoundingClientRect();
            const nearEditor = Math.abs(r.bottom - edRect.bottom) < 60;
            return nearEditor && /^(Submit|Send)$/.test(b.textContent?.trim());
        });

        if (sendBtn) {
            sendBtn.click();
            return { ok: true, textLanded: afterText.trim(), method: 'button', btnClass: sendBtn.className.slice(0,40) };
        }

        // Fallback: Enter key — Lexical's chat input submits on Enter (Shift+Enter = newline)
        editor.dispatchEvent(new KeyboardEvent('keydown', {
            bubbles: true, cancelable: true, key: 'Enter', code: 'Enter', keyCode: 13, which: 13
        }));
        editor.dispatchEvent(new KeyboardEvent('keypress', {
            bubbles: true, cancelable: true, key: 'Enter', code: 'Enter', keyCode: 13, which: 13
        }));
        editor.dispatchEvent(new KeyboardEvent('keyup', {
            bubbles: true, cancelable: true, key: 'Enter', code: 'Enter', keyCode: 13, which: 13
        }));

        return { ok: true, textLanded: afterText.trim(), method: 'enter' };
    })()`;

    try {
        const res = await cdp.call('Runtime.evaluate', {
            expression: SCRIPT,
            returnByValue: true,
            awaitPromise: true,
            contextId: cdp.rootContextId
        });
        return res.result?.value || { ok: false, reason: 'no result' };
    } catch (e) {
        console.error('injectMessage error:', e.message);
        return { ok: false, reason: e.message };
    }
}

main();
