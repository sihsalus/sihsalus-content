#!/usr/bin/env python3
"""Integridad terminológica de los formularios AMPATH y los destinos del paciente.

Comprueba que cada formulario use los conceptos de forma inequívoca y con el
datatype correcto. Dos categorías de comprobación:

  * Bloqueantes: hoy no tienen violaciones, así que cualquier aparición es una
    regresión y falla el CI.
  * Con baseline: la deuda existente está inventariada en
    `form_concept_integrity_baseline.json`. Las violaciones nuevas fallan; las
    inventariadas se listan como deuda pendiente. El baseline solo debe
    encoger: si una entrada deja de reproducirse, el validador exige quitarla.

También comprueba el contrato de Hospitalización con EMRAPI: los conceptos que el
módulo busca por código y `dispositions.json`. Si algo falta, el servidor no
devuelve las solicitudes de cama ni los pacientes ingresados de ninguna sala.

Regenerar el baseline tras corregir deuda:
    python3 .github/scripts/validate_form_concept_integrity.py --update-baseline
"""
import argparse
import csv
import json
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

OCL_DIR = Path("configuration/ocl")
FORM_DIR = Path("configuration/ampathforms")
BASELINE_PATH = Path(".github/scripts/form_concept_integrity_baseline.json")
CONCEPTS_DIR = Path("configuration/concepts")
DISPOSITIONS_PATH = Path("configuration/dispositions/dispositions.json")

# Conceptos que EMRAPI busca por código en su propia fuente, con el datatype que usa.
EMRAPI_MAPPING_HEADER = "Mappings|SAME-AS|org.openmrs.module.emrapi"
EMRAPI_DATATYPES = {
    "Disposition Concept Set": "N/A",
    "Disposition": "Coded",
    "Admission Location": "Text",
    "Internal Transfer Location": "Text",
    "Admission Decision": "Coded",
    "Deny Admission": "N/A",
}
# Propiedades y valores de las clases Disposition y DispositionObs de EMRAPI 3.5.1.
# Con cualquier otro el servidor rechaza el archivo completo.
DISPOSITION_FIELDS = {
    "actions", "additionalObs", "careSettingTypes", "conceptCode", "encounterTypes",
    "excludedEncounterTypes", "keepsVisitOpen", "name", "type", "uuid",
}
DISPOSITION_OBS_FIELDS = {"conceptCode", "label", "params"}
CARE_SETTINGS = {"INPATIENT", "OUTPATIENT"}
# Cada tipo de solicitud guarda la sala en su propio concepto.
WARD_CONCEPT_BY_TYPE = {
    "ADMIT": "Admission Location",
    "TRANSFER": "Internal Transfer Location",
    "DISCHARGE": None,
}

# El label promete un código pero el concepto guarda texto libre.
CODE_PROMISING = re.compile(r"\bcie[\s\-]?10\b|\bcpms\b|\bc[oó]digo\b", re.IGNORECASE)

# Renderings que persisten el UUID de una respuesta. Sobre un concepto Text el
# motor guardaría ese UUID como cadena, produciendo datos incomputables.
CODED_RENDERINGS = {
    "select",
    "radio",
    "checkbox",
    "content-switcher",
    "toggle",
    "checkbox-searchable",
}


def load_concept_index(errors):
    """Reuse the AMPATH validator's OCL + native Initializer concept index."""
    from validate_ampath_forms import load_ocl_bundle

    bundle, bundle_errors = load_ocl_bundle(OCL_DIR)
    errors.extend(bundle_errors)
    index = {}
    for external_id, concepts in bundle["active_by_external_id"].items():
        if len(concepts) != 1:
            errors.append(f"concept {external_id} has {len(concepts)} active bundled definitions")
        else:
            index[external_id] = concepts[0]
    return index


def walk_questions(container):
    """Recorre preguntas, descendiendo a las anidadas en obsGroup."""
    for question in container.get("questions") or []:
        yield question
        yield from walk_questions(question)


def form_questions(form):
    for page in form.get("pages") or []:
        for section in page.get("sections") or []:
            yield from walk_questions(section)


def normalize_label(label):
    if not isinstance(label, str):
        return ""
    text = unicodedata.normalize("NFKD", label.lower())
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def split_list(value):
    return {item.strip() for item in (value or "").split(";") if item.strip()}


