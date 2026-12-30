// Esegue lo script vero di page.html, con un DOM finto minimo, contro il server vero.
// Uso: node page_dom.js <indirizzo> <prova>
"use strict";
const fs = require("fs"), path = require("path"), vm = require("vm"), assert = require("assert");
const [, , base, which] = process.argv;
const listeners = {}, ids = {}, held = [], late = [];

class El {
  constructor(tag) {
    Object.assign(this, { tagName: tag.toUpperCase(), children: [], attrs: {}, L: {}, className: "", style: {} });
    this.classList = { contains: c => this.className.split(" ").includes(c) };
  }
  append(...k) { this.children.push(...k); }
  replaceChildren(...k) { this.children = k; }
  setAttribute(a, v) { this.attrs[a] = v; }
  addEventListener(t, f) { this.L[t] = f; }
  querySelector() { return null; }
  getBoundingClientRect() { return { left: 0, top: 0, width: 640, height: 360 }; }
  getContext() { return new Proxy({}, { get: (t, p) => t[p] ?? (() => {}), set: (t, p, v) => (t[p] = v, true) }); }
  get options() { return this.children; }
  get text() { return this.textContent ?? this.children.map(c => typeof c === "string" ? c : c.text).join(" "); }
  get value() { return this._v ?? (this.tagName === "SELECT" ? String(this.children[0].value) : undefined); }
  set value(v) { this._v = String(v); }
}
const find = (n, ok) => { for (const c of n.children) if (c instanceof El) { if (ok(c)) return c; const r = find(c, ok); if (r) return r; } return null; };
for (const i of ["date", "steps", "side", "title", "info", "stage", "view", "panel", "hint", "tools", "notice"]) ids[i] = new El("div");

const ctx = {
  console, setInterval, clearInterval, setTimeout, encodeURIComponent, devicePixelRatio: 1, hold: false, delay: false, performance,
  document: { getElementById: i => ids[i] ?? find(ids.tools, e => e.id === i), createElement: t => new El(t), body: {},
              addEventListener: (t, f) => (listeners[t] = f) },
  getComputedStyle: () => ({ getPropertyValue: () => "red" }), ResizeObserver: class { observe() {} },
  async fetch(u, o) {
    const r = await fetch(base + u, o);
    if (ctx.delay && u === "/api/stato") await new Promise(ok => late.push(ok));
    return r;
  },
  Image: class {
    naturalWidth = 640; naturalHeight = 360;
    set src(u) { const go = async () => { const r = await fetch(base + u); await r.arrayBuffer(); r.ok ? this.onload() : this.onerror(); }; ctx.hold ? held.push(go) : go(); }
  },
};
vm.createContext(ctx);
const script = fs.readFileSync(path.join(__dirname, "../crono/page.html"), "utf8").match(/<script>([\s\S]*)<\/script>/)[1];
vm.runInContext(script + ";globalThis.P = { get state() { return state }, get item() { return item }, get frame() { return frame }, get clicks() { return clicks }, get visible() { return shown?.index === frame }, queue, open, enter, go };", ctx);

const wait = ms => new Promise(r => setTimeout(r, ms));
async function until(ok, what) { for (let i = 0; i < 500; i++) { if (ok()) return; await wait(50); } throw new Error("mai successo: " + what + " · " + ids.hint.text); }
const P = ctx.P, body = { tagName: "BODY", classList: { contains: () => false } };
const click = (x, y) => ids.view.L.pointerdown({ clientX: x, clientY: y, button: 0 });
const key = (k, more = {}) => listeners.keydown({ key: k, target: body, preventDefault() {}, ...more });
async function settle() { await wait(450); await until(() => P.visible, "immagine"); } // oltre il doppio clic, e con l'immagine arrivata
const ready = () => !find(ids.tools, e => e.className === "main").disabled;
const CROSS = { A: [60, 0, 2], B: [30, 3.217, 4.75], C: [120, -1.4, 8.33] };
const runner = (q, i) => { const [fps, clock, c] = CROSS[q.line]; return 320 + 800 * (i / fps - ([3, 17][q.n] + c + clock)); };
async function lines() {
  P.enter(2);
  for (let k = 0; k < 3; k++) { await settle(); click(320, 350); await settle(); click(320, 10); key("Enter"); await until(() => P.queue()[k].done, "linea " + k); }
  await until(() => !P.state.avanzamento.attivo && Object.keys(P.state.candidati).length === 6, "ricerca");
}
async function pass() {
  const k = P.item, q = P.queue()[k];
  for (let i = 0; i < 6 && !ready(); i++) { await settle(); click(runner(q, P.frame), 180); }
  key("Enter");
  await until(() => P.queue()[k].done, "passaggio " + q.key);
}

