/* Compone la página a partir de window.GEIH_DATOS (generado por publicar.py).
   Todo texto con cifras se calcula aquí, así que cambia solo con cada nueva ejecución. */
(function () {
  'use strict';
  var G = window.GEIH;
  var D = window.GEIH_DATOS;
  var f = G.f, E = G.etiquetas;

  function $(id) { return document.getElementById(id); }
  function mostrarError(msg) {
    var n = $('error');
    n.textContent = msg;
    n.hidden = false;
  }
  /* Inserta texto con cifras en negrita: partes = ['texto', {b: 'cifra'}, ...]. */
  function frase(nodo, partes) {
    nodo.textContent = '';
    partes.forEach(function (p) {
      if (typeof p === 'string') nodo.appendChild(document.createTextNode(p));
      else { var b = document.createElement('b'); b.textContent = p.b; nodo.appendChild(b); }
    });
  }
  function buscar(lista, pred) { return (lista || []).filter(pred)[0]; }

  if (!D || D.esquema !== 2) {
    mostrarError('No se encontraron datos válidos. Ejecute «python publicar.py» para generarlos.');
    return;
  }

  var anios = D.periodo.anios, A = anios[0], B = anios[1];
  var estado = { universo: 'todos', universoD: 'todos', variable: 'media_real', grupoGob: 'asalariados', variableGob: 'media_real', medidaGob: 'dentro' };
  var GRUPOS_SERIE = ['asalariados', 'publico', 'particular', 'cuenta_propia', 'ocupados_remunerables'];
  var ESCENARIOS = ['base', 'sin_ingresos_cero', 'recorte_p99', 'sin_primer_mes', 'smmlv_unico_por_ano'];
  var VARIABLES = ['media_real', 'mediana_real', 'mediana_hora_real', 'ocupados'];
  var CAMPO = { media_real: 'media', mediana_real: 'mediana', mediana_hora_real: 'mediana_hora', ocupados: 'ocupados' };

  var inter = function (g, u) { return buscar(D.intervalos, function (r) { return r.grupo === g && r.universo === u; }); };
  var vari = function (g, u) { return buscar(D.variaciones, function (r) { return r.grupo === g && r.universo === u; }); };
  var hora = function (g, a) { return buscar(D.horas, function (r) { return r.grupo === g && r.anio === a; }); };
  var gl = function (g) { return E.grupos[g] || g; };
  var baseTxt = f.mesLargoNum(D.periodo.base[0], D.periodo.base[1]);

  /* ---------- Portada y ficha ---------- */
  function portada() {
    document.querySelectorAll('[data-dato="base"]').forEach(function (n) { n.textContent = baseTxt; });
    document.querySelectorAll('[data-dato="anio-i"]').forEach(function (n) { n.textContent = A; });
    document.querySelectorAll('[data-dato="anio-f"]').forEach(function (n) { n.textContent = B; });
    var ultimo = D.serie && D.serie.length ? D.serie[D.serie.length - 1].fecha : null;
    var primero = D.serie && D.serie.length ? D.serie[0].fecha : null;
    var gobs = nombresGobiernos();
    frase($('entradilla'), [
      'Cuánto cambió, en pesos de ' + baseTxt + ', lo que ganan los ocupados durante ',
      { b: gobs.length ? 'los últimos ' + (NUMERO[gobs.length] || gobs.length) + ' períodos presidenciales' : 'el período analizado' },
      ', medido con el mismo criterio para todos, y qué se espera para los próximos meses.'
    ]);
    var filas = [
      ['Fuente', 'DANE · GEIH'],
      ['Datos', primero && ultimo ? f.mesCorto(primero) + ' a ' + f.mesCorto(ultimo) : baseTxt],
      ['Períodos presidenciales', gobs.length ? gobs.map(function (g) { return g.nombre; }).join(', ') : 'sin dato'],
      ['Ejecución', f.fechaHora(D.ejecucion_utc || D.generado_utc)],
      ['Versión del código', D.commit || 'sin dato']
    ];
    var dl = $('ficha');
    dl.textContent = '';
    filas.forEach(function (fila) {
      var div = document.createElement('div');
      var dt = document.createElement('dt'); dt.textContent = fila[0];
      var dd = document.createElement('dd'); dd.textContent = fila[1];
      div.appendChild(dt); div.appendChild(dd); dl.appendChild(div);
    });
  }

  /* ---------- Gobiernos ---------- */
  var GRUPOS_GOB = ['asalariados', 'particular', 'publico', 'cuenta_propia', 'ocupados_remunerables'];
  var VARIABLES_GOB = ['media_real', 'mediana_real', 'mediana_hora_real', 'ocupados', 'smmlv_real'];
  var CORTO = { p1: '2002–06', p2: '2006–10', p3: '2010–14', p4: '2014–18', p5: '2018–22', p6: '2022–26' };
  var NUMERO = { 1: 'un', 2: 'dos', 3: 'tres', 4: 'cuatro', 5: 'cinco', 6: 'seis', 7: 'siete', 8: 'ocho' };
  var CORTES = [{ fecha: '2006-01', texto: 'Ruptura ECH–GEIH' }, { fecha: '2010-01', texto: 'Cambio de fuente' }, { fecha: '2021-01', texto: 'Cambio de fuente' }];
  function gobFilas(g, v) {
    var grupo = v === 'smmlv_real' ? 'smmlv' : g;
    return (D.gobiernos || []).filter(function (r) { return r.grupo === grupo && r.variable === v; });
  }
  function etiquetaGob(r) { return r.gobierno; }
  function nombresGobiernos() {
    return gobFilas('asalariados', 'media_real').map(function (r) { return { nombre: r.gobierno, clave: r.clave }; });
  }
  function sumarMeses(ym, k) {
    var p = ym.split('-'), n = (+p[0]) * 12 + (+p[1] - 1) + k;
    return Math.floor(n / 12) + '-' + ('0' + (n % 12 + 1)).slice(-2);
  }
  function serieContigua(g, v) {
    var mapa = {}, fechas = [];
    if (v === 'smmlv_real') { (D.smmlv_real || []).forEach(function (r) { mapa[r.fecha] = r.v; fechas.push(r.fecha); }); }
    else (D.serie || []).forEach(function (r) {
      if (r.grupo !== g) return;
      mapa[r.fecha] = r[CAMPO[v]];
      fechas.push(r.fecha);
    });
    if (!fechas.length) return [];
    fechas.sort();
    var out = [], c = fechas[0], fin = fechas[fechas.length - 1];
    while (c <= fin) { out.push({ fecha: c, v: mapa[c] == null ? null : mapa[c] }); c = sumarMeses(c, 1); }
    return out;
  }
  function cobertura(g, desde, hasta) {
    var xs = (D.serie || []).filter(function (r) { return r.grupo === g && r.fecha >= desde && r.fecha <= hasta && r.cobertura != null; });
    if (!xs.length) return null;
    return xs.reduce(function (a, r) { return a + r.cobertura; }, 0) / xs.length;
  }

  function marcaDesplazada(r) { return r.desplazada ? ' ‡' : ''; }

  function textoGobiernos() {
    var g = estado.grupoGob, v = estado.variableGob;
    var filas = gobFilas(g, v).filter(function (r) { return r.dentro != null; });
    if (!filas.length) { $('txt-gobiernos').textContent = 'Sin comparación por gobierno en esta ejecución.'; $('aviso-gobiernos').hidden = true; return; }
    var sujeto = v === 'smmlv_real' ? 'El salario mínimo legal real' : (E.variablesLargo[v].charAt(0).toUpperCase() + E.variablesLargo[v].slice(1) + ' de ' + gl(g).toLowerCase());
    var partes = [sujeto + ' cambió entre el primer y el último año de cada período presidencial: '];
    filas.forEach(function (r, i) {
      partes.push('período ' + r.gobierno + ' ', { b: f.pct(r.dentro, 1, true) + (r.cruza ? ' †' : '') + marcaDesplazada(r) }, i < filas.length - 1 ? '; ' : '.');
    });
    partes.push(' Es la misma regla para todos: promedio de 12 meses en pesos constantes de ' + baseTxt + '.');
    frase($('txt-gobiernos'), partes);
    var av = $('aviso-gobiernos');
    var c19 = cobertura(g, '2019-01', '2019-12'), c21 = cobertura(g, '2021-01', '2021-12');
    var t = '† La comparación cruza un cambio de fuente: de 2002 a 2009 la serie es la MESEP homologada, de 2010 a 2020 la GEIH empalmada y desde 2021 el marco 2018. ' +
      '‡ El último año se adelanta un año por falta de datos. En 2006 y 2007 no hay microdatos y entre 2005 y 2008 la encuesta cambia (de la ECH a la GEIH), por lo que no se compara a través de ese corte. ' +
      'Entre marzo y julio de 2020 no se recogieron ingresos.';
    if (c19 != null && c21 != null && v !== 'ocupados' && v !== 'smmlv_real') {
      t += ' La proporción de ocupados del grupo con ingreso reportado fue ' + f.pct(100 * c19, 0, false) + ' en 2019 y ' + f.pct(100 * c21, 0, false) + ' en 2021.';
    }
    var ob = serieContigua(g, v), dic = null, ene = null;
    ob.forEach(function (r) { if (r.fecha === '2020-12') dic = r.v; if (r.fecha === '2021-01') ene = r.v; });
    if (dic != null && ene != null && v !== 'smmlv_real') {
      t += ' En esta serie, enero de 2021 es ' + f.pct(100 * (ene / dic - 1), 0, true) + ' frente a diciembre de 2020: parte de ese salto es del cambio de fuente, no solo de la economía.';
    }
    av.textContent = t;
    av.hidden = false;
  }

  function lineaGob() {
    var g = estado.grupoGob, v = estado.variableGob;
    var host = $('lienzo-g0');
    var filas = gobFilas(g, v);
    var obs = serieContigua(g, v);
    if (!filas.length || !obs.length) { host.textContent = 'Sin serie larga en esta ejecución.'; return; }
    var largo = E.variablesLargo[v];
    $('cap-g0').textContent = largo.charAt(0).toUpperCase() + largo.slice(1) + (v === 'smmlv_real' ? '' : ', ' + gl(g).toLowerCase()) +
      (v === 'ocupados' ? '' : ' (pesos de ' + baseTxt + ')') + ': estimación mensual y promedio de 12 meses';
    var bandas = filas.map(function (r) { return { nombre: etiquetaGob(r), corto: CORTO[r.clave] || r.gobierno, desde: r.desde, hasta: r.hasta }; });
    
    var ventanas = [];
    filas.forEach(function (r) {
      if (r.inicial != null) ventanas.push({ desde: r.desde, hasta: sumarMeses(r.desde, 11), v: r.inicial });
      ventanas.push({ desde: r.ult_desde, hasta: r.ult_hasta, v: r.final, hueco: !!r.cruza });
    });
    var primera = obs.filter(function (d) { return d.v != null; })[0];
    var cortes = v === 'smmlv_real' ? [] : CORTES.filter(function (c) { return primera && primera.fecha < c.fecha; });
    G.lineaGobiernos(host, obs, bandas, ventanas, cortes, {
      titulo: largo + ' por mes y promedio de 12 meses del primer y último año de cada gobierno. Use las flechas del teclado para recorrer los meses.',
      eje: function (x) { return f.eje(x, v); }, valor: function (x) { return f.valor(x, v); }
    });
    G.tabla($('tabla-g0'), ['Período', 'Primer año', 'Último año', 'Cambio'], filas.map(function (r) {
      return { celdas: [etiquetaGob(r) + marcaDesplazada(r), r.inicial != null ? f.valor(r.inicial, v) : '—', f.valor(r.final, v),
        r.dentro != null ? f.pct(r.dentro, 1, true) + (r.cruza ? ' †' : '') : '—'] };
    }));
    var ley = $('leyenda-g0');
    ley.textContent = '';
    [['llave--linea', 'Estimación mensual'], ['llave--ventana', 'Promedio de 12 meses (primer y último año)'],
      ['', 'Franjas grises alternas: períodos presidenciales. Línea punteada: cambio de fuente. Los meses sin línea no tienen ingresos recogidos.']]
      .forEach(function (p) {
        var s = document.createElement('span');
        if (p[0]) { var k = document.createElement('i'); k.className = 'llave ' + p[0]; s.appendChild(k); }
        s.appendChild(document.createTextNode(p[1])); ley.appendChild(s);
      });
  }

  function barrasGob() {
    var g = estado.grupoGob, v = estado.variableGob, m = estado.medidaGob;
    var host = $('lienzo-gg');
    var todas = gobFilas(g, v);
    var dentro = m === 'dentro';
    var filas = todas.filter(function (r) { return dentro ? r.dentro != null : r.vs_anterior != null; }).map(function (r, i, arr) {
      var previo = todas[todas.indexOf(r) - 1];
      return dentro
        ? { etiqueta: etiquetaGob(r) + marcaDesplazada(r), v: r.dentro, lo: r.dentro_inf, hi: r.dentro_sup, hueco: !!r.cruza, r: r, ini: r.inicial, fin: r.final, anual: r.dentro_anual }
        : { etiqueta: r.gobierno + ' frente a ' + (previo ? previo.gobierno : '') + marcaDesplazada(r), v: r.vs_anterior, lo: r.vs_inf, hi: r.vs_sup, hueco: !!r.vs_cruza, r: r,
            ini: previo ? previo.final : null, fin: r.final, anual: r.vs_anual };
    });
    var largo = E.variablesLargo[v];
    $('cap-gg').textContent = 'Cambio real ' + (dentro ? 'entre el primer y el último año de cada gobierno' : 'del último año de cada gobierno frente al último año del anterior') +
      ': ' + largo + (v === 'smmlv_real' ? '' : ', ' + gl(g).toLowerCase());
    if (!filas.length) { host.textContent = 'Sin datos para esta medida.'; return; }
    G.puntosConIntervalo(host, filas, {
      titulo: 'Cambio de ' + largo + ' ' + (dentro ? 'dentro de cada gobierno' : 'frente al gobierno anterior'),
      leer: function (r) { return r.etiqueta + ': ' + f.pct(r.v) + (r.lo != null ? ', intervalo aproximado ' + f.pct(r.lo) + ' a ' + f.pct(r.hi) : '') + (r.hueco ? '; cruza un cambio de fuente' : ''); },
      tip: function (r) {
        var l = [f.pct(r.v), r.etiqueta, f.valor(r.ini, v) + ' → ' + f.valor(r.fin, v), 'Por año: ' + f.pct(r.anual, 1, true)];
        if (r.lo != null) l.push('Intervalo 95 % aprox.: ' + f.pct(r.lo) + ' a ' + f.pct(r.hi));
        if (r.hueco) l.push('Cruza un cambio de fuente');
        return l;
      }
    });
    G.tabla($('tabla-gg'), ['Comparación', 'Valor inicial', 'Valor final', 'Cambio', 'Por año', 'Intervalo 95 %'], filas.map(function (r) {
      return { celdas: [r.etiqueta + (r.hueco ? ' †' : ''), f.valor(r.ini, v), f.valor(r.fin, v), f.pct(r.v, 1, true), f.pct(r.anual, 1, true),
        r.lo != null ? f.pct(r.lo) + ' a ' + f.pct(r.hi) : '—'] };
    }));
    var ley = $('leyenda-gg');
    ley.textContent = '';
    [['llave--punto', 'Comparación en una sola fuente'], ['llave--hueco', 'Cruza el cambio de fuente (†)']].forEach(function (p) {
      var s = document.createElement('span'), k = document.createElement('i');
      k.className = 'llave ' + p[0]; s.appendChild(k); s.appendChild(document.createTextNode(p[1])); ley.appendChild(s);
    });
  }

  function cuadroGob() {
    var v = estado.variableGob;
    var host = $('tabla-cg');
    var gobs = nombresGobiernos();
    if (!gobs.length) { host.textContent = 'Sin comparación por gobierno en esta ejecución.'; return; }
    $('cap-cg').textContent = 'Cambio de la ' + E.variablesLargo[v] + ' en cada gobierno, por grupo';
    var grupos = v === 'smmlv_real' ? ['smmlv'] : GRUPOS_GOB;
    G.tabla(host, ['Grupo'].concat(gobs.map(function (x) { return x.nombre; })), grupos.map(function (g) {
      var filas = gobFilas(g, v);
      return { destacada: g === estado.grupoGob, celdas: [g === 'smmlv' ? 'Salario mínimo legal' : gl(g)].concat(gobs.map(function (x) {
        var r = buscar(filas, function (y) { return y.clave === x.clave; });
        return r && r.dentro != null ? f.pct(r.dentro, 1, true) + (r.cruza ? ' †' : '') + marcaDesplazada(r) : '—';
      })) };
    }));
  }

  function gobiernos() { textoGobiernos(); cuadroGob(); }

  /* ---------- Resumen ---------- */
  function resumen() {
    var guia = $('cifra-guia');
    guia.textContent = '';
    var cg = gobFilas('asalariados', 'media_real');
    if (cg.length) {
      var intro = document.createElement('p'); intro.className = 'cifra-guia__texto';
      intro.textContent = 'Cambio real de la media del ingreso de los asalariados entre el primer y el último año de cada gobierno.';
      var dl = document.createElement('dl'); dl.className = 'cifras4';
      cg.forEach(function (r) {
        var div = document.createElement('div');
        var dt = document.createElement('dt'); dt.textContent = etiquetaGob(r);
        var dd = document.createElement('dd'); dd.textContent = f.pct(r.dentro, 1, true) + (r.cruza ? '\u00a0†' : '');
        div.appendChild(dt); div.appendChild(dd); dl.appendChild(div);
      });
      guia.appendChild(intro); guia.appendChild(dl);
    }
    var ol = $('hallazgos');
    ol.textContent = '';
    function add(partes) { var li = document.createElement('li'); frase(li, partes); ol.appendChild(li); }

    if (cg.length) {
      var ant = cg.filter(function (r) { return r.vs_anterior != null; });
      var p1 = ['Frente al último año del gobierno anterior, la media de los asalariados cambió: '];
      ant.forEach(function (r, i) {
        p1.push('período ' + r.gobierno + ' ', { b: f.pct(r.vs_anterior, 1, true) + (r.vs_cruza ? ' †' : '') }, i < ant.length - 1 ? '; ' : '.');
      });
      p1.push(' † indica que la comparación cruza un cambio de fuente (2010 o 2021); ‡, que el último año se adelantó por falta de datos. De marzo a julio de 2020 no se recogieron ingresos.');
      add(p1);
    }
    var todos = (D.intervalos || []).filter(function (r) { return r.universo === 'todos'; })
      .sort(function (a, b) { return b.variacion - a.variacion; });
    if (todos.length > 1) {
      var mx = todos[0], mn = todos[todos.length - 1];
      var partes = ['Entre grupos, el mayor cambio es el de ' + gl(mx.grupo).toLowerCase() + ' (', { b: f.pct(mx.variacion) },
        ') y el menor, el de ' + gl(mn.grupo).toLowerCase() + ' (', { b: f.pct(mn.variacion) }, ').'];
      if (mn.inf95 <= 0 && mn.sup95 >= 0) partes.push(' El intervalo aproximado de este último incluye el cero.');
      add(partes);
    }
    var h1 = hora('asalariados', A), h2 = hora('asalariados', B), va = vari('asalariados', 'todos');
    if (h1 && h2 && va) {
      add(['Las horas semanales usuales de los asalariados pasaron de ', { b: f.dec(h1.horas, 1) }, ' a ', { b: f.dec(h2.horas, 1) },
        '. La mediana del ingreso por hora cambió ', { b: f.pct(100 * (h2.mediana_hora / h1.mediana_hora - 1), 0) },
        ', frente a ', { b: f.pct(va.variacion, 0) }, ' de la media mensual.']);
    }
    var vm = vari('asalariados', 'superior_minimo_nominal');
    if (vm && va) {
      add(['Entre los asalariados que ganan más que el mínimo legal el cambio es ', { b: f.pct(vm.variacion) },
        ', ' + (vm.variacion < va.variacion ? 'menor' : 'mayor') + ' que el ', { b: f.pct(va.variacion) }, ' del universo completo.']);
    }
    var sens = (D.sensibilidad || []).filter(function (r) { return r.grupo === 'asalariados' && r.universo === 'todos'; });
    if (sens.length) {
      var ordenado = sens.slice().sort(function (a, b) { return a.media - b.media; });
      add(['Según el supuesto metodológico, el cambio de los asalariados oscila entre ', { b: f.pct(ordenado[0].media) },
        ' y ', { b: f.pct(ordenado[ordenado.length - 1].media) }, '.']);
    }
    var pr = pronosticoAsalariados();
    if (pr) {
      add(['Para ' + f.mesLargo(pr.fecha) + ', la media de los asalariados se proyecta en ', { b: f.pesos(pr.p) },
        ' (intervalo del 80 %: ' + f.pesos(pr.i80) + ' a ' + f.pesos(pr.s80) + ').']);
    }
  }
  function pronosticoAsalariados() {
    if (!D.pronostico) return null;
    var fil = D.pronostico.filas.filter(function (r) { return r.grupo === 'asalariados' && r.variable === 'media_real'; });
    return fil.length ? fil[fil.length - 1] : null;
  }

  /* ---------- Controles segmentados ---------- */
  function segmentado(id, opciones, actual, alElegir) {
    var host = $(id);
    host.textContent = '';
    opciones.forEach(function (op) {
      var b = document.createElement('button');
      b.type = 'button'; b.textContent = op.texto;
      b.setAttribute('aria-pressed', String(op.valor === actual()));
      b.addEventListener('click', function () {
        alElegir(op.valor);
        Array.prototype.forEach.call(host.children, function (c, i) {
          c.setAttribute('aria-pressed', String(opciones[i].valor === op.valor));
        });
      });
      host.appendChild(b);
    });
  }

  /* ---------- Gráfico 1 ---------- */
  function comparacion() {
    var u = estado.universo;
    var filas = (D.intervalos || []).filter(function (r) { return r.universo === u; })
      .sort(function (a, b) { return b.variacion - a.variacion; })
      .map(function (r) { return { etiqueta: gl(r.grupo), v: r.variacion, lo: r.inf95, hi: r.sup95, grupo: r.grupo }; });
    var host = $('lienzo-g1');
    if (!filas.length) { host.textContent = 'Sin intervalos en esta ejecución.'; return; }
    G.puntosConIntervalo(host, filas, {
      titulo: 'Variación real de la media, ' + E.universos[u],
      leer: function (r) { return r.etiqueta + ': ' + f.pct(r.v) + ', intervalo aproximado ' + f.pct(r.lo) + ' a ' + f.pct(r.hi); },
      tip: function (r) { return [f.pct(r.v), r.etiqueta, 'Intervalo 95 % aprox.: ' + f.pct(r.lo) + ' a ' + f.pct(r.hi)]; }
    });
    G.tabla($('tabla-g1'), ['Grupo', 'Variación', 'Límite inferior', 'Límite superior', 'Media ' + A, 'Media ' + B], filas.map(function (r) {
      var vv = vari(r.grupo, u);
      return { celdas: [r.etiqueta, f.pct(r.v), f.pct(r.lo), f.pct(r.hi), vv ? f.pesos(vv.inicio) : '', vv ? f.pesos(vv.fin) : ''] };
    }), { caption: E.universos[u] });
    var txt = {
      todos: 'Incluye todos los ocupados con ingreso válido, también quienes ganan menos que el mínimo.',
      superior_minimo_nominal: 'Deja solo a quienes ganan más que el salario mínimo vigente en el mes de la encuesta.',
      superior_umbral_real_fijo: 'Deja solo a quienes ganan más que un valor real constante, expresado en pesos de ' + baseTxt + '.'
    }[u];
    frase($('txt-comparacion'), ['Cada punto es la variación de la media del ingreso real entre los mismos meses de ' + A + ' y ' + B +
      '; la barra es el intervalo aproximado del 95 %. ' + txt]);
  }

  /* ---------- Gráfico 2 y pronóstico ---------- */
  function serie() {
    var v = estado.variable;
    var host = $('lienzo-g2');
    host.textContent = '';
    if (!D.serie) { host.textContent = 'Sin serie mensual en esta ejecución.'; return; }
    $('cap-g2').textContent = (E.variablesLargo[v].charAt(0).toUpperCase() + E.variablesLargo[v].slice(1)) +
      (v === 'ocupados' ? '' : ' (pesos de ' + baseTxt + ')') + ', por grupo: observado y pronóstico';
    var filasTabla = [], pendientes = [];
    GRUPOS_SERIE.forEach(function (g) {
      var se = {};
      D.serie.forEach(function (r) { if (r.grupo === g) se[r.fecha] = r.se; });
      var obs = serieContigua(g, v).map(function (r) { return { fecha: r.fecha, v: r.v, se: se[r.fecha] }; });
      if (!obs.some(function (r) { return r.v != null; })) obs = [];
      var pron = D.pronostico ? D.pronostico.filas.filter(function (r) { return r.grupo === g && r.variable === v; }) : [];
      if (!obs.length) return;
      var panel = document.createElement('div'); panel.className = 'panel';
      var h = document.createElement('h3'); h.className = 'panel__titulo'; h.textContent = gl(g);
      var val = document.createElement('p'); val.className = 'panel__valor';
      var ult = obs.filter(function (r) { return r.v != null; }).pop();
      val.textContent = f.mesCorto(ult.fecha) + ': ' + f.valor(ult.v, v) +
        (pron.length ? ' · ' + f.mesCorto(pron[pron.length - 1].fecha) + ': ' + f.valor(pron[pron.length - 1].p, v) : '');
      var lienzo = document.createElement('div');
      panel.appendChild(h); panel.appendChild(val); panel.appendChild(lienzo);
      host.appendChild(panel);
      pendientes.push(function () {
        G.panelAbanico(lienzo, obs, pron, {
          variable: v,
          titulo: gl(g) + ': ' + E.variablesLargo[v] + '. Use las flechas del teclado para recorrer los meses.'
        });
      });
      pron.forEach(function (p) {
        filasTabla.push({ celdas: [gl(g), f.mesCorto(p.fecha), f.valor(p.p, v), f.valor(p.i80, v) + ' a ' + f.valor(p.s80, v),
          f.valor(p.i95, v) + ' a ' + f.valor(p.s95, v)] });
      });
    });
    pendientes.forEach(function (dibujar) { dibujar(); });
    G.tabla($('tabla-g2'), ['Grupo', 'Mes', 'Pronóstico', 'Intervalo 80 %', 'Intervalo 95 %'], filasTabla);
    var ley = $('leyenda-g2');
    ley.textContent = '';
    [['llave--linea', 'Observado'], ['llave--discontinua', 'Pronóstico central'], ['llave--banda', 'Intervalos del 80 % y del 95 %']]
      .forEach(function (p) {
        var s = document.createElement('span'), k = document.createElement('i');
        k.className = 'llave ' + p[0]; s.appendChild(k); s.appendChild(document.createTextNode(p[1])); ley.appendChild(s);
      });
    var primero = D.serie[0].fecha, ult2 = D.serie[D.serie.length - 1].fecha;
    var h2 = D.pronostico && D.pronostico.supuestos ? D.pronostico.supuestos.horizonte : null;
    frase($('txt-serie'), ['La serie estima cada mes por separado, de ' + f.mesLargo(primero) + ' a ' + f.mesLargo(ult2) + '.' +
      (h2 ? ' Después del último dato aparece el pronóstico a ' + h2 + ' meses. Pase el cursor o use las flechas para leer cada mes.' : '')]);
    cuadroPronostico();
  }

  function cuadroPronostico() {
    var host = $('tabla-pronostico');
    host.textContent = '';
    if (!D.pronostico) { host.textContent = 'Sin pronóstico en esta ejecución.'; return; }
    var v = estado.variable;
    $('cap-c1').textContent = 'Pronóstico de la ' + E.variablesLargo[v] + ', con intervalo del 80 %';
    var fechas = [];
    D.pronostico.filas.forEach(function (r) { if (r.variable === v && fechas.indexOf(r.fecha) < 0) fechas.push(r.fecha); });
    var filas = GRUPOS_SERIE.map(function (g) {
      return {
        celdas: [gl(g)].concat(fechas.map(function (fe) {
          var r = buscar(D.pronostico.filas, function (x) { return x.grupo === g && x.variable === v && x.fecha === fe; });
          return r ? { texto: f.valor(r.p, v), pie: f.valor(r.i80, v) + ' a ' + f.valor(r.s80, v) } : '';
        }))
      };
    });
    G.tabla(host, ['Grupo'].concat(fechas.map(f.mesCorto)), filas);
    var sup = D.pronostico.supuestos || {};
    var nota = $('nota-smmlv');
    nota.textContent = sup.incremento_smmlv_pct == null
      ? 'El SMMLV del año siguiente se supone con un incremento igual a la inflación de los últimos 12 meses (SMMLV real constante).'
      : 'El SMMLV del año siguiente se supone con un incremento de ' + f.pct(sup.incremento_smmlv_pct, 1, false) +
        '. Es un supuesto, no un dato oficial: se reemplaza al publicarse el decreto.';
  }

  function cuadroModelos() {
    var host = $('tabla-modelos');
    if (!D.pronostico || !D.pronostico.modelos) { host.textContent = 'Sin backtest en esta ejecución.'; return; }
    var orden = D.pronostico.modelos.slice().sort(function (a, b) { return a.rmse - b.rmse; });
    G.tabla(host, ['Modelo', 'Error medio', 'Cobertura 95 %', 'Cobertura 80 %', 'Error vs. referencia'], orden.map(function (m) {
      return {
        destacada: m.modelo === 'combinado',
        celdas: [E.modelos[m.modelo] || m.modelo, f.pct(100 * m.rmse, 1, false), f.pct(100 * m.cobertura95, 0, false),
          f.pct(100 * m.cobertura80, 0, false), f.dec(m.relativo, 2)]
      };
    }));
    var c = buscar(D.pronostico.modelos, function (m) { return m.modelo === 'combinado'; });
    var p = $('txt-pronostico');
    if (c) {
      frase(p, ['El pronóstico publicado es el promedio de seis modelos. En el backtest su error medio es de ', { b: f.pct(100 * c.rmse, 1, false) },
        ' y el intervalo nominal del 95 % contuvo el ', { b: f.pct(100 * c.cobertura95, 0, false) },
        ' de los valores observados. Cuanto más lejano el horizonte, mayor el error.']);
    }
  }

  /* ---------- Gráfico 3 ---------- */
  function horas() {
    var host = $('lienzo-g3');
    host.textContent = '';
    if (!D.horas) { host.textContent = 'Sin análisis por hora en esta ejecución.'; return; }
    var filasH = [], filasI = [];
    GRUPOS_SERIE.forEach(function (g) {
      var a = hora(g, A), b = hora(g, B);
      if (!a || !b) return;
      filasH.push({ etiqueta: gl(g), a: a.horas, b: b.horas });
      filasI.push({ etiqueta: gl(g), a: a.mediana_hora, b: b.mediana_hora });
    });
    var pendientes = [];
    function panel(titulo, filas, opciones) {
      var d = document.createElement('div');
      var h = document.createElement('h4'); h.textContent = titulo;
      var l = document.createElement('div');
      d.appendChild(h); d.appendChild(l); host.appendChild(d);
      pendientes.push(function () { G.mancuernas(l, filas, opciones); });
    }
    panel('Horas semanales usuales', filasH, {
      titulo: 'Horas semanales usuales por grupo, ' + A + ' y ' + B,
      eje: function (v) { return f.dec(v, 0); }, valor: function (v) { return f.dec(v, 1); },
      leer: function (r) { return r.etiqueta + ': de ' + f.dec(r.a, 1) + ' a ' + f.dec(r.b, 1) + ' horas'; },
      tip: function (r) { return [f.dec(r.b, 1) + ' h', r.etiqueta, A + ': ' + f.dec(r.a, 1) + ' h', 'Cambio: ' + f.dec(r.b - r.a, 1) + ' h']; }
    });
    panel('Mediana del ingreso por hora', filasI, {
      titulo: 'Mediana del ingreso real por hora por grupo, ' + A + ' y ' + B,
      eje: function (v) { return f.entero(v); }, valor: function (v) { return f.entero(v); },
      leer: function (r) { return r.etiqueta + ': de ' + f.pesos(r.a) + ' a ' + f.pesos(r.b) + ' por hora'; },
      tip: function (r) { return [f.pesos(r.b) + ' / h', r.etiqueta, A + ': ' + f.pesos(r.a) + ' / h', 'Cambio: ' + f.pct(100 * (r.b / r.a - 1))]; }
    });
    pendientes.forEach(function (dibujar) { dibujar(); });  // tras crear ambos paneles, el ancho ya es el final
    G.tabla($('tabla-g3'), ['Grupo', 'Horas ' + A, 'Horas ' + B, 'Mediana por hora ' + A, 'Mediana por hora ' + B, 'Cambio'],
      GRUPOS_SERIE.map(function (g) {
        var a = hora(g, A), b = hora(g, B);
        return a && b ? { celdas: [gl(g), f.dec(a.horas, 1), f.dec(b.horas, 1), f.pesos(a.mediana_hora), f.pesos(b.mediana_hora),
          f.pct(100 * (b.mediana_hora / a.mediana_hora - 1))] } : { celdas: [gl(g), '', '', '', '', ''] };
      }));
    var ley = $('leyenda-g3');
    ley.textContent = '';
    [['llave--hueco', String(A)], ['llave--punto', String(B)]].forEach(function (p) {
      var s = document.createElement('span'), k = document.createElement('i');
      k.className = 'llave ' + p[0]; s.appendChild(k); s.appendChild(document.createTextNode(p[1])); ley.appendChild(s);
    });
    var a = hora('asalariados', A), b = hora('asalariados', B);
    if (a && b) {
      frase($('txt-horas'), ['Los asalariados trabajan en promedio ', { b: f.dec(a.horas - b.horas, 1) + ' horas menos' },
        ' por semana que en ' + A + ' (' + f.dec(b.horas, 1) + ' frente a ' + f.dec(a.horas, 1) + '). La mediana del ingreso por hora subió ',
        { b: f.pct(100 * (b.mediana_hora / a.mediana_hora - 1), 0, false) }, ', un cambio mayor que el de su ingreso mensual.']);
    }
  }

  /* ---------- Gráfico 4 ---------- */
  var DISJUNTOS = ['publico', 'particular', 'otros_asalariados'];
  function descomposicion() {
    var u = estado.universoD;
    var host = $('lienzo-g4');
    host.textContent = '';
    if (!D.descomposicion) { host.textContent = 'Sin descomposición en esta ejecución.'; return; }
    var filas = DISJUNTOS.map(function (g) {
      var r = buscar(D.descomposicion, function (x) { return x.grupo === g && x.universo === u; });
      return r ? { etiqueta: gl(g), media: r.media, comp: r.composicion, total: r.total } : null;
    }).filter(Boolean);
    if (!filas.length) { host.textContent = 'Sin datos para este universo.'; return; }
    var suma = filas.reduce(function (acc, r) { return { media: acc.media + r.media, comp: acc.comp + r.comp, total: acc.total + r.total }; },
      { media: 0, comp: 0, total: 0 });
    filas.push({ etiqueta: 'Total asalariados', media: suma.media, comp: suma.comp, total: suma.total, destacada: true });
    var datos = filas.map(function (r) {
      return {
        etiqueta: r.etiqueta, total: r.total, destacada: r.destacada, media: r.media, comp: r.comp,
        partes: [{ v: r.media, clase: 'marca-azul', nombre: 'Efecto de la media' }, { v: r.comp, clase: 'marca-naranja', nombre: 'Efecto de la composición' }]
      };
    });
    G.barrasDivergentes(host, datos, {
      titulo: 'Aporte a la variación de la media de los asalariados, ' + E.universos[u],
      leer: function (r) { return r.etiqueta + ': efecto de la media ' + f.pp(r.media) + ', efecto de la composición ' + f.pp(r.comp) + ', total ' + f.pp(r.total); },
      tip: function (r) { return [f.pp(r.total), r.etiqueta, 'Efecto de la media: ' + f.pp(r.media), 'Efecto de la composición: ' + f.pp(r.comp)]; }
    });
    G.tabla($('tabla-g4'), ['Grupo', 'Efecto de la media', 'Efecto de la composición', 'Aporte total'], datos.map(function (r) {
      return { destacada: r.destacada, celdas: [r.etiqueta, f.pp(r.media), f.pp(r.comp), f.pp(r.total)] };
    }), { caption: E.universos[u] });
    var ley = $('leyenda-g4');
    ley.textContent = '';
    [['llave--azul', 'Efecto de la media dentro del grupo'], ['llave--naranja', 'Efecto del cambio de participación del grupo'], ['', 'Marca vertical: aporte total']]
      .forEach(function (p) {
        var s = document.createElement('span');
        if (p[0]) { var k = document.createElement('i'); k.className = 'llave ' + p[0]; s.appendChild(k); }
        s.appendChild(document.createTextNode(p[1])); ley.appendChild(s);
      });
    var mayor = filas.slice(0, 3).sort(function (a, b) { return Math.abs(b.total) - Math.abs(a.total); })[0];
    frase($('txt-descomposicion'), ['En el universo «' + E.universos[u].toLowerCase() + '», la suma de los tres aportes reproduce la variación de la media de los asalariados: ',
      { b: f.pp(suma.total) }, '. El mayor aporte individual es el de ' + mayor.etiqueta.toLowerCase() + ' (', { b: f.pp(mayor.total) }, ').']);
  }

  /* ---------- Gráfico 5 ---------- */
  function sensibilidad() {
    var host = $('lienzo-g5');
    host.textContent = '';
    if (!D.sensibilidad) { host.textContent = 'Sin sensibilidad en esta ejecución.'; return; }
    var u = estado.universo;
    var filas = GRUPOS_SERIE.map(function (g) {
      var items = ESCENARIOS.map(function (e) {
        var r = buscar(D.sensibilidad, function (x) { return x.grupo === g && x.universo === u && x.escenario === e; });
        return r ? { clave: e, nombre: E.escenarios[e], v: r.media, base: e === 'base' } : null;
      }).filter(Boolean);
      return { etiqueta: gl(g), items: items };
    }).filter(function (r) { return r.items.length; });
    if (!filas.length) { host.textContent = 'Sin datos para este universo.'; return; }
    G.tiraSensibilidad(host, filas, {
      titulo: 'Variación real de la media por escenario, ' + E.universos[u],
      leer: function (r) { return r.etiqueta + ': ' + r.items.map(function (i) { return i.nombre + ' ' + f.pct(i.v); }).join('; '); },
      tipFila: function (r) { return [r.etiqueta].concat(r.items.map(function (i) { return i.nombre + ': ' + f.pct(i.v); })); },
      tipItem: function (r, it) { return [f.pct(it.v), it.nombre, r.etiqueta]; }
    });
    G.tabla($('tabla-g5'), ['Grupo'].concat(ESCENARIOS.map(function (e) { return E.escenarios[e]; })), filas.map(function (r) {
      return { celdas: [r.etiqueta].concat(ESCENARIOS.map(function (e) {
        var it = buscar(r.items, function (i) { return i.clave === e; });
        return it ? f.pct(it.v) : '';
      })) };
    }), { caption: E.universos[u] });
    var ley = $('leyenda-g5');
    ley.textContent = '';
    [['llave--punto', 'Escenario base'], ['llave--hueco', 'Variantes metodológicas']].forEach(function (p) {
      var s = document.createElement('span'), k = document.createElement('i');
      k.className = 'llave ' + p[0]; s.appendChild(k); s.appendChild(document.createTextNode(p[1])); ley.appendChild(s);
    });
    var a = filas[0].items, vs = a.map(function (i) { return i.v; });
    var extremo = a.slice().sort(function (x, y) { return Math.abs(y.v - a[0].v) - Math.abs(x.v - a[0].v); })[0];
    var base = buscar(a, function (i) { return i.base; });
    frase($('txt-sensibilidad'), ['Para los ' + filas[0].etiqueta.toLowerCase() + ' el cambio va de ', { b: f.pct(Math.min.apply(null, vs)) }, ' a ',
      { b: f.pct(Math.max.apply(null, vs)) }, ' según el escenario. La variante que más se aleja de la base (', { b: f.pct(base ? base.v : 0) },
      ') es «' + extremo.nombre.toLowerCase() + '».']);
  }

  /* ---------- Método ---------- */
  var POSICIONES = { 1: 'Empleado de empresa particular', 2: 'Empleado del gobierno', 3: 'Empleado doméstico', 4: 'Cuenta propia',
    5: 'Patrón o empleador', 6: 'Familiar sin remuneración', 7: 'Sin remuneración en otras empresas', 8: 'Jornalero o peón', 9: 'Otro' };
  function homologacion() {
    var h = D.homologacion, host = $('tabla-homologacion');
    if (!host) return;
    if (!h) { host.textContent = 'Sin datos de homologación en esta ejecución.'; return; }
    var filas = Object.keys(h.factores).map(function (k) {
      var d = h.detalle ? h.detalle[k] : null;
      return { celdas: [POSICIONES[k] || ('Posición ' + k), d && d.calibrado ? f.dec(h.factores[k], 3) : '1,000 (sin calibrar)',
        d && d.calibrado ? f.pesos(d.media_geih) : '—', d && d.calibrado ? f.pesos(d.media_mesep) : '—'] };
    });
    G.tabla(host, ['Posición ocupacional', 'Factor de ingreso', 'Media GEIH 2010', 'Media MESEP 2010'], filas);
    $('factor-pesos').textContent = f.dec(h.factor_pesos, 2);
  }

  function metodo() {
    homologacion();
    var dl = $('huellas');
    dl.textContent = '';
    Object.keys(D.huellas || {}).forEach(function (k) {
      var dt = document.createElement('dt'); dt.textContent = k;
      var dd = document.createElement('dd'); dd.textContent = D.huellas[k];
      dl.appendChild(dt); dl.appendChild(dd);
    });
  }

  /* ---------- Orquestación ---------- */
  var dibujos = [];
  function registrar(id, fn) { dibujos.push({ id: id, fn: fn, ancho: 0 }); }
  function redibujar(forzar) {
    dibujos.forEach(function (d) {
      var nodo = $(d.id);
      var ancho = nodo ? Math.round(nodo.getBoundingClientRect().width) : 0;
      if (forzar || ancho !== d.ancho) { d.ancho = ancho; try { d.fn(); } catch (e) { mostrarError('No se pudo dibujar un gráfico: ' + e.message); } }
    });
  }

  function iniciar() {
    portada(); resumen(); gobiernos(); metodo(); cuadroModelos();
    var universos = Object.keys(E.universos).map(function (k) { return { valor: k, texto: E.universos[k] }; });
    segmentado('ctl-grupo-gob', GRUPOS_GOB.map(function (k) { return { valor: k, texto: gl(k) }; }),
      function () { return estado.grupoGob; }, function (v) { estado.grupoGob = v; gobiernos(); lineaGob(); barrasGob(); });
    segmentado('ctl-variable-gob', VARIABLES_GOB.map(function (k) { return { valor: k, texto: E.variables[k] }; }),
      function () { return estado.variableGob; }, function (v) { estado.variableGob = v; gobiernos(); lineaGob(); barrasGob(); });
    segmentado('ctl-medida-gob', [{ valor: 'dentro', texto: 'Primer a último año' }, { valor: 'vs', texto: 'Frente al gobierno anterior' }],
      function () { return estado.medidaGob; }, function (v) { estado.medidaGob = v; barrasGob(); });
    segmentado('ctl-universo', universos, function () { return estado.universo; }, function (v) { estado.universo = v; comparacion(); sensibilidad(); });
    segmentado('ctl-universo-d', universos, function () { return estado.universoD; }, function (v) { estado.universoD = v; descomposicion(); });
    segmentado('ctl-variable', VARIABLES.map(function (k) { return { valor: k, texto: E.variables[k] }; }),
      function () { return estado.variable; }, function (v) { estado.variable = v; serie(); });
    registrar('lienzo-g0', lineaGob); registrar('lienzo-gg', barrasGob);
    registrar('lienzo-g1', comparacion); registrar('lienzo-g2', serie); registrar('lienzo-g3', horas);
    registrar('lienzo-g4', descomposicion); registrar('lienzo-g5', sensibilidad);
    redibujar(true);
    var pendiente = 0;
    window.addEventListener('resize', function () {
      cancelAnimationFrame(pendiente);
      pendiente = requestAnimationFrame(function () { redibujar(false); });
    });
    window.addEventListener('scroll', function () { G.tip.hide(); }, { passive: true });
  }

  /* Índice con sección activa. */
  function indice() {
    var enlaces = Array.prototype.slice.call(document.querySelectorAll('#indice a'));
    if (!('IntersectionObserver' in window)) return;
    var visibles = {};
    var obs = new IntersectionObserver(function (entradas) {
      entradas.forEach(function (e) { visibles[e.target.id] = e.isIntersecting; });
      var activa = enlaces.filter(function (a) { return visibles[a.hash.slice(1)]; })[0];
      enlaces.forEach(function (a) { a.removeAttribute('aria-current'); });
      if (activa) activa.setAttribute('aria-current', 'true');
    }, { rootMargin: '-20% 0px -60% 0px' });
    enlaces.forEach(function (a) { var s = document.getElementById(a.hash.slice(1)); if (s) obs.observe(s); });
  }

  /* Tema: automático, claro u oscuro; se recuerda en el navegador. */
  function tema() {
    var raiz = document.documentElement, boton = $('tema');
    var orden = ['auto', 'claro', 'oscuro'], etiqueta = { auto: 'auto', claro: 'claro', oscuro: 'oscuro' };
    var valor = 'auto';
    try { valor = localStorage.getItem('geih-tema') || 'auto'; } catch (e) { /* almacenamiento bloqueado */ }
    function aplicar() {
      if (valor === 'claro') raiz.setAttribute('data-theme', 'light');
      else if (valor === 'oscuro') raiz.setAttribute('data-theme', 'dark');
      else raiz.removeAttribute('data-theme');
      boton.textContent = 'Tema: ' + etiqueta[valor];
    }
    boton.addEventListener('click', function () {
      valor = orden[(orden.indexOf(valor) + 1) % orden.length];
      try { localStorage.setItem('geih-tema', valor); } catch (e) { /* ignorar */ }
      aplicar();
    });
    aplicar();
  }

  tema();
  indice();
  iniciar();
})();
