// Leest EAN-13-barcodes uit een foto of camerabeeld, zonder externe bibliotheek.
(() => {
  const L = ['3211', '2221', '2122', '1411', '1132', '1231', '1114', '1312', '1213', '3112'].map(p => [...p].map(Number));
  const G = L.map(p => [...p].reverse());
  const PARITEIT = ['LLLLLL', 'LLGLGG', 'LLGGLG', 'LLGGGL', 'LGLLGG', 'LGGLLG', 'LGGGLL', 'LGLGLG', 'LGLGGL', 'LGGLGL'];

  const geldig = c => /^\d{13}$/.test(c) && [...c].reduce((s, x, i) => s + x * (i % 2 ? 3 : 1), 0) % 10 === 0;

  function cijfer(runs, i, metG) {
    const totaal = runs[i] + runs[i + 1] + runs[i + 2] + runs[i + 3];
    let best = null, fout = 1.6;
    for (const [soort, tabel] of metG ? [['L', L], ['G', G]] : [['L', L]]) {
      tabel.forEach((p, n) => {
        let f = 0;
        for (let k = 0; k < 4; k++) f += Math.abs(runs[i + k] / totaal * 7 - p[k]);
        if (f < fout) { fout = f; best = { n, soort }; }
      });
    }
    return best;
  }

  function leesRuns(runs, eersteDonker) {
    for (let i = eersteDonker; i + 59 <= runs.length; i += 2) {
      let breedte = 0;
      for (let k = 0; k < 59; k++) breedte += runs[i + k];
      const m = breedte / 95;
      const rand = [0, 1, 2, 27, 28, 29, 30, 31, 56, 57, 58];
      if (m < 0.8 || rand.some(k => runs[i + k] < m * 0.3 || runs[i + k] > m * 2.1)) continue;
      let code = '', par = '';
      for (let d = 0; d < 6 && code !== null; d++) {
        const c = cijfer(runs, i + 3 + d * 4, true);
        if (c) { code += c.n; par += c.soort; } else code = null;
      }
      for (let d = 0; d < 6 && code !== null; d++) {
        const c = cijfer(runs, i + 32 + d * 4, false);
        code = c ? code + c.n : null;
      }
      const eerste = PARITEIT.indexOf(par);
      if (code !== null && eerste >= 0 && geldig(eerste + code)) return eerste + code;
    }
    return null;
  }

  function leesLijn(lijn) {
    const n = lijn.length, venster = Math.max(12, Math.round(n / 24));
    const som = new Float64Array(n + 1);
    for (let i = 0; i < n; i++) som[i + 1] = som[i] + lijn[i];
    const runs = [];
    let vorige = null, eersteDonker = 0;
    for (let i = 0; i < n; i++) {
      const a = Math.max(0, i - venster), b = Math.min(n, i + venster + 1);
      const donker = lijn[i] < (som[b] - som[a]) / (b - a) - 3;
      if (vorige === null) eersteDonker = donker ? 0 : 1;
      if (donker === vorige) runs[runs.length - 1]++; else runs.push(1);
      vorige = donker;
    }
    const heen = leesRuns(runs, eersteDonker);
    if (heen) return heen;
    const laatste = runs.length - 1;
    return leesRuns(runs.reverse(), (laatste - eersteDonker) % 2);
  }

  function leesBeeld(beeld) {
    const { data, width: w, height: h } = beeld;
    const grijs = new Float32Array(w * h);
    for (let i = 0; i < grijs.length; i++) grijs[i] = data[i * 4] * 0.3 + data[i * 4 + 1] * 0.59 + data[i * 4 + 2] * 0.11;
    const stemmen = {};
    for (const [lang, kort, dl, dk] of [[w, h, 1, w], [h, w, w, 1]]) {
      const stap = Math.max(2, Math.round(kort / 120));
      for (let r = 1; r < kort - 1; r += stap) {
        const lijn = new Float32Array(lang);
        for (let i = 0; i < lang; i++) {
          const p = r * dk + i * dl;
          lijn[i] = (grijs[p - dk] + grijs[p] + grijs[p + dk]) / 3;
        }
        const code = leesLijn(lijn);
        // Pas geloven als twee lijnen hetzelfde zeggen.
        if (code && (stemmen[code] = (stemmen[code] || 0) + 1) >= 2) return code;
      }
    }
    return null;
  }

  function leesBron(bron, breedte, hoogte, maten) {
    const c = document.createElement('canvas'), g = c.getContext('2d', { willReadFrequently: true });
    for (const maat of maten) {
      const s = Math.min(1, maat / Math.max(breedte, hoogte));
      c.width = Math.round(breedte * s); c.height = Math.round(hoogte * s);
      g.drawImage(bron, 0, 0, c.width, c.height);
      const code = leesBeeld(g.getImageData(0, 0, c.width, c.height));
      if (code) return code;
    }
    return null;
  }

  window.Scanner = {
    geldig,
    async foto(bestand) {
      const b = await createImageBitmap(bestand);
      try { return leesBron(b, b.width, b.height, [1400, 2400, 800, 3600]); } finally { b.close(); }
    },
    canvas: c => leesBron(c, c.width, c.height, [1400, 2400, 800]),
    video: v => v.videoWidth ? leesBron(v, v.videoWidth, v.videoHeight, [1280]) : null,
  };
})();
