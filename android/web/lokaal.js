// Vervangt in de Android-app de pc-server: alles staat op de telefoon en wordt met de pc uitgewisseld als die bereikbaar is.
(() => {
  const app = window.PuzzelApp, echt = window.fetch.bind(window);
  let data = { wijzigingen: [], codes: [], eigen: [], extra: [], pc: {} }, catIds = null, catalogus = null, timer = 0, bezig = false;
  const ruw = app.laad();
  if (ruw) data = { ...data, ...JSON.parse(ruw) };
  const hex = n => [...crypto.getRandomValues(new Uint8Array(n))].map(b => b.toString(16).padStart(2, '0')).join('');
  const bewaar = () => { if (!app.bewaar(JSON.stringify(data))) throw new Error('Opslaan op de telefoon is mislukt.'); };

  function sommen() { const s = {}; for (const [, id, v] of data.wijzigingen) s[id] = (s[id] || 0) + v; return s; }
  function stand() {
    const s = sommen(), eigen = data.eigen.filter(e => s[e[0]] > 0).map(([id, titel, stuks, nr, jaar, delen]) => ({
      id, nl: titel, en: '', jaar, tekenaar: '', stuks, nrs: nr ? [nr] : [], eans: [], img: null, link: null,
      delen: JSON.parse(delen).map(t => ({ titel: t, stuks })), eigen: true }));
    const extra = data.extra.filter(r => r[2] === 1 && !catIds.has(r[0])).map(r => ({ ...JSON.parse(r[1]), extra: true }));
    const bekend = id => catIds.has(id) || eigen.some(e => e.id === id) || extra.some(e => e.id === id);
    return { bezit: Object.fromEntries(Object.entries(s).filter(([id, n]) => n > 0 && bekend(id))),
      codes: Object.fromEntries(data.codes.filter(c => bekend(c[1])).map(c => [c[0], c[1]])), eigen, extra, overgeslagen: data.extra.filter(r => r[2] === 0).map(r => r[0]) };
  }
  function tel(id, verschil) {
    const nu = sommen()[id] || 0, nieuw = Math.max(0, Math.max(0, nu) + verschil);
    if (nieuw !== nu) data.wijzigingen.push([hex(16), id, nieuw - nu]);
  }
  // Zelfde regels als schoon, zet_extra en voeg_eigen_samen op de pc.
  function schoon(p) {
    const t = (o, k, n = 200) => String(o[k] || '').trim().slice(0, n), id = t(p, 'id', 40), adres = (k, b) => t(p, k, 500).startsWith(b) ? t(p, k, 500) : null;
    if (!/^j\d{5,12}$/.test(id) || !t(p, 'nl')) throw new Error('Ongeldige gegevens.');
    return { id, nl: t(p, 'nl'), en: '', jaar: t(p, 'jaar', 4), tekenaar: '', stuks: t(p, 'stuks', 60), nrs: [id.slice(1)],
      eans: (p.eans || []).slice(0, 3).filter(e => Scanner.geldig(String(e[0]))).map(e => [String(e[0]), 'jumbo']),
      img: adres('img', 'https://cdn.shopify.com/'), link: adres('link', 'https://jumboplay.com/'),
      delen: (p.delen || []).slice(0, 12).map(x => ({ titel: t(x, 'titel'), stuks: t(x, 'stuks', 60) })) };
  }
  function zetExtra(p, status) {
    p = schoon(p); const oud = data.extra.find(r => r[0] === p.id);
    if (!oud) data.extra.push([p.id, JSON.stringify(p), status ? 1 : 0]);
    else if (status && !oud[2]) { oud[1] = JSON.stringify(p); oud[2] = 1; }
    return p.id;
  }
  function voegEigenSamen(eigen, id) {
    const n = sommen()[eigen] || 0, basis = (eigen.slice(1) + id.slice(1)).padEnd(31, '0');
    if (n <= 0 || !/^e[0-9a-f]{12}$/.test(eigen) || data.wijzigingen.some(w => w[0] === basis + '1')) return;
    data.wijzigingen.push([basis + '1', id, n], [basis + '2', eigen, -n]);
    data.codes = data.codes.map(c => c[1] === eigen ? [c[0], id, Date.now()] : c);
  }
  function wijzig(pad, d) {
    if (pad === '/api/nieuw') {
      const nieuw = zetExtra(d.puzzel, d.toevoegen === true);
      if (d.toevoegen === true && d.eigen) voegEigenSamen(String(d.eigen), nieuw);
      return nieuw;
    }
    let id = String(d.id || '');
    const ean = String(d.ean || '').trim();
    if (ean && !Scanner.geldig(ean)) throw new Error('Deze barcode klopt niet.');
    if (pad === '/api/eigen') {
      const v = (k, n) => String(d[k] || '').trim().slice(0, n), titel = v('titel', 200);
      if (!titel) throw new Error('Vul een titel in.');
      id = 'e' + hex(6);
      const delen = String(d.delen || '').split(/\r?\n/).map(t => t.trim().slice(0, 200)).filter(Boolean).slice(0, 12);
      data.eigen.push([id, titel, v('stuks', 60), v('nr', 60), v('jaar', 60), JSON.stringify(delen)]);
      tel(id, 1);
    } else if (!catIds.has(id) && !data.eigen.some(e => e[0] === id) && !data.extra.some(r => r[0] === id && r[2] === 1)) throw new Error('Deze puzzel bestaat niet.');
    if (pad === '/api/aantal') tel(id, d.verschil === 1 ? 1 : -1);
    if (ean) data.codes = [...data.codes.filter(c => c[0] !== ean), [ean, id, Date.now()]];
    return id;
  }
  // Zelfde regels als op de pc: nieuwe nummers erbij, en bij barcodes wint de laatste koppeling.
  function voegSamen(d) {
    for (const t of ['wijzigingen', 'eigen']) {
      const heb = new Set(data[t].map(r => r[0]));
      data[t].push(...d[t].filter(r => !heb.has(r[0])));
    }
    for (const r of d.extra || []) zetExtra(JSON.parse(r[1]), r[2]); // een pc van voor versie 1.3 stuurt dit niet mee
    const c = new Map(data.codes.map(r => [r[0], r]));
    for (const r of d.codes) { const o = c.get(r[0]); if (!o || r[2] > o[2] || (r[2] === o[2] && r[1] > o[1])) c.set(r[0], r); }
    data.codes = [...c.values()];
  }

  const antwoord = (status, j) => new Response(JSON.stringify(j), { status, headers: { 'Content-Type': 'application/json' } });
  window.fetch = async (pad, opt = {}) => {
    if (typeof pad !== 'string' || !pad.startsWith('/api/')) return echt(pad, opt);
    if (pad === '/api/catalogus') {
      catalogus = await (await echt('/catalogus.json')).json(); catIds = new Set(catalogus.puzzels.map(p => p.id));
      return antwoord(200, catalogus);
    }
    if (pad === '/api/stand') return antwoord(200, stand());
    if (opt.method !== 'POST') return antwoord(404, { fout: 'Niet gevonden' });
    const terug = JSON.stringify(data);
    try {
      const id = wijzig(pad, JSON.parse(opt.body)); bewaar();
      clearTimeout(timer); timer = setTimeout(() => bijwerken(false), 1500);
      return antwoord(200, { id, ...stand() });
    } catch (e) { data = JSON.parse(terug); return antwoord(400, { fout: e.message }); }
  };

  // Bijwerken met de pc
  const wacht = {};
  window.PuzzelAntwoord = (nr, status, tekst) => { wacht[nr]?.({ status, tekst }); delete wacht[nr]; };
  const vraag = (soort, body) => new Promise(ok => { const nr = hex(8); wacht[nr] = ok; app.verstuur(nr, soort, data.pc.adres, data.pc.bewijs || '', body); });
  async function bijwerken(tonen, code) {
    const zeg = t => { const m = document.querySelector('#pcmelding'); if (m) m.textContent = t; };
    if (!data.pc.adres || bezig) return;
    bezig = true;
    try {
      if (code) {
        const r = await vraag('koppelen', code);
        if (r.status === 429) return zeg('Te vaak een verkeerde code. Probeer het over 10 minuten opnieuw.');
        if (r.status === 403) return zeg('Deze code klopt niet. Kijk op de pc bij Telefoon koppelen.');
        if (r.status !== 303) return zeg(r.tekst || 'De pc is niet bereikbaar. Staat Puzzelkast daar aan met "Start met telefoon", en zit je op dezelfde wifi?');
        data.pc.bewijs = r.tekst; bewaar();
      }
      if (!data.pc.bewijs) return zeg('Vul de code in die op de pc staat bij Telefoon koppelen.');
      const r = await vraag('bijwerken', JSON.stringify({ wijzigingen: data.wijzigingen, codes: data.codes, eigen: data.eigen, extra: data.extra }));
      if (r.status === 403) return zeg('De pc herkent deze telefoon niet meer. Vul de code opnieuw in.');
      if (r.status !== 200) return zeg(r.tekst || 'De pc is niet bereikbaar. Je wijzigingen blijven op je telefoon staan en gaan later mee.');
      voegSamen(JSON.parse(r.tekst)); data.pc.laatst = Date.now(); bewaar();
      await ververs(); toonStatus(); zeg('Bijgewerkt. Je telefoon en je pc zijn nu gelijk.');
    } catch (e) { zeg('Bijwerken is mislukt: ' + e.message); }
    finally { bezig = false; }
  }
  const tijd = t => new Date(t).toLocaleString('nl-NL', { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' });
  function toonStatus() { document.querySelector('#pclaatst').textContent = data.pc.laatst ? 'Laatst bijgewerkt: ' + tijd(data.pc.laatst) : 'Nog niet met je pc verbonden.'; }

  addEventListener('DOMContentLoaded', () => {
    const knop = document.querySelector('#telefoon'), venster = document.querySelector('#telefoonvenster');
    knop.textContent = 'Bijwerken met pc'; knop.hidden = false;
    document.querySelector('#telefoontitel').textContent = 'Bijwerken met je pc';
    document.querySelector('#telefoontekst').innerHTML = `<p>Open Puzzelkast op de pc en klik daar in het menu op Telefoon koppelen. Zet je telefoon op dezelfde wifi.</p>
      <form id="pcform"><label>Adres van de pc <input id="pcadres" inputmode="url" autocapitalize="off" autocomplete="off" placeholder="192.168.1.20:8791"></label>
      <label>Code (alleen de eerste keer) <input id="pccode" inputmode="numeric" maxlength="6" autocomplete="off"></label>
      <button class="hoofd">Nu bijwerken</button></form><p id="pcmelding" role="status"></p><p id="pclaatst" class="leeg"></p>`;
    knop.onclick = () => { document.querySelector('#pcadres').value = (data.pc.adres || '').replace('http://', ''); document.querySelector('#pccode').value = ''; document.querySelector('#pcmelding').textContent = ''; toonStatus(); venster.showModal(); };
    document.querySelector('#pcform').onsubmit = e => {
      e.preventDefault();
      const m = document.querySelector('#pcadres').value.trim().match(/^(?:http:\/\/)?([\w.-]+)(?::(\d{1,5}))?\/?$/), code = document.querySelector('#pccode').value.trim();
      if (!m) { document.querySelector('#pcmelding').textContent = 'Dit adres klopt niet. Neem het over van het scherm van de pc.'; return; }
      const adres = `http://${m[1]}:${m[2] || 8791}`;
      // De koppeling hoort bij de pc, niet bij het adres: dat kan thuis veranderen.
      data.pc.adres = adres; bewaar();
      document.querySelector('#pcmelding').textContent = 'Bezig met bijwerken…';
      bijwerken(true, code);
    };
    document.querySelector('#export').onclick = () => {
      const s = stand(), v = t => '"' + String(/^[=+\-@]/.test(t) ? "'" + t : t).replace(/"/g, '""') + '"';
      const rij = catalogus.puzzels.concat(s.extra, s.eigen).filter(p => s.bezit[p.id]).sort((a, b) => a.nl.localeCompare(b.nl, 'nl'))
        .map(p => [p.nl, p.stuks, p.jaar, p.nrs.join(', '), p.delen.map(d => d.titel).join(' | '), s.bezit[p.id]].map(v).join(';'));
      app.exporteer('\ufeff' + ['Titel;Stukjes;Jaar;Doosnummer;Inhoud combidoos;Aantal dozen', ...rij].join('\r\n') + '\r\n');
    };
    setTimeout(() => bijwerken(false), 2000);
  });
  document.addEventListener('visibilitychange', () => { if (!document.hidden) setTimeout(() => bijwerken(false), 500); });
  window.PuzzelTerug = () => { const d = document.querySelector('dialog[open]'); if (d) d.close(); return !!d; };
})();
