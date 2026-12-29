import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { test } from 'node:test';
import { pathToFileURL } from 'node:url';
import dayjs from 'dayjs';

// The form engine evaluates both logical operands, unlike JavaScript.
// Run the shipped expressions with its actual evaluator, including empty inputs.
assert.ok(process.env.SIHSALUS_EXPRESSION_EVALUATOR,
  'Set SIHSALUS_EXPRESSION_EVALUATOR to the pinned frontend esm-expression-evaluator/dist/index.js; see README.md');
const { compile, evaluateAsBoolean, evaluateAsType, extractVariableNames } = await import(
  pathToFileURL(process.env.SIHSALUS_EXPRESSION_EVALUATOR).href
);
const isEmpty = (value) => value == null || (typeof value === 'string' && !value.trim())
  || (Array.isArray(value) && !value.length);
const evaluateNative = (expression, values) => evaluateAsBoolean(expression, { dayjs, isEmpty, ...values });
const calculateValue = (expression, values) => evaluateAsType(expression, { dayjs, isEmpty, ...values },
  (result) => result == null || result instanceof Date || Number.isFinite(result));
const formDirectory = new URL('../../../configuration/ampathforms/', import.meta.url);
const readForm = (filename) => JSON.parse(readFileSync(new URL(filename, formDirectory)));

function fields(filename) {
  const form = readForm(filename);
  const walk = ({ questions = [] }) => questions.flatMap((question) => [question, ...walk(question)]);
  return Object.fromEntries(form.pages.flatMap((page) => page.sections.flatMap(walk)).map((q) => [q.id, q]));
}

const anemia = fields('CRED-001-TAMIZAJE DE ANEMIA.json');
const obstetrics = fields('OBST-002-EMBARAZO ACTUAL.json');
const history = fields('OBST-001-ANTECEDENTES.json');
const mentalHealth = fields('CRED-011-SALUD MENTAL NIÑO Y CUIDADOR.json');
const birth = fields('(CRED) Detalles de Nacimiento.json');
const huanca = fields('CRED-026-HUANCA TEST VIGILANCIA NEURODESARROLLO.json');
const edi = fields('CRED-009-EDI.json');
const tped = fields('CRED-028-TPED.json');
const followUp = fields('CRED-004-SEGUIMIENTO DEL DESARROLLO.json');
const supplements = fields('OBST-011-SUPLEMENTACIÓN GESTANTE.json');
const isBlank = (value) => value == null || value === '';
const validates = (key) => (field, values) => field.validators
  .filter((validator) => validator[key])
  .some((validator) => evaluateNative(validator[key], { isEmpty: isBlank, ...values }));
const fails = validates('failsWhenExpression');
const warns = validates('warnsWhenExpression');
const calculate = (field, values) => evaluateAsType(
  field.questionOptions.calculate.calculateExpression, { dayjs, isEmpty: isBlank, ...values }, () => true,
);
// Two years after this birth date are 730 days.
const childAged = (days, semanasPrematuridad) => ({
  patient: { birthDate: '2025-01-10' },
  fechaEvaluacion: dayjs('2025-01-10').add(days, 'day').hour(10).toDate(),
  edadCronologicaDias: days,
  semanasPrematuridad,
});
const date = (value) => dayjs(value).toDate();

test('all shipped expressions compile in the form engine', () => {
  function check(node, location) {
    if (!node || typeof node !== 'object') return;
    for (const [key, value] of Object.entries(node)) {
      if (typeof value === 'string' && (key.endsWith('Expression') || key === 'required')) {
        assert.doesNotThrow(() => compile(value), `${location}.${key}`);
      } else {
        check(value, `${location}.${key}`);
      }
    }
  }
  for (const filename of readdirSync(formDirectory).filter((file) => file.endsWith('.json'))) {
    check(readForm(filename), filename);
  }
});

