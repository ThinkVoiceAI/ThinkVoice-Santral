(function () {
  'use strict';
  var D = window.SANTRAL, T = D.tables;
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var L = 'en';
  var t = function (en, tr) { return L === 'tr' ? tr : en; };
  var esc = function (s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); };
  function num(x, d) {
    return Number(x).toLocaleString(L === 'tr' ? 'tr-TR' : 'en-US', { minimumFractionDigits: d, maximumFractionDigits: d });
  }
  function pct(x, d) { d = d == null ? 2 : d; return L === 'tr' ? '%' + num(x, d) : num(x, d) + '%'; }

  /* ---------- systems, scenarios ---------- */
  var SYS = {
    soniox: ['Soniox', 'stt-async-v6'], deepgram: ['Deepgram', 'nova-3'], gemini: ['Google', 'gemini-transcribe-1'],
    elevenlabs: ['ElevenLabs', 'scribe_v3'], openai: ['OpenAI', 'gpt-transcribe'], assemblyai: ['AssemblyAI', 'assemblyai-stt-3-7'],
    speechmatics: ['Speechmatics', 'enhanced'], whisper: ['Whisper', 'large-v3 (open)']
  };
  var ORDER = Object.keys(SYS).sort(function (a, b) { return T.overall[a].all.wer - T.overall[b].all.wer; });
  var DOMAINS = [
    ['banking', ['Banking', 'Bankacılık'], ['bank_card_loss', 'bank_dispute', 'bank_info_update']],
    ['ecommerce_logistics', ['E-commerce & logistics', 'E-ticaret ve lojistik'], ['ecom_tracking', 'ecom_return']],
    ['telecommunications', ['Telecom', 'Telekom'], ['telco_bill']],
    ['insurance', ['Insurance', 'Sigorta'], ['ins_accident', 'ins_health']]
  ];
  var SCEN = {
    bank_card_loss: ['Card loss', 'Kart kaybı'], bank_dispute: ['Transaction dispute', 'İşlem itirazı'],
    bank_info_update: ['Account info update', 'Bilgi güncelleme'], ecom_tracking: ['Order tracking', 'Sipariş takibi'],
    ecom_return: ['Return & exchange', 'İade ve değişim'], telco_bill: ['Bill dispute & tariff', 'Fatura itirazı ve tarife'],
    ins_accident: ['Accident report', 'Kaza bildirimi'], ins_health: ['Health pre-authorization', 'Sağlık provizyonu']
  };
  var DOMAIN_NAME = {}; DOMAINS.forEach(function (d) { DOMAIN_NAME[d[0]] = d[1]; });
  var tl = function (pair) { return L === 'tr' ? pair[1] : pair[0]; };
  var sysLab = function (k) { return '<div class="lab">' + SYS[k][0] + '<small>' + esc(SYS[k][1]) + '</small></div>'; };

  /* ---------- tooltip ---------- */
  var tip = $('#tip');
  function showTip(el, x, y) {
    var s = el.getAttribute('data-tip'); if (!s) return;
    tip.textContent = s; tip.classList.add('on');
    var w = tip.offsetWidth, h = tip.offsetHeight;
    var left = Math.min(Math.max(8, x + 12), window.innerWidth - w - 8);
    var top = y - h - 12; if (top < 8) top = y + 16;
    tip.style.left = left + 'px'; tip.style.top = top + 'px';
  }
  document.addEventListener('pointermove', function (e) {
    var el = e.target.closest && e.target.closest('[data-tip]');
    if (el && e.pointerType === 'mouse') showTip(el, e.clientX, e.clientY);
    else if (e.pointerType === 'mouse') tip.classList.remove('on');
  });
  document.addEventListener('pointerdown', function (e) {
    if (e.pointerType === 'mouse') return;
    var el = e.target.closest && e.target.closest('[data-tip]');
    if (el) showTip(el, e.clientX, e.clientY); else tip.classList.remove('on');
  });
  window.addEventListener('scroll', function () { tip.classList.remove('on'); }, { passive: true });

  /* ---------- helpers ---------- */
  function seg(id, cb) {
    $$('#' + id + ' button').forEach(function (b) {
      b.addEventListener('click', function () {
        $$('#' + id + ' button').forEach(function (x) { x.setAttribute('aria-pressed', x === b); });
        cb(b);
      });
    });
  }
  function axis(max, step, title) {
    var h = '<div class="axis"><div></div><div class="ticks">';
    for (var v = 0; v <= max + 1e-9; v += step) h += '<span style="left:' + (v / max * 100) + '%">' + num(v, 0) + '</span>';
    return h + '</div><div></div>' + (title ? '<div class="ttl">' + title + '</div>' : '') + '</div>';
  }
  function grid(max, step) {
    var h = '';
    for (var v = 0; v <= max + 1e-9; v += step) h += '<i class="grid-l" style="left:' + (v / max * 100) + '%"></i>';
    return h;
  }
  var P = function (v, max) { return (v / max * 100) + '%'; };

  /* ---------- leaderboard ---------- */
  var lbMetric = 'wer';
  function renderLB() {
    var m = lbMetric, rows = Object.keys(SYS).slice().sort(function (a, b) { return T.overall[a].all[m] - T.overall[b].all[m]; });
    var max = m === 'wer' ? 25 : 12, step = m === 'wer' ? 5 : 2;
    $('#lb-hint').textContent = m === 'wer'
      ? t('WER (%) with 95% confidence interval · all 1,759 segments', 'WER (%) ve %95 güven aralığı · 1.759 segmentin tamamı')
      : t('CER (%) · all 1,759 segments', 'CER (%) · 1.759 segmentin tamamı');
    var h = '';
    rows.forEach(function (k) {
      var r = T.overall[k].all, v = r[m];
      var tipTxt = SYS[k][0] + ' ' + SYS[k][1] + '\nWER ' + pct(r.wer) + '  (95% CI ' + num(r.wer_ci_low, 2) + '–' + num(r.wer_ci_high, 2) + ')\nCER ' + pct(r.cer);
      h += '<div class="crow" data-tip="' + esc(tipTxt) + '">' + sysLab(k) + '<div class="plot">' + grid(max, step);
      if (m === 'wer') h += '<i class="whisk" style="left:' + P(r.wer_ci_low, max) + ';width:calc(' + P(r.wer_ci_high, max) + ' - ' + P(r.wer_ci_low, max) + ')"></i><i class="dot" style="left:' + P(v, max) + '"></i>';
      else h += '<i class="cbar" style="width:' + P(v, max) + '"></i>';
      h += '</div><div class="v">' + num(v, 2) + '</div></div>';
    });
    $('#lb').innerHTML = h + axis(max, step, m.toUpperCase() + ' (%)');
  }
  seg('lb-m', function (b) { lbMetric = b.dataset.m; renderLB(); });

  /* ---------- dumbbell ---------- */
  function renderDB() {
    var max = 40, step = 10, h = '';
    ORDER.forEach(function (k) {
      var s = T.condition[k].standard.wer, c = T.condition[k].challenging.wer;
      var tipTxt = SYS[k][0] + ' ' + SYS[k][1] + '\n' + t('standard', 'standart') + ': ' + pct(s) + '\n' + t('challenging', 'zorlu') + ': ' + pct(c) + '\n×' + num(c / s, 1);
      h += '<div class="crow" data-tip="' + esc(tipTxt) + '">' + sysLab(k) + '<div class="plot">' + grid(max, step) +
        '<i class="link" style="left:' + P(s, max) + ';width:calc(' + P(c, max) + ' - ' + P(s, max) + ')"></i>' +
        '<i class="dot" style="left:' + P(s, max) + '"></i><i class="dot chal" style="left:' + P(c, max) + '"></i></div>' +
        '<div class="v">×' + num(c / s, 1) + '</div></div>';
    });
    $('#db').innerHTML = h + axis(max, step, 'WER (%) · ' + t('right column: challenging ÷ standard', 'sağ sütun: zorlu ÷ standart'));
  }

  /* ---------- error composition ---------- */
  function renderEC() {
    var max = 20, step = 5, h = '';
    ORDER.forEach(function (k) {
      var r = T.overall[k].all, n = r.ref_words;
      var s = r.sub / n * 100, d = r.del / n * 100, i = r.ins / n * 100;
      var tipTxt = SYS[k][0] + ' ' + SYS[k][1] + '\n' + t('substitutions', 'değiştirme') + ': ' + num(s, 2) + '\n' + t('deletions', 'silme') + ': ' + num(d, 2) + '\n' + t('insertions', 'ekleme') + ': ' + num(i, 2) + '\n' + t('per 100 reference words', '100 referans kelime başına');
      h += '<div class="crow" data-tip="' + esc(tipTxt) + '">' + sysLab(k) + '<div class="plot">' + grid(max, step) +
        '<div class="stack" style="width:calc(' + P(s + d + i, max) + ' + 4px)">' +
        '<i style="flex:' + s + ';background:var(--std)"></i><i style="flex:' + d + ';background:var(--chal)"></i><i style="flex:' + i + ';background:var(--ins)"></i></div></div>' +
        '<div class="v">' + num(r.wer, 2) + '</div></div>';
    });
    $('#ec').innerHTML = h + axis(max, step, t('errors per 100 reference words', '100 referans kelime başına hata'));
  }

  /* ---------- heatmap ---------- */
  var RAMP = ['#f3f7fe', '#cce3fd', '#9dc8f7', '#6aabf1', '#338ced', '#2370cd', '#1757ac', '#0e3d7e', '#0a2c5e'];
  function hex(h) { return [1, 3, 5].map(function (i) { return parseInt(h.substr(i, 2), 16); }); }
  function color(v) {
    var x = Math.max(0, Math.min(1, v / 45)) * (RAMP.length - 1), i = Math.min(RAMP.length - 2, Math.floor(x)), f = x - i;
    var a = hex(RAMP[i]), b = hex(RAMP[i + 1]);
    return 'rgb(' + a.map(function (c, j) { return Math.round(c + (b[j] - c) * f); }).join(',') + ')';
  }
  $('#hm-scale').style.background = 'linear-gradient(90deg,' + RAMP.join(',') + ')';
  var hmMode = 'scenario';
  function renderHM() {
    var cols, groups, src;
    if (hmMode === 'scenario') {
      src = T.scenario;
      groups = DOMAINS.map(function (d) { return [tl(d[1]), d[2].map(function (s) { return [s, tl(SCEN[s])]; })]; });
      $('#hm-hint').textContent = t('WER (%) per scenario. Darker means more errors.', 'Senaryo bazında WER (%). Koyu renk daha fazla hata demek.');
    } else {
      src = T.tags;
      groups = [
        [t('Challenging', 'Zorlu'), [['challenging+has_number', t('numbers', 'sayı')], ['challenging+has_spelling', t('spelling', 'harf kodlama')], ['challenging+has_email', t('email', 'e-posta')], ['challenging+untagged', t('untagged', 'etiketsiz')]]],
        [t('Standard', 'Standart'), [['standard+has_number', t('numbers', 'sayı')], ['standard+untagged', t('untagged', 'etiketsiz')]]]
      ];
      $('#hm-hint').textContent = t('WER (%) by content tag within each condition. Darker means more errors.', 'Her koşul içinde içerik etiketine göre WER (%). Koyu renk daha fazla hata demek.');
    }
    cols = []; groups.forEach(function (g) { g[1].forEach(function (c) { cols.push(c); }); });
    var h = '<thead><tr><th></th>' + groups.map(function (g) { return '<th class="dom" colspan="' + g[1].length + '">' + esc(g[0]) + '</th>'; }).join('') + '</tr><tr><th></th>';
    h += cols.map(function (c) { var n = src.soniox[c[0]].segments; return '<th>' + esc(c[1]) + '<small>n=' + num(n, 0) + '</small></th>'; }).join('') + '</tr></thead><tbody>';
    ORDER.forEach(function (k) {
      h += '<tr><td class="s">' + SYS[k][0] + '</td>';
      cols.forEach(function (c) {
        var r = src[k][c[0]], v = r.wer;
        var tipTxt = SYS[k][0] + ' · ' + c[1] + '\nWER ' + pct(v) + ' (95% CI ' + num(r.wer_ci_low, 1) + '–' + num(r.wer_ci_high, 1) + ')\nCER ' + pct(r.cer) + ' · n=' + r.segments;
        h += '<td data-tip="' + esc(tipTxt) + '" style="background:' + color(v) + ';color:' + (v > 17 ? '#fff' : 'var(--ink)') + '">' + num(v, 1) + '</td>';
      });
      h += '</tr>';
    });
    $('#hm').innerHTML = h + '</tbody>';
  }
  seg('hm-m', function (b) { hmMode = b.dataset.m; renderHM(); });

  /* ---------- full table ---------- */
  function renderFull() {
    var h = '<thead><tr><th>' + t('Provider', 'Sağlayıcı') + '</th><th>' + t('Model', 'Model') + '</th><th>WER</th><th>95% CI</th><th>CER</th><th>WER ' + t('std', 'std') + '</th><th>WER ' + t('chal.', 'zorlu') + '</th><th>S</th><th>D</th><th>I</th></tr></thead><tbody>';
    ORDER.forEach(function (k) {
      var r = T.overall[k].all, c = T.condition[k];
      h += '<tr><td>' + SYS[k][0] + '</td><td class="mono">' + esc(SYS[k][1]) + '</td><td>' + num(r.wer, 2) + '</td><td>' + num(r.wer_ci_low, 2) + '–' + num(r.wer_ci_high, 2) + '</td><td>' + num(r.cer, 2) + '</td><td>' + num(c.standard.wer, 2) + '</td><td>' + num(c.challenging.wer, 2) + '</td><td>' + num(r.sub, 0) + '</td><td>' + num(r.del, 0) + '</td><td>' + num(r.ins, 0) + '</td></tr>';
    });
    $('#full').innerHTML = h + '</tbody>';
  }

  /* ---------- dataset charts ---------- */
  function renderScen() {
    var st = D.stats.scen, max = 340, h = '';
    DOMAINS.forEach(function (d) {
      h += '<div class="domain-h">' + esc(tl(d[1])) + '</div>';
      d[2].forEach(function (s) {
        var a = st[s + '|standard'] || 0, c = st[s + '|challenging'] || 0, min = D.stats.dur[s] / 60;
        var tipTxt = tl(SCEN[s]) + '\n' + t('standard', 'standart') + ': ' + a + '  ·  ' + t('challenging', 'zorlu') + ': ' + c + '\n' + num(min, 1) + ' ' + t('min of audio', 'dk ses');
        h += '<div class="hrow" data-tip="' + esc(tipTxt) + '"><div class="lab">' + esc(tl(SCEN[s])) + '</div><div class="track">' +
          (a ? '<i class="bar" style="left:0;width:' + P(a, max) + ';background:var(--std)"></i>' : '') +
          (c ? '<i class="bar" style="left:calc(' + P(a, max) + ' + ' + (a ? 2 : 0) + 'px);width:' + P(c, max) + ';background:var(--chal)"></i>' : '') +
          '</div><div class="v">' + num(a + c, 0) + '</div></div>';
      });
    });
    $('#scen').innerHTML = h;
  }
  function renderHist() {
    var hs = D.stats.hist, max = Math.max.apply(null, hs), h = '';
    hs.forEach(function (n, i) {
      var lab = i === 20 ? '≥ 20 s' : i + '–' + (i + 1) + ' s';
      h += '<i style="height:' + (n / max * 100) + '%" data-tip="' + esc(lab + ': ' + n + ' ' + t('segments', 'segment')) + '"></i>';
    });
    var med = D.stats.median;
    h += '<div class="median" style="left:' + (med / 21 * 100) + '%"><span>' + t('median ', 'medyan ') + num(med, 1) + ' s</span></div>';
    $('#hist').innerHTML = h;
  }

  /* ---------- samples ---------- */
  var NOTES = {
    AJ_JxcWwgtGhynE_U006: {
      title: ['An 8-digit number, read with pauses', 'Duraksamalarla okunan 8 haneli numara'],
      note: ['Long pauses between digits. Whisper large-v3 fills the silence with a count to 30; OpenAI drops the last digit. Deepgram and ElevenLabs get it exactly.',
        'Rakamlar arasında uzun duraksamalar var. Whisper large-v3 sessizliği 30\'a kadar sayarak dolduruyor; OpenAI son rakamı atlıyor. Deepgram ve ElevenLabs birebir doğru.']
    },
    AJ_YG85sPyhxcdh_U010: {
      title: ['Dictating an email, then correcting it', 'E-posta dikte edip düzeltme'],
      note: ['The caller starts with the old domain, corrects it mid-sentence (hotmail → outlook) and repeats the address. Note how the surname "pektaş" becomes "tektaş", "sektaş" or disappears.',
        'Arayan önce eski alan adını söylüyor, cümle ortasında düzeltiyor (hotmail → outlook) ve adresi tekrar ediyor. "pektaş" soyadının "tektaş", "sektaş" olduğuna ya da tamamen kaybolduğuna dikkat edin.']
    },
    AJ_ojSw3mxMnG8Z_U003: {
      title: ['Spelling a surname while crossing the street', 'Karşıdan karşıya geçerken soyadı kodlama'],
      note: ['Letter-by-letter spelling with traffic in the background. Several systems hear S as T, or "Sökmen" as "Sökmem"; Gemini drops most of the segment.',
        'Arkada trafik sesi varken harf harf kodlama. Birçok sistem S harfini T, "Sökmen"i "Sökmem" olarak duyuyor; Gemini segmentin büyük kısmını atlıyor.']
    },
    AJ_eZtVpKUQaAG6_U004: {
      title: ['Customer number and name, standard call', 'Müşteri numarası ve isim, standart görüşme'],
      note: ['Clear speech in the standard condition. Whisper outputs a subtitle credit ("Altyazı M.K.") instead of the utterance, a typical hallucination learned from subtitle data.',
        'Standart koşulda net bir konuşma. Whisper söyleneni değil bir altyazı imzası ("Altyazı M.K.") üretiyor; altyazı verisinden öğrenilmiş tipik bir halüsinasyon.']
    },
    AJ_L3YPcKsGBtQf_U003: {
      title: ['Four seconds, fast casual speech', 'Dört saniye, hızlı gündelik konuşma'],
      note: ['A short sentence spoken quickly. Most systems turn "e-posta adresimi" into "en çok …", which changes the meaning for a downstream voice agent.',
        'Hızlı söylenmiş kısa bir cümle. Çoğu sistem "e-posta adresimi" ifadesini "en çok …" olarak duyuyor; bu, sonraki adımdaki sesli asistan için anlamı değiştiriyor.']
    }
  };
  var cur = 0, hview = 'align', audio = $('#audio'), waveEl = $('#wave'), playBtn = $('#play');
  function renderTabs() {
    $('#stabs').innerHTML = D.samples.map(function (s, i) {
      return '<button class="stab" role="tab" aria-selected="' + (i === cur) + '" data-i="' + i + '"><b>' + esc(tl(NOTES[s.id].title)) + '</b><span>' +
        esc(t(s.condition, s.condition === 'standard' ? 'standart' : 'zorlu')) + ' · ' + num(s.duration, 1) + ' s</span></button>';
    }).join('');
    $$('#stabs .stab').forEach(function (b) { b.addEventListener('click', function () { selectSample(+b.dataset.i); }); });
  }
  function tokens(ops) {
    return ops.map(function (o) {
      if (o[0] === 'c') return esc(o[1]);
      if (o[0] === 's') return '<span class="tk-s" data-tip="' + esc(t('reference: ', 'referans: ') + o[2]) + '">' + esc(o[1]) + '</span>';
      if (o[0] === 'd') return '<span class="tk-d" data-tip="' + esc(t('missing word', 'eksik kelime')) + '">' + esc(o[1]) + '</span>';
      return '<span class="tk-i" data-tip="' + esc(t('inserted word', 'eklenmiş kelime')) + '">' + esc(o[1]) + '</span>';
    }).join(' ');
  }
  function renderSample() {
    var s = D.samples[cur], n = NOTES[s.id];
    var chips = [tl(DOMAIN_NAME[s.domain]), tl(SCEN[s.scenario])];
    var h = chips.map(function (c) { return '<span class="chip">' + esc(c) + '</span>'; }).join('');
    h += '<span class="chip' + (s.condition === 'challenging' ? ' c' : '') + '">' + esc(t(s.condition, s.condition === 'standard' ? 'standart' : 'zorlu')) + '</span>';
    s.tags.forEach(function (g) { h += '<span class="chip">' + g + '</span>'; });
    h += '<span class="chip">' + s.id + '</span>';
    $('#schips').innerHTML = h;
    $('#snotice').textContent = tl(n.note);
    $('#sref').textContent = s.text;
    $('#hlegend').style.display = hview === 'align' ? '' : 'none';
    var keys = Object.keys(s.sys).sort(function (a, b) { return s.sys[a].wer - s.sys[b].wer || ORDER.indexOf(a) - ORDER.indexOf(b); });
    $('#hyps').innerHTML = keys.map(function (k) {
      var r = s.sys[k];
      return '<div class="hyp"><div class="sys">' + SYS[k][0] + '<small>' + esc(SYS[k][1]) + '</small></div><div class="w' + (r.wer === 0 ? ' zero' : '') + '">' + num(r.wer, 1) + '</div><div class="t">' +
        (hview === 'align' ? tokens(r.ops) : esc(r.raw)) + '</div></div>';
    }).join('');
  }
  function renderWave() {
    var s = D.samples[cur];
    waveEl.innerHTML = s.peaks.map(function (p) { return '<i style="height:' + Math.max(4, p * 100) + '%"></i>'; }).join('');
    updateProgress();
  }
  function selectSample(i) {
    cur = i; audio.pause(); audio.src = 'assets/audio/' + D.samples[i].id + '.wav'; audio.load();
    renderTabs(); renderSample(); renderWave(); setPlay(false);
  }
  function setPlay(on) { playBtn.innerHTML = '<svg><use href="#i-' + (on ? 'pause' : 'play') + '"/></svg>'; playBtn.setAttribute('aria-label', on ? 'Pause' : 'Play'); }
  function updateProgress() {
    var s = D.samples[cur], d = audio.duration || s.duration, p = (audio.currentTime || 0) / d;
    var bars = waveEl.children, k = Math.round(p * bars.length);
    for (var i = 0; i < bars.length; i++) bars[i].classList.toggle('on', i < k);
    waveEl.setAttribute('aria-valuenow', Math.round(p * 100));
    $('#ptime').textContent = num(audio.currentTime || 0, 1) + ' / ' + num(d, 1) + ' s';
  }
  playBtn.addEventListener('click', function () { if (audio.paused) audio.play(); else audio.pause(); });
  audio.addEventListener('play', function () { setPlay(true); });
  audio.addEventListener('pause', function () { setPlay(false); });
  audio.addEventListener('ended', function () { setPlay(false); });
  audio.addEventListener('timeupdate', updateProgress);
  function seekTo(clientX) {
    var r = waveEl.getBoundingClientRect(), p = Math.max(0, Math.min(1, (clientX - r.left) / r.width));
    var d = audio.duration || D.samples[cur].duration;
    try { audio.currentTime = p * d; } catch (e) {}
    updateProgress();
  }
  waveEl.addEventListener('click', function (e) { seekTo(e.clientX); if (audio.paused) audio.play(); });
  waveEl.addEventListener('keydown', function (e) {
    var d = audio.duration || D.samples[cur].duration;
    if (e.key === 'ArrowRight') { audio.currentTime = Math.min(d, audio.currentTime + 1); e.preventDefault(); }
    if (e.key === 'ArrowLeft') { audio.currentTime = Math.max(0, audio.currentTime - 1); e.preventDefault(); }
    if (e.key === ' ' || e.key === 'Enter') { playBtn.click(); e.preventDefault(); }
  });
  seg('hview', function (b) { hview = b.dataset.v; renderSample(); });

  /* ---------- code tabs ---------- */
  var CODE = {
    repro: {
      code: '<span class="c"># reproduce the published tables, no API key needed</span>\n<span class="k">git clone</span> https://github.com/ThinkVoiceAI/ThinkVoice-Santral.git\n<span class="k">cd</span> ThinkVoice-Santral\n<span class="k">pip install</span> -r requirements.txt\n<span class="k">python</span> evaluate.py',
      note: ['Writes <code>results/tables/wer_*.csv</code> (overall, condition, domain, scenario, tags) and prints the overall table.',
        '<code>results/tables/wer_*.csv</code> dosyalarını (genel, koşul, alan, senaryo, etiket) yazar ve genel tabloyu yazdırır.']
    },
    provider: {
      code: '<span class="c"># santral/providers/mymodel.py</span>\nNAME    = <span class="s">"mymodel"</span>\nMODEL   = <span class="s">"my-turkish-asr-v1"</span>\nPARAMS  = {<span class="s">"language"</span>: <span class="s">"tr"</span>}   <span class="c"># every option that can change the output</span>\nWORKERS = 4\nENV     = [<span class="s">"MYMODEL_API_KEY"</span>]\n\n<span class="k">def</span> transcribe(audio_path):\n    <span class="c"># 8 kHz mono WAV in, Turkish transcript out</span>\n    <span class="k">return</span> my_client.transcribe(audio_path)\n\n<span class="c"># add "mymodel" to SYSTEMS in santral/providers/__init__.py, then:</span>\n<span class="k">python</span> transcribe.py mymodel --limit 5   <span class="c"># quick test</span>\n<span class="k">python</span> transcribe.py mymodel\n<span class="k">python</span> evaluate.py',
      note: ['Local models can define <code>transcribe_batch(audio_paths)</code> instead. Runs resume where they stopped; <code>results/mymodel/run_info.json</code> records model, parameters and date.',
        'Yerel modeller bunun yerine <code>transcribe_batch(audio_paths)</code> tanımlayabilir. Yarıda kalan koşu kaldığı yerden devam eder; <code>results/mymodel/run_info.json</code> model, parametre ve tarihi kaydeder.']
    },
    jsonl: {
      code: '<span class="c"># already have transcripts? one JSON object per segment:</span>\n<span class="c"># results/mymodel/hypotheses.jsonl</span>\n{<span class="s">"segment_id"</span>: <span class="s">"AJ_ynWDvG2sDYzx_U001"</span>, <span class="s">"text"</span>: <span class="s">"Ablacığım ben cüzdanımı düşürdüm de, restoranda."</span>}\n{<span class="s">"segment_id"</span>: <span class="s">"AJ_ynWDvG2sDYzx_U002"</span>, <span class="s">"text"</span>: <span class="s">"..."</span>}\n\n<span class="k">python</span> evaluate.py mymodel',
      note: ['<code>evaluate.py</code> scores every folder in <code>results/</code> that has a <code>hypotheses.jsonl</code>. Missing segments are scored as empty output.',
        '<code>evaluate.py</code>, <code>results/</code> altında <code>hypotheses.jsonl</code> içeren her klasörü puanlar. Eksik segmentler boş çıktı olarak puanlanır.']
    },
    hf: {
      code: '<span class="k">from</span> datasets <span class="k">import</span> load_dataset\n\nds = load_dataset(<span class="s">"ThinkVoiceAI/ThinkVoice-Santral"</span>, split=<span class="s">"test"</span>)\nrow = ds[0]\nrow[<span class="s">"audio"</span>]      <span class="c"># 8 kHz waveform</span>\nrow[<span class="s">"text"</span>]       <span class="c"># reference transcript</span>\nrow[<span class="s">"condition"</span>], row[<span class="s">"scenario"</span>], row[<span class="s">"has_email"</span>]',
      note: ['Use this to plug Santral into your own evaluation pipeline. To compare with the published numbers, score with <code>santral/normalization.py</code>.',
        'Santral\'ı kendi değerlendirme hattınıza eklemek için. Yayınlanan sonuçlarla karşılaştırmak için <code>santral/normalization.py</code> ile puanlayın.']
    }
  };
  var codeKey = 'repro';
  function renderCode() { $('#code').innerHTML = CODE[codeKey].code; $('#code-note').innerHTML = tl(CODE[codeKey].note); }
  seg('code-tabs', function (b) { codeKey = b.dataset.c; renderCode(); });
  function copy(el, btn) {
    var done = function () { var o = btn.innerHTML; btn.textContent = t('Copied', 'Kopyalandı'); setTimeout(function () { btn.innerHTML = o; }, 1500); };
    if (navigator.clipboard) navigator.clipboard.writeText(el.textContent).then(done, function () {});
  }
  $('#copy-code').addEventListener('click', function (e) { copy($('#code'), e.currentTarget); });
  $('#copy-bib').addEventListener('click', function (e) { copy($('#bib'), e.currentTarget); });

  /* ---------- language ---------- */
  var TITLES = {
    en: 'ThinkVoice-Santral: A Turkish Call Center ASR Evaluation Dataset',
    tr: 'ThinkVoice-Santral: Türkçe Çağrı Merkezi ASR Değerlendirme Veri Seti'
  };
  function setLang(l, save) {
    L = l; document.documentElement.lang = l; document.title = TITLES[l];
    $$('.lang button').forEach(function (b) { b.setAttribute('aria-pressed', b.dataset.lang === l); });
    if (save) try { localStorage.setItem('santral-lang', l); } catch (e) {}
    $('#best-wer').textContent = pct(T.overall[ORDER[0]].all.wer);
    renderLB(); renderDB(); renderEC(); renderHM(); renderFull(); renderScen(); renderHist(); renderTabs(); renderSample(); renderCode(); updateProgress();
  }
  $$('.lang button').forEach(function (b) { b.addEventListener('click', function () { setLang(b.dataset.lang, true); }); });

  var saved = null;
  try { saved = localStorage.getItem('santral-lang'); } catch (e) {}
  var q = new URLSearchParams(location.search).get('lang');
  var initial = q === 'tr' || q === 'en' ? q : saved || ((navigator.language || '').toLowerCase().indexOf('tr') === 0 ? 'tr' : 'en');
  audio.src = 'assets/audio/' + D.samples[0].id + '.wav';
  renderWave();
  setLang(initial, false);
})();
