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
const ws = new WebSocket(wb.webSocketDebuggerUrl);
let idCtr = 1;
const calls = new Map();
const allContexts = [];

ws.on('open', async () => {
    function call(method, params) {
        return new Promise((resolve, reject) => {
            const id = idCtr++;
            calls.set(id, { resolve, reject });
            ws.send(JSON.stringify({ id, method, params }));
        });
    }
    await call('Runtime.enable', {});
    await new Promise(r => setTimeout(r, 1500));

    // Try ALL contexts looking for conversation list
    await call('Runtime.enable', {});

    // Try in each context
    for (const ctx of allContexts.slice(0, 20)) {
        try {
            const r = await call('Runtime.evaluate', {
                expression: `JSON.stringify((() => {
          const items = Array.from(document.querySelectorAll('[class*="convers"], [class*="thread"], [class*="history"], [class*="session"]'));
          if (!items.length) return null;
          return items.slice(0,8).map(el => ({ text: el.textContent?.trim().slice(0,60), class: el.className.slice(0,60) }));
        })())`,
                returnByValue: true,
                contextId: ctx.id
            });
            if (r.result?.value && r.result.value !== 'null') {
                console.log(`Context ${ctx.id} (${ctx.name}):`, r.result.value);
            }
        } catch (e) { }
    }

    // Also try a simplified search in the main context for new chat button
    const simpleResult = await call('Runtime.evaluate', {
        expression: `JSON.stringify((() => {
      // Look for text "New" in buttons
      const btns = Array.from(document.querySelectorAll('button, [role="button"]'));
      const newBtns = btns.filter(b => {
        const t = (b.textContent || b.getAttribute('aria-label') || '').toLowerCase();
        return t.includes('new') || t.includes('add') || t.includes('create');
      });
      return newBtns.slice(0,8).map(b => ({
        text: b.textContent?.trim().slice(0,40),
        label: b.getAttribute('aria-label'),
        class: b.className.slice(0,60)
      }));
    })())`,
        returnByValue: true
    });
    console.log('New/Add buttons in main context:', simpleResult.result?.value);

    ws.close();
    process.exit(0);
});

ws.on('message', (msg) => {
    const d = JSON.parse(msg);
    if (d.id && calls.has(d.id)) {
        const { resolve, reject } = calls.get(d.id);
        calls.delete(d.id);
        if (d.error) reject(d.error);
        else resolve(d.result);
    }
    if (d.method === 'Runtime.executionContextCreated') {
        allContexts.push(d.params.context);
    }
});
ws.on('error', e => { console.error(e.message); process.exit(1); });
setTimeout(() => process.exit(1), 10000);