for (const [filename, dateId, textIds] of [
  ['(Página 11 y 12) Valoración de Enfermería.json', 'fechaDeLaValorizacion',
    ['diagnosticoDeEnfermeria', 'intervencionDeEnfermeria']],
  ['(Página 8) Ficha de Observación del Amamantamiento de la Consejería en Lactancia Materna.json',
    'fechaDeExamen', ['notas']],
]) {
  const form = fields(filename);
  test(`${dateId}: new forms default to today without replacing an existing or edited date`, () => {
    const expression = form[dateId].questionOptions.calculate.calculateExpression;
    const now = new Date('2026-11-07T11:00:00Z');
    const historic = new Date('2026-10-22T13:00:00Z');
    for (const [mode, myValue, expected] of [
      ['enter', null, now], ['enter', historic, historic],
      ['edit', historic, historic], ['edit', null, null],
    ]) {
      const actual = calculateValue(expression, { mode, myValue, today: () => now });
      assert.equal(actual, expected);
    }
  });
  test(`${dateId}: birth-day boundary and missing demographics remain explicit`, () => {
    const validator = form[dateId].validators.find((v) => v.type === 'js_expression');
    for (const [patient, myValue, rejected] of [
      [{ birthDate: '2026-10-01' }, date('2026-09-30'), true],
      [{ birthDate: '2026-10-01' }, date('2026-10-01'), false],
      [{ birthDate: '2026-10-01' }, date('2026-10-02'), false],
      [null, date('2026-10-02'), true], [{}, date('2026-10-02'), true],
      [{ birthDate: 'invalid' }, date('2026-10-02'), true], [null, null, false],
    ]) {
      assert.equal(evaluateNative(validator.failsWhenExpression, {
        patient, myValue,
      }), rejected);
    }
    assert.equal(form[dateId].validators.find((v) => v.type === 'date').allowFutureDates, 'false');
  });
  test(`${filename}: uses the requested common text limit and explicit minute precision`, () => {
    for (const id of textIds) assert.equal(form[id].questionOptions.maxLength, '255');
    if (form.tiempoQueElBebeMamoMin) {
      assert.equal(form.tiempoQueElBebeMamoMin.questionOptions.disallowDecimals, true);
    }
  });
}

test('native evaluator: neonatal discharge rejects days before birth and allows the birth day', () => {
  const validator = birth.fechaAltaRecienNacido.validators.find((v) => v.type === 'js_expression');
  for (const [value, expected] of [
    ['2026-10-14T23:59:00', true], ['2026-10-15T00:00:00', false], ['2026-10-16T10:30:00', false],
  ]) {
    assert.equal(evaluateNative(validator.failsWhenExpression, {
      myValue: date(value), patient: { birthDate: '2026-10-15' },
    }), expected);
  }
  for (const patient of [undefined, null, {}, { birthDate: null }, { birthDate: '' }, { birthDate: 'invalid' }]) {
    assert.equal(evaluateNative(validator.failsWhenExpression, { myValue: date('2026-10-15'), patient }), true);
    for (const myValue of [undefined, null, '']) {
      assert.equal(evaluateNative(validator.failsWhenExpression, { myValue, patient }), false);
    }
  }
  assert.ok(birth.fechaAltaRecienNacido.validators.some((v) => v.type === 'date' && v.allowFutureDates === 'false'));
});

