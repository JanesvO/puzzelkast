// Leest EAN-13-barcodes uit een foto of camerabeeld, zonder externe bibliotheek.
(() => {
  const L = ['3211', '2221', '2122', '1411', '1132', '1231', '1114', '1312', '1213', '3112'].map(p => [...p].map(Number));
  const G = L.map(p => [...p].reverse());
  const PARITEIT = ['LLLLLL', 'LLGLGG', 'LLGGLG', 'LLGGGL', 'LGLLGG', 'LGGLLG', 'LGGGLL', 'LGLGLG', 'LGLGGL', 'LGGLGL'];

  const geldig = c => /^\d{13}$/.test(c) && [...c].reduce((s, x, i) => s + x * (i % 2 ? 3 : 1), 0) % 10 === 0;

  function cijfer(runs, i, metG) {
    const totaal = runs[i] + runs[i + 1] + runs[i + 2] + runs[i + 3];
    let best = null, fout = 1.9, tweede = 9;
    for (const [soort, tabel] of metG ? [['L', L], ['G', G]] : [['L', L]]) {
      tabel.forEach((p, n) => {
        let f = 0;
        for (let k = 0; k < 4; k++) f += Math.abs(runs[i + k] / totaal * 7 - p[k]);
        if (f < fout) { tweede = fout; fout = f; best = { n, soort }; } else if (f < tweede) tweede = f;
      });
    }
    return best && tweede - fout > 0.12 ? best : null; // twijfel tussen twee cijfers telt niet
  }

  const RAND = [0, 1, 2, 27, 28, 29, 30, 31, 56, 57, 58];
  function leesRuns(runs, eersteDonker) {
    const r = new Float64Array(59);
    for (let i = eersteDonker; i + 59 <= runs.length; i += 2) {
      let breedte = 0;
      for (let k = 0; k < 59; k++) breedte += runs[i + k];
      const m = breedte / 95;
      if (m < 0.8 || RAND.some(k => runs[i + k] < m * 0.2 || runs[i + k] > m * 2.3)) continue;
      // Door onscherpte en licht lijken streepjes te dik of te dun. De randstreepjes zijn altijd even breed en verraden hoeveel.
      let donker = 0, licht = 0;
      for (const k of RAND) if (k % 2) licht += runs[i + k] / 5; else donker += runs[i + k] / 6;
      const dik = (donker - licht) / 2;
      for (let k = 0; k < 59; k++) r[k] = Math.max(m * 0.2, runs[i + k] + (k % 2 ? dik : -dik));
      let code = '', par = '';
      for (let d = 0; d < 6 && code !== null; d++) {
        const c = cijfer(r, 3 + d * 4, true);
        if (c) { code += c.n; par += c.soort; } else code = null;
      }
      for (let d = 0; d < 6 && code !== null; d++) {
        const c = cijfer(r, 32 + d * 4, false);
        code = c ? code + c.n : null;
      }
      const eerste = PARITEIT.indexOf(par);
      if (code !== null && eerste >= 0 && geldig(eerste + code)) return eerste + code;
    }
    return null;
  }

  // Zet een lijn om in breedtes van streepjes, met overgangen op een deel van een beeldpunt nauwkeurig.
  function leesLijn(lijn, venster) {
    const n = lijn.length, som = new Float64Array(n + 1), wijk = new Float64Array(n + 1), d = new Float64Array(n);
    for (let i = 0; i < n; i++) som[i + 1] = som[i] + lijn[i];
    for (let i = 0; i < n; i++) {
      const a = Math.max(0, i - venster), b = Math.min(n, i + venster + 1);
      d[i] = lijn[i] - (som[b] - som[a]) / (b - a);
      wijk[i + 1] = wijk[i] + Math.abs(d[i]);
    }
    const runs = [];
    let donker = d[0] < 0, begin = 0, kruis = 0;
    const eersteDonker = donker ? 0 : 1;
    for (let i = 1; i < n; i++) {
      if ((d[i] < 0) !== (d[i - 1] < 0)) kruis = i - 1 + d[i - 1] / (d[i - 1] - d[i]);
      if ((d[i] < 0) === donker) continue;
      // Kleine rimpels zijn ruis, geen streepje.
      const a = Math.max(0, i - venster), b = Math.min(n, i + venster + 1);
      if (Math.abs(d[i]) < Math.max(1.5, (wijk[b] - wijk[a]) / (b - a) * 0.25)) continue;
      runs.push(Math.max(0.01, kruis - begin)); begin = kruis; donker = !donker;
    }
    runs.push(n - begin);
    const heen = leesRuns(runs, eersteDonker);
    if (heen) return heen;
    const laatste = runs.length - 1;
    return leesRuns(runs.reverse(), (((laatste - eersteDonker) % 2) + 2) % 2);
  }

  // Haalt onscherpte terug door verschil met de buurpunten op afstand r te versterken.
  function scherp(l, r, kracht) {
    const n = l.length;
    return l.map((x, i) => x + kracht * (2 * x - l[Math.max(0, i - r)] - l[Math.min(n - 1, i + r)]));
  }
  const SCHERP = [null, [4, 1.5], [6, 1.5], [3, 1.5], null, [5, 3], [8, 1.5], [6, 3]];

  // Leest evenwijdige lijnen onder een hoek. Pas geloven als twee lijnen hetzelfde zeggen en geen andere code even sterk is.
  function leesBeeld(beeld, hoeken, stemmen = {}) {
    const { data, width: w, height: h } = beeld;
    const grijs = new Float32Array(w * h);
    for (let i = 0; i < grijs.length; i++) grijs[i] = data[i * 4] * 0.3 + data[i * 4 + 1] * 0.59 + data[i * 4 + 2] * 0.11;
    for (const hoek of hoeken) {
      const c = Math.cos(hoek * Math.PI / 180), s = Math.sin(hoek * Math.PI / 180);
      const lang = Math.round(Math.abs(w * c) + Math.abs(h * s)), kort = Math.round(Math.abs(w * s) + Math.abs(h * c));
      const stap = Math.max(3, Math.round(kort / 70)), dik = Math.min(4, Math.max(1, stap >> 1));
      for (let nr = 0; nr * stap < kort / 2; nr++) for (const kant of nr ? [1, -1] : [1]) { // vanuit het midden, daar mik je
        const v = kant * nr * stap, lijn = [];
        for (let i = 0; i < lang; i++) {
          const u = i - lang / 2;
          let t = 0, aantal = 0;
          for (let q = -dik; q <= dik; q++) {
            const x = Math.round(w / 2 + u * c - (v + q) * s), y = Math.round(h / 2 + u * s + (v + q) * c);
            if (x >= 0 && y >= 0 && x < w && y < h) { t += grijs[y * w + x]; aantal++; }
          }
          if (aantal) lijn.push(t / aantal);
        }
        if (lijn.length < 80) continue;
        const venster = Math.max(12, Math.round(lang / (nr % 2 ? 24 : 60))), sterk = SCHERP[(nr * 2 + (kant < 0 ? 1 : 0)) % SCHERP.length];
        const code = leesLijn(sterk ? scherp(lijn, ...sterk) : lijn, venster);
        if (!code) continue;
        stemmen[code] = (stemmen[code] || 0) + 1;
        const op = Object.values(stemmen).sort((a, b) => b - a);
        if (stemmen[code] === op[0] && op[0] >= 2 && op[0] >= 2 * (op[1] || 0)) return code;
      }
    }
    return null;
  }

  const doek = document.createElement('canvas');
  // deel = welk stuk van het midden, maat = langste zijde om in te lezen
  function pak(bron, breedte, hoogte, deel, maat) {
    const b = breedte * deel, h = hoogte * deel, s = Math.min(deel < 1 ? 2 : 1, maat / Math.max(b, h));
    const g = doek.getContext('2d', { willReadFrequently: true });
    doek.width = Math.round(b * s); doek.height = Math.round(h * s);
    g.drawImage(bron, (breedte - b) / 2, (hoogte - h) / 2, b, h, 0, 0, doek.width, doek.height);
    return g.getImageData(0, 0, doek.width, doek.height);
  }
  function leesBron(bron, breedte, hoogte, maten) {
    for (const hoeken of [[0, 90], [45, 135]]) for (const [deel, maat] of maten) {
      const code = leesBeeld(pak(bron, breedte, hoogte, deel, maat), hoeken);
      if (code) return code;
    }
    return null;
  }

  // De ingebouwde herkenning van Android, als die er is. Anders alleen de eigen herkenning.
  let ingebouwd = null;
  const binnen = (belofte, ms) => Promise.race([belofte, new Promise((_, nee) => setTimeout(() => nee(new Error('te traag')), ms))]);
  const klaar = (async () => {
    try { if ((await binnen(window.BarcodeDetector?.getSupportedFormats(), 2000))?.includes('ean_13')) ingebouwd = new window.BarcodeDetector({ formats: ['ean_13'] }); } catch { /* niet aanwezig */ }
  })();
  async function viaAndroid(bron) {
    await klaar;
    if (!ingebouwd) return null;
    try { return (await binnen(ingebouwd.detect(bron), 3000)).map(b => b.rawValue).find(geldig) || null; }
    catch (e) { if (e.name === 'NotSupportedError' || e.message === 'te traag') ingebouwd = null; return null; }
  }

  // Elke beurt een andere uitsnede, zodat het camerabeeld vlot blijft. Stemmen uit de vorige beelden tellen even mee.
  const BEURTEN = [[0.5, 1280, [0, 90]], [1, 1600, [0, 90]], [0.7, 1400, [0, 90]], [0.5, 1280, [30, 60, 120, 150]]];
  function volger() {
    let beurt = 0, stemmen = {};
    return async (v, zoom = 1) => {
      const w = v.videoWidth, h = v.videoHeight;
      if (!w) return null;
      if (beurt % 8 === 0) stemmen = {};
      const [deel, maat, hoeken] = BEURTEN[beurt++ % BEURTEN.length];
      const beeld = pak(v, w, h, deel / zoom, maat);
      return await viaAndroid(doek) || leesBeeld(beeld, hoeken, stemmen);
    };
  }

  window.Scanner = {
    geldig, volger,
    async foto(bestand) {
      const b = await createImageBitmap(bestand);
      try { return await viaAndroid(b) || leesBron(b, b.width, b.height, [[1, 1400], [1, 2400], [0.5, 1600], [1, 800], [1, 3600]]); } finally { b.close(); }
    },
    canvas: c => leesBron(c, c.width, c.height, [[1, 1400], [1, 2400], [1, 800]]),
  };
})();
