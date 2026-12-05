# Confirmación de pago en Admisión

Initializer provisiona el atributo desde
[arrival_payment.csv](../../configuration/attributetypes/arrival_payment.csv),
incluido desde `1.25.20`:

- UUID: `090eb9b3-a306-450f-8623-9fc00b8d82fa`.
- Entidad: `Visit`; nombre: `Confirmación de pago en Admisión`.
- Datatype: `org.openmrs.customdatatype.datatype.FreeTextDatatype`.
- Cardinalidad: mínimo 0, máximo 1 valor activo por visita.

El frontend usa `arrivalPaymentVisitAttributeTypeUuid` para persistir un objeto
JSON con `version: 1`, `confirmed: true`, `financingUuid` (UUID normalizado del
financiador), `appointmentUuid`, `confirmedBy` (UUID del usuario) y `confirmedAt`
(fecha y hora ISO 8601). Estos campos expresan la declaración manual del usuario;
la auditoría nativa del backend identifica al autor de la escritura. FreeText
almacena el JSON, pero no valida su esquema ni verifica una transacción de Caja.
No se captura número de boleta en esta versión.

Admisión debe revisar el comprobante y marcar explícitamente la confirmación para
continuar el registro de llegada con un financiador conocido distinto de SIS.
No se precarga una confirmación positiva. SIS mantiene su validación de cobertura.
El frontend debe comprobar la disponibilidad del atributo y su persistencia antes
de completar la llegada; un fallo de guardado no acredita pago.

La metadata es aditiva: no modifica visitas históricas, permisos, financiación ni
FUA. Su ausencia en una visita histórica no significa que el paciente no pagó.
El máximo de un valor activo describe la confirmación vigente de la visita, no un
libro de pagos por cada cita. Una corrección debe conservar la auditoría de OpenMRS.

## Registro prestacional del SIS

La RJ 000178-2024-SIS/J dejó sin efecto la versión 01 aprobada por la RJ 000050-2024-SIS/J y aprobó la Directiva 002-2024-SIS/GREP-V.02. Su numeral 6.2.4 exige para el FUA digital los componentes del formato, el código de acreditación único del SITEDS y la firma digital del responsable de la prestación. La IPRESS custodia el documento. Una descarga de PDF confirma únicamente la obtención del archivo. La cobertura, validación prestacional y liquidación deben acreditarse en los procesos correspondientes del SIS. [Resolución y directiva](https://www.gob.pe/institucion/sis/normas-legales/6245149-000178-2024-sis-j)

Desde el 1 de marzo de 2026, los criterios de registro modular del primer nivel permiten consignar el código de curso de vida aplicable en el campo de prestación del FUA. El catálogo `prestacionales` ya contiene 301 (niño), 302 (adolescente), 303 (joven), 304 (adulto), 305 (adulto mayor) y 306 (prenatal). Según los numerales 6.4.1, 6.4.2 y 6.4.5, el formato oficial conserva su estructura y los códigos anteriores siguen vigentes según la intervención realizada y las reglas de consistencia. La pregunta de respuesta codificada del resumen de consulta recoge el código elegido. La generación del formato, su firma, custodia y presentación corresponden al flujo FUA. [Pregunta del resumen](../../configuration/concepts/prestacional_question_concepts.csv) · [RG 000002-2026-SIS/GREP y criterios técnicos](https://www.gob.pe/institucion/sis/normas-legales/7772769-000002-2026-sis-grep)