test('native evaluator: hospitalization duration disables unless Yes and rejects contradictions without clearing', () => {
  const yes = birth.requirioHospitalizacion.questionOptions.answers.find((answer) => answer.label === 'Sí').concept;
  const no = birth.requirioHospitalizacion.questionOptions.answers.find((answer) => answer.label === 'No').concept;
  for (const response of [yes, no, undefined, null]) {
    assert.equal(evaluateNative(birth.tiempoDeHospitalizacion.disabled.disableWhenExpression, {
      requirioHospitalizacion: response,
    }), response !== yes);
    for (const duration of [undefined, null, '', 0, 3]) {
      assert.equal(evaluateNative(birth.requirioHospitalizacion.validators[0].failsWhenExpression, {
        myValue: response, tiempoDeHospitalizacion: duration,
      }), response !== yes && !isEmpty(duration));
    }
  }
  assert.equal(birth.tiempoDeHospitalizacion.hide, undefined);
  assert.equal(birth.tiempoDeHospitalizacion.questionOptions.calculate, undefined);
  assert.ok(extractVariableNames(birth.tiempoDeHospitalizacion.disabled.disableWhenExpression)
    .includes('requirioHospitalizacion'));
  assert.ok(extractVariableNames(birth.requirioHospitalizacion.validators[0].failsWhenExpression)
    .includes('tiempoDeHospitalizacion'));
});

test('altitude warning includes the first nonzero adjustment band', () => {
  for (const [altitud, expected] of [[0, false], [499, false], [500, true], [501, true], [5500, true]]) {
    assert.equal(warns(anemia.altitud, { myValue: altitud }), expected, `altitude ${altitud}`);
  }
  assert.ok(Number(anemia.altitud.questionOptions.max) >= 5500);
});

for (const [filename, startId, endId, precision] of [
  ['(Página 12) Puerperio - Epicrisis.json', 'fechaYHoraDeIngreso', 'fechaYHoraDeEgreso', 'minute'],
  ['(Página 14) Puerperio - Informe de Alta.json', 'fechaYHoraDeIngreso', 'fechaYHoraDeEgreso', 'minute'],
  ['FormularioEpicrisisMédica.json', 'fechaDeIngreso', 'fechaYHoraDeAlta', 'day'],
  ['HOSP-007-RESUMEN DE PARTO-POSTPARTO.json', 'fechaHoraDeIngreso', 'fechaHoraEgreso', 'minute'],
  ['HOSP-008-HOJA TERAPÉUTICA.json', 'fechaYHoraInicio', 'fechaYHoraDeSuspension', 'minute'],
  ['HOSP-010-EPICRISIS OBSTÉTRICO-POSTPARTO.json', 'fechaYHoraDeIngreso', 'fechaYHoraDeEgreso', 'minute'],
  ['HOSP-012-INFORME DE ALTA.json', 'fechaHoraIngreso', 'fechaHoraEgreso', 'minute'],
  ['OBST-008-REINGRESO MATERNO.json', 'fechaHoraReingreso', 'fechaHoraEgreso', 'minute'],
  ['OBST-003-ATENCIÓN PRENATAL.json', 'fechaYHoraAtencion', 'proximaCita', 'day'],
  ['OBST-009-CONTROL DE PUERPERIO.json', 'fechaYHoraAtencion', 'proximaCita', 'day'],
  ['OBST-010-SERVICIO DE OBSTETRICIA.json', 'fechaYHoraAtencion', 'proximaCita', 'day'],
]) {
  test(`${filename}: ${endId} cannot precede ${startId} at ${precision} precision`, () => {
    const form = fields(filename);
    const validator = form[endId].validators?.find((v) => v.type === 'js_expression');
    assert.ok(validator?.message?.trim(), 'show an actionable validation error');
    const expression = validator.failsWhenExpression;
    assert.ok(extractVariableNames(expression).includes(startId), 'recheck after the starting date changes');
    const fails = (start, end) => evaluateNative(expression, { [startId]: start, myValue: end });
    // Historic encounters, including a clock change in America/New_York.
    const start = date('2024-03-10T11:30:59');
    for (const empty of [undefined, null, '']) {
      assert.equal(fails(empty, start), false);
      assert.equal(fails(start, empty), false);
      assert.equal(fails(empty, empty), false);
    }
    for (const [end, expected] of [
      ['2024-03-09T23:59', true], ['2024-03-10T00:00', precision === 'minute'],
      ['2024-03-10T11:29', precision === 'minute'], ['2024-03-10T11:30', false],
      ['2024-03-10T11:31', false], ['2024-03-11T00:00', false],
    ]) {
      assert.equal(fails(start, date(end)), expected, end);
    }
  });
}

