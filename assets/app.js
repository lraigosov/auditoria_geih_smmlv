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

  if (!D || D.esquema !== 1) {
    mostrarError('No se encontraron datos válidos. Ejecute «python publicar.py» para generarlos.');
    return;
  }

  var anios = D.periodo.anios, A = anios[0], B = anios[1];
  var estado = { universo: 'todos', universoD: 'todos', variable: 'media_real' };
  var GRUPOS_SERIE = ['asalariados', 'publico', 'particular', 'cuenta_propia', 'ocupados_remunerables'];
  var ESCENARIOS = ['base', 'sin_ingresos_cero', 'recorte_p99', 'sin_primer_mes', 'smmlv_unico_por_ano'];
  var VARIABLES = ['media_real', 'mediana_real', 'mediana_hora_real', 'ocupados'];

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
    var m = D.periodo.meses;
    var rango = f.mesLargoNum(A, m[0]).split(' de ')[0] + ' a ' + f.mesLargoNum(A, m[m.length - 1]).split(' de ')[0];
    var ultimo = D.serie && D.serie.length ? D.serie[D.serie.length - 1].fecha : null;
    frase($('entradilla'), [
      'Cuánto cambió, en pesos de ' + baseTxt + ', lo que ganan los ocupados entre ',
      { b: A + ' y ' + B }, ' (' + rango + '), qué parte se debe a la composición del empleo y qué se espera para los próximos meses.'
    ]);
    var filas = [
      ['Fuente', 'DANE · GEIH'],
      ['Meses comparados', rango],
      ['Último dato' + (ultimo ? '' : ''), ultimo ? f.mesLargo(ultimo) : baseTxt],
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

  /* ---------- Resumen ---------- */
  function resumen() {
    var ic = inter('asalariados', 'todos');
    var guia = $('cifra-guia');
    guia.textContent = '';
    if (ic) {
      var v = document.createElement('div'); v.className = 'cifra-guia__valor'; v.textContent = f.pct(ic.variacion, 1, true);
      var t = document.createElement('div'); t.className = 'cifra-guia__texto';
      frase(t, ['Cambio real del ingreso medio de los asalariados entre ' + A + ' y ' + B +
        '. Intervalo aproximado del 95 %: de ', { b: f.pct(ic.inf95, 1, true) }, ' a ', { b: f.pct(ic.sup95, 1, true) }, '.']);
      guia.appendChild(v); guia.appendChild(t);
    }
    var ol = $('hallazgos');
    ol.textContent = '';
    function add(partes) { var li = document.createElement('li'); frase(li, partes); ol.appendChild(li); }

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
  var CAMPO = { media_real: 'media', mediana_real: 'mediana', mediana_hora_real: 'mediana_hora', ocupados: 'ocupados' };
  function serie() {
    var v = estado.variable;
    var host = $('lienzo-g2');
    host.textContent = '';
    if (!D.serie) { host.textContent = 'Sin serie mensual en esta ejecución.'; return; }
    $('cap-g2').textContent = (E.variablesLargo[v].charAt(0).toUpperCase() + E.variablesLargo[v].slice(1)) +
      (v === 'ocupados' ? '' : ' (pesos de ' + baseTxt + ')') + ', por grupo: observado y pronóstico';
    var filasTabla = [], pendientes = [];
    GRUPOS_SERIE.forEach(function (g) {
      var obs = D.serie.filter(function (r) { return r.grupo === g && r[CAMPO[v]] != null; })
        .map(function (r) { return { fecha: r.fecha, v: r[CAMPO[v]], se: r.se }; });
      var pron = D.pronostico ? D.pronostico.filas.filter(function (r) { return r.grupo === g && r.variable === v; }) : [];
      if (!obs.length) return;
      var panel = document.createElement('div'); panel.className = 'panel';
      var h = document.createElement('h3'); h.className = 'panel__titulo'; h.textContent = gl(g);
      var val = document.createElement('p'); val.className = 'panel__valor';
      var ult = obs[obs.length - 1];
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
  function metodo() {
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
    portada(); resumen(); metodo(); cuadroModelos();
    var universos = Object.keys(E.universos).map(function (k) { return { valor: k, texto: E.universos[k] }; });
    segmentado('ctl-universo', universos, function () { return estado.universo; }, function (v) { estado.universo = v; comparacion(); sensibilidad(); });
    segmentado('ctl-universo-d', universos, function () { return estado.universoD; }, function (v) { estado.universoD = v; descomposicion(); });
    segmentado('ctl-variable', VARIABLES.map(function (k) { return { valor: k, texto: E.variables[k] }; }),
      function () { return estado.variable; }, function (v) { estado.variable = v; serie(); });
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
