import WebSocket from 'ws';
import http from 'http';

function getJson(url) {
    return new Promise((resolve) => {
        http.get(url, (res) => {
            let data = '';
            res.on('data', c => data += c);
            res.on('end', () => resolve(JSON.parse(data)));
        }).on('error', () => resolve([]));
    });
}

const targets = await getJson('http://localhost:9000/json/list');
const wb = targets.find(t => t.url && t.url.includes('workbench'));
if (!wb) { console.log('No workbench found'); process.exit(1); }

const ws = new WebSocket(wb.webSocketDebuggerUrl);
ws.on('open', () => {
    ws.send(JSON.stringify({ id: 1, method: 'Runtime.enable', params: {} }));
    setTimeout(() => {
        ws.send(JSON.stringify({
            id: 2,
            method: 'Runtime.evaluate',
            params: {
                expression: `JSON.stringify((() => {
          const editors = Array.from(document.querySelectorAll('[contenteditable="true"]'));
          return editors.map(e => ({
            tag: e.tagName,
            id: e.id,
            class: e.className.slice(0, 80),
            role: e.getAttribute('role'),
            ariaLabel: e.getAttribute('aria-label'),
            dataLexical: e.getAttribute('data-lexical-editor'),
            parentTag: e.parentElement?.tagName,
            parentClass: e.parentElement?.className?.slice(0,60)
          }));
        })())`,
                returnByValue: true
            }
        }));
    }, 1000);
});
ws.on('message', (msg) => {
    const d = JSON.parse(msg);
    if (d.id === 2) {
        console.log('Editors found:', d.result?.result?.value);
        ws.close();
        process.exit(0);
    }
});
setTimeout(() => { console.log('timeout'); process.exit(1); }, 6000);
