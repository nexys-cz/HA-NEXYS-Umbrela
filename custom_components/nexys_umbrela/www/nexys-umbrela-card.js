// NEXYS Umbrela: živá mapa místnosti pro Home Assistant
// Karta ukazuje přímo stránku radaru (/radar) a předává jí data, která integrace z radaru čte,
// takže mapa je vždy stejná jako na webu radaru a funguje i zvenku. V nastavení karty se vybírá místnost: `radar` je
// MAC adresa Umbrely a za lomítkem stálé číslo místnosti (první místnost ho nemá). Přejmenování ani přepnutí radaru ho nezmění. Sama do ní přikresluje jen to,
// co radar neví: jak svítí světla a jestli hraje televize.
const ONLY_MAP = "location.search==='?mapa'";
// Nastavení každé karty; v konfiguraci je jen to, co se od těchto hodnot liší
const DEFAULTS = {
  theme: 'auto', background: 'radar', height: 75, solid: false, around: 50,
  heading: true, counts: true, furniture: true, names: true, access: true, zones: 'all', openings: true, ways: true, rooms: true, grid: true, sizes: true, sensor: true, trails: true, history: true,
  lights: true, dim: 'lux', dim_lux: 100, climate: true,
};
const SUN = 'sun.sun';
const OWN_DOT = [70, 216, 198];
// Jak je která mapa právě natočená; nastavení karty si odtud bere výchozí pohled
const VIEWS = new Map();