test('CRED growth: BMI waits for a positive height and retains full precision', () => {
  const { imc } = fields('CRED-015-CRECIMIENTO Y ESTADO NUTRICIONAL.json');
  const expression = imc.questionOptions.calculate.calculateExpression;
  const bmi = (pesoKg, tallaCm) => calculateValue(expression, { pesoKg, tallaCm });
  for (const empty of [undefined, null, '']) {
    assert.equal(bmi(empty, 125), undefined);
    assert.equal(bmi(25, empty), undefined);
  }
  for (const height of [0, '0', -1]) {
    assert.equal(bmi(25, height), undefined);
    assert.equal(bmi(0, height), undefined);
  }
  assert.equal(bmi(25, 125), 16);
  assert.equal(bmi(25.6, 125), 16.384);
});

test('gestational weeks use the encounter date, full weeks and calendar days', () => {
  const expression = obstetrics.edadGestacionalFUM.questionOptions.calculate.calculateExpression;
  const fum = date('2026-01-01');
  for (const [at, expected] of [['2026-03-12', 10], ['2026-03-18', 10], ['2026-03-19', 11]]) {
    assert.equal(calculateValue(expression, { fum, fechaAtencion: date(at) }), expected);
  }
  // Includes a daylight-saving boundary in zones that observe one.
  assert.equal(calculateValue(expression, { fum: date('2026-03-02'), fechaAtencion: date('2026-03-09') }), 1);
  for (const values of [{ fum }, { fechaAtencion: date('2026-03-12') }, {}]) {
    assert.equal(calculateValue(expression, { fum: undefined, fechaAtencion: undefined, ...values }), undefined);
  }
});

test('FUM cannot be after the encounter but can be on its calendar date', () => {
  const expression = obstetrics.fum.validators.find((v) => v.type === 'js_expression').failsWhenExpression;
  for (const [value, expected] of [['2026-03-11', false], ['2026-03-12', false], ['2026-03-13', true]]) {
    assert.equal(evaluateNative(expression, { myValue: date(value), fechaAtencion: date('2026-03-12') }), expected);
  }
});

test('a past expected delivery date remains recordable; dates before FUM are rejected', () => {
  const validators = obstetrics.fechaProbableDeParto.validators;
  for (const [value, expected] of [['2026-09-07', false], ['2025-11-30', true]]) {
    const fails = validators.some((v) => evaluateNative(v.failsWhenExpression, {
      myValue: date(value), fum: date('2025-12-01'),
    }));
    assert.equal(fails, expected);
  }
});

function checkExclusiveAnswers(field, exclusive) {
  const choices = field.questionOptions.answers.map((answer) => answer.concept);
  const validator = field.validators?.find((entry) => entry.type === 'js_expression');
  assert.ok(validator, `${field.id}: contradictory answers need validation`);
  const fails = (myValue) => evaluateNative(validator.failsWhenExpression, {
    myValue,
    arrayContains: (array, member) => Array.isArray(array) && array.includes(member),
    arrayContainsAny: (array, members) => Array.isArray(array) && members.some((v) => array.includes(v)),
  });
  for (const value of [undefined, null, '', []]) assert.equal(fails(value), false);
  for (const concept of exclusive) assert.ok(choices.includes(concept), field.id);
  for (const first of choices) {
    assert.equal(fails([first]), false);
    for (const second of choices) {
      if (first === second) continue;
      assert.equal(fails([first, second]), exclusive.includes(first) || exclusive.includes(second),
        `${field.id}: ${first} + ${second}`);
    }
  }
}

