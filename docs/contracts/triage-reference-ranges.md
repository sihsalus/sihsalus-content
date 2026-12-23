# Rangos de referencia de triaje

## Fuente normativa

La **NT 042-MINSA/DGSP-V.01, Norma Técnica de Salud de los Servicios de Emergencia**,
aprobada por **R.M. N. 386-2006/MINSA**, sustenta únicamente los umbrales `Critical`
de emergencia enumerados abajo. No es la fuente de los rangos `Normal`, la antropometría ni el
registro longitudinal de signos vitales del chart.

Referencias consultadas:

- `https://www.gob.pe/institucion/minsa/informes-publicaciones/353462-norma-tecnica-de-salud-de-los-servicios-de-emergencia-nt-n-042-minsa-dgsp-v-01`
- `https://cdn.www.gob.pe/uploads/document/file/417851/117933904798456740620191106-32001-yhk5it.pdf?v=1573077740`
- `https://www.sis.gob.pe/Portal/20140516_Prioridades.pdf`
- `http://bvs.minsa.gob.pe/local/dgsp/NT042emerg.pdf`

## Umbrales normativos

Adulto:

- Frecuencia cardiaca `< 50/min` o `> 150/min`.
- Presión arterial sistólica `< 90 mmHg` o `> 220 mmHg`.
- Presión arterial diastólica `> 110 mmHg` o `30 mmHg` sobre basal.
- Frecuencia respiratoria `< 10/min` o `> 35/min`.

Pediátrico lactante:

- Frecuencia cardiaca `<= 60/min` o `>= 200/min`.
- Presión arterial sistólica `< 60 mmHg`.
- Frecuencia respiratoria `>= 60/min` hasta 2 meses.
- Frecuencia respiratoria `>= 50/min` desde 2 meses hasta 1 año.
- Saturación de oxígeno `<= 85%`.

Pediátrico preescolar:

- Frecuencia cardiaca `<= 60/min` o `>= 180/min`.
- Presión arterial sistólica `< 80 mmHg`.
- Frecuencia respiratoria `> 40/min` sin fiebre.
- Saturación de oxígeno `<= 85%`.

## Signos vitales normales en niños

Los rangos `Normal` de frecuencia cardiaca, frecuencia respiratoria, presión arterial y
temperatura siguen la NTS 238-MINSA/DGIESP-2025, página 87, que declara su tabla referencia
obligatoria. Se usan sus franjas: 0–28 días, 1–12 meses, 1–2 años, 3–5 años y 6–11 años. La
última fila se extiende a los 12 años, que la norma no cubre.

La norma no fija umbrales críticos. Decisiones propias, pendientes de validación clínica:

- Frecuencia respiratoria del recién nacido: la NTS 238 admite hasta 60/min y la NT 042 marca
  prioridad I desde 60/min. Se conserva `Critical high=60` y `Normal high=59`.
- Presión diastólica del recién nacido: `Critical low=15`, por debajo del mínimo normal de 20.
- Temperatura: menores de 6 semanas, 36.0 y 38.0 °C; hasta 1 año, 35.5 y 38.0 °C; de 1 a 12
  años, 35.0 y 39.0 °C. Entre el límite normal y el crítico el valor se marca alto o bajo.

## Codificación en `conceptreferencerange`

`conceptreferencerange` no calcula la prioridad de triaje completa; solo marca rangos para
conceptos numéricos. Por eso:

- Los umbrales numéricos de Prioridad I se modelan como alertas `Critical low` / `Critical high`.
  La clasificación completa queda fuera de los rangos.
- Los consumidores SIHSALUS comparan estos campos de forma inclusiva (`<=` y `>=`). Como los
  conceptos de frecuencia, presión y saturación se capturan como enteros, los operadores estrictos
  de la norma se codifican desplazando una unidad la frontera almacenada:

  | Regla de la NT 042 | Campo inclusivo almacenado |
  | --- | --- |
  | Adulto: FC `<50` / `>150` | `Critical low=49` / `Critical high=151` |
  | Adulto: PAS `<90` / `>220` | `Critical low=89` / `Critical high=221` |
  | Adulto: PAD `>110` | `Critical high=111` |
  | Adulto: FR `<10` / `>35` | `Critical low=9` / `Critical high=36` |
  | Lactante: PAS `<60` | `Critical low=59` |
  | Preescolar: PAS `<80` | `Critical low=79` |
  | Preescolar: FR `>40` | `Critical high=41` |

  Los límites que la norma expresa con `<=` o `>=` conservan el mismo número: FC pediátrica,
  FR del lactante y SpO2 pediátrica.
- `Absolute low` / `Absolute high` replican, lado por lado, los límites técnicos del
  `ConceptNumeric` incluido en el export OCL. Quedan vacíos cuando el concepto no define ese lado;
  no se derivan de los intervalos normales ni de la NT 042.
- La frecuencia respiratoria infantil se alinea a la norma separando `0 - 28 días`, `29 días - <2 meses` y `2 meses - <1 año`.
- Las 26 filas rotuladas como `gestante` requieren sexo femenino, una inscripción activa en el
  programa `Madre Gestante` evaluada en `$date` y una observación previa de
  `Edad gestacional (semanas actuales)` (`1e35f0dd-...`), concepto producido por siete
  formularios obstétricos. La selección inline de SpEL comprueba null/datatype y ejecuta
  `getLatestObs` una sola vez por criterio.
- `Actualmente embarazada` (`abaf7d91-...`) es una respuesta `N/A` de una pregunta coded; no se
  invoca como pregunta Boolean. Tampoco se usa en estos rangos el duplicado `Edad gestacional`
  (`0f053bc0-...`), que no tiene productores bundleados.
- El rango no representa la alternativa de PAD `30 mmHg` sobre el basal ni la condición
  "sin fiebre" de la FR preescolar; el módulo de emergencia evalúa esos contextos y el resto
  de criterios de Prioridad I de forma explícita.
- OpenMRS Core 2.8.7 combina campo por campo los límites más estrictos cuando coinciden el rango
  por edad y uno obstétrico. En las tres bandas de PAS gestante se almacena `Critical low=89` y
  `Normal low=90`: así `90` es normal y `<90` es crítico para conceptos enteros, sin divergencia
  por el orden de evaluación de Core.

## Fuera de los rangos

La clasificación completa Prioridad I/II/III/IV de la NT 042 corresponde al módulo embebido de
emergencia. No se agrega un formulario JSON al content package para ese flujo, y los rangos de
referencia no implementan esa regla de negocio.

La edad gestacional debe existir antes de guardar el vital y la inscripción `Madre Gestante` debe
cerrarse al parto o aborto. `getLatestObs` ordena por `dateCreated`; no resuelve la última
observación dentro del episodio ni "as of" `$date`. Los registros retrospectivos y los embarazos
múltiples requieren un helper backend consciente del episodio. Las bandas etarias también deben
hacerse conscientes de fecha.
