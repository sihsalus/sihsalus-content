# Suplementación prenatal, atención neonatal y seguimiento CRED

## Registro prenatal

La Directiva Sanitaria 069 de 2016 abordaba la prevención y el control de la anemia por deficiencia de hierro en gestantes y puérperas. La referencia del formulario se actualiza a la NTS 213 para las decisiones actuales sobre hierro y ácido fólico. [Publicación del MINSA sobre la Directiva 069](https://www.gob.pe/institucion/minsa/noticias/15340-minsa-promueve-el-consumo-de-suplementos-con-hierro-en-las-mujeres-antes-durante-y-despues-de-la-gestacion)

`OBST-011-SUPLEMENTACIÓN GESTANTE` consigna cantidades indicadas en tabletas y porcentajes de adherencia. Una cantidad de tabletas no informa por sí sola la concentración, la dosis diaria ni la duración del esquema. La tabla 11 de la NTS 213 distingue, entre otros casos, el inicio tardío de la atención prenatal. Por eso la semana de gestación, por sí sola, no determina una recomendación farmacológica en el formulario. El indicador de adherencia a hierro con ácido fólico conserva el concepto institucional definido para gestaciones de 16 semanas o más. [NTS 213, RM 251-2024/MINSA](https://www.gob.pe/institucion/minsa/normas-legales/5440166-251-2024-minsa) · [Modificatoria RM 429-2024/MINSA](https://www.gob.pe/institucion/minsa/normas-legales/5670414-429-2024-minsa)

La NTS 105 rige el registro materno. La RM 159-2014 precisa, entre otros puntos, la atención del parto y el puerperio. Las RM 670-2015 y 686-2023 modifican la atención prenatal reenfocada. La primera incorpora la valoración de exposición a metales pesados y la segunda precisa el tamizaje de riesgo de preeclampsia y las evaluaciones ecográficas. El campo “Ecografía obstétrica” de `OBST-002` y las mediciones de `OBST-003` aportan al seguimiento. Verificar el cumplimiento de esos exámenes exige revisar el informe correspondiente. [NTS 105, RM 827-2013/MINSA](https://www.gob.pe/institucion/minsa/normas-legales/198935-827-2013-minsa) · [RM 159-2014/MINSA](https://www.gob.pe/institucion/minsa/normas-legales/197707-159-2014-minsa) · [RM 670-2015/MINSA](https://www.gob.pe/institucion/minsa/normas-legales/193474-670-2015-minsa) · [RM 686-2023/MINSA](https://www.gob.pe/institucion/minsa/normas-legales/4440627-686-2023-minsa)

## Contacto piel a piel al nacer

La NTS 214 prevé que el contacto pueda prolongarse después de los 60 minutos. En la atención inmediata del recién nacido se registra la duración observada con el concepto numérico institucional `3308` (`ff8d124f-6858-466d-94fb-1e1655aea36b`). Admite, por ejemplo, 59, 60 y 75 minutos. Cuando se desconoce el tiempo, el campo queda vacío. [NTS 214, numerales 5.1.6 y 6.1.1](https://www.gob.pe/institucion/minsa/normas-legales/5874349-545-2024-minsa)

Los encuentros previos conservan en su esquema original las categorías “menos de 45 minutos” y “45 a 60 minutos”. El resumen neonatal presenta el intervalo registrado o la duración observada según el concepto de la observación. El antecedente “Contacto piel a piel” de `(CRED) Detalles de Nacimiento` conserva sus respuestas Sí/No. El seguimiento del niño prematuro tiene además un reglamento específico de atención integral e individualizada. [DS 005-2026-SA](https://www.gob.pe/institucion/minsa/normas-legales/8169614-005-2026-sa)

## Tamizaje neonatal en CRED

El numeral 6.8.4.c de la NTS 238 dispone que, si al evaluar al niño falta un resultado de tamizaje neonatal que corresponde a su edad, se gestione la toma o la referencia. En el encuentro de antecedentes del nacimiento, el concepto de texto institucional `218` (`8f634c38-562a-441e-bf8c-097cbddb78bd`) permite consignar qué pruebas, fechas y resultados figuran en el informe. Un campo vacío no acredita que el resultado sea normal ni que el examen jamás se haya realizado. [NTS 238, publicación oficial del MINSA](https://www.gob.pe/institucion/minsa/informes-publicaciones/7857089) · [RM 682-2025/MINSA](https://www.gob.pe/institucion/minsa/normas-legales/7281593)

El DS 010-2026-SA reglamenta el tamizaje neonatal universal. El campo de antecedentes remite al informe de la prueba realizada. El detalle por componente, el diagnóstico confirmatorio y el seguimiento corresponden a los servicios responsables. Los formularios `CRED-017` y `CRED-018` registran la evaluación visual y auditiva realizada en CRED. Por sí solos no acreditan el tamizaje neonatal completo. [DS 010-2026-SA](https://www.gob.pe/institucion/minsa/normas-legales/8229300-010-2026-sa)

## Identidad e historia

| Formulario | Versión anterior y UUID persistido | Nueva versión y UUID persistido |
| --- | --- | --- |
| OBST-011 Suplementación gestante | `1.0.0` · `c5286693-4cc9-355e-80b4-328912ce4b9e` | `1.1.0` · `906dc420-99eb-3c3c-9395-0551a69921ce` |
| Atención inmediata del recién nacido | `1.3` · `33b6449b-3fc6-3ec1-be3f-0bd29146315f` | `1.4` · `2089e1fc-e54f-3781-96f5-528e3bcfa696` |
| (CRED) Detalles de Nacimiento | `1.2` · `78ce8615-b438-3c7d-8671-f1acb34e9c21` | `1.3` · `700b4dc8-70ee-361f-8f89-3834553274eb` |

Al actualizar, Initializer retira la versión anterior por nombre, conserva el esquema y el vínculo de los encuentros previos, y crea el formulario de nueva captura. Los nombres de búsqueda y los tipos de encuentro siguen siendo los mismos. El dashboard CRED consulta los encuentros por tipo y nombre y conserva el UUID del formulario de origen en la edición. Si el formulario está retirado, el resumen sigue mostrando las observaciones y el editor rechaza la escritura. Las vistas de antecedentes y atención inmediata requieren el frontend coordinado para mostrar el informe de tamizaje y la duración en minutos.

La aceptación integrada requiere a Obstetricia para la captura prenatal, a Neonatología para la duración observada y los intervalos históricos, y a CRED y Laboratorio para la lectura del informe. Deben comprobarse con encuentros sintéticos la captura, el guardado y la relectura de cada dato en su sujeto y encuentro.