def load_emrapi_concepts(errors):
    """Filas de los CSV de conceptos indexadas por el código que EMRAPI busca."""
    rows = defaultdict(list)
    for csv_path in sorted(CONCEPTS_DIR.glob("*.csv")):
        with csv_path.open(encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                for code in split_list(row.get(EMRAPI_MAPPING_HEADER)):
                    rows[code].append(row)

    for code, datatype in EMRAPI_DATATYPES.items():
        found = [row["Data type"] for row in rows[code]]
        if found != [datatype]:
            errors.append(f"EMRAPI needs one {datatype} concept mapped as '{code}', found {found}")
    return {code: matches[0] for code, matches in rows.items() if matches}


def check_dispositions(index, errors):
    """Comprueba que EMRAPI pueda leer los destinos y resolver sus conceptos."""
    concept_errors = []
    concepts = load_emrapi_concepts(concept_errors)
    if concept_errors:
        errors.extend(concept_errors)
        return

    members = split_list(concepts["Disposition Concept Set"]["Members"])
    for code in ("Disposition", "Admission Location", "Internal Transfer Location"):
        if concepts[code]["Uuid"] not in members:
            errors.append(f"the concept mapped as '{code}' must be a member of 'Disposition Concept Set'")
    if concepts["Deny Admission"]["Uuid"] not in split_list(concepts["Admission Decision"]["Answers"]):
        errors.append("the concept mapped as 'Deny Admission' must answer 'Admission Decision'")

    answers = split_list(concepts["Disposition"]["Answers"])
    names_by_concept = defaultdict(list)
    types = set()
    for disposition in json.loads(DISPOSITIONS_PATH.read_text(encoding="utf-8")):
        name = f"{DISPOSITIONS_PATH.name}: {disposition.get('name')}"
        additional = disposition.get("additionalObs") or []
        unknown = set(disposition) - DISPOSITION_FIELDS
        for observation in additional:
            unknown |= set(observation) - DISPOSITION_OBS_FIELDS
        if unknown:
            errors.append(f"{name}: EMRAPI does not know {sorted(unknown)} and rejects the whole file")
        if not set(disposition.get("careSettingTypes") or []) <= CARE_SETTINGS:
            errors.append(f"{name}: careSettingTypes only accepts {sorted(CARE_SETTINGS)}")

        concept = disposition.get("conceptCode")
        names_by_concept[concept].append(disposition.get("name"))
        if concept not in answers:
            errors.append(f"{name}: concept {concept} is not an answer of the disposition question")
        recorded = {observation.get("conceptCode") for observation in additional}
        for missing in sorted(({concept} | recorded) - set(index), key=str):
            errors.append(f"{name}: concept {missing} is not defined in this package")

        kind = disposition.get("type")
        types.add(kind)
        if kind is not None and kind not in WARD_CONCEPT_BY_TYPE:
            errors.append(f"{name}: EMRAPI does not know the type {kind}")
        ward = WARD_CONCEPT_BY_TYPE.get(kind)
        if ward and concepts[ward]["Uuid"] not in recorded:
            errors.append(f"{name}: a {kind} request must record its ward in '{ward}'")

    for concept, names in names_by_concept.items():
        if len(names) > 1:
            errors.append(f"EMRAPI cannot tell apart {names}: they share the concept {concept}")
    for kind in sorted(set(WARD_CONCEPT_BY_TYPE) - types):
        errors.append(f"{DISPOSITIONS_PATH.name}: no disposition of type {kind}")


def collect(errors, index):
    """Devuelve (bloqueantes, deuda) como dict clave -> mensaje."""
    blocking = {}
    debt = {}

    answer_sets = defaultdict(lambda: defaultdict(list))
    label_owners = defaultdict(set)

    for form_path in sorted(FORM_DIR.glob("*.json")):
        try:
            form = json.loads(form_path.read_text())
        except (OSError, json.JSONDecodeError) as error:
            errors.append(f"{form_path}: cannot load form: {error}")
            continue

        name = form_path.name
        uses_by_concept = defaultdict(list)

        for question in form_questions(form):
            options = question.get("questionOptions") or {}
            concept = options.get("concept")
            question_id = question.get("id") or "?"
            label = question.get("label") or ""
            rendering = options.get("rendering")

            for answer in options.get("answers") or []:
                answer_concept = answer.get("concept")
                if isinstance(answer_concept, str) and answer_concept and answer_concept not in index:
                    key = f"unknown-answer|{name}|{question_id}|{answer_concept}"
                    blocking[key] = (
                        f"{name}:{question_id}: answer concept {answer_concept} "
                        f"is not defined in any OCL export"
                    )

            if not isinstance(concept, str) or not concept:
                continue

            metadata = index.get(concept)
            if metadata is None:
                key = f"unknown-concept|{name}|{question_id}|{concept}"
                blocking[key] = (
                    f"{name}:{question_id}: concept {concept} is not defined in any OCL export"
                )
                continue

            datatype = metadata.get("datatype")
            uses_by_concept[concept].append((question_id, label))
            label_owners[normalize_label(label)].add(concept)

            answers = options.get("answers") or []
            literal_text_select = rendering == "select" and answers and all(
                isinstance(answer.get("value"), str) and answer["value"].strip()
                and not answer.get("concept") for answer in answers
            )
            if rendering in CODED_RENDERINGS and datatype == "Text" and not literal_text_select:
                key = f"coded-over-text|{name}|{question_id}"
                blocking[key] = (
                    f"{name}:{question_id}: rendering '{rendering}' stores an answer UUID, "
                    f"but concept {concept} is Text; use a Coded concept instead"
                )

            if CODE_PROMISING.search(label) and datatype == "Text":
                key = f"code-as-text|{name}|{question_id}"
                debt[key] = (
                    f"{name}:{question_id}: label promises a code ('{label}') "
                    f"but concept {concept} is Text"
                )

            codes = tuple(sorted(a.get("concept") for a in answers if a.get("concept")))
            if codes:
                answer_sets[concept][codes].append(f"{name}:{question_id}")

        for concept, uses in uses_by_concept.items():
            distinct = {normalize_label(label) for _, label in uses}
            if len(uses) > 1 and len(distinct) > 1:
                key = f"collision|{name}|{concept}"
                rendered = ", ".join(f"{qid} ('{label}')" for qid, label in uses)
                debt[key] = (
                    f"{name}: concept {concept} is reused by {len(uses)} questions with "
                    f"different meanings: {rendered}"
                )

    for concept, variants in answer_sets.items():
        if len(variants) > 1:
            key = f"answer-set|{concept}"
            detail = "; ".join(
                f"{len(codes)} answers in {', '.join(sorted(users))}" for codes, users in variants.items()
            )
            debt[key] = f"concept {concept} has divergent answer sets: {detail}"

    for label, concepts in label_owners.items():
        if label and len(concepts) > 1:
            key = f"duplicate-label|{label}"
            debt[key] = (
                f"label '{label}' is backed by {len(concepts)} different concepts: "
                f"{', '.join(sorted(concepts))}"
            )

    return blocking, debt


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--update-baseline", action="store_true")
    args = parser.parse_args()

    errors = []
    index = load_concept_index(errors)
    blocking, debt = collect(errors, index)
    check_dispositions(index, errors)

    if args.update_baseline:
        BASELINE_PATH.write_text(json.dumps(sorted(debt), indent=2, ensure_ascii=False) + "\n")
        print(f"[OK] baseline rewritten with {len(debt)} known issues")
        return 0

    try:
        baseline = set(json.loads(BASELINE_PATH.read_text()))
    except (OSError, json.JSONDecodeError) as error:
        errors.append(f"{BASELINE_PATH}: cannot load baseline: {error}")
        baseline = set()

    for key in sorted(blocking):
        errors.append(blocking[key])

    new_debt = sorted(set(debt) - baseline)
    for key in new_debt:
        errors.append(f"new terminology debt (not in baseline): {debt[key]}")

    stale = sorted(baseline - set(debt))
    for key in stale:
        errors.append(
            f"baseline entry no longer reproduces and must be removed: {key} "
            f"(run --update-baseline)"
        )

    if errors:
        for error in errors:
            print(f"[ERROR] {error}", file=sys.stderr)
        return 1

    print(
        f"[OK] form/concept integrity: {len(debt)} known issues pending in the baseline, "
        f"no blocking violations and no regressions"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
