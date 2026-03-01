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
console.log('All targets:');
targets.forEach(t => console.log(' -', t.title, '|', t.url?.slice(-50)));

// Try each workbench target
const workbenches = targets.filter(t => t.url && t.url.includes('workbench'));

for (const wb of workbenches) {
    console.log('\n=== Inspecting:', wb.title, '===');
    await new Promise((resolve) => {
        const ws = new WebSocket(wb.webSocketDebuggerUrl);
        ws.on('open', () => {
            ws.send(JSON.stringify({ id: 1, method: 'Runtime.enable', params: {} }));
            setTimeout(() => {
                ws.send(JSON.stringify({
                    id: 2,
                    method: 'Runtime.evaluate',
                    params: {
                        expression: `JSON.stringify({
              hasCascade: !!document.getElementById('cascade'),
              title: document.title,
              idsWithCascade: Array.from(document.querySelectorAll('[id*="cascade"],[id*="chat"],[id*="conversation"],[id*="message"]')).map(e => e.id + '(' + e.tagName + ')'),
              classesWithCascade: Array.from(document.querySelectorAll('[class*="cascade"],[class*="chat"],[class*="conversation"],[class*="message"]')).slice(0,10).map(e => e.className.slice(0,60)),
              dataAttrs: Array.from(document.querySelectorAll('[data-viewid],[data-mode-id]')).slice(0,5).map(e => e.dataset.viewid || e.dataset.modeId)
            })`,
                        returnByValue: true
                    }
                }));
            }, 800);
        });
        ws.on('message', (msg) => {
            const d = JSON.parse(msg);
            if (d.id === 2) {
                try {
                    const val = JSON.parse(d.result.result.value);
                    console.log('  hasCascade:', val.hasCascade);
                    console.log('  cascade/chat IDs:', val.idsWithCascade.join(', ') || 'none');
                    console.log('  cascade/chat classes:', val.classesWithCascade.join('\n    ') || 'none');
                    console.log('  data viewids:', val.dataAttrs.join(', ') || 'none');
                } catch (e) { console.log('  Parse error:', e.message); }
                ws.close();
                resolve();
            }
        });
        ws.on('error', e => { console.log('WS Error:', e.message); resolve(); });
        setTimeout(resolve, 5000);
    });
}
process.exit(0);
