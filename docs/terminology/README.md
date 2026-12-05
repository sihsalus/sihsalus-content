# Curación pendiente de inmunizaciones

El [borrador JSONL](2026-10-19-immunization-curation.draft.jsonl) contiene tres
conceptos propuestos y tres Q-AND-A de `sihsalus:4121`, en el formato del
importador masivo nativo de OCL. Es una propuesta revisable: no es un export
oficial, no está en `configuration/`, no se empaqueta ni se importa automáticamente.
No hay una segunda definición operativa del catálogo.

## Producto veterinario en el selector de vacunación humana

En la versión OCL `sihsalus:2026-10-22-01`, la pregunta «Vacuna administrada»
(`sihsalus:4121`) tiene 22 respuestas codificadas y 40 miembros de conjunto.
La relación `CONCEPT-SET` activa `sihsalus/mappings/659`,
UUID `08cdc673-a922-58bc-a037-1accf6c54df0`, incluye el producto antirrábico
de uso veterinario `medicamentos:702` (SISMED 30602).
La respuesta `inmunizaciones:5340` identifica la vacuna antirrábica humana.
La norma de rabia humana distingue el registro de vacunación humana y las
acciones de control en animales. [NTS 131, RM 024-2017/MINSA](https://www.gob.pe/institucion/minsa/normas-legales/190520-024-2017-)
y [modificatoria RM 1176-2023/MINSA](https://www.gob.pe/institucion/minsa/normas-legales/4985944-1176-2023-minsa).

El formulario de vacunación del frontend combina respuestas, miembros y
suplementos. El control AMPATH de INMU-001 usa los miembros cuando existen.
Con la proyección del export, ambas rutas ofrecen el producto veterinario.
Una prueba local retiró únicamente esa membresía de la proyección. En ambas
rutas desapareció el producto veterinario y el selector del workspace conservó
la vacuna humana. [Workspace de vacunación](https://github.com/sihsalus/sihsalus-frontend/blob/3bb09899ef862cb590428cb40303d3ec34dec796/packages/apps/esm-patient-immunizations-app/src/hooks/useImmunizationsConceptSet.ts)
y [datasource AMPATH](https://github.com/sihsalus/sihsalus-frontend/blob/3bb09899ef862cb590428cb40303d3ec34dec796/packages/libs/esm-form-engine-lib/src/datasources/select-concept-answers-datasource.ts).

El [lote JSONL para revisión](2026-12-04-human-immunization-membership.draft.jsonl)
contiene una sola operación. El importador nativo interpreta `DELETE` sobre un
mapping como una retirada versionada. Si no encuentra la relación indicada,
devuelve `NOT_FOUND`. El lote está fuera de la configuración distribuida.
[Implementación de OCL](https://github.com/sihsalus/sihsalus-terminology/blob/e82791c0ad1e0ca0e685e550e279f52b0136c5c1/apps/api/core/importers/models.py#L679-L693).

El export oficial debe entregar la fila 659 con `retired: true` y el mismo
`external_id` de la membresía. Initializer pasa el ZIP a OpenConceptLab
4.0.0, que retira el miembro por ese UUID. En una base sintética, importar una
versión que omitía la fila conservó la membresía anterior. Una carga posterior
con la retirada explícita eliminó la membresía y conservó la respuesta humana y
el producto en Farmacia. [Exportador de la fuente](https://github.com/sihsalus/sihsalus-terminology/blob/e82791c0ad1e0ca0e685e550e279f52b0136c5c1/apps/api/core/common/utils.py#L318-L351),
[cargador de Initializer](https://github.com/sihsalus/openmrs-module-initializer/blob/806aec0a11fbb6b582629ecb2c89992e2e46107e/api/src/main/java/org/openmrs/module/initializer/api/loaders/OpenConceptLabLoader.java#L28-L51)
e [importador de membresías](https://github.com/openmrs/openmrs-module-openconceptlab/blob/69d0e7b2f6fa1233baaa0320fe5b981efaab0146/api/src/main/java/org/openmrs/module/openconceptlab/importer/Saver.java#L541-L579).

Terminología debe verificar fuente, ID, UUID y extremos de la relación en HEAD
antes de aprobar su retirada y publicar el export. Farmacia e Inmunizaciones deben comprobar la selección para
uso humano. La corrección propuesta conserva el producto en el catálogo
logístico y las identidades de las observaciones anteriores. La aceptación
requiere importar el export oficial en instalación nueva y en actualización:
comprobar en REST y en ambos selectores que la membresía se retiró, y que los
registros históricos conservan su producto.

## Evidencia

Se consultó todo el bundle y HEAD institucional mediante HTTPS autenticado de
solo lectura el 19 de octubre de 2026. Las consultas `hexavalente` y
`meningococo` en `inmunizaciones` y `medicamentos` devolvieron cero conceptos
(hash SHA-256 de cada respuesta JSON vacía:
`4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945`).
No se modificó HEAD ni se publicaron versiones. Los procedimientos CPMS de
administración no son productos y no se usan como equivalencias.

La [NTS 246 / RM 561-2026](https://www.gob.pe/institucion/minsa/normas-legales/8265031-561-2026-minsa)
y la [comunicación MINSA](https://www.gob.pe/institucion/minsa/noticias/1406009-minsa-fortalece-la-salud-publica-con-la-aprobacion-del-nuevo-esquema-nacional-de-inmunizaciones-uno-de-los-mas-completos-de-la-region)
incorporan hexavalente y meningococo para niños con VIH. Los anexos 1–2 de la
norma regulan la transición de pentavalente/IPV; el primer refuerzo cambia en
2027. Incorporar el producto no vuelve universal su pauta ni completa esa
transición automáticamente.

## Formulaciones verificadas

La [parte 1 oficial de la NTS 246](https://cdn.www.gob.pe/uploads/document/file/10154198/8265031-nts-n-246-minsa-digiesp-2026-parte-1.pdf)
se revisó visualmente, incluyendo estos cuadros:

| Producto propuesto | Evidencia |
| --- | --- |
| Hexavalente con componente pertussis de células enteras | Numeral 6.1.1.3, página 16: DPT-HvB-Hib-IPV. |
| Hexavalente acelular | Numeral 6.1.1.22, páginas 40–41: DTaP-HvB-Hib-IPV, con indicaciones específicas. |
| Meningocócica conjugada tetravalente A, C, W, Y | Numeral 6.1.1.23, páginas 42–43; numeral 6.3.1, páginas 48–49, para población infantil con VIH. |

Las dos formulaciones hexavalentes tienen identidades propuestas distintas;
el borrador inicial genérico se precisó antes de importar. Se conservan los
UUIDs propuestos previos y se añade uno para la formulación acelular. No se
codifican indicaciones ni intercambios de productos como reglas de frontend.

## Revisión y cierre

1. El responsable clínico y de terminología revisa los tres productos, clase,
   UUIDs propuestos y equivalencias en HEAD actualizado antes de importar.
   La revisión de los cuadros oficiales reduce la ambigüedad terminológica;
   la aceptación clínica y la publicación siguen pendientes.
2. Con autorización expresa, importar primero conceptos y luego mappings en las
   fuentes existentes. Reconciliar códigos, UUIDs y Q-AND-A mediante el mecanismo
   nativo; no crear otra fuente o un CSV operativo paralelo.
3. Publicar versiones OCL aprobadas y descargar sus exports oficiales. Dividirlos
   con el script existente `split_ocl_export.py`, preservando las exclusiones
   históricas del source principal y todos los UUIDs anteriores.
4. Actualizar el bundle y sus validaciones en este PR antes de considerarlo listo
   para merge. Incorporar los productos al selector existente y verificar
   persistencia, lectura histórica y poblaciones/transición en DEV/QLTY con
   datos sintéticos. No sustituir vacunas ni reasignar dosis ya administradas.

Los pendientes tienen responsables: terminología para equivalencias y publicación;
responsable de inmunizaciones para formulación, poblaciones y fases; backend y
frontend para la aceptación integrada. El borrador se retira cuando el bundle
contenga los exports oficiales aceptados. No requiere SQL ni migración de datos.