// Běží uvnitř stránky radaru ještě před jejím programem. Stránka je oddělená (sandbox),
// k přihlášení do Home Assistantu se nedostane a do sítě nemusí: na dotazy odpovídá tahle část.
function inPage(theme) {
  let data = null, max = 600, view = {}, have;
  // Vlastní jas okolí platí i na pozadí Home Assistanta
  const tinted = () => (view.around ?? 50) !== 50;
  // Co stránka kreslí, jde po částech vypnout. Když některá část v jiné verzi stránky chybí, nakreslí se vše.
  const show = () => {
    document.documentElement.classList.toggle('see-through', view.background === 'ha');
    document.documentElement.classList.toggle('tinted', tinted());
    try { aura = view.around ?? 50; } catch (_) { /* stránka před 0.9.18 */ }
    document.documentElement.classList.toggle('no-counts', view.counts === false);
    try { nextFloor = view.ways !== false && view.openings !== false; nextNames = view.rooms !== false && view.openings !== false; } catch (_) { /* stránka před 0.20.0 */ }
    try { trailToggle.checked = view.trails !== false; } catch (_) { /* beze stop */ }
  };
  // ---- Světla a televize. Kde jsou a kam svítí, říká výkres radaru, stav a barvu Home Assistant.
  let devs = {}, baked = null, spots = '';
  const still = matchMedia('(prefers-reduced-motion: reduce)'), WHITE = [255, 224, 184];
  const isTv = it => !it.lk && artOf(it) === 'tv';
  // Monitor a notebook: svítí obrazovka, ale klepnutí nepřepíná, zásuvka by vypnula běžící počítač
  const isScreen = it => !it.lk && ['monitor', 'laptop'].includes(artOf(it));
  // Kus, který si stav kreslí sám (stránka od verze 0.10.1): klimatizace, garážová vrata, vysavač, ventilátor
  const ownNow = it => { try { return it.t === 'F' && !it.lk && K[artOf(it)].now; } catch (_) { return null; } };
  // Vrata s čidlem místo ovládání jsou jen otevřená, nebo zavřená
  // Topení (radiátor, bojler, kotel, podlaha) jen topí, nebo ne; běh jde poznat i podle spotřeby ve wattech
  const warms = it => { try { return K[artOf(it)].ha === 'heater'; } catch (_) { return false; } };
  const nowOf = (d, it) => ({ on: d.ok && (warms(it) ? d.on || d.watts > 10 : d.mode ? d.mode !== 'idle' : d.on || (d.watts > 10 && !!K[artOf(it)].moves)), mode: warms(it) ? undefined : d.mode, pos: !d.ok ? null : d.pos === undefined ? (d.on ? 100 : 0) : d.pos });
  const isHeat = it => !it.lk && artOf(it) === 'radiator', HOT = [255, 112, 40];
  // LED u nábytku (stránka od verze 0.9.17) je světlo navíc, má číslo kusu s písmenem l
  const linked = () => view.lights === false ? [] : R().items.filter(i => i.t === 'F').flatMap(i => [...(devs[i.id] ? [i] : []), ...(i.le && devs[i.id + 'l'] && typeof ledOf === 'function' ? [ledOf(i, R())] : [])]);
  const playing = () => { try { return !still.matches && linked().some(i => isTv(i) && devs[i.id].tv === 'play'); } catch (_) { return false; } };
  // Něco topí, chladí nebo se točí: kresba se hýbe
  const moves = () => { try { return !still.matches && linked().some(i => ownNow(i) && K[artOf(i)].moves && nowOf(devs[i.id], i).on); } catch (_) { return false; } };
  const FADE = [[0, 1], [.2, .8], [.45, .45], [.7, .17], [.88, .04], [1, 0]];
  const stops = (g, list, tint, much = 1) => { for (const [at, a] of list) g.addColorStop(at, tint(a * much)); return g; };
  // Kužel s měkkými okraji: kruh, ze kterého zůstane jen výseč. Stačí poloviční rozlišení.
  const fan = (c, x, y, dir, wide, r, tint) => {
    const e = document.createElement('canvas'), n = e.width = e.height = Math.max(2, Math.ceil(r)), q = e.getContext('2d'), h = n / 2;
    q.fillStyle = stops(q.createRadialGradient(h, h, 0, h, h, h), FADE, tint); q.fillRect(0, 0, n, n);
    const half = Math.min(.5, wide * .62 / (2 * Math.PI)), g = q.createConicGradient(dir + Math.PI, h, h);
    for (const [at, v] of [[1, 0], [.86, .16], [.7, .55], [.5, .88], [.3, 1]]) g.addColorStop(.5 - half * at, `rgba(0,0,0,${v})`);
    for (const [at, v] of [[.3, 1], [.5, .88], [.7, .55], [.86, .16], [1, 0]]) g.addColorStop(.5 + half * at, `rgba(0,0,0,${v})`);
    q.globalCompositeOperation = 'destination-in'; q.fillStyle = g; q.fillRect(0, 0, n, n);
    c.drawImage(e, x - r, y - r, 2 * r, 2 * r);
  };
  const tvView = (it, o, b) => {
    const back = backOf(it, o, false), k = unit(), m = mid(it), dir = ({ 1: 90, 2: 270, 4: 0, 8: 180 }[back] + (it.a || 0)) * Math.PI / 180;
    return { back, dir, x: b.x1 + m.x * k, y: b.y1 + m.y * k, half: (back > 2 ? it.h : it.s) * k / 2 };
  };
  // Obdélník i s výklenky, kam světlo dosáhne (stránka od 0.15.0)
  const reach = (o, b) => { try { const e = extOf(o), k = unit(); return { x1: b.x1 + e[0] * k, y1: b.y1 + e[1] * k, x2: b.x1 + e[2] * k, y2: b.y1 + e[3] * k }; } catch (_) { return b; } };
  const shine = (c, it, o, b, tint) => {
    const k = unit(), m = mid(it), x = b.x1 + m.x * k, y = b.y1 + m.y * k, r = Math.max(1, it.lr * k);
    if (isTv(it)) {
      const t = tvView(it, o, b), d = t.half / Math.tan(.6);   // paprsky vycházejí z celé šířky obrazovky
      c.save(); c.translate(t.x, t.y); c.rotate(t.dir); c.beginPath(); c.rect(0, -9999, 9999, 19998); c.clip();
      fan(c, -d, 0, 0, 1.2, d + Math.max(t.half * 3.2, 120 * k), tint); c.restore();
    } else if (it.lk === 1) {
      const far = Math.max(...[[b.x1, b.y1], [b.x2, b.y1], [b.x1, b.y2], [b.x2, b.y2]].map(p => Math.hypot(p[0] - x, p[1] - y)));
      c.fillStyle = stops(c.createRadialGradient(x, y, 0, x, y, far), [[0, 1], [.12, .9], [.45, .68], [1, .45]], tint);
      const e = reach(o, b); c.fillRect(e.x1, e.y1, e.x2 - e.x1, e.y2 - e.y1);
    } else if (it.lk === 3 && it.lw < 360) fan(c, x, y, lightDir(it) * Math.PI / 180, it.lw * Math.PI / 180, r, tint);
    else if (it.lk === 4) {
      const L = Math.max(it.s, it.h) * k / 2, both = [...FADE].reverse().map(([at, a]) => [.5 - at / 2, a]).concat(FADE.map(([at, a]) => [.5 + at / 2, a]));
      c.save(); c.translate(x, y); c.rotate((lightDir(it) - 90) * Math.PI / 180);
      c.fillStyle = stops(c.createLinearGradient(0, -r, 0, r), both, tint); c.fillRect(-L, -r, 2 * L, 2 * r);
      for (const e of [-1, 1]) {
        c.fillStyle = stops(c.createRadialGradient(e * L, 0, 0, e * L, 0, r), FADE, tint);
        c.beginPath(); c.arc(e * L, 0, r, e > 0 ? -Math.PI / 2 : Math.PI / 2, e > 0 ? Math.PI / 2 : Math.PI * 1.5); c.closePath(); c.fill();
      }
      c.restore();
    } else { c.fillStyle = stops(c.createRadialGradient(x, y, 0, x, y, r), FADE, tint); c.beginPath(); c.arc(x, y, r, 0, 2 * Math.PI); c.fill(); }
  };
  // Propojená okna a dveře: čidlo otevření má číslo okna, stínění totéž číslo s písmenem c
  const wins = () => view.lights === false || view.openings === false ? [] : R().items.filter(i => i.t !== 'F' && i.id && (devs[i.id] || devs[i.id + 'c']));
  const windows = () => {
    for (const it of wins()) {
      const g = openingPx(it), size = Math.hypot(g.x2 - g.x1, g.y2 - g.y1), ux = (g.x2 - g.x1) / size, uy = (g.y2 - g.y1) / size, sash = devs[it.id], blind = devs[it.id + 'c'];
      const at = (d, n) => [g.x1 + ux * d + g.nx * n, g.y1 + uy * d + g.ny * n];
      if (blind && blind.pos !== null) {
        // Lišta podél okna, vyplněná podle toho, jak moc je zatažené
        const cover = (size - 4) * (1 - blind.pos / 100), kind = it.hb || 1, tone = '#c5d6e6', mid = 11;
        ctx.lineCap = 'round'; line(...at(2, mid), ...at(size - 2, mid), '#8fa9c155', 7);
        if (cover > 1 && kind === 4) {                // závěs se stahuje z obou stran ve vlnách
          for (const [from, dir] of [[2, 1], [size - 2, -1]]) {
            ctx.beginPath(); ctx.moveTo(...at(from, mid));
            for (let d = 1; d <= cover / 2; d++) ctx.lineTo(...at(from + dir * d, mid + 3 * Math.sin(d * .9)));
            ctx.strokeStyle = tone; ctx.lineWidth = 2; ctx.stroke();
          }
        } else if (cover > 1 && kind === 2) {         // svislé lamely, pootočené stojí napříč
          const lean = blind.tilt > 10 ? .6 : 2.6;
          for (let d = 4; d < cover + 1; d += 5) line(...at(d - lean, mid - 3), ...at(d + lean, mid + 3), tone, 1.8);
        } else if (cover > 1 && kind === 1 && blind.tilt > 10) {
          for (let d = 4; d < cover + 1; d += 6) line(...at(d - 1.2, mid), ...at(d + 1.2, mid), tone, 4);
        } else if (cover > 1) line(...at(2, mid), ...at(2 + cover, mid), tone, kind === 3 ? 3 : 5);
        ctx.lineCap = 'butt';
      }
      if (it.t === 'O' && sash?.ok && sash.on) {
        const leaf = (from, dir, long) => line(...at(from, 0), ...at(from + dir * long * .82, long * .57), '#f59e0b', 3.5);
        ctx.lineCap = 'round';
        if (it.s >= 100) { leaf(0, 1, size / 2); leaf(size, -1, size / 2); } else leaf(0, 1, size);
        ctx.lineCap = 'butt';
      }
    }
  };
  let facingYaw = null;
  const darkness = list => typeof view.dim === 'number' ? view.dim : view.dim !== false && list.some(i => i.lk === 1) ? 1 : 0;
  // Šero kolem místnosti: s rozsvíceným stropním světlem není
  const evening = list => typeof view.dim === 'number' && !view.sun ? view.dim : list.some(i => i.lk === 1 && devs[i.id].on) ? 0 : darkness(list);
  // Štítek s hodnotou, drží se uvnitř mapy
  const plate = (label, x, y, x1, x2) => {
    ctx.save(); ctx.font = '700 11px system-ui,sans-serif';
    const half = Math.min(ctx.measureText(label).width / 2 + 5, (x2 - x1) / 2);
    x = Math.max(x1 + half, Math.min(x2 - half, x));
    ctx.beginPath(); ctx.roundRect(x - half, y - 8, 2 * half, 16, 5); ctx.fillStyle = '#0b1727cc'; ctx.fill(); ctx.restore();
    text(label, x, y, '#ecf4ff', 11);
    return [x - half, x + half, y - 8, y + 8];
  };
  // Klepnutí na nábytek otevře jeho LED. Má-li kus i vlastní entitu, zůstane jí štítek s hodnotou, bez štítku pravá třetina.
  // U televize je to obráceně: klepnutí patří televizi a LED má pravou třetinu. Obdélníky jsou [x1, x2, y1, y2].
  const whole = (a, b) => a && b ? [Math.min(a[0], b[0]), Math.max(a[1], b[1]), Math.min(a[2], b[2]), Math.max(a[3], b[3])] : a || b;
  const share = (list, places, tags) => {
    const third = ([x1, x2, y1, y2]) => [x1 + (x2 - x1) * 2 / 3, x2, y1, y2], out = new Map();
    for (const it of list) {
      const own = String(it.id);
      if (own.endsWith('l')) {
        const piece = list.find(i => String(i.id) === own.slice(0, -1)), all = whole(places.get(it.id), places.get(Number(own.slice(0, -1))));
        out.set(it.id, all && piece && isTv(piece) ? third(all) : all);
      } else {
        const e = places.get(it.id), led = list.some(i => String(i.id) === own + 'l');
        out.set(it.id, e && led && !isTv(it) ? tags.get(it.id) || third(e) : e);
      }
    }
    return out;
  };
  const told = (it, d) => d.label && !(d.auto && (it.lk === 4 || view.names === false)) ? d.label : '';
  const said = it => [devs[it.id], devs[it.id + 'c']].filter(d => d?.label && !(d.auto && view.names === false)).map(d => d.label).join(' · ');
  // Kam jde klepnout; tlačítka má karta, stránka sama nic neovládá
  const tell = now => { const seen = JSON.stringify(now); if (seen !== spots) { spots = seen; send({ spots: now }); } };
  // ---- 3D pohled umí stránka radaru od verze 0.9.14. Stav prvků a volby karty dostane odsud.
  const live = () => {
    const out = { lights: {}, tv: {}, heat: {}, state: {}, open: {}, shade: {}, dark: 0, dot: view.dot };
    for (const k of ['furniture', 'openings', 'grid', 'zones', 'names', 'sensor']) out[k] = view[k];
    out.access = view.access !== false && view.furniture !== false; out.sizes = view.sizes !== false;
    const list = linked();
    for (const it of list) {
      const d = devs[it.id];
      if (it.lk) { if (d.on) out.lights[it.id] = { rgb: d.rgb || WHITE, level: d.level }; } else if (isTv(it) || isScreen(it)) out.tv[it.id] = d.on; else if (ownNow(it)) out.state[it.id] = nowOf(d, it); else if (isHeat(it)) out.heat[it.id] = d.on;
    }
    out.dark = darkness(list);
    out.dusk = evening(list);
    for (const it of wins()) {
      if (devs[it.id]?.ok) out.open[it.id] = devs[it.id].on;
      const blind = devs[it.id + 'c'];
      if (blind && blind.pos !== null) out.shade[it.id] = 1 - blind.pos / 100;
    }
    return out;
  };
  const after = (c, places) => {
    const at = canvas.getBoundingClientRect(), now = [], w = at.width;
    // Přiblížená mapa: co je mimo výřez, nejde klepnout
    const seen = e => e && (e[0] + e[1]) / 2 > 0 && (e[0] + e[1]) / 2 < w && (e[2] + e[3]) / 2 > 0 && (e[2] + e[3]) / 2 < at.height ? e : null;
    const add = (id, [x1, x2, y1, y2]) => now.push([id, Math.round(at.left + x1), Math.round(at.top + y1), Math.round(x2 - x1), Math.round(y2 - y1)]);
    for (const it of wins()) {
      const e = seen(places.get(it.id));
      if (!e) continue;
      const label = said(it);
      if (label) plate(label, (e[0] + e[1]) / 2, (e[2] + e[3]) / 2, 0, w);
      add(devs[it.id + 'c'] ? it.id + 'c' : it.id, e);
    }
    const list = linked(), tags = new Map();
    for (const it of list) {
      const e = seen(places.get(it.id)), label = told(it, devs[it.id]);
      if (e && label) tags.set(it.id, plate(label, (e[0] + e[1]) / 2, Math.min(at.height - 9, e[3] + 8), 0, w));
    }
    for (const [id, e] of share(list, places, tags)) if (seen(e)) add(id, e);
    tell(now);
    const yaw = D3.yaw();
    if (yaw !== facingYaw) { facingYaw = yaw; send({ yaw }); }
  };
  // Stín a barvy se počítají jen při změně, jinak se do mapy pouze kopírují
  const bake = (o, b) => {
    const list = linked(), light = document.documentElement.dataset.theme === 'light', dpr = window.devicePixelRatio || 1, w = Math.round(canvas.width / dpr), h = Math.round(canvas.height / dpr);
    const key = JSON.stringify([w, h, b, o.parts, light, view.dim, view.lights, list.map(i => [i, devs[i.id]])]);
    if (baked?.key === key) return baked;
    const all = reach(o, b), layer = () => { const c = document.createElement('canvas'); c.width = Math.max(1, w); c.height = Math.max(1, h); const x = c.getContext('2d'); x.beginPath(); x.rect(all.x1, all.y1, all.x2 - all.x1, all.y2 - all.y1); x.clip(); return [c, x]; };
    const on = list.filter(i => devs[i.id].on && (i.lk || isTv(i))), hot = list.filter(i => isHeat(i) && !ownNow(i) && devs[i.id].on), strength = i => isTv(i) ? .5 : i.lk === 4 ? .15 + .85 * devs[i.id].level : .4 + .6 * devs[i.id].level;
    // LED má sytější barvu a silnější záři, ať je při plném jasu dobře vidět
    const tone = i => { const c = devs[i.id].rgb || WHITE; return i.lk === 4 && light ? c.map(v => Math.max(0, Math.round(255 - (255 - v) * 1.6))) : c; };
    baked = { key, list, colour: null, shade: null };
    // Číslo = tma podle luxů. Jinak jen podle hlavního světla, pásek nebo lampa sami místnost neosvítí.
    const dark = darkness(list);
    try { dusk = evening(list); } catch (_) { /* stránka před 0.9.18 */ }
    if (dark > 0) {
      const [c, x] = layer(); baked.shade = c;
      x.fillStyle = light ? `rgba(24,24,28,${.15 * dark})` : `rgba(0,0,0,${.24 * dark})`; x.fillRect(all.x1, all.y1, all.x2 - all.x1, all.y2 - all.y1);
      x.globalCompositeOperation = 'destination-out';
      for (const i of on) shine(x, i, o, b, a => `rgba(0,0,0,${(a * strength(i)).toFixed(3)})`);
    }
    if (on.some(i => i.lk) || hot.length) {
      const [c, x] = layer(); baked.colour = c;
      x.globalCompositeOperation = 'lighter';
      for (const i of hot) shine(x, { ...i, lk: 4, lr: 55 }, o, b, a => `rgba(${HOT},${(a * (light ? .55 : .5)).toFixed(3)})`);
      for (const i of on) if (i.lk) shine(x, i, o, b, a => `rgba(${tone(i)},${(a * strength(i) * (i.lk === 4 ? .85 : light ? .5 : .42) * (i.lk === 1 ? .55 : 1)).toFixed(3)})`);
    }
    return baked;
  };
  const put = (c, alpha = 1) => { if (!c) return; ctx.save(); ctx.globalAlpha = alpha; ctx.drawImage(c, 0, 0); ctx.restore(); };
  const own = (it, o, k) => facing(it, backOf(it, o, shortBack(K[artOf(it)])) || 1, (W, H) => ownNow(it).call(K[artOf(it)], { W, H, k, ...nowOf(devs[it.id], it) }));
  const under = (o, b) => { const { colour, list } = bake(o, b); put(colour); for (const it of list) if (ownNow(it) && K[artOf(it)].floor) own(it, o, unit()); };
  const over = (o, b) => {
    const { shade, colour, list } = bake(o, b), k = unit(), t = performance.now() / 1000;
    put(shade); put(colour, .5);
    for (const it of list) {
      const d = devs[it.id], m = mid(it), x = b.x1 + m.x * k, y = b.y1 + m.y * k;
      if (isTv(it)) {
        const v = tvView(it, o, b), run = d.tv === 'play' && !still.matches;
        const colourAt = n => { const q = run ? t : 0; return [95 + 75 * Math.sin(q * .53 + n * 1.9), 145 + 65 * Math.sin(q * .37 + n * 2.7 + 1), 222 + 33 * Math.sin(q * .71 + n)].map(Math.round); };
        if (d.on) shine(ctx, it, o, b, a => `rgba(${colourAt(0)},${(a * (run ? .62 + .1 * Math.sin(t * 1.3) : .4)).toFixed(3)})`);
        facing(it, v.back, (W, H) => {
          const thick = Math.max(4.5, 7 * k), top = kindOf(it) ? Math.max(0, H / 2 - thick / 2) : 0;
          ctx.fillStyle = 'rgb(9,13,20)'; ctx.fillRect(0, top, W, thick);
          if (!d.on) return;
          const g = ctx.createLinearGradient(0, 0, W, 0);
          for (let n = 0; n < 5; n++) g.addColorStop(n / 4, `rgb(${colourAt(n)})`);
          ctx.fillStyle = g; ctx.fillRect(1.5, top + 1, W - 3, thick);
        });
      } else if (isScreen(it)) {
        if (!d.on) continue;
        const back = typeof screenBack === 'function' && screenBack(it, o) || backOf(it, o, null) || 1, lap = artOf(it) === 'laptop';
        facing(it, back, (W, H) => {
          const y0 = H * (lap ? .08 : .5), thick = Math.max(4, H * .2), far = Math.max(26, W * .9), f = ctx.createRadialGradient(W / 2, y0 + thick, 0, W / 2, y0 + thick, far);
          f.addColorStop(0, 'rgba(70,150,255,.6)'); f.addColorStop(.5, 'rgba(70,150,255,.2)'); f.addColorStop(1, 'rgba(70,150,255,0)');
          ctx.beginPath(); ctx.arc(W / 2, y0 + thick, far, 0, Math.PI); ctx.fillStyle = f; ctx.fill();
          const g = ctx.createLinearGradient(0, 0, W, 0);
          g.addColorStop(0, 'rgb(59,130,246)'); g.addColorStop(.5, 'rgb(34,211,238)'); g.addColorStop(1, 'rgb(168,85,247)');
          ctx.fillStyle = g; ctx.fillRect(0, y0, W, thick);
        });
      } else if (isHeat(it) && !ownNow(it)) {   // stránka před 0.11.2
        // Kreslí se znovu i studené, protože bývá schované pod gaučem nebo stolem
        ctx.save(); ctx.translate(x, y); ctx.rotate((it.a || 0) * Math.PI / 180);
        const W = it.s * k, H = it.h * k, wide = W >= H, edge = d.on ? `rgb(${HOT})` : '#8fa9c1';
        ctx.beginPath(); ctx.roundRect(-W / 2, -H / 2, W, H, 3); ctx.fillStyle = d.on ? `rgba(${HOT},.5)` : '#0b172799'; ctx.fill(); ctx.strokeStyle = edge; ctx.lineWidth = d.on ? 2 : 1.4; ctx.stroke();
        for (let n = 7, L = wide ? W : H; n < L - 4; n += 7) wide ? line(n - W / 2, -H * .32, n - W / 2, H * .32, edge, 1) : line(-W * .32, n - H / 2, W * .32, n - H / 2, edge, 1);
        ctx.restore();
      } else if (ownNow(it)) {
        if (!K[artOf(it)].floor) own(it, o, k);
      } else if (it.lk && d.on) {
        const c = `rgb(${d.rgb || WHITE})`;
        if (it.lk === 4) {
          const v = rot(Math.max(it.s, it.h) * k / 2 - 2, 0, lightDir(it) - 90);
          ctx.lineCap = 'round'; line(x - v.x, y - v.y, x + v.x, y + v.y, c, 6); line(x - v.x, y - v.y, x + v.x, y + v.y, 'rgb(255,255,255)', 2); ctx.lineCap = 'butt';
        } else {
          if (typeof lampBadge === 'function') {
            const [r, g, bl] = d.rgb || WHITE;
            lampBadge(it, x, y, c, 'rgb(255,255,255)', r * .3 + g * .59 + bl * .11 > 110 ? 'rgb(48,36,16)' : 'rgb(255,255,255)', [r, g, bl]);
            continue;
          }
          const r = Math.max(5, Math.min(it.s, it.h) * k * .28);
          ctx.beginPath(); ctx.ellipse(x, y, r, r, 0, 0, 2 * Math.PI); ctx.fillStyle = 'rgb(255,255,255)'; ctx.fill(); ctx.strokeStyle = c; ctx.lineWidth = Math.max(2.5, r * .45); ctx.stroke();
        }
      }
    }
    // Hodnoty až nakonec, ať je nepřekryje jiný kus
    const holes = wins();
    for (const it of holes) {
      const g = openingPx(it), label = said(it);
      if (label) plate(label, (g.x1 + g.x2) / 2 + g.nx * 26, (g.y1 + g.y2) / 2 + g.ny * 26, b.x1, b.x2);
    }
    const tags = new Map();
    for (const it of list) {
      const label = told(it, devs[it.id]);
      if (!label) continue;
      const q = boxOf([it]), low = b.y1 + (q.y + q.h) * k + 9, y = low < b.y2 - 8 ? low : b.y1 + q.y * k - 9;
      tags.set(it.id, plate(label, b.x1 + (q.x + q.s / 2) * k, y, b.x1, b.x2));
    }
    const at = canvas.getBoundingClientRect(), now = [], places = new Map();
    for (const it of o.items) if (it.t === 'F') { const q = boxOf([it]); places.set(it.id, [b.x1 + q.x * k, b.x1 + (q.x + q.s) * k, b.y1 + q.y * k, b.y1 + (q.y + q.h) * k]); }
    for (const it of list) if (!places.has(it.id)) { const q = boxOf([it]); places.set(it.id, [b.x1 + q.x * k, b.x1 + (q.x + q.s) * k, b.y1 + q.y * k, b.y1 + (q.y + q.h) * k]); }
    for (const [id, [x1, x2, y1, y2]] of share(list, places, tags)) now.push([id, Math.round(at.left + x1), Math.round(at.top + y1), Math.round(x2 - x1), Math.round(y2 - y1)]);
    for (const it of holes) {
      const g = openingPx(it), x = Math.min(g.x1, g.x2, g.x1 + g.nx * 16), y = Math.min(g.y1, g.y2, g.y1 + g.ny * 16);
      now.push([devs[it.id + 'c'] ? it.id + 'c' : it.id, Math.round(at.left + x), Math.round(at.top + y), Math.round(Math.abs(g.x2 - g.x1) || 16), Math.round(Math.abs(g.y2 - g.y1) || 16)]);
    }
    tell(now);
  };
  const parts = () => {
    let mute = '', radar = false;
    if (typeof window.live3 === 'function') { window.live3 = live; window.after3 = after; }
    const wrap = (name, make) => { try { if (typeof window[name] === 'function') window[name] = make(window[name]); } catch (_) { /* zůstane, jak je */ } };
    const during = (name, off, what, after) => wrap(name, draw => (...a) => { mute = off() ? what : ''; try { draw(...a); } finally { mute = ''; after?.(); } });
    wrap('text', draw => (...a) => { if (mute !== 'text') draw(...a); });
    wrap('line', draw => (...a) => { if (mute !== 'line' && !(radar && view.sensor === false)) draw(...a); });
    wrap('drawWalls', draw => (...a) => { draw(...a); try { windows(); } catch (_) { /* jen okna bez stavu */ } });
    during('drawFloor', () => view.grid === false, 'line');
    during('drawPlan', () => view.names === false, 'text');
    // Hned po stěnách kreslí stránka značku radaru a potom osoby
    during('drawWalls', () => view.sizes === false, 'text', () => { radar = true; });
    wrap('drawPerson', draw => (...a) => { radar = false; draw(...a); });
    wrap('drawFloor', draw => (...a) => { radar = false; draw(...a); });
    wrap('drawPlan', draw => (...a) => { if (view.furniture !== false) draw(...a); });
    wrap('drawAccess', draw => (...a) => { if (view.access !== false) draw(...a); });
    wrap('drawOpening', draw => (it, on) => { const d = it.t === 'D' && it.id && view.lights !== false && devs[it.id]; if (view.openings !== false) draw(it, on, d?.ok ? d.on : undefined); });
    wrap('drawZone', draw => (z, i) => { if (view.zones !== 'none' && (view.zones !== 'on' || z.enabled)) draw(z, i); });
    wrap('drawFloor', draw => (o, b) => { draw(o, b); try { under(o, b); } catch (_) { /* bez svícení */ } });
    wrap('planLayer', draw => (o, b) => { draw(o, b); try { over(o, b); } catch (_) { /* bez svícení */ } });
    try {
      const { arc, fillRect } = ctx;
      ctx.arc = function (x, y, size, ...a) { if (!(radar && view.sensor === false && size === 7)) arc.call(this, x, y, size, ...a); };
      ctx.fillRect = function (x, y, w, h) {
        if (view.background === 'ha' && !tinted() && !x && !y) this.clearRect(x, y, w, h); else fillRect.call(this, x, y, w, h);
      };
    } catch (_) { /* značka i pozadí zůstanou */ }
  };
  const first = new Promise(done => { have = done; }), send = m => parent.postMessage({ umbrela: true, ...m }, '*');
  const state = (id, v) => ({ id, value: v, state: v === true ? 'ON' : v === false ? 'OFF' : String(v) });
  Object.defineProperty(window, 'localStorage', { value: { umbrelaTheme: theme }, configurable: true });
  Object.defineProperty(window, 'innerHeight', { get: () => max, configurable: true });
  // Hrající televize se překresluje 9× za sekundu, topení a ventilátory 12×. Karta bývá chvíli bez šířky (otevírané okno, skrytá záložka) a kreslení by se na tom zastavilo
  const solid = () => { try { return v3; } catch (_) { return false; } };
  // Kreslí se úsporně: 30× za sekundu, když se někdo hýbe, v klidu jen 2× (stopy pomalu mizí)
  let drawn = 0;
  // Výška se hlásí, až když je místnost opravdu nakreslená; do té doby si karta drží místo sama
  let painted = false;
  const ready = () => { try { return saved.planOk && roomSet(saved) && !!data.scene.guest === guest(); } catch (_) { return true; } };
  const tellHeight = () => { if (painted) send({ height: Math.ceil(document.querySelector('main').getBoundingClientRect().height) }); };
  // Výchozí 3D pohled místnosti uložený v radaru (od programu 0.11.3). Pošle se, jen když je jiný.
  let sight = null, sent = 'null';
  const tellSight = () => { try { if (sight === saved.w3) return; sight = saved.w3; const t = JSON.stringify(sight || null); if (t !== sent) { sent = t; send({ sight: sight || null }); } } catch (_) { /* starší stránka */ } };
  const moving = () => { try { return solid() && D3.busy || [...people.values()].some(p => Math.hypot(p.tx - p.x, p.ty - p.y) > .01); } catch (_) { return true; } };
  const frame = window.requestAnimationFrame.bind(window), next = work => frame(time => {
    if (document.documentElement.clientWidth < 100 || time !== drawn && (time - drawn < 30 || time - drawn < (moves() ? 80 : playing() && !solid() ? 110 : 500) && !moving())) return void next(work);
    drawn = time;
    try { work(time); } catch (_) { next(work); }
    if (!painted && data && ready()) { painted = true; tellHeight(); }
    tellSight();
  });
  window.requestAnimationFrame = next;
  // Barva osob a stop; stránka ji má pro tmavý a světlý vzhled
  for (const name of ['fillStyle', 'strokeStyle']) {
    const own = Object.getOwnPropertyDescriptor(CanvasRenderingContext2D.prototype, name);
    Object.defineProperty(CanvasRenderingContext2D.prototype, name, { ...own, set(c) { own.set.call(this, view.dot && typeof c === 'string' && /^#(46d8c6|0d9488)/.test(c) ? view.dot + c.slice(7) : c); } });
  }
  window.fetch = async (url, options) => {
    await first;
    const path = decodeURIComponent(String(url)).replace(/^\//, ''), guest = data.scene.guest, json = v => new Response(JSON.stringify(v), { headers: { 'Content-Type': 'application/json' } });
    if (options?.method && options.method !== 'GET') return new Response('', { status: 405 });
    if (path === 'umbrela/osoby') return json({ age: data.scene.online && data.people.ok ? 0 : 1e9, off: data.people.off ? 1 : 0, p: data.people.p });
    if (path === 'umbrela/vykres') return new Response(guest ? 'v1\n' : data.scene.plan);
    if (path.startsWith('umbrela/mistnost?')) return guest ? new Response(guest.text) : new Response('', { status: 404 });
    return path in data.scene.states ? json(state(path, data.scene.states[path])) : new Response('', { status: 404 });
  };
  // Místnost bez radaru otevře stránka stejně jako na webu; číslo má platné vždy jen to poslední
  const enter = () => { const g = data?.scene.guest; if (g) try { openRoom(g.id).then(() => { drawn = 0; }); } catch (_) { /* stránka před 0.11.0 další místnosti nezná */ } };
  addEventListener('message', e => {
    if (e.source !== parent || !e.data?.umbrela) return;
    if (Array.isArray(e.data.gates)) {
      // Jména dveří do historie zná stránka od programu 0.22.0
      try { send({ gates: e.data.gates.map(([x, y]) => [`${x},${y}`, gateOf(x / 100, y / 100)]) }); } catch (_) { /* starší stránka */ }
      return;
    }
    if ('turn' in e.data) { try { D3.turn = e.data.turn; drawn = 0; } catch (_) { /* starší stránka bez 3D */ } return; }
    const old = data, now = e.data;
    max = now.max;
    data = now;
    have();
    try { if (look !== now.theme) { look = now.theme; setLook(); } } catch (_) { /* starší stránka bez vzhledů */ }
    view = now.view;
    devs = now.devices || {};
    try {
      // Výhled z oken (stránka od verze 0.12.0): slunce, počasí a která okna jsou zatažená
      const blinds = Object.entries(devs).filter(([id, d]) => id.endsWith('c') && d.pos !== null), ids = list => list.map(([id]) => Number(id.slice(0, -1)));
      outdoors = now.outside && { ...now.outside, shut: ids(blinds.filter(([, d]) => d.pos <= 5 && !(d.tilt > 10))), tilt: ids(blinds.filter(([, d]) => d.tilt > 10)) };
    } catch (_) { /* starší stránka okna nezná */ }
    show();
    try { v3 = view.solid === true; } catch (_) { /* starší stránka bez 3D */ }
    drawn = 0;   // změna je vidět hned
    if (!old) return;
    if (now.scene.guest) { if (old.scene.guest?.text !== now.scene.guest.text) enter(); } else if (old.scene.plan !== now.scene.plan) readPlan();
    for (const [id, v] of Object.entries(now.scene.states)) if (old.scene.states[id] !== v) ingest(state(id, v));
  });
  addEventListener('DOMContentLoaded', () => {
    parts();
    first.then(enter);
    const main = document.querySelector('main');
    new ResizeObserver(tellHeight).observe(main);
    first.then(() => setTimeout(() => { painted = true; tellHeight(); }, 3000));   // prázdná místnost
    let can = false;
    try { can = !!D3; } catch (_) { /* starší stránka bez 3D */ }
    let zooms = false;
    try { zooms = typeof D3.zoom === 'function'; } catch (_) { /* stránka před 0.9.16 */ }
    send({ hello: true, solid: can, zooms });
  });
}

// Řádek historie a jeho části
const row = (...parts) => { const d = document.createElement('div'); d.append(...parts); return d; };
const cell = (tag, text) => { const c = document.createElement(tag); c.textContent = text; return c; };
class NexysUmbrelaCard extends HTMLElement {
  setConfig(config) {
    const same = this._config && this.shadowRoot && this._config.radar === config?.radar, view = JSON.stringify(this._config?.view);
    this._config = config || {};
    if (same && view !== JSON.stringify(this._config.view)) this._view3(this._home());
    if (same) return void this._apply();   // stejný radar: mapa běží dál, jen se změní vzhled
    this._stop();
    // Jiná místnost: nic z té předchozí nesmí zůstat
    this._rows = this._gates = this._scene = this._people = this._radar = this._places = this._turn = this._yaw = this._sight = undefined;
    if (!this.shadowRoot) this.attachShadow({ mode: 'open' });
    this.shadowRoot.innerHTML = `<style>
      ha-card{--bg:#1a1b1e;--fg:#e6e7ea;--soft:#a3a6ad;--warn:#ffb199;--edge:#9a9da5;display:block;overflow:hidden;background:var(--bg);color:var(--fg);padding:10px 12px 12px;box-sizing:border-box}
      ha-card.light{--bg:#ffffff;--fg:#2a2c31;--soft:#5f6268;--warn:#b3401a;--edge:#7d8087}
      ha-card.plain{background:var(--ha-card-background,var(--card-background-color,#fff));color:var(--primary-text-color);--fg:var(--primary-text-color)}
      .title{font-weight:600;font-size:15px;text-align:center}.title:empty{display:none}
      .note{color:var(--warn);font-size:13px;text-align:center;padding:4px 0}.note:empty{display:none}
      iframe{display:block;width:100%;height:320px;border:0;pointer-events:none;background:transparent}
      .map.wait::before{content:attr(data-wait);position:absolute;inset:0;display:grid;place-items:center;text-align:center;color:var(--soft);font-size:14px}.map.wait+.zoom{display:none}
      .map{position:relative}.map.solid{cursor:grab;touch-action:pan-y;user-select:none;-webkit-user-select:none}.map.solid button{touch-action:pan-y}.map button{position:absolute;margin:0;padding:0;border:0;border-radius:8px;background:none;cursor:pointer;touch-action:manipulation;-webkit-tap-highlight-color:transparent;-webkit-touch-callout:none;user-select:none}
      ha-card.full{position:fixed;inset:0;z-index:9999;width:100vw;height:100vh;height:100dvh;max-width:none;max-height:none;margin:0;border:0;border-radius:0;display:flex;flex-direction:column;justify-content:center;overflow:auto;padding:max(10px,env(safe-area-inset-top)) 12px max(12px,env(safe-area-inset-bottom))}ha-card.full.plain{background:var(--primary-background-color,var(--bg))}ha-card.full details{display:none}
      .stage{position:relative}.stage .map{overflow:hidden}.zoom{position:absolute;right:8px;bottom:8px;display:flex;gap:6px}.zoom button[hidden]{display:none}
      .zoom button{display:grid;place-items:center;width:36px;height:36px;padding:0;border:1px solid color-mix(in srgb,var(--edge) 45%,transparent);border-radius:9px;background:color-mix(in srgb,var(--bg,var(--card-background-color,#fff)) 82%,transparent);color:var(--fg);cursor:pointer;--mdc-icon-size:20px}.zoom button:focus-visible{outline:2px solid var(--fg);outline-offset:1px}
      .map button:hover{background:color-mix(in srgb,var(--fg) 9%,transparent)}.map button:focus-visible,.room button:focus-visible{outline:2px solid var(--fg);outline-offset:1px}
      .room{display:flex;flex-wrap:wrap;justify-content:center;gap:2px 6px;padding:4px 0}.room:empty{display:none}
      .room button{display:flex;align-items:center;gap:5px;font:inherit;font-size:14px;color:var(--fg);background:none;border:0;border-radius:8px;padding:4px 6px;cursor:pointer;font-variant-numeric:tabular-nums}
      .room .target{margin-left:-14px}
      .room ha-icon{--mdc-icon-size:18px;color:var(--soft)}
      details{margin-top:8px;border-top:1px solid color-mix(in srgb,var(--edge) 35%,transparent);font-size:13px}
      details[hidden]{display:none}summary{cursor:pointer;padding:9px 2px;font-weight:600}
      .list{max-height:260px;overflow:auto}.list div{display:flex;gap:10px;padding:5px 2px;border-top:1px solid color-mix(in srgb,var(--edge) 22%,transparent)}
      .list time{color:var(--soft);font-variant-numeric:tabular-nums}.list span{flex:1}.list .off{color:var(--soft)}
    </style><ha-card><div class="title"></div><div class="room"></div><div class="note" role="status"></div><div class="stage"><div class="map wait" data-wait="Načítám mapu z radaru…"></div><div class="zoom"></div></div>
      <details><summary>Historie příchodů a odchodů</summary><div class="list"></div></details></ha-card>`;
    this._frame = null;
    this._html = '';
    this.shadowRoot.querySelector('details').addEventListener('toggle', () => this._history());
    this._drag(this.shadowRoot.querySelector('.map'));
    this.shadowRoot.querySelector('.zoom').append(...[['back', 'mdi:backup-restore', 'Obnovit pohled', () => this._view3(this._home())], ['turn', 'mdi:minus', 'Oddálit', () => this._zoom(1 / 1.35)], ['turn', 'mdi:plus', 'Přiblížit', () => this._zoom(1.35)], ['wide', 'mdi:fullscreen', 'Celá obrazovka', () => this._full(!this._wide)]].map(([name, icon, title, run]) => {
      const b = document.createElement('button'), i = document.createElement('ha-icon');
      b.type = 'button'; b.className = name; b.title = title; b.setAttribute('aria-label', title); i.setAttribute('icon', icon); b.append(i);
      b.addEventListener('click', () => { run(); this._keep(); });
      return b;
    }));
    this._apply();
    if (this.isConnected) this._start();
  }
  set hass(hass) {
    // Po výpadku Home Assistanta je spojení nové, odběr se musí založit znovu
    const fresh = !this._hass || this._hass.connection !== hass.connection, old = this._hass?.states;
    this._hass = hass;
    if (this._config) this._look();
    // Home Assistant volá tohle při každé změně čehokoli; zajímají nás jen propojené entity
    if (this._scene && this._entities().some(e => old?.[e] !== hass.states[e])) { this._room(); this._send(); }
    if (fresh && this._config && this.isConnected) this._start();
  }
  connectedCallback() {
    this._hear ??= e => this._message(e);
    window.addEventListener('message', this._hear);
    this._size ??= () => this._send();
    window.addEventListener('resize', this._size);
    if (this._hass && this._config) this._start();
  }
  disconnectedCallback() {
    window.removeEventListener('message', this._hear);
    window.removeEventListener('resize', this._size);
    this._full(false);
    this._stop();
  }

  _get(name) { return this._config[name] ?? DEFAULTS[name]; }
  _apply() {
    if (this._scene) this._heading();
    this._look();
    if (this._scene && this._people) this._update();
    this._history();
  }
  // Místnost bez radaru: jen mapa a stav zařízení, bez osob a historie
  _guest() { return !!this._scene?.guest; }
  _heading() {
    this.shadowRoot.querySelector('.title').textContent = this._get('heading') ? this._config.title ?? this._scene?.title ?? '' : '';
  }
  // Vzhled: podle Home Assistanta, nebo pevně světlý či tmavý
  _look() {
    const mode = this._get('theme'), theme = mode === 'auto' ? (this._hass?.themes?.darkMode ? 'dark' : 'light') : mode, box = this.shadowRoot.querySelector('ha-card');
    box.classList.toggle('light', theme === 'light');
    box.classList.toggle('plain', this._get('background') === 'ha');
    if (this._frame) this._frame.style.colorScheme = theme;
    if (theme === this._theme) return;
    this._theme = theme;
    this._send();
  }
  _entities() {
    const { other = [], ...room } = this._scene?.room || {};
    return [...Object.values(this._scene?.links || {}), ...Object.values(this._scene?.show || {}).flatMap(s => s.extra || []), ...Object.values(room), ...other, ...Object.values(this._scene?.outside || {}), ...(this._get('dim') === 'sun' ? [SUN] : [])];
  }
  _value(s) { return !s || ['unavailable', 'unknown'].includes(s.state) ? '–' : this._hass.formatEntityState?.(s) ?? `${s.state} ${s.attributes.unit_of_measurement || ''}`.trim(); }
  _attribute(s, name) {
    const v = s.attributes[name];
    if (v === null || v === undefined || v === '') return '';
    return this._hass.formatEntityAttributeValue?.(s, name) ?? (typeof v === 'number' ? `${v} °C` : String(v));
  }
  // Text u kusu na mapě. Bez vlastního výběru jen to nejdůležitější podle druhu entity.
  _label(entity, show, s, level, on, id) {
    const domain = entity.split('.')[0], extra = (show?.extra || []).map(e => this._value(this._hass.states[e])), air = domain === 'climate' && this._cools(id, s);
    const what = show?.what || (air ? ['none'] : null) || [{ light: 'brightness', climate: 'target', water_heater: 'target', media_player: 'none', switch: 'none', input_boolean: 'none', remote: 'none', cover: 'position' }[domain] || (['window', 'door', 'garage_door', 'opening'].includes(s.attributes.device_class) ? 'none' : 'state')];
    const one = {
      // Klimatizace a tepelné čerpadlo ukazují stav kresbou. Slovem jen na přání v nastavení, a vypnuté nikdy.
      state: () => air ? this._doing(s) : this._value(s),
      brightness: () => on && (show?.what || level < .995) ? `${Math.max(1, Math.round(level * 100))} %` : '',
      target: () => s.state === 'off' ? '' : this._attribute(s, 'temperature'),
      current: () => this._attribute(s, 'current_temperature'),
      position: () => { const p = s.attributes.current_position; return Number.isFinite(p) && (show?.what || (p > 0 && p < 100)) ? `${p} %` : ''; },
      media_title: () => on ? this._attribute(s, 'media_title') : '',
    };
    const text = [...(what.includes('none') ? [] : what.map(w => one[w]?.() || '')), ...extra].filter(Boolean).join(' · ');
    return text.length > 42 ? text.slice(0, 41) + '…' : text;
  }
  // Zapnuto, hraje, topí
  _active(entity, s) {
    const domain = entity.split('.')[0], a = s.attributes;
    if (['unavailable', 'unknown'].includes(s.state)) return false;
    if (domain === 'media_player') return !['off', 'standby'].includes(s.state);
    if (domain === 'climate' && a.hvac_action) return ['heating', 'preheating'].includes(a.hvac_action);
    if (domain === 'climate') return ['heat', 'heat_cool', 'auto'].includes(s.state) && a.current_temperature < a.temperature;
    if (domain === 'water_heater') return s.state !== 'off' && a.current_temperature < a.temperature;
    if (domain === 'cover') return s.state !== 'closed';
    if (domain === 'vacuum') return ['cleaning', 'returning'].includes(s.state);
    if (domain === 'sensor' && ['open', 'opened', 'tilted', 'on'].includes(s.state.toLowerCase())) return true;
    if (domain === 'sensor') return a.unit_of_measurement === '%' && Number(s.state) > 0;   // otevření ventilu
    return s.state === 'on';
  }
  // Klimatizace nebo tepelné čerpadlo: podle nakresleného kusu, nebo podle toho, že umí chladit
  _cools(id, s) {
    const plan = this._scene.plan;
    if (this._airs?.plan !== plan) this._airs = { plan, ids: new Set([...plan.matchAll(/^I,(\d+),.*\n(?:[CXE],.*\n)*U,0,0,0,0,(?:ac|heatpump|heatpumpin)$/gm)].map(m => m[1])) };
    return this._airs.ids.has(String(id)) || (s.attributes.hvac_modes || [s.state]).some(m => ['cool', 'heat_cool', 'dry'].includes(m));
  }
  // Co právě dělá. Když to zařízení samo nehlásí (hvac_action), platí zvolený režim. Čidlo u stropu ukazuje víc,
  // než je v místnosti, proto se za hotovo počítá až o 3 stupně přes cíl.
  _air(s) {
    const { hvac_action: act, temperature: want, current_temperature: now } = s.attributes;
    if (['off', 'unavailable', 'unknown'].includes(s.state)) return 'idle';
    if (act) return { cooling: 'cool', heating: 'heat', preheating: 'heat', defrosting: 'heat', drying: 'dry', fan: 'fan' }[act] || 'idle';
    const gap = Number.isFinite(want) && Number.isFinite(now) ? now - want : 0;
    if (s.state === 'cool' && gap < -3 || s.state === 'heat' && gap > 3) return 'idle';
    if (['cool', 'heat', 'dry'].includes(s.state)) return s.state;
    if (['heat_cool', 'auto'].includes(s.state) && Math.abs(gap) > .4) return gap > 0 ? 'cool' : 'heat';
    return s.state === 'fan_only' ? 'fan' : 'idle';
  }
  _doing(s) {
    if (['unavailable', 'unknown'].includes(s.state)) return 'Nedostupné';
    if (s.state === 'off') return '';
    if (s.attributes.hvac_action === 'defrosting') return 'Odmrazuje';
    return { cool: 'Chladí', heat: 'Topí', dry: 'Odvlhčuje', fan: 'Větrá', idle: 'V klidu' }[this._air(s)];
  }
  // Stav propojených kusů pro mapu
  // Slunce po celých stupních, ať se mapa zbytečně nepřekresluje
  _outside() {
    const { sun, weather } = this._scene.outside || {}, e = Number(this._hass?.states[sun]?.attributes.elevation ?? NaN), w = this._hass?.states[weather]?.state;
    if (!sun && !weather) return null;
    return { sun: Number.isFinite(e) ? Math.round(Math.min(20, Math.max(-14, e))) : null, weather: w && !['unavailable', 'unknown'].includes(w) ? w : null };
  }
  _devices() {
    const out = {};
    for (const [id, entity] of Object.entries(this._scene.links || {})) {
      const s = this._hass?.states[entity];
      if (!s) continue;
      const on = this._active(entity, s), { brightness, rgb_color: rgb } = s.attributes, show = this._scene.show?.[id];
      const level = on && brightness > 0 ? brightness / 255 : 1;
      out[id] = { on, level, tv: entity.startsWith('media_player.') && ['paused', 'idle'].includes(s.state) ? 'still' : 'play', label: this._label(entity, show, s, level, on, id), auto: !show, ok: !['unavailable', 'unknown'].includes(s.state) };
      const power = { W: 1, kW: 1000 }[s.attributes.unit_of_measurement];
      if (power) out[id].watts = Number(s.state) * power || 0;
      if (entity.startsWith('climate.')) out[id].mode = this._air(s);
      if (entity.startsWith('cover.')) {
        const { current_position: p, current_tilt_position: t } = s.attributes;
        out[id].pos = ['unavailable', 'unknown'].includes(s.state) ? null : Number.isFinite(p) ? p : on ? 100 : 0;
        out[id].tilt = Number.isFinite(t) ? t : 0;
      }
      if (on && Array.isArray(rgb) && rgb.length === 3) out[id].rgb = rgb.map(v => Math.round(Number(v) || 0));
    }
    return out;
  }
  // 3D: tažením do stran se místnost otáčí, dvojí klepnutí mimo prvky pohled srovná. Natočení si pamatuje prohlížeč.
  _drag(map) {
    let from = null, turned = false;
    const solid = () => this._get('solid') && this._solid, fingers = new Map();
    // Dva prsty: přiblížení a posun
    const pinch = () => { if (fingers.size !== 2 || !this._zooms) return null; const [a, b] = [...fingers.values()]; return { x: (a[0] + b[0]) / 2, y: (a[1] + b[1]) / 2, d: Math.max(20, Math.hypot(a[0] - b[0], a[1] - b[1])) }; };
    map.addEventListener('touchmove', e => { if (solid() && this._zooms && e.touches.length > 1) e.preventDefault(); }, { passive: false });
    map.addEventListener('wheel', e => {
      if (!solid() || !this._zooms || !e.ctrlKey) return;
      e.preventDefault();
      this._zoom(Math.exp(-Math.min(100, Math.max(-100, e.deltaY)) * .0025), ...this._at(e.clientX, e.clientY));
      this._keep();
    }, { passive: false });
    map.addEventListener('pointerdown', e => {
      if (!solid() || e.button) return;
      fingers.set(e.pointerId, [e.clientX, e.clientY]);
      if (fingers.size > 1) { from = null; turned = true; for (const id of fingers.keys()) map.setPointerCapture(id); }   // i prst na světle, ať se neotevřou jeho podrobnosti
    }, true);
    map.addEventListener('pointerdown', e => { if (fingers.size > 1) return; turned = false; from = solid() && !e.button ? { x: e.clientX, y: e.clientY, pan: e.shiftKey && this._zooms, yaw: this._turn?.yaw ?? this._yaw ?? 0, pitch: this._turn?.pitch ?? 48 } : null; });
    map.addEventListener('pointermove', e => {
      const held = fingers.get(e.pointerId), was = pinch();
      if (held) fingers.set(e.pointerId, [e.clientX, e.clientY]);
      if (held && was) {
        const now = pinch(), box = map.getBoundingClientRect();
        this._zoom(now.d / was.d, ...this._at(now.x, now.y));
        return void this._pan((now.x - was.x) / box.width, (now.y - was.y) / box.height);
      }
      if (!from) return;
      if (from.pan && held) { const box = map.getBoundingClientRect(); turned = true; map.setPointerCapture(e.pointerId); return void this._pan((e.clientX - held[0]) / box.width, (e.clientY - held[1]) / box.height); }
      const dx = e.clientX - from.x, dy = e.clientY - from.y;
      if (!turned) {
        if (Math.hypot(dx, dy) < 8) return;
        turned = true;
        map.setPointerCapture(e.pointerId);   // tlačítko pod prstem tím ztratí podržení i klepnutí
      }
      const yaw = ((from.yaw - dx * .4 + 180) % 360 + 360) % 360 - 180;
      this._view3({ ...this._turn, yaw: Math.round(yaw * 2) / 2, pitch: e.pointerType === 'touch' ? from.pitch : Math.round(Math.min(80, Math.max(28, from.pitch + dy * .25))) });
    });
    // Klepnutí, které tažení ukončí, nic nepřepne; to další už ano
    const end = e => { const two = fingers.size > 1; fingers.delete(e.pointerId); if ((from || two) && turned) { this._keep(); setTimeout(() => { turned = false; }, 60); } from = null; };
    map.addEventListener('pointerup', end);
    map.addEventListener('pointercancel', end);
    map.addEventListener('click', e => { if (turned) { turned = false; e.stopPropagation(); e.preventDefault(); } }, true);
    map.addEventListener('dblclick', e => { if (solid() && !e.target.closest('button')) { this._view3(this._home()); this._keep(); } });
  }
  // Místo na mapě od jejího středu, v dílech šířky a výšky; přiblížení počítá stejně i stránka radaru
  _at(x, y) { const box = this.shadowRoot.querySelector('.map').getBoundingClientRect(); return [(x - box.left) / box.width - .5, (y - box.top) / box.height - .5]; }
  _zoom(much, x = 0, y = 0) {
    const t = this._turn || { yaw: this._yaw ?? 0, pitch: 48 }, a = t.zoom || 1, z = Math.min(5, Math.max(1, a * much));
    this._turn = { yaw: t.yaw, pitch: t.pitch, zoom: z, x: x - (x - (t.x || 0)) * z / a, y: y - (y - (t.y || 0)) * z / a };
    this._pan(0, 0);
  }
  _pan(x, y) {
    const t = this._turn, z = t?.zoom || 1, most = (z - 1) / 2, fit = v => Math.min(most, Math.max(-most, v));
    if (!t) return;
    this._view3(z < 1.02 ? { yaw: t.yaw, pitch: t.pitch } : { ...t, x: fit((t.x || 0) + x), y: fit((t.y || 0) + y) });
  }
  // Výchozí pohled z nastavení karty, jinak ten z radaru; bez obou se místnost natočí sama
  _home() {
    const own = this._config.view, ok = n => Number.isFinite(n);
    const v = own && ok(own.yaw) && ok(own.pitch) ? own : this._sight;
    if (!v || !ok(v.yaw) || !ok(v.pitch)) return null;
    const zoom = ok(v.zoom) ? Math.min(5, Math.max(1, v.zoom)) : 1, most = (zoom - 1) / 2, fit = n => ok(n) ? Math.min(most, Math.max(-most, n)) : 0;
    return { yaw: v.yaw, pitch: Math.min(80, Math.max(28, v.pitch)), ...(zoom > 1 ? { zoom, x: fit(v.x), y: fit(v.y) } : {}) };
  }
  // Celá obrazovka. Karta se přesune do horní vrstvy, mapa se nenačítá znovu. Kde to jde, schová se i lišta prohlížeče.
  _full(on) {
    const box = this.shadowRoot?.querySelector('ha-card');
    if (!box || !!this._wide === on) return;
    this._wide = on;
    box.classList.toggle('full', on);
    const doc = document.documentElement;
    if (on) {
      if (box.showPopover) try { box.setAttribute('popover', 'manual'); box.showPopover(); } catch (_) { box.removeAttribute('popover'); }
      this._esc = e => { if (e.key === 'Escape') this._full(false); };
      this._left = () => { if (!document.fullscreenElement) this._full(false); };
      window.addEventListener('keydown', this._esc);
      if (!document.fullscreenElement && doc.requestFullscreen) Promise.resolve(doc.requestFullscreen()).then(() => {
        if (!this._wide) return void document.exitFullscreen().catch(() => {});   // mezitím zavřeno
        this._own = true;
        document.addEventListener('fullscreenchange', this._left);
      }).catch(() => { /* aplikace to nedovolí, karta je i tak přes celé okno */ });
    } else {
      window.removeEventListener('keydown', this._esc);
      document.removeEventListener('fullscreenchange', this._left);
      if (box.hasAttribute('popover')) { try { box.hidePopover(); } catch (_) { /* už zavřené */ } box.removeAttribute('popover'); }
      if (this._own && document.fullscreenElement) document.exitFullscreen().catch(() => {});
      this._own = false;
    }
    const b = box.querySelector('.wide'), title = on ? 'Zavřít celou obrazovku' : 'Celá obrazovka';
    b.title = title; b.setAttribute('aria-label', title); b.firstChild.setAttribute('icon', on ? 'mdi:fullscreen-exit' : 'mdi:fullscreen');
    this._send();
  }
  _view3(turn) { this._turn = turn; if (this._radar) VIEWS.set(this._radar, turn); this._tools(); this._frame?.contentWindow?.postMessage({ umbrela: true, turn }, '*'); }
  _tools() {
    const box = this.shadowRoot.querySelector('.zoom');
    const turns = this._get('solid') && this._solid && this._zooms;
    for (const b of box.querySelectorAll('.turn')) b.hidden = !turns;
    box.querySelector('.back').hidden = !turns || JSON.stringify(this._turn || null) === JSON.stringify(this._home());
  }
  _keep() {
    try { const key = `nexysUmbrelaTurn.${this._radar}`; if (this._turn) localStorage.setItem(key, JSON.stringify(this._turn)); else localStorage.removeItem(key); } catch (_) { /* bez paměti */ }
  }
  _more(entityId) { this._full(false); this.dispatchEvent(new CustomEvent('hass-more-info', { detail: { entityId }, bubbles: true, composed: true })); }
  // Hodnoty místnosti nad mapou, jen informace
  _room() {
    const box = this.shadowRoot.querySelector('.room'), { other = [], ...main } = this._scene?.room || {};
    const ICON = { temperature: 'mdi:thermometer', humidity: 'mdi:water-percent', illuminance: 'mdi:brightness-5', carbon_dioxide: 'mdi:molecule-co2' };
    const rows = this._get('climate') ? [...Object.keys(ICON).filter(k => main[k]).map(k => [main[k], ICON[k], '']), ...other.map(e => [e, null, 'name'])] : [];
    // Nastavená teplota hned za naměřenou: 22,4 °C → 23 °C
    if (main.climate && this._get('climate')) rows.splice(main.temperature ? 1 : 0, 0, [main.climate, main.temperature ? '' : ICON.temperature, main.temperature ? 'target' : 'both']);
    const key = JSON.stringify(rows);
    if (box.dataset.key !== key) {
      box.dataset.key = key;
      box.replaceChildren(...rows.map(([entity, icon, kind]) => {
        const b = document.createElement('button'), i = document.createElement('ha-icon');
        b.type = 'button';
        i.icon = icon || this._hass?.states[entity]?.attributes.icon || 'mdi:gauge';
        if (icon !== '') b.append(i);
        b.append(document.createElement('span'));
        if (kind === 'target') b.className = 'target';
        b.addEventListener('click', () => this._more(entity));
        return b;
      }));
    }
    rows.forEach(([entity, , kind], n) => {
      const s = this._hass?.states[entity], b = box.children[n], name = s?.attributes.friendly_name || entity;
      let value = this._value(s);
      if (s && (kind === 'target' || kind === 'both') && value !== '–') {
        const now = kind === 'both' ? this._attribute(s, 'current_temperature') : '', want = (s.state !== 'off' && this._attribute(s, 'temperature')) || value;
        value = `${now}${now ? ' ' : ''}→ ${want}`;
      }
      b.lastChild.textContent = kind === 'name' ? `${name}: ${value}` : value;
      b.title = name;
      b.setAttribute('aria-label', `${name}: ${value}`);
    });
  }
  // Klepnutí vždy jen otevře podrobnosti, z mapy se nic nepřepíná
  _spots(list = this._places || []) {
    this._places = list;
    const map = this.shadowRoot.querySelector('.map'), links = this._scene?.links || {}, have = new Map([...map.querySelectorAll('button')].map(b => [b.dataset.id, b]));
    // Větší dole, aby malé světlo nad televizí šlo trefit
    for (const [n, [id, x, y, w, h]] of [...list].sort((a, b) => b[3] * b[4] - a[3] * a[4]).entries()) {
      const entity = links[id], s = this._hass?.states[entity];
      if (!s) continue;
      let b = have.get(String(id));
      have.delete(String(id));
      if (!b) {
        b = document.createElement('button');
        b.type = 'button';
        b.dataset.id = id;
        b.addEventListener('contextmenu', e => { e.preventDefault(); this._more(b.dataset.entity); });
        b.addEventListener('click', () => this._more(b.dataset.entity));
        map.append(b);
      }
      const W = Math.max(36, w), H = Math.max(36, h);
      Object.assign(b.style, { left: `${x + (w - W) / 2}px`, top: `${y + (h - H) / 2}px`, width: `${W}px`, height: `${H}px`, zIndex: n + 1 });
      b.dataset.entity = entity;
      b.title = s.attributes.friendly_name || entity;
      b.setAttribute('aria-label', b.title);
    }
    for (const b of have.values()) b.remove();
  }
  async _history() {
    clearTimeout(this._later);
    const box = this.shadowRoot.querySelector('details'), list = box.querySelector('.list'), run = this._run;
    if (!box.open || box.hidden || !this._radar || !this.isConnected) return;
    try {
      const rows = await this._hass.callWS({ type: 'nexys_umbrela/history', radar: this._radar });
      if (run !== this._run) return;
      this._rows = rows;
      this._passed();
      const gates = rows.filter(r => r.length > 5).map(r => [r[4], r[5]]);
      if (gates.length) this._frame?.contentWindow?.postMessage({ umbrela: true, gates }, '*');
    } catch (_) {
      if (run !== this._run) return;
      list.replaceChildren(row(cell('span', 'Historii se nepodařilo načíst.')));
    }
    this._later = setTimeout(() => this._history(), 5000);
  }
  _passed() {
    const list = this.shadowRoot.querySelector('details .list'), today = new Date().toDateString();
    list.replaceChildren(...(this._rows || []).map(([at, num, count, why, x, y]) => {
      const t = new Date(at * 1000), day = t.toDateString() === today ? '' : t.toLocaleDateString('cs-CZ', { day: 'numeric', month: 'numeric' }) + ' ';
      const gate = x === undefined ? '' : this._gates?.get(`${x},${y}`), what = cell('span', gate ? why.replace(/ dveřmi$/, '') + ': ' : why);
      if (gate) what.append(cell('strong', gate));
      const r = row(cell('time', day + t.toLocaleTimeString('cs-CZ')), what, cell('b', count));
      r.lastChild.title = 'Počet osob potom';
      if (num < 0) r.className = 'off';
      return r;
    }));
    if (!this._rows?.length) list.replaceChildren(row(cell('span', 'Zatím žádný příchod ani odchod.')));
  }
  // Stránka radaru v odděleném rámu
  _show(html) {
    if (html === this._html && this._frame) return;
    this._html = html;
    this._frame?.remove();
    this._frame = null;
    if (!html.includes(ONLY_MAP) || !html.includes('<head>')) return void this._note('Radar má starší program, který mapu do Home Assistantu neumí. Nahraj do něj novější.');
    const frame = document.createElement('iframe');
    frame.setAttribute('sandbox', 'allow-scripts');
    frame.title = 'Mapa místnosti s polohou osob';
    frame.srcdoc = html.replace(ONLY_MAP, 'true').replace('<head>', () => `<head><script>(${inPage})(${JSON.stringify(this._theme)})</script><style>#zoom3,body.only main>:not(.layout),.no-counts .summary{display:none!important}.see-through body.only,.see-through .panel,.see-through:not(.tinted) .canvas-wrap{background:none!important}</style>`);
    frame.style.colorScheme = this._theme;
    this._frame = frame;
    this._tall = 0;
    const map = this.shadowRoot.querySelector('.map');
    if (map.classList.contains('wait') && map.style.height) frame.style.height = map.style.height;
    map.append(frame);
  }
  _message(e) {
    if (!this._frame || e.source !== this._frame.contentWindow || !e.data?.umbrela) return;
    if (e.data.hello) {
      this._solid = e.data.solid === true;
      this._zooms = e.data.zooms === true;
      try { const t = JSON.parse(localStorage.getItem(`nexysUmbrelaTurn.${this._radar}`)); this._turn = Number.isFinite(t?.yaw) && Number.isFinite(t?.pitch) ? t : null; } catch (_) { this._turn = null; }
      this._send();
      if (this._home()) this._turn = this._home();   // vlastní výchozí pohled má přednost před naposledy otočeným
      if (this._turn) this._view3(this._turn);
      if (this._scene && this._people) this._update();
    }
    if (Array.isArray(e.data.gates)) {
      const names = new Map(e.data.gates.filter(g => Array.isArray(g) && typeof g[1] === 'string')), old = this._gates;
      if (names.size !== old?.size || [...names].some(([k, v]) => old.get(k) !== v)) { this._gates = names; this._passed(); }
    }
    if ('sight' in e.data) {
      const old = JSON.stringify(this._home());
      this._sight = e.data.sight && typeof e.data.sight === 'object' ? e.data.sight : null;
      if (JSON.stringify(this._home()) !== old) this._view3(this._home()); else this._tools();
    }
    if (Number.isFinite(e.data.yaw)) this._yaw = e.data.yaw;
    if (Array.isArray(e.data.spots)) this._spots(e.data.spots);
    if (e.data.height > 0) { this._tall = Math.min(4000, Math.ceil(Number(e.data.height))); this._settle(); }
  }
  // Tmavnutí mapy: false = nikdy, true = podle stropního světla, 0 až 1 = podle luxů nebo podle slunce.
  // Oko vnímá světlo po násobcích, proto logaritmus: plná tma je při padesátině zvolené hranice.
  _dim() {
    const mode = this._get('dim');
    if (mode === false || mode === 'off') return false;
    if (mode === 'sun') {
      // Slunce 8° nad obzorem je ještě den, 6° pod ním už tma
      const e = Number(this._hass?.states[SUN]?.attributes.elevation ?? NaN);
      return Number.isFinite(e) ? Math.round(10 * Math.min(1, Math.max(0, (8 - e) / 14))) / 10 : true;
    }
    if (mode !== 'lux') return true;
    const s = this._hass?.states[this._scene?.room?.illuminance], lux = s && s.state !== '' ? Number(s.state) : NaN;
    if (!Number.isFinite(lux)) return true;   // čidlo chybí nebo mlčí
    const full = Math.max(1, Number(this._get('dim_lux')) || DEFAULTS.dim_lux);
    return Math.round(10 * Math.min(1, Math.max(0, Math.log(full / Math.max(lux, .001)) / Math.log(50)))) / 10;
  }
  _send() {
    if (!this._frame?.contentWindow || !this._scene || !this._people) return;
    const view = {}, dot = this._config.dot, height = Math.min(100, Math.max(20, Number(this._get('height')) || DEFAULTS.height));
    for (const k of ['background', 'counts', 'furniture', 'names', 'access', 'zones', 'openings', 'ways', 'rooms', 'grid', 'sizes', 'sensor', 'trails', 'lights', 'solid', 'around']) view[k] = this._get(k);
    this.shadowRoot.querySelector('.map').classList.toggle('solid', !!(view.solid && this._solid));
    this._tools();
    view.dim = this._dim(); view.sun = this._get('dim') === 'sun';
    this._spots();
    if (Array.isArray(dot) && dot.length === 3) view.dot = '#' + dot.map(v => Math.min(255, Math.max(0, Math.round(Number(v) || 0))).toString(16).padStart(2, '0')).join('');
    this._frame.contentWindow.postMessage({ umbrela: true, scene: this._scene, people: this._people, devices: this._devices(), outside: this._outside(), theme: this._theme, view, max: this._wide ? this._room4() : Math.round(window.innerHeight * height / 100) }, '*');
  }
  // Kolik výšky zbývá mapě na celé obrazovce pod nadpisem a hodnotami
  _room4() {
    const box = this.shadowRoot.querySelector('ha-card'), css = getComputedStyle(box);
    return Math.max(200, Math.floor(window.innerHeight - parseFloat(css.paddingTop) - parseFloat(css.paddingBottom) - ['.title', '.room', '.note'].reduce((sum, q) => sum + box.querySelector(q).offsetHeight, 0) - 4));
  }
  _stop() {
    this._run = (this._run || 0) + 1;
    clearTimeout(this._retry);
    clearTimeout(this._later);
    if (this._unsub) { const u = this._unsub; this._unsub = null; Promise.resolve(u()).catch(() => {}); }
  }
  async _start() {
    this._stop();
    this._reserve();
    if (!this._hass) return;
    const run = this._run, again = text => {
      if (run !== this._run) return;
      this._stop();
      // Mapa zůstane, jen bez osob
      if (this._scene) { this._scene = { ...this._scene, online: false }; this._send(); }
      this._note(text);
      this._retry = setTimeout(() => this._start(), 5000);
    };
    try {
      let radar = this._config.radar;
      const list = await this._hass.callWS({ type: 'nexys_umbrela/list' });
      if (run !== this._run) return;
      if (!radar) radar = list[0]?.id;
      if (!radar) return again('V Home Assistantu zatím není přidaná žádná Umbrela.');
      if (!list.some(r => r.id === radar || r.ready === false && radar.startsWith(r.id))) return again('Tahle místnost v Home Assistantu není. Vyber v nastavení karty jinou, nebo ji na stránce radaru zaškrtni k zobrazení.');
      let boot;
      const page = async () => {
        try {
          const html = await this._hass.callWS({ type: 'nexys_umbrela/page', radar });
          if (run === this._run) this._show(html);
          if (run === this._run) this._wait('');
        } catch (_) {
          if (run !== this._run) return;
          this._wait('Radar odpovídá pomalu, mapu zkouším načíst znovu…');
          this._retry = setTimeout(page, 5000);
        }
      };
      const unsub = await this._hass.connection.subscribeMessage(m => {
        if (run !== this._run) return;
        if (m.moved) return void this._start();   // radar se přepnul do jiné místnosti, karta zůstává u své
        if (m.gone) return again('Radar není dostupný.');
        if (m.scene && this._frame && !!m.scene.guest !== !!this._scene?.guest) { const map = this.shadowRoot.querySelector('.map'); map.style.height = this._frame.offsetHeight + 'px'; map.classList.add('wait'); this._frame.remove(); this._frame = null; }
        if (m.scene) this._scene = m.scene;
        if (m.people) this._people = m.people;
        this._update();
        // Po restartu může mít radar novou verzi stránky
        if (this._scene.online && boot !== this._scene.boot) { boot = this._scene.boot; page(); }
      }, { type: 'nexys_umbrela/watch', radar });
      if (run !== this._run) return void unsub();
      this._unsub = unsub;
      this._radar = radar;
      this._history();
    } catch (err) { again(err?.code === 'not_ready' ? 'Radar není dostupný.' : 'Mapu se nepodařilo načíst, zkusím to znovu.'); }
  }
  // Velikost, jakou karta měla naposledy, si pamatuje každý prohlížeč. Místo si zabere hned, dashboard při načítání neposkočí.
  _sizeKey() {
    const look = ['solid', 'height', 'heading', 'title', 'counts', 'climate', 'history', 'sizes'].map(k => this._config[k] ?? DEFAULTS[k] ?? '').join('|');
    return `nexysUmbrelaSize.${this._config.radar || ''}.${look}`;
  }
  _reserve() {
    if (this._scene || !this.shadowRoot) return;
    const q = s => this.shadowRoot.querySelector(s), width = Math.round(q('ha-card').clientWidth);
    let all = {};
    try { all = JSON.parse(localStorage.getItem(this._sizeKey())) || {}; } catch (_) { /* bez paměti */ }
    const known = Object.keys(all).map(Number).sort((a, b) => Math.abs(a - width) - Math.abs(b - width))[0];
    // Poprvé jen odhad podle šířky karty
    const [map, title, room, history] = all[known] || [Math.min(window.innerHeight * (Number(this._get('height')) || DEFAULTS.height) / 100, (width || 400) * .9), 0, 0, 1];
    q('.map').style.height = Math.round(map) + 'px';
    for (const [name, size, show] of [['.title', title, 'block'], ['.room', room, 'flex']]) q(name).style.cssText = size ? `display:${show};box-sizing:border-box;min-height:${size}px` : '';
    q('details').hidden = !this._get('history') || !history;
  }
  // Mapa je nakreslená: platí skutečné rozměry a uloží se pro příště
  _settle() {
    clearTimeout(this._calm);
    this._calm = setTimeout(() => {
      if (!this._frame || !this._tall || !this._scene) return;
      const q = s => this.shadowRoot.querySelector(s), map = q('.map'), width = Math.round(q('ha-card').clientWidth);
      map.classList.remove('wait');
      map.style.height = '';
      this._frame.style.height = this._tall + 'px';
      if (this._wide || width < 100) return;
      try {
        const key = this._sizeKey(), all = JSON.parse(localStorage.getItem(key)) || {};
        delete all[width];
        const kept = Object.entries(all).slice(-7);
        localStorage.setItem(key, JSON.stringify({ ...Object.fromEntries(kept), [width]: [this._tall, q('.title').offsetHeight, q('.room').offsetHeight, this._guest() ? 0 : 1] }));
      } catch (_) { /* bez paměti */ }
    }, this.shadowRoot.querySelector('.map').classList.contains('wait') ? 60 : 0);
  }
  _wait(text) { this.shadowRoot.querySelector('.map').dataset.wait = text || 'Načítám mapu z radaru…'; }
  _note(text) { this.shadowRoot.querySelector('.note').textContent = text; }
  _update() {
    for (const q of ['.title', '.room']) this.shadowRoot.querySelector(q).style.cssText = '';
    this.shadowRoot.querySelector('details').hidden = !this._get('history') || this._guest();
    this._heading();
    this._room();
    this._note(!this._scene.online ? (this._guest() ? 'Umbrela není dostupná, mapa je z posledního načtení.' : 'Radar není dostupný.') : this._people.off ? 'Nábytek na mapě nesedí s radarem. Na stránce radaru ho znovu zkalibruj.' : this._get('solid') && this._solid === false ? '3D pohled umí radar až s programem 0.9.14.' : '');
    this._send();
  }
  getCardSize() { return 8; }
  getGridOptions() { return { columns: 12, min_columns: 6 }; }
  static async getStubConfig(hass) {
    try { return { radar: (await hass.callWS({ type: 'nexys_umbrela/list' }))[0]?.id }; } catch (_) { return {}; }
  }
  static getConfigElement() { return document.createElement('nexys-umbrela-card-editor'); }
}
// Nastavení karty
const LABELS = {
  radar: 'Místnost', title: 'Vlastní nadpis (nepovinný)', theme: 'Barvy', background: 'Pozadí karty', solid: '3D pohled', around: 'Jas okolí místnosti', dot: 'Barva osob a stop', height: 'Největší výška mapy (% obrazovky)',
  heading: 'Nadpis', counts: 'Počet osob', furniture: 'Nábytek', names: 'Popisky nábytku', access: 'Kudy se sedá a opěradla', zones: 'Zóny', openings: 'Dveře a okna', ways: 'Průchody do sousedních místností', rooms: 'Názvy sousedních místností', grid: 'Mřížka',
  sizes: 'Rozměry místnosti', sensor: 'Značka radaru', trails: 'Stopy pohybu', history: 'Historie příchodů a odchodů',
  lights: 'Stav světel, televize a dalších prvků', dim: 'Tmavnutí mapy', dim_lux: 'Úplně světlá mapa od', climate: 'Hodnoty místnosti',
};
const HELP = {
  around: 'Jak světlé je pozadí kolem místnosti, 50 je běžné. Ve světlém vzhledu samo ztmavne, když je v místnosti šero.',
  solid: 'Tažením do stran mapu otočíš, tlačítky, dvěma prsty nebo kolečkem s klávesou Ctrl přiblížíš, dvojím klepnutím na podlahu obnovíš původní pohled. Popisky, zóny i klepnutí na světla fungují stejně jako v pohledu shora.',
  rooms: 'Název dveří ze stránky radaru, vidět je u otevřených dveří a průchodů.',
  grid: 'Jen když je v radaru pro podlahu vybraná Mřížka 0,5 m.',
  dim_lux: 'Čím méně luxů, tím tmavší mapa. Čidlo vybereš v nastavení integrace v Hodnotách místnosti nad mapou, bez něj se mapa řídí stropním světlem.',
};
const pick = (...options) => ({ select: { mode: 'dropdown', options: options.map(([value, label]) => ({ value, label })) } });
const onOff = name => ({ name, selector: { boolean: {} } });
class NexysUmbrelaCardEditor extends HTMLElement {
  setConfig(config) { this._config = config; this._draw(); }
  set hass(hass) {
    this._hass = hass;
    if (!this._list) {
      this._list = [];
      hass.callWS({ type: 'nexys_umbrela/list' }).then(list => { this._list = list; this._draw(); }).catch(() => { this._list = null; });
    }
    if (this._form) this._form.hass = hass;
    else this._draw();
  }
  _draw() {
    if (!this._config || !this._hass) return;
    if (!this._form) {
      this._form = document.createElement('ha-form');
      this._form.computeLabel = f => LABELS[f.name] || f.title;
      this._form.computeHelper = f => HELP[f.name];
      this._form.addEventListener('value-changed', e => {
        e.stopPropagation();
        const config = { ...this._config, ...e.detail.value };
        if (!config.title) delete config.title;
        for (const k of Object.keys(DEFAULTS)) if (config[k] === DEFAULTS[k]) delete config[k];
        if (String(config.dot) === String(OWN_DOT)) delete config.dot;
        this.dispatchEvent(new CustomEvent('config-changed', { detail: { config }, bubbles: true, composed: true }));
      });
      this.append(this._form);
      // Výchozí pohled: natočit náhled (nebo kartu na ploše) a uložit
      const row = document.createElement('div'), text = document.createElement('div'), use = document.createElement('button'), drop = document.createElement('button');
      row.style.cssText = 'display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-top:16px';
      text.style.cssText = 'flex:1 1 100%;font-size:14px';
      for (const b of [use, drop]) { b.type = 'button'; b.style.cssText = 'font:inherit;font-size:14px;padding:8px 14px;border-radius:8px;border:1px solid var(--divider-color,#8888);background:none;color:var(--primary-text-color);cursor:pointer'; }
      use.textContent = 'Uložit současný pohled jako výchozí'; drop.textContent = 'Zrušit výchozí pohled';
      const save = view => { const config = { ...this._config }; if (view) config.view = view; else delete config.view; this._config = config; this._draw(); this.dispatchEvent(new CustomEvent('config-changed', { detail: { config }, bubbles: true, composed: true })); };
      use.addEventListener('click', () => {
        const t = VIEWS.get(this._config.radar || this._list?.[0]?.id), round = (n, k) => Math.round(n * k) / k;
        if (!t) { text.textContent = 'Nejdřív náhled karty natoč nebo přibliž, pak pohled ulož.'; return; }
        save({ yaw: t.yaw, pitch: t.pitch, ...(t.zoom > 1 ? { zoom: round(t.zoom, 100), x: round(t.x || 0, 1000), y: round(t.y || 0, 1000) } : {}) });
      });
      drop.addEventListener('click', () => save(null));
      row.append(text, use, drop); this._view = { row, text, drop }; this.append(row);
    }
    this._view.row.hidden = !this._config.solid; this._view.row.style.display = this._config.solid ? 'flex' : 'none';
    this._view.drop.hidden = !this._config.view;
    this._view.text.textContent = this._config.view ? 'Karta se otevírá ve tvém výchozím pohledu.' : 'Výchozí pohled: natoč a přibliž náhled karty a ulož ho. Karta se pak na všech zařízeních otevře takhle. Bez něj platí výchozí pohled místnosti ze stránky radaru.';
    this._form.hass = this._hass;
    const guest = !!(this._list || []).find(r => r.id === this._config.radar)?.guest, ours = n => !guest || !['counts', 'trails', 'history', 'access', 'sensor'].includes(n);
    this._form.schema = [
      { name: 'radar', selector: { select: { mode: 'dropdown', options: (this._list || []).map(r => ({ value: r.id, label: r.title })) } } },
      { name: 'title', selector: { text: {} } },
      { type: 'expandable', name: 'look', flatten: true, title: 'Vzhled', schema: [
        onOff('solid'),
        { name: 'theme', selector: pick(['auto', 'Podle Home Assistanta'], ['light', 'Světlé'], ['dark', 'Tmavé']) },
        { name: 'background', selector: pick(['radar', 'Jako na webu radaru'], ['ha', 'Jako ostatní karty v Home Assistantu']) },
        { name: 'around', selector: { number: { min: 0, max: 100, step: 5, mode: 'slider' } } },
        ...(guest ? [] : [{ name: 'dot', selector: { color_rgb: {} } }]),
        { name: 'height', selector: { number: { min: 20, max: 100, step: 5, mode: 'slider', unit_of_measurement: '%' } } },
      ] },
      { type: 'expandable', name: 'show', flatten: true, title: 'Zobrazit', schema: [
        { type: 'grid', name: '', schema: ['heading', 'counts', 'climate', 'lights', 'trails', 'history', 'furniture', 'names', 'access', 'openings', 'ways', 'rooms', 'grid', 'sizes', 'sensor'].filter(ours).map(onOff) },
        ...(guest ? [] : [{ name: 'zones', selector: pick(['all', 'Všechny'], ['on', 'Jen zapnuté'], ['none', 'Žádné']) }]),
        { name: 'dim', selector: pick(['lux', 'Podle čidla osvětlení (lx)'], ['sun', 'Podle denní doby'], ['light', 'Když je zhasnuté stropní světlo'], ['off', 'Nikdy']) },
        ...((this._config.dim ?? DEFAULTS.dim) === 'lux' ? [{ name: 'dim_lux', selector: { number: { min: 5, max: 1000, step: 5, mode: 'box', unit_of_measurement: 'lx' } } }] : []),
      ] },
    ];
    this._form.data = { ...DEFAULTS, dot: OWN_DOT, ...this._config, ...(typeof this._config.dim === 'boolean' ? { dim: this._config.dim ? 'light' : 'off' } : {}) };
  }
}
if (!customElements.get('nexys-umbrela-card')) {
  customElements.define('nexys-umbrela-card', NexysUmbrelaCard);
  customElements.define('nexys-umbrela-card-editor', NexysUmbrelaCardEditor);
}
window.customCards = window.customCards || [];
if (!window.customCards.some(c => c.type === 'nexys-umbrela-card')) window.customCards.push({ type: 'nexys-umbrela-card', name: 'NEXYS Umbrela', description: 'Živá mapa místnosti s polohou osob', preview: true });
