/* Formato numérico es-CO y diccionarios de etiquetas. Sin dependencias. */
(function () {
  'use strict';
  var G = (window.GEIH = window.GEIH || {});
  var NBSP = ' ';
  var MINUS = '−';

  function nf(min, max) {
    return new Intl.NumberFormat('es-CO', { minimumFractionDigits: min, maximumFractionDigits: max });
  }
  var cache = {};
  function fmtN(n, min, max) {
    var key = min + '_' + max;
    cache[key] = cache[key] || nf(min, max);
    return cache[key].format(n).replace('-', MINUS);
  }

  var MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
  var MESES_LARGO = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto',
    'septiembre', 'octubre', 'noviembre', 'diciembre'];

  G.f = {
    NBSP: NBSP,
    entero: function (n) { return fmtN(n, 0, 0); },
    dec: function (n, d) { return fmtN(n, d, d); },
    pct: function (n, d, signo) {
      d = d == null ? 1 : d;
      var s = fmtN(n, d, d);
      if (signo !== false && n > 0) s = '+' + s;
      return s + NBSP + '%';
    },
    pp: function (n, d) {
      d = d == null ? 1 : d;
      return (n > 0 ? '+' : '') + fmtN(n, d, d) + NBSP + 'pp';
    },
    pesos: function (n) { return '$' + NBSP + fmtN(n, 0, 0); },
    millones: function (n, d) { return fmtN(n / 1e6, d == null ? 2 : d, d == null ? 2 : d) + NBSP + 'M'; },
    /* Marca de eje compacta: 2,5 M, 10.300, 12,4 M. */
    eje: function (n, variable) {
      if (variable === 'mediana_hora_real') return fmtN(n, 0, 0);
      if (Math.abs(n) >= 1e6) return fmtN(n / 1e6, 0, 2) + NBSP + 'M';
      return fmtN(n, 0, 0);
    },
    mesCorto: function (ym) { var p = ym.split('-'); return MESES[+p[1] - 1] + NBSP + p[0]; },
    mesLargo: function (ym) { var p = ym.split('-'); return MESES_LARGO[+p[1] - 1] + ' de ' + p[0]; },
    mesLargoNum: function (y, m) { return MESES_LARGO[m - 1] + ' de ' + y; },
    fechaHora: function (iso) {
      var d = new Date(iso);
      if (isNaN(d)) return iso;
      return d.getUTCDate() + ' ' + MESES[d.getUTCMonth()] + ' ' + d.getUTCFullYear();
    },
    /* Valor según la variable de la serie. */
    valor: function (v, variable) {
      if (v == null) return 'sin dato';
      return variable === 'ocupados' ? G.f.millones(v) : G.f.pesos(v);
    }
  };

  G.etiquetas = {
    grupos: {
      asalariados: 'Asalariados',
      asalariados_sin_publico: 'Asalariados sin sector público',
      publico: 'Sector público',
      particular: 'Empresa particular',
      otros_asalariados: 'Doméstico y jornalero',
      cuenta_propia: 'Cuenta propia',
      patron: 'Patrón o empleador',
      ocupados_remunerables: 'Ocupados remunerados'
    },
    universos: {
      todos: 'Todos con ingreso',
      superior_minimo_nominal: 'Sobre el mínimo legal',
      superior_umbral_real_fijo: 'Sobre umbral real fijo'
    },
    variables: {
      media_real: 'Media',
      mediana_real: 'Mediana',
      mediana_hora_real: 'Mediana por hora',
      ocupados: 'Ocupados',
      smmlv_real: 'Salario mínimo'
    },
    variablesLargo: {
      media_real: 'media del ingreso laboral real',
      mediana_real: 'mediana del ingreso laboral real',
      mediana_hora_real: 'mediana del ingreso real por hora',
      ocupados: 'número de ocupados',
      smmlv_real: 'salario mínimo legal real'
    },
    escenarios: {
      base: 'Base',
      sin_ingresos_cero: 'Sin ingresos en cero',
      recorte_p99: 'Recorte en el percentil 99',
      sin_primer_mes: 'Sin enero',
      smmlv_unico_por_ano: 'SMMLV único por año'
    },
    modelos: {
      snaive: 'Caminata estacional (referencia)',
      deriva: 'Caminata con deriva',
      ets: 'Suavizamiento exponencial (ETS)',
      arimax_est: 'Regresión con errores AR(1)',
      arimax_dif: 'Regresión con errores ARIMA(0,1,1)',
      estructural: 'Modelo estructural',
      combinado: 'Combinado (publicado)',
      arimax_est_sin_smmlv: 'Diagnóstico: sin regresor del SMMLV'
    }
  };
})();
