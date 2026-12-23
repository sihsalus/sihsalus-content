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

## Temperatura en niños

La NTS 238-MINSA/DGIESP-2025 (página 87) considera normal una temperatura axilar de
36.5 °C a 37.5 °C. Las filas de 0 a menos de 13 años usan ese rango. La norma no fija
umbrales críticos: 36.0 °C y 38.0 °C son los que ya tenía la fila de menores de 6 semanas
y requieren validación clínica.

## Frecuencia cardiaca, frecuencia respiratoria y presión arterial en niños

Los rangos `Normal` siguen la tabla «Valores normales de signos vitales» de la NTS 238
(página 87), que la norma declara referencia obligatoria. Los umbrales `Critical` siguen
siendo los de la NT 042. Las franjas de edad no son idénticas: aquí los niños de 2 años usan
los valores de 3 a 5, y los de 12 usan los de 6 a 11.

Las filas del recién nacido no se han alineado: la norma considera normal una presión
diastólica desde 20 mmHg y una frecuencia respiratoria hasta 60/min, valores que hoy son
críticos (`Critical low=35` y `Critical high=60`). Requiere decisión clínica.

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
- La frecuencia respiratoria infantil se alinea a la norma separando `0 - <2 meses` y `2 meses - <1 año`.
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
