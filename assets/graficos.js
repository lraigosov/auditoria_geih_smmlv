/* Gráficos SVG sin dependencias: puntos con intervalo, paneles con abanico de pronóstico,
   mancuernas, barras divergentes y tiras de sensibilidad. Todos redibujan al cambiar el ancho.
   Los textos que vienen de los datos se insertan con textContent, nunca con innerHTML. */
(function () {
  'use strict';
  var G = (window.GEIH = window.GEIH || {});
  var NS = 'http://www.w3.org/2000/svg';

  function el(name, attrs, parent, text) {
    var node = document.createElementNS(NS, name);
    if (attrs) Object.keys(attrs).forEach(function (k) { node.setAttribute(k, attrs[k]); });
    if (text != null) node.textContent = text;
    if (parent) parent.appendChild(node);
    return node;
  }
  function html(name, cls, parent, text) {
    var node = document.createElement(name);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    if (parent) parent.appendChild(node);
    return node;
  }
  function niceStep(range, count) {
    var raw = range / count;
    var p = Math.pow(10, Math.floor(Math.log10(raw)));
    var f = raw / p;
    return (f < 1.5 ? 1 : f < 3 ? 2 : f < 7 ? 5 : 10) * p;
  }
  function nice(min, max, count) {
    if (min === max) { min -= 1; max += 1; }
    var step = niceStep(max - min, count);
    var a = Math.floor(min / step) * step;
    var b = Math.ceil(max / step) * step;
    var ticks = [];
    for (var v = a; v <= b + step * 1e-6; v += step) ticks.push(+v.toFixed(10));
    return { min: a, max: b, ticks: ticks, step: step };
  }
  function svgRoot(host, w, h, label) {
    var svg = el('svg', { width: w, height: h, viewBox: '0 0 ' + w + ' ' + h, role: 'img', 'aria-label': label });
    host.appendChild(svg);
    return svg;
  }

  /* ---------- Información emergente (un único elemento compartido) ---------- */
  var tipEl = null;
  var vivo = null;
  var Tip = {
    show: function (lines, x, y) {
      tipEl = tipEl || document.getElementById('tip');
      tipEl.textContent = '';
      lines.forEach(function (line, i) { html(i === 0 ? 'b' : 'span', null, tipEl, line); });
      tipEl.hidden = false;
      var w = tipEl.offsetWidth, h = tipEl.offsetHeight;
      var left = Math.min(x + 14, window.innerWidth - w - 8);
      var top = y + 14 + h > window.innerHeight ? y - h - 14 : y + 14;
      tipEl.style.left = Math.max(8, left) + 'px';
      tipEl.style.top = Math.max(8, top) + 'px';
    },
    hide: function () { tipEl = tipEl || document.getElementById('tip'); tipEl.hidden = true; },
    anunciar: function (texto) { vivo = vivo || document.getElementById('vivo'); vivo.textContent = texto; },
    sobreElemento: function (node, lines) {
      var r = node.getBoundingClientRect();
      Tip.show(lines, r.left + r.width / 2, r.top + r.height / 2);
    }
  };
  G.tip = Tip;

  /* Vincula puntero y foco de un nodo a una información emergente. */
  function ligar(node, lineas) {
    node.addEventListener('pointermove', function (e) { Tip.show(lineas(), e.clientX, e.clientY); });
    node.addEventListener('pointerleave', Tip.hide);
    node.addEventListener('focus', function () { Tip.sobreElemento(node, lineas()); Tip.anunciar(lineas().join('. ')); });
    node.addEventListener('blur', Tip.hide);
  }

  /* ---------- Tabla accesible ---------- */
  G.tabla = function (host, cabeza, filas, opciones) {
    opciones = opciones || {};
    host.textContent = '';
    var t = html('table', null, host);
    if (opciones.caption) html('caption', null, t, opciones.caption);
    var thead = html('thead', null, t);
    var trh = html('tr', null, thead);
    cabeza.forEach(function (c) { var th = html('th', null, trh, c); th.scope = 'col'; });
    var tb = html('tbody', null, t);
    filas.forEach(function (fila) {
      var tr = html('tr', fila.destacada ? 'destacada' : null, tb);
      fila.celdas.forEach(function (c, i) {
        var cell = html(i === 0 ? 'th' : 'td', null, tr);
        if (i === 0) cell.scope = 'row';
        if (c && typeof c === 'object') {
          cell.appendChild(document.createTextNode(c.texto));
          if (c.pie) html('small', null, cell, c.pie);
        } else cell.textContent = c;
      });
    });
    return t;
  };

  /* ---------- Gráfico 1: puntos con intervalo ---------- */
  G.puntosConIntervalo = function (host, filas, o) {
    host.textContent = '';
    var W = Math.max(host.clientWidth, 280);
    var angosto = W < 560;
    var izq = angosto ? 0 : Math.min(230, Math.round(W * 0.3));
    var der = 76, alto = angosto ? 54 : 36, arriba = 6, abajo = 30;
    var H = arriba + filas.length * alto + abajo;
    var low = function (r) { return r.lo == null ? r.v : r.lo; }, high = function (r) { return r.hi == null ? r.v : r.hi; };
    var lo = Math.min(0, Math.min.apply(null, filas.map(low)));
    var hi = Math.max(0, Math.max.apply(null, filas.map(high)));
    var t = nice(lo, hi, 5);
    var x = function (v) { return izq + (v - t.min) / (t.max - t.min) * (W - izq - der); };
    var svg = svgRoot(host, W, H, o.titulo);
    t.ticks.forEach(function (v) {
      el('line', { x1: x(v), x2: x(v), y1: arriba, y2: H - abajo, class: v === 0 ? 'cero' : 'rejilla' }, svg);
      el('text', { x: x(v), y: H - abajo + 16, 'text-anchor': 'middle' }, svg, G.f.pct(v, 0, false));
    });
    filas.forEach(function (r, i) {
      var y0 = arriba + i * alto;
      var yc = angosto ? y0 + alto - 14 : y0 + alto / 2;
      var g = el('g', { class: 'fila-foco', tabindex: 0, role: 'img', 'aria-label': o.leer(r) }, svg);
      el('rect', { class: 'golpe', x: 0, y: y0, width: W, height: alto }, g);
      el('text', { x: 0, y: angosto ? y0 + 16 : yc + 4, class: 't-fuerte' }, g, r.etiqueta);
      if (r.lo != null && r.hi != null) el('line', { class: 'bigote', x1: x(r.lo), x2: x(r.hi), y1: yc, y2: yc }, g);
      el('circle', { class: r.hueco ? 'hueco' : 'marca-azul anillo', cx: x(r.v), cy: yc, r: 5 }, g);
      el('text', { class: 't-valor', x: x(high(r)) + 10, y: yc + 4 }, g, G.f.pct(r.v, 1, true) + (r.hueco ? ' †' : ''));
      ligar(g, function () { return o.tip(r); });
    });
    return svg;
  };

  /* ---------- Gráfico 2: panel con serie, abanico de pronóstico y mira ---------- */
  G.panelAbanico = function (host, obs, pron, o) {
    host.textContent = '';
    var W = Math.max(host.clientWidth, 240), H = 190;
    var izq = 46, der = 56, arriba = 10, abajo = 26;
    var fechas = obs.map(function (d) { return d.fecha; }).concat(pron.map(function (d) { return d.fecha; }));
    var N = fechas.length;
    var vals = obs.filter(function (d) { return d.v != null; }).map(function (d) { return d.v; });
    pron.forEach(function (d) { vals.push(d.i95, d.s95); });
    var t = nice(Math.min.apply(null, vals), Math.max.apply(null, vals), 4);
    var x = function (i) { return izq + i / (N - 1) * (W - izq - der); };
    var y = function (v) { return arriba + (1 - (v - t.min) / (t.max - t.min)) * (H - arriba - abajo); };
    var svg = svgRoot(host, W, H, o.titulo);
    svg.setAttribute('tabindex', '0');
    t.ticks.forEach(function (v) {
      el('line', { x1: izq, x2: W - der, y1: y(v), y2: y(v), class: 'rejilla' }, svg);
      el('text', { x: izq - 6, y: y(v) + 4, 'text-anchor': 'end' }, svg, G.f.eje(v, o.variable));
    });
    var cadaAnios = W < 420 ? 4 : W < 700 ? 2 : 1;
    fechas.forEach(function (f, i) {
      if (f.slice(5) === '01' && (+f.slice(0, 4)) % cadaAnios === 0) {
        el('line', { x1: x(i), x2: x(i), y1: H - abajo, y2: H - abajo + 4, class: 'eje' }, svg);
        el('text', { x: x(i), y: H - 6, 'text-anchor': 'middle' }, svg, f.slice(0, 4));
      }
    });
    el('line', { x1: izq, x2: W - der, y1: H - abajo, y2: H - abajo, class: 'eje' }, svg);
    var n = obs.length;
    var lastObs = obs.filter(function (d) { return d.v != null; }).pop();
    var iUlt = obs.lastIndexOf(lastObs);  // último mes con dato
    function franja(lo, hi, clase) {
      var arr = [[x(iUlt), y(lastObs.v)]], rev = [];
      pron.forEach(function (d, k) { arr.push([x(n + k), y(d[hi])]); rev.unshift([x(n + k), y(d[lo])]); });
      var pts = arr.concat(rev).map(function (p) { return p[0].toFixed(1) + ',' + p[1].toFixed(1); }).join(' ');
      el('polygon', { points: pts, class: clase }, svg);
    }
    if (pron.length) { franja('i95', 's95', 'banda95'); franja('i80', 's80', 'banda80'); }
    var d1 = '', previo = false;
    obs.forEach(function (d, i) {
      if (d.v == null) { previo = false; return; }
      d1 += (previo ? 'L' : 'M') + x(i).toFixed(1) + ' ' + y(d.v).toFixed(1);
      previo = true;
    });
    el('path', { d: d1, class: 'linea' }, svg);
    if (pron.length) {
      var d2 = 'M' + x(iUlt).toFixed(1) + ' ' + y(lastObs.v).toFixed(1) + pron.map(function (d, k) {
        return 'L' + x(n + k).toFixed(1) + ' ' + y(d.p).toFixed(1);
      }).join('');
      el('path', { d: d2, class: 'linea linea--pron' }, svg);
      var lastP = pron[pron.length - 1];
      el('circle', { class: 'marca-azul anillo', cx: x(N - 1), cy: y(lastP.p), r: 4 }, svg);
      el('text', { class: 't-valor', x: x(N - 1) + 8, y: y(lastP.p) + 4 }, svg, G.f.eje(lastP.p, o.variable));
    }
    el('circle', { class: 'marca-azul anillo', cx: x(iUlt), cy: y(lastObs.v), r: 4 }, svg);
    /* Mira y punto de lectura. */
    var mira = el('line', { class: 'mira', y1: arriba, y2: H - abajo, visibility: 'hidden' }, svg);
    var punto = el('circle', { class: 'marca-azul anillo', r: 4, visibility: 'hidden' }, svg);
    var capa = el('rect', { class: 'golpe', x: izq, y: arriba, width: W - izq - der, height: H - arriba - abajo }, svg);
    var actual = -1;
    function lineas(i) {
      var f = fechas[i];
      if (i < n) {
        var d = obs[i];
        if (d.v == null) return ['Sin dato', G.f.mesCorto(f), 'El DANE no recogió ingresos este mes'];
        var l = [G.f.valor(d.v, o.variable), G.f.mesCorto(f) + ', observado'];
        if (d.se != null && o.variable === 'media_real') l.push('Error estándar de la encuesta: ' + G.f.pesos(d.se));
        return l;
      }
      var p = pron[i - n];
      return [G.f.valor(p.p, o.variable), G.f.mesCorto(f) + ', pronóstico',
        'Intervalo 80 %: ' + G.f.valor(p.i80, o.variable) + ' a ' + G.f.valor(p.s80, o.variable),
        'Intervalo 95 %: ' + G.f.valor(p.i95, o.variable) + ' a ' + G.f.valor(p.s95, o.variable)];
    }
    function ir(i, cx, cy) {
      i = Math.max(0, Math.min(N - 1, i));
      actual = i;
      var v = i < n ? obs[i].v : pron[i - n].p;
      if (v == null) v = t.min;
      mira.setAttribute('x1', x(i)); mira.setAttribute('x2', x(i)); mira.setAttribute('visibility', 'visible');
      punto.setAttribute('cx', x(i)); punto.setAttribute('cy', y(v)); punto.setAttribute('visibility', 'visible');
      var r = svg.getBoundingClientRect();
      Tip.show(lineas(i), cx != null ? cx : r.left + x(i), cy != null ? cy : r.top + y(v));
    }
    function salir() {
      mira.setAttribute('visibility', 'hidden'); punto.setAttribute('visibility', 'hidden'); Tip.hide(); actual = -1;
    }
    capa.addEventListener('pointermove', function (e) {
      var r = svg.getBoundingClientRect();
      ir(Math.round((e.clientX - r.left - izq) / (W - izq - der) * (N - 1)), e.clientX, e.clientY);
    });
    capa.addEventListener('pointerleave', salir);
    svg.addEventListener('blur', salir);
    svg.addEventListener('focus', function () { ir(iUlt); Tip.anunciar(lineas(iUlt).join('. ')); });
    svg.addEventListener('keydown', function (e) {
      var step = { ArrowLeft: -1, ArrowRight: 1, Home: -N, End: N }[e.key];
      if (step == null) { if (e.key === 'Escape') salir(); return; }
      e.preventDefault();
      ir((actual < 0 ? iUlt : actual) + step);
      Tip.anunciar(lineas(actual).join('. '));
    });
    return svg;
  };

  /* ---------- Gráfico 1: serie larga con períodos de gobierno ---------- */
  /* obs: [{fecha 'AAAA-MM', v|null}] contiguos; bandas: [{nombre, desde, hasta}] ('AAAA-MM');
     ventanas: [{desde, hasta, v, hueco}] promedios de 12 meses; cortes: [{fecha, texto}]. */
  G.lineaGobiernos = function (host, obs, bandas, ventanas, cortes, o) {
    host.textContent = '';
    var W = Math.max(host.clientWidth, 280), H = 250;
    var izq = 56, der = 12, arriba = 26, abajo = 26, N = obs.length;
    var idx = {};
    obs.forEach(function (d, i) { idx[d.fecha] = i; });
    var x = function (i) { return izq + i / (N - 1) * (W - izq - der); };
    var vals = obs.filter(function (d) { return d.v != null; }).map(function (d) { return d.v; });
    var t = nice(o.desdeCero ? 0 : Math.min.apply(null, vals), Math.max.apply(null, vals), 4);
    var y = function (v) { return arriba + (1 - (v - t.min) / (t.max - t.min)) * (H - arriba - abajo); };
    var svg = svgRoot(host, W, H, o.titulo);
    svg.setAttribute('tabindex', '0');
    var inicio = function (f) { return idx[f] != null ? idx[f] : 0; };
    var fin = function (f) { return idx[f] != null ? idx[f] : N - 1; };
    bandas.forEach(function (b, k) {
      var a = Math.max(0, inicio(b.desde)), c = Math.min(N - 1, fin(b.hasta));
      if (k % 2 === 0) el('rect', { class: 'franja-gob', x: x(a), y: arriba, width: Math.max(0, x(c) - x(a)), height: H - arriba - abajo }, svg);
      var centro = (x(a) + x(c)) / 2;
      el('text', { class: 't-banda', x: centro, y: arriba - 9, 'text-anchor': 'middle' }, svg, W < 520 ? b.corto : b.nombre);
    });
    t.ticks.forEach(function (v) {
      el('line', { x1: izq, x2: W - der, y1: y(v), y2: y(v), class: 'rejilla' }, svg);
      el('text', { x: izq - 6, y: y(v) + 4, 'text-anchor': 'end' }, svg, o.eje(v));
    });
    var cadaAnios = W < 520 ? 4 : 2;
    obs.forEach(function (d, i) {
      if (d.fecha.slice(5) === '01' && (+d.fecha.slice(0, 4)) % cadaAnios === 0) {
        el('line', { x1: x(i), x2: x(i), y1: H - abajo, y2: H - abajo + 4, class: 'eje' }, svg);
        el('text', { x: x(i), y: H - 8, 'text-anchor': 'middle' }, svg, d.fecha.slice(0, 4));
      }
    });
    el('line', { x1: izq, x2: W - der, y1: H - abajo, y2: H - abajo, class: 'eje' }, svg);
    var trazo = '', previo = false;
    obs.forEach(function (d, i) {
      if (d.v == null) { previo = false; return; }
      trazo += (previo ? 'L' : 'M') + x(i).toFixed(1) + ' ' + y(d.v).toFixed(1);
      previo = true;
    });
    el('path', { d: trazo, class: 'linea linea--fina' }, svg);
    var nCorte = 0;
    cortes.forEach(function (c) {
      if (idx[c.fecha] == null) return;
      var cx = x(idx[c.fecha]);
      el('line', { x1: cx, x2: cx, y1: arriba, y2: H - abajo, class: 'corte' }, svg);
      var derecha = cx + 6 + c.texto.length * 5.6 > W - 4;
      el('text', { class: 't-corte', x: derecha ? cx - 4 : cx + 4, y: H - abajo - 6 - 13 * (W < 560 ? nCorte : 0),
        'text-anchor': derecha ? 'end' : 'start' }, svg, c.texto);
      nCorte += 1;
    });
    ventanas.forEach(function (w) {
      var a = x(inicio(w.desde)), c = x(fin(w.hasta));
      el('line', { class: w.hueco ? 'ventana ventana--hueca' : 'ventana', x1: a, x2: c, y1: y(w.v), y2: y(w.v) }, svg);
    });
    var mira = el('line', { class: 'mira', y1: arriba, y2: H - abajo, visibility: 'hidden' }, svg);
    var punto = el('circle', { class: 'marca-azul anillo', r: 4, visibility: 'hidden' }, svg);
    var capa = el('rect', { class: 'golpe', x: izq, y: arriba, width: W - izq - der, height: H - arriba - abajo }, svg);
    var actual = -1;
    function lineas(i) {
      var d = obs[i];
      return d.v == null ? ['Sin dato', G.f.mesCorto(d.fecha), 'El DANE no recogió ingresos este mes'] : [o.valor(d.v), G.f.mesCorto(d.fecha)];
    }
    function ir(i, cx, cy) {
      i = Math.max(0, Math.min(N - 1, i));
      actual = i;
      var v = obs[i].v;
      mira.setAttribute('x1', x(i)); mira.setAttribute('x2', x(i)); mira.setAttribute('visibility', 'visible');
      punto.setAttribute('cx', x(i)); punto.setAttribute('cy', v == null ? y(t.min) : y(v));
      punto.setAttribute('visibility', v == null ? 'hidden' : 'visible');
      var r = svg.getBoundingClientRect();
      Tip.show(lineas(i), cx != null ? cx : r.left + x(i), cy != null ? cy : r.top + (v == null ? y(t.min) : y(v)));
    }
    function salir() { mira.setAttribute('visibility', 'hidden'); punto.setAttribute('visibility', 'hidden'); Tip.hide(); actual = -1; }
    capa.addEventListener('pointermove', function (e) {
      var r = svg.getBoundingClientRect();
      ir(Math.round((e.clientX - r.left - izq) / (W - izq - der) * (N - 1)), e.clientX, e.clientY);
    });
    capa.addEventListener('pointerleave', salir);
    svg.addEventListener('blur', salir);
    svg.addEventListener('focus', function () { ir(N - 1); Tip.anunciar(lineas(N - 1).join('. ')); });
    svg.addEventListener('keydown', function (e) {
      var paso = { ArrowLeft: -1, ArrowRight: 1, PageUp: -12, PageDown: 12, Home: -N, End: N }[e.key];
      if (paso == null) { if (e.key === 'Escape') salir(); return; }
      e.preventDefault();
      ir((actual < 0 ? N - 1 : actual) + paso);
      Tip.anunciar(lineas(actual).join('. '));
    });
    return svg;
  };

  /* ---------- Gráfico 3: mancuernas (antes y después) ---------- */
  G.mancuernas = function (host, filas, o) {
    host.textContent = '';
    var W = Math.max(host.clientWidth, 260);
    var izq = Math.min(150, Math.round(W * 0.3)), der = 64, alto = 38, arriba = 6, abajo = 28;
    var H = arriba + filas.length * alto + abajo;
    var vals = [];
    filas.forEach(function (r) { vals.push(r.a, r.b); });
    var t = nice(Math.min.apply(null, vals) - (Math.max.apply(null, vals) - Math.min.apply(null, vals)) * 0.18,
      Math.max.apply(null, vals) + (Math.max.apply(null, vals) - Math.min.apply(null, vals)) * 0.18, 4);
    var x = function (v) { return izq + 30 + (v - t.min) / (t.max - t.min) * (W - izq - der - 60); };
    var svg = svgRoot(host, W, H, o.titulo);
    t.ticks.forEach(function (v) {
      el('line', { x1: x(v), x2: x(v), y1: arriba, y2: H - abajo, class: 'rejilla' }, svg);
      el('text', { x: x(v), y: H - abajo + 16, 'text-anchor': 'middle' }, svg, o.eje(v));
    });
    filas.forEach(function (r, i) {
      var yc = arriba + i * alto + alto / 2;
      var g = el('g', { class: 'fila-foco', tabindex: 0, role: 'img', 'aria-label': o.leer(r) }, svg);
      el('rect', { class: 'golpe', x: 0, y: yc - alto / 2, width: W, height: alto }, g);
      el('text', { x: 0, y: yc + 4, class: 't-fuerte' }, g, r.etiqueta);
      el('line', { class: 'union', x1: x(r.a), x2: x(r.b), y1: yc, y2: yc }, g);
      el('circle', { class: 'hueco', cx: x(r.a), cy: yc, r: 5 }, g);
      el('circle', { class: 'marca-azul anillo', cx: x(r.b), cy: yc, r: 5 }, g);
      var sube = r.b >= r.a;
      el('text', { x: x(r.a) + (sube ? -10 : 10), y: yc + 4, 'text-anchor': sube ? 'end' : 'start' }, g, o.valor(r.a));
      el('text', { class: 't-valor', x: x(r.b) + (sube ? 10 : -10), y: yc + 4, 'text-anchor': sube ? 'start' : 'end' }, g, o.valor(r.b));
      el('text', { class: 't-valor', x: W, y: yc + 4, 'text-anchor': 'end' }, g, G.f.pct(100 * (r.b / r.a - 1), 0, true));
      ligar(g, function () { return o.tip(r); });
    });
    return svg;
  };

  /* ---------- Gráfico 4: barras divergentes apiladas ---------- */
  G.barrasDivergentes = function (host, filas, o) {
    host.textContent = '';
    var W = Math.max(host.clientWidth, 280);
    var izq = Math.min(190, Math.round(W * 0.3)), der = 84, alto = 44, arriba = 6, abajo = 30;
    var H = arriba + filas.length * alto + abajo;
    var ext = [0];
    filas.forEach(function (r) {
      var pos = 0, neg = 0;
      r.partes.forEach(function (p) { if (p.v >= 0) pos += p.v; else neg += p.v; });
      ext.push(pos, neg, r.total);
    });
    var t = nice(Math.min.apply(null, ext), Math.max.apply(null, ext), 5);
    var x = function (v) { return izq + (v - t.min) / (t.max - t.min) * (W - izq - der); };
    var svg = svgRoot(host, W, H, o.titulo);
    t.ticks.forEach(function (v) {
      el('line', { x1: x(v), x2: x(v), y1: arriba, y2: H - abajo, class: v === 0 ? 'cero' : 'rejilla' }, svg);
      el('text', { x: x(v), y: H - abajo + 16, 'text-anchor': 'middle' }, svg, G.f.dec(v, 0));
    });
    filas.forEach(function (r, i) {
      var yc = arriba + i * alto + alto / 2;
      var g = el('g', { class: 'fila-foco', tabindex: 0, role: 'img', 'aria-label': o.leer(r) }, svg);
      el('rect', { class: 'golpe', x: 0, y: yc - alto / 2, width: W, height: alto }, g);
      el('text', { x: 0, y: yc + 4, class: r.destacada ? 't-valor' : 't-fuerte' }, g, r.etiqueta);
      var pos = 0, neg = 0;
      r.partes.forEach(function (p) {
        var a, b;
        if (p.v >= 0) { a = pos; b = pos + p.v; pos = b; } else { b = neg; a = neg + p.v; neg = a; }
        var ancho = Math.max(0, x(b) - x(a) - 2);
        if (ancho > 0) {
          el('rect', { x: x(a) + 1, y: yc - 10, width: ancho, height: 20, class: p.clase }, g);
        }
      });
      el('rect', { x: x(r.total) - 1.5, y: yc - 15, width: 3, height: 30, class: 'marca-tinta' }, g);
      el('text', { class: 't-valor', x: Math.max(x(r.total), x(Math.max(pos, 0))) + 10, y: yc + 4 }, g,
        G.f.pp(r.total, 1));
      ligar(g, function () { return o.tip(r); });
    });
    return svg;
  };

  /* ---------- Gráfico 5: tira de sensibilidad ---------- */
  G.tiraSensibilidad = function (host, filas, o) {
    host.textContent = '';
    var W = Math.max(host.clientWidth, 280);
    var izq = Math.min(190, Math.round(W * 0.3)), der = 96, alto = 40, arriba = 6, abajo = 30;
    var H = arriba + filas.length * alto + abajo;
    var vals = [];
    filas.forEach(function (r) { r.items.forEach(function (it) { vals.push(it.v); }); });
    var t = nice(Math.min.apply(null, vals), Math.max.apply(null, vals), 5);
    var x = function (v) { return izq + (v - t.min) / (t.max - t.min) * (W - izq - der); };
    var svg = svgRoot(host, W, H, o.titulo);
    t.ticks.forEach(function (v) {
      el('line', { x1: x(v), x2: x(v), y1: arriba, y2: H - abajo, class: v === 0 ? 'cero' : 'rejilla' }, svg);
      el('text', { x: x(v), y: H - abajo + 16, 'text-anchor': 'middle' }, svg, G.f.pct(v, 0, false));
    });
    filas.forEach(function (r, i) {
      var yc = arriba + i * alto + alto / 2;
      var g = el('g', { class: 'fila-foco', tabindex: 0, role: 'img', 'aria-label': o.leer(r) }, svg);
      el('rect', { class: 'golpe', x: 0, y: yc - alto / 2, width: W, height: alto }, g);
      el('text', { x: 0, y: yc + 4, class: 't-fuerte' }, g, r.etiqueta);
      var vs = r.items.map(function (it) { return it.v; });
      el('line', { class: 'union', x1: x(Math.min.apply(null, vs)), x2: x(Math.max.apply(null, vs)), y1: yc, y2: yc }, g);
      r.items.slice().sort(function (a, b) { return (a.base ? 1 : 0) - (b.base ? 1 : 0); }).forEach(function (it) {
        var c = el('circle', { class: it.base ? 'marca-azul anillo' : 'hueco', cx: x(it.v), cy: yc, r: it.base ? 6 : 4.5 }, g);
        var hit = el('circle', { class: 'golpe', cx: x(it.v), cy: yc, r: 12 }, g);
        hit.addEventListener('pointermove', function (e) { e.stopPropagation(); Tip.show(o.tipItem(r, it), e.clientX, e.clientY); });
        hit.addEventListener('pointerleave', Tip.hide);
        void c;
      });
      el('text', { class: 't-valor', x: W, y: yc + 4, 'text-anchor': 'end' }, g,
        G.f.dec(Math.min.apply(null, vs), 1) + ' a ' + G.f.dec(Math.max.apply(null, vs), 1));
      g.addEventListener('focus', function () { Tip.sobreElemento(g, o.tipFila(r)); Tip.anunciar(o.tipFila(r).join('. ')); });
      g.addEventListener('blur', Tip.hide);
    });
    return svg;
  };
})();
