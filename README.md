# Auditoría reproducible del ingreso laboral colombiano

**Estado:** pipeline modular con obtención automatizada de insumos, validado con datos sintéticos (41 pruebas) y ejecutado sobre microdatos reales de 2002 a septiembre de 2026 (2006 y 2007 sin datos publicados; 2002–2009 homologados desde la MESEP) con el índice oficial de precios del DANE. Los resultados son descriptivos: no replican cálculos de terceros sin conocer sus definiciones, filtros e imputaciones.

## Qué hace

Descarga los microdatos del módulo Ocupados de la GEIH (DANE) y el IPC, y calcula cuánto cambió, en pesos constantes, el ingreso laboral de los ocupados durante los últimos seis períodos presidenciales (2002–2006, 2006–2010, 2010–2014, 2014–2018, 2018–2022 y 2022–2026, desde agosto de 2002; se identifican solo por sus años), con el mismo criterio para todos: promedio de 12 meses del primer año contra el del último año de cada mandato, y último año contra último año del gobierno anterior. Además detalla 2023 frente a 2026 (mismos meses de cada año). Para cada grupo ocupacional entrega medias y cuantiles ponderados, la variación real con intervalo de confianza aproximado, la descomposición entre cambio interno y de composición, el ingreso por hora y pruebas de sensibilidad. Además proyecta la serie mensual (modelo combinado con backtest) y publica todo en `informe.html` y en la página `index.html`, que se actualiza con cada ejecución.

**Alcance temporal, fuentes y homologación.** La serie cubre de 2002 a 2026 con tres fuentes:

| Años | Fuente | Tratamiento |
|---|---|---|
| 2002–2005 y 2008–2009 | MESEP (Misión para el Empalme de las Series de Empleo, Pobreza y Desigualdad, DANE, catálogo 341): ECH hasta 2005, GEIH desde 2008 | Homologada a la GEIH 2010 (abajo) |
| 2006–2007 | No publicados | Sin dato; las ventanas que cruzan 2006 no se comparan |
| 2010–2020 | GEIH empalmada por el DANE (marco 2018) | Se usa tal cual |
| 2021–2026 | GEIH marco 2018 | Se usa tal cual |

Homologación de la MESEP (`auditoria_geih/mesep.py`, calibración en `data/homologacion_mesep.json`):

1. Se conservan los ocupados y la posición ocupacional (`P6430`, o `P27` en la ECH).
2. El ingreso laboral es la suma de ingreso monetario de asalariados, de independientes y en especie, usando el valor imputado cuando existe y el observado en su defecto.
3. Por posición ocupacional se calcula un factor multiplicativo = media ponderada de `INGLABO` de la GEIH 2010 / media ponderada del ingreso MESEP de 2010 (año en que ambas fuentes se traslapan, 12 meses agrupados). Si una posición tiene menos de 1000 observaciones en alguna fuente, su factor es 1,0.
4. Los factores de expansión se escalan por la razón de ocupados ponderados GEIH/MESEP de 2010.

Supuesto: la relación entre ambas definiciones de ingreso es estable de 2002 a 2010, por lo que los **niveles** previos a 2010 dependen de ese supuesto; los **cambios dentro de una misma fuente** no. Se observa además una ruptura entre la ECH (2005) y la GEIH (2008) (la mediana de asalariados pasa de 0,95 a 1,07 SMMLV), por lo que no se calculan comparaciones que crucen 2006. Las ventanas que cruzan los cambios de fuente de 2010 y de 2021 se marcan con † y las últimas ventanas desplazadas por falta de datos con ‡. El IPC de 2002 se interpola con la inflación anual oficial (6,99 %) y el SMMLV de 2001 a 2008 se toma del decreto anual; se supone que cada incremento rige desde enero.

## Qué produce

Una ejecución válida conserva las tres salidas tabulares originales y añade trazabilidad:

- `resumen.csv`: cobertura, población ponderada, media y cuantiles por grupo.
- `descomposicion.csv`: aportes de cambios internos y de composición.
- `variaciones.csv`: variación real de las medias entre los dos años.
- `calidad.csv`: filas, cobertura de ingresos, población ponderada e identificadores por mes.
- `manifiesto.json`: períodos, fecha de ejecución y huellas SHA-256 de los insumos.
- `sensibilidad.csv`: variación de media y mediana bajo escenarios (sin ceros, recorte p99, sin primer mes, SMMLV único por año).
- `intervalos.csv`: IC 95 % **aproximados** por bootstrap de viviendas (ver límites abajo).
- `horas.csv`: horas semanales e ingreso real por hora (mediana, percentiles, media truncada) por grupo y año.
- `gobiernos.csv` (lo escribe `pronosticar.py`): cambio por gobierno, grupo y variable, con intervalo aproximado en la media, cobertura de ingreso y marca de comparaciones que cruzan el cambio de fuente de 2021. `smmlv_real.csv`: salario mínimo mensual en pesos constantes.
- `informe.html`: vista legible de calidad, cobertura, variaciones, intervalos, descomposición y sensibilidad.