for (const [filename, required] of [
  ['OBST-001-ANTECEDENTES.json', true],
  ['HOSP-002-HISTORIA CLÍNICA OBSTÉTRICA-PARTO.json', false],
  ['OBST-010-SERVICIO DE OBSTETRICIA.json', false],
]) {
  test(`${filename}: absence of history is exclusive and never inferred from an empty answer`, () => {
    const form = fields(filename);
    for (const id of ['antecedentesFamiliares', 'antecedentesPersonales']) {
      assert.equal(form[id].required ?? false, required, id);
      assert.equal(form[id].defaultValue, undefined, id);
      assert.deepEqual(form[id].questionOptions.answers, history[id].questionOptions.answers, id);
      checkExclusiveAnswers(form[id], ['dbb7efe1-12d9-58b0-8de2-c218f626ff48']);
    }
  });
}

test('prenatal counselling: No se hizo and No aplica must each stand alone', () => {
  const { orientacionYConsejeria } = fields('OBST-003-ATENCIÓN PRENATAL.json');
  checkExclusiveAnswers(orientacionYConsejeria, [
    'ed38dc0c-3d91-4b61-9d83-fce06de092d5', '41bff726-d5a3-4213-ae62-fbe2ba0f6446',
  ]);
});

test('a prior preterm birth can retain its route, outcomes and weight without term births', () => {
  for (const partos of [undefined, null, 0, 1]) {
    for (const id of ['vaginales', 'cesaReas', 'nacidosVivos', 'nacidosMuertos', 'rnDeMayorPesoG']) {
      const field = history[id];
      const hidden = field.hide?.hideWhenExpression
        ? evaluateNative(field.hide.hideWhenExpression, { gestaciones: 1, partos })
        : false;
      assert.equal(hidden, false, `${id}: term births ${partos}`);
      assert.equal(field.required, false, `${id}: absence of a count is not zero`);
    }
  }
});

test('child mental-health results and required plans work without a caregiver violence field', () => {
  const instrument = mentalHealth.instrumentoTamizaje.questionOptions.answers[0].concept;
  for (const [result, risk, required, hidden] of [
    [undefined, undefined, false, true],
    ['f1000000-0000-4000-8000-000000000191', 0, false, true],
    ['f1000000-0000-4000-8000-000000000192', 1, true, false],
    ['f1000000-0000-4000-8000-000000000193', 2, true, false],
  ]) {
    // No deleted field is supplied: an obsolete reference must fail evaluation.
    const values = { instrumentoTamizaje: instrument, resultadoTamizaje: result };
    assert.equal(calculateValue(mentalHealth.nivelRiesgoCalculado.questionOptions.calculate.calculateExpression, values), risk);
    assert.equal(evaluateNative(mentalHealth.plan.required, values), required);
    assert.equal(evaluateNative(mentalHealth.plan.hide.hideWhenExpression, values), hidden);
    assert.equal(mentalHealth.puntajeTamizaje.required, true);
    assert.equal(mentalHealth.puntajeTamizaje.hide?.hideWhenExpression
      ? evaluateNative(mentalHealth.puntajeTamizaje.hide.hideWhenExpression, values) : false, false);
  }
});

test('native evaluator: corrected age follows the NTS 238 formula until two years', () => {
  for (const form of [huanca, edi, tped, followUp]) {
    for (const [days, weeks, expected] of [
      [130, 8, 74], [130, 4, 102], [56, 8, 0], [729, 8, 673],
      [130, 3, undefined], [130, 0, undefined], [130, undefined, undefined], [130, null, undefined],
      [50, 8, undefined], [730, 8, undefined],
    ]) {
      assert.equal(calculate(form.edadCorregidaDias, childAged(days, weeks)), expected, `${days} days, ${weeks} weeks`);
    }
    assert.ok(extractVariableNames(form.edadCorregidaDias.questionOptions.calculate.calculateExpression)
      .includes('semanasPrematuridad'));
  }
});