const tests = {
  async flusso() {
    await lines(); P.enter(3);
    for (let k = 0; k < 6; k++) await pass();
    P.enter(4);
    const row = P.state.giri[0].righe[1];
    assert(Math.abs(row.primo - 2.715) < 0.002 && Math.abs(row.totale - (6.33 + 0.012)) < 0.002, JSON.stringify(row));
    assert(ids.panel.text.includes("2,7"), ids.panel.text);
    const save = find(ids.panel, e => e.className === "main");
    assert(!save.disabled); await save.onclick();
    assert(ids.hint.text.includes("risultati.csv"), ids.hint.text);
  },
  async fischio_proprio() { // senza passaggio trovato si parte dal fischio di quel giocatore
    P.enter(3); P.open(3); await settle();
    assert.strictEqual(P.queue()[3].key, "giro1/A/1");
    assert(Math.abs(P.frame - 17 * 60) <= 2, "fotogramma " + P.frame);
  },
  async doppio_clic() {
    await lines(); P.enter(3); P.open(1); await settle();
    const first = P.frame;
    click(300, 180); await wait(80); click(300, 180);
    assert.deepStrictEqual([...P.clicks].map(c => c.i), [first]);
  },
  async immagine_in_arrivo() { // il clic vale solo per il fotogramma che si vede
    await lines(); P.enter(3); P.open(0); await settle();
    ctx.hold = true; P.go(P.frame + 60); await wait(450);
    click(300, 180); assert.strictEqual(P.clicks.length, 0);
    ctx.hold = false; held.forEach(f => f()); await settle();
    click(300, 180); assert.strictEqual(P.clicks.length, 1);
  },
  async correzione() { // i clic nuovi sostituiscono quelli sbagliati
    await lines(); P.enter(3); P.open(0); await settle();
    P.go(260); await settle(); click(300, 180); await settle(); click(340, 180); key("Enter");
    await until(() => P.state.passaggi["giro1/A/0"], "primo salvataggio");
    P.open(0); await settle(); P.go(300); await settle(); click(310, 180); await settle();
    assert.deepStrictEqual([...P.clicks].map(c => c.i), [300]);
    click(335, 180); key("Enter");
    await until(() => P.state.passaggi["giro1/A/0"].prima.i === 300, "correzione");
  },
  async dopo_un_urto() {
    await lines(); P.enter(2); P.open(0); await settle();
    const from = ctx.document.getElementById("from"); from.value = "1"; from.onchange(); await settle();
    assert(Math.abs(P.frame - 17 * 60) <= 2, "fotogramma " + P.frame);
    click(400, 350); await settle(); click(400, 10); key("Enter");
    await until(() => P.state.linee["giro1/A"].length === 2, "seconda linea");
    P.enter(2); P.open(0); await settle(); click(318, 350); await settle(); click(318, 10); key("Enter");
    await until(() => P.state.linee["giro1/A"][0].punti[0][0] === 318, "linea unica");
    assert.strictEqual(P.state.linee["giro1/A"].length, 1);
  },
  async risposta_vecchia() { // uno stato chiesto prima di un salvataggio non deve cancellarlo
    P.enter(2); await settle(); ctx.delay = true;
    click(320, 350); await settle(); click(320, 10); key("Enter");
    await until(() => late.length, "richiesta di stato");
    await settle(); click(320, 350); await settle(); click(320, 10); key("Enter");
    await until(() => P.queue()[1].done, "seconda linea");
    ctx.delay = false; late.forEach(f => f()); await wait(100);
    assert(P.queue()[1].done, "la seconda linea è sparita");
    await until(() => !P.state.avanzamento.attivo && Object.keys(P.state.candidati).length === 4, "ricerca");
  },
  async ricerca_finita() { // chi si è già spostato non viene mosso, ma il messaggio si aggiorna
    P.enter(2); await settle(); click(320, 350); await settle(); click(320, 10); key("Enter");
    await until(() => P.queue()[0].done, "linea");
    P.enter(3); P.open(3);
    if (!P.queue()[3].cand) assert(ids.hint.text.includes("Sto ancora cercando"), ids.hint.text);
    key("ArrowRight"); const at = P.frame;
    await until(() => P.queue()[3].cand, "ricerca"); await wait(100);
    assert.strictEqual(P.frame, at);
    assert(ids.hint.text.includes("Clicca il centro"), ids.hint.text);
  },
  async salto_lungo() {
    P.enter(2); P.open(0); await settle();
    const at = P.frame; key("PageDown"); assert.strictEqual(P.frame, at + 300);
  },
};
(async () => {
  await until(() => P.state && ids.title.text !== "Apro la giornata…", "apertura");
  await tests[which]();
  process.exit(0);
})().catch(e => { console.error(e.message); process.exit(1); });