## Insumos (obtención automatizada)

```sh
pip install -r requirements.txt
python descargar.py --data data --ipc ipc.csv           # solo los 18 meses de la comparación 2023-2026
python descargar.py --serie --data data --ipc ipc.csv   # toda la serie desde 2002 (opción --desde AAAA para acotar; gobiernos y pronósticos; ≈2,5 GB de descarga)
```

- **GEIH 2010–2020:** serie que el DANE empalmó con la metodología del marco 2018, un zip anual por año (catálogos 755 a 765); se toma `Ocupados.CSV` de cada mes (factor `FEX_C`). **2021:** los dos zips semestrales en marco 2018; el total nacional viene partido en cabecera y resto y se concatena. **2022–2026:** zips mensuales. Entre diciembre de 2020 y enero de 2021 hay un cambio de fuente, y de marzo a julio de 2020 el DANE no recogió ingresos (esos meses quedan sin dato). Desde 2023 los catálogos mensuales son ( [2023](https://microdatos.dane.gov.co/index.php/catalog/782/get-microdata), [2026](https://microdatos.dane.gov.co/index.php/catalog/900/get-microdata)), extrae solo `Ocupados.CSV` (incluso si viene en un `CSV.zip` anidado, como abril 2023), lo convierte de cp1252 a UTF-8, verifica que PERIODO/MES del contenido coincidan con el mes pedido y lo deja en `data/AAAA/MM.csv`. Es reanudable y deja `data/procedencia.json` con huellas. Usa los enlaces directos de descarga, que responden sin el reCAPTCHA de la interfaz web; la descarga se hace con pausas entre solicitudes. Confirme que el uso automatizado sea aceptable para su caso.
- **IPC:** el anexo «Índices - Serie de empalme» del DANE (`anex-IPC-Indices-<mes><año>.xlsx`, 2003 en adelante), que se toma del último mes publicado. Coincide con la reconstrucción previa a partir de variaciones de año corrido (diferencia < 0,01 %).
- Variables: P6430, INGLABO, FEX_C18 (o FEX_C en el empalme), P6800. [2023](https://microdatos.dane.gov.co/index.php/catalog/782/data-dictionary/F64), [2026](https://microdatos.dane.gov.co/index.php/catalog/900/data-dictionary/F2).
- Si prefiere insumos manuales, basta dejar los mismos archivos con ese formato.

## Ejecución

```sh
pip install -r requirements.txt
python auditar.py --data data --ipc ipc.csv --out outputs --metodologia metodologia.json
```

La corrida completa (con sensibilidad y 500 réplicas bootstrap) tarda ≈35 s. `--sin-robustez` la omite; `--replicas N` cambia las réplicas.

Los parámetros públicos —años, meses, período base y SMMLV— están en `metodologia.json`. `minimum_wage_overrides` permite fijar un SMMLV distinto en un mes: en los datos reales, la moda de INGLABO de enero 2026 es 1.423.500 (el mínimo de 2025) y 1.750.905 aparece desde febrero; por eso enero 2026 usa 1.423.500 en la banda «superior al mínimo». El mismo patrón se observa en **todos** los eneros (ene-2023 → 1.000.000; ene-2024 → 1.160.000; ene-2025 → 1.300.000): el ingreso reportado en enero refleja el SMMLV del año anterior. Por simetría, la comparación 2023 vs 2026 ajusta enero de ambos años. `sensibilidad.csv` incluye el escenario sin ese ajuste. Para otro escenario, copie ese archivo y páselo con `--metodologia` sin modificar el código.

## Página de resultados

`index.html` (con `assets/`) presenta resultados y análisis como un boletín estático: no necesita servidor ni dependencias externas (fuentes propias, CSP estricta). Se alimenta de `assets/datos.js` y `assets/datos.json`, generados solo con agregados (sin microdatos):

```sh
python publicar.py --outputs outputs --sitio assets --serie serie.json
```

Cada nueva ejecución de `auditar.py` y `pronosticar.py` seguida de `publicar.py` actualiza textos, cifras y gráficos. Para verla en local: `python -m http.server` y abrir `http://127.0.0.1:8000/`. El directorio raíz incluye `.nojekyll` por si se publica con GitHub Pages.

## Pronósticos

```sh
python pronosticar.py --data data --ipc ipc.csv --out outputs
```

Parámetros en `serie.json` (grupos, variables, horizonte, SMMLV por año y ajustes de enero). Salidas: `serie_mensual.csv`, `pronostico.csv`, `backtest_metricas.csv`, `backtest_horizontes.csv`, `modelo_seleccionado.csv` e `informe_pronostico.html` (con gráficos). Tarda ≈4 min con la serie completa (el backtest evalúa un origen cada `paso_origen` meses, con mínimo de `min_entrenamiento`).

**Técnicas y por qué.** La serie (200 meses por grupo) tiene estacionalidad anual, un salto por el SMMLV cada año y ruido muestral propio de la encuesta. Por eso no se usa una sola técnica: se comparan, con **backtest de origen rodante** y en escala logarítmica, una caminata estacional con deriva (referencia), caminata con deriva, suavizamiento exponencial (ETS), regresión con errores AR(1) y ARIMA(0,1,1) con armónicos y log del SMMLV real, y un modelo estructural. Se publica el **promedio de los modelos (combinado)**: aun con 16 años, elegir el mejor de varios por serie premia el azar. Los meses sin ingreso de 2020 se interpolan solo para ajustar y nunca se evalúan en el backtest. El modelo ganador por serie se informa, pero no se usa para publicar. Los intervalos usan como piso el RMSE empírico del backtest en cada horizonte; son por tanto optimistas en la medida en que ese piso se estimó con los mismos datos.

**Supuestos.** Para meses sin IPC publicado se extiende la inflación de los últimos 12 meses. El SMMLV de un año nuevo sube según `incremento_smmlv_proximo_pct` de `serie.json`, hoy **8,0 %** (extremo alto del rango de prensa de 6–8 %; el decreto de 2027 no estaba publicado). Con `null` sube como la inflación de 12 meses (SMMLV real constante). Para probar otro escenario sin editar el archivo: `python pronosticar.py --incremento-smmlv 6`. Los pronósticos de enero en adelante dependen de este supuesto; reemplácelo cuando salga el decreto. Son pronósticos estadísticos, no escenarios de política.

**Límite.** Cada mes tiene error muestral propio (≈2–3 % de la media), por lo que un error de pronóstico menor a ese piso no es alcanzable.

## Verificación

```sh
python -m unittest discover -s tests -v
python test_sintetico.py
```

La primera orden cubre validación, configuración, CLI, conciliación matemática, adquisición, robustez, series y pronósticos. La segunda conserva la comprobación sintética histórica.

## Estructura

```text
auditoria_geih/
  analysis.py   # estimaciones y descomposición
  cli.py        # interfaz de línea de comandos
  config.py     # contrato metodológico
  pipeline.py   # lectura, validación, trazabilidad y reporte
  robustez.py   # sensibilidad e intervalos bootstrap
  descarga.py   # obtención de GEIH (DANE)
  ipc.py        # reconstrucción del índice IPC
  series.py     # series mensuales con error muestral
  pronostico.py # modelos, backtest e intervalos
descargar.py    # entrada de la obtención automatizada
pronosticar.py  # entrada de series y pronósticos
serie.json      # parámetros de la serie y el pronóstico
tests/
```

## Criterios y alcance

- Promedio de personas-mes ponderado, pesos FEX_C18 divididos por 9; deflactor por mes de encuesta a pesos de septiembre de 2026. No es panel de personas. Verificar cobertura mensual contra boletines del DANE y, en particular, tratamiento de factores de expansión de agosto 2026.
- Compara todos los ingresos válidos, superiores al mínimo de cada año y superiores a un umbral real fijo. INGLABO es ingreso laboral, no necesariamente salario básico; revisar definición de auxilios, ingresos secundarios, prestaciones y no respuesta para replicar a un tercero.
- Descomposición simétrica de la media: efecto dentro de cada grupo y efecto de variación de las participaciones de grupos. Los efectos internos también incluyen composición interna, no son aumentos de las mismas personas ni efectos causales.
- Sector particular es P6430=1, no representa todas las formas de trabajo privado; los demás asalariados se informan por separado. No identifica origen público/privado de los honorarios de independientes. SECOP requiere auditoría separada de personas naturales, fechas de vigencia, ejecución, duplicados y pagos; no se deben sumar contratos a personas GEIH. PILA individual no se presupone abierta.
- Los intervalos de `intervalos.csv` remuestrean viviendas (DIRECTORIO) dentro de cada año. Sin estratos ni UPM públicos subestiman la varianza del diseño oficial: no publicar diferencias como significativas con ellos. Falta sensibilidad a actividad, ocupación y composición, e imputación de no respuesta.

## Controles de publicación

- `data/`, `outputs/`, `cache/` e `ipc.csv` están excluidos preventivamente de Git.
- El manifiesto registra huellas, no copia los microdatos.
- El HTML es descriptivo: no convierte diferencias en inferencias causales o significativas.