test('native evaluator: Huanca uses the age table of NTS 238 with the corrected age', () => {
  const label = (days, weeks) => {
    const concept = calculate(huanca.pautaEdad, childAged(days, weeks));
    return huanca.pautaEdad.questionOptions.answers.find((answer) => answer.concept === concept)?.label;
  };
  for (const [days, expected] of [
    [15, 'Recién nacido'], [89, 'Recién nacido'], [90, '3 meses'], [179, '3 meses'], [180, '6 meses'],
    [269, '6 meses'], [270, '9 meses'], [364, '9 meses'], [365, '12 meses'], [456, '12 meses'],
    [548, '18 meses'], [729, '18 meses'],
  ]) assert.equal(label(days, 0), expected, `${days} days at term`);
  // From two years on, prematurity is neither asked nor corrected.
  for (const [days, expected] of [
    [730, '24 meses'], [912, '24 meses'], [913, '30 meses'], [1125, '30 meses'], [1126, undefined],
  ]) {
    assert.equal(label(days, undefined), expected, `${days} days`);
    assert.equal(label(days, 8), expected, `${days} days, formerly preterm`);
  }
  for (const [days, weeks, expected] of [
    [130, 8, 'Recién nacido'], [146, 8, '3 meses'], [50, 8, undefined], [130, undefined, undefined],
  ]) assert.equal(label(days, weeks), expected, `${days} days, ${weeks} weeks early`);
  const variables = extractVariableNames(huanca.pautaEdad.questionOptions.calculate.calculateExpression);
  assert.ok(variables.includes('semanasPrematuridad') && variables.includes('fechaEvaluacion'));
});

test('native evaluator: EDI and TPED show the age to apply in months', () => {
  for (const form of [edi, tped]) {
    for (const [days, weeks, expected] of [
      [130, 8, 2], [130, 0, 4], [130, undefined, undefined], [800, undefined, 26], [800, 8, 26],
    ]) assert.equal(calculate(form.edadAplicableMeses, childAged(days, weeks)), expected, `${days} days, ${weeks} weeks`);
  }
});

test('native evaluator: prematurity is required and visible only before two years', () => {
  for (const form of [huanca, edi, tped, followUp]) {
    const field = form.semanasPrematuridad;
    for (const [days, asked] of [[60, true], [729, true], [730, false], [1000, false]]) {
      assert.equal(evaluateNative(field.required, childAged(days)), asked);
      assert.equal(evaluateNative(field.hide.hideWhenExpression, childAged(days)), !asked);
    }
    for (const [myValue, rejected] of [[undefined, false], [0, false], [1, true], [3, true], [4, false], [20, false]]) {
      assert.equal(fails(field, { ...childAged(200), myValue }), rejected, `${myValue} weeks`);
    }
  }
  for (const form of [huanca, tped, followUp]) {
    assert.equal(warns(form.semanasPrematuridad, { ...childAged(55), myValue: 8 }), true);
    assert.equal(warns(form.semanasPrematuridad, { ...childAged(56), myValue: 8 }), false);
  }
  assert.equal(warns(edi.semanasPrematuridad, { ...childAged(84), myValue: 8 }), true);
  assert.equal(warns(edi.semanasPrematuridad, { ...childAged(85), myValue: 8 }), false);
});

test('native evaluator: prenatal supplements warn outside their gestational weeks', () => {
  for (const [id, week, expected] of [
    ['indicacionAcidoFolico', 13, false], ['indicacionAcidoFolico', 14, true],
    ['indicacionFierroAcFolico', 13, true], ['indicacionFierroAcFolico', 14, false],
    ['indicacionCalcio', 19, true], ['indicacionCalcio', 20, false],
  ]) {
    assert.equal(warns(supplements[id], { myValue: 30, edadGestacional: week }), expected, `${id} at ${week}`);
    assert.equal(warns(supplements[id], { myValue: 0, edadGestacional: week }), false);
    assert.equal(warns(supplements[id], { myValue: 30, edadGestacional: undefined }), false);
  }
});
