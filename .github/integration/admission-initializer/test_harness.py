#!/usr/bin/env python3
"""Pure harness contracts. No Docker, network, backend, or existing credentials."""

import csv
import io
import hashlib
import json
import tempfile
import unittest
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import Mock, patch
from contextlib import redirect_stdout
from urllib.parse import parse_qs, urlsplit

import guards
import harness
from guards import HarnessFailure, LEGACY_ROLE, CANONICAL_UUID


def clinical_drug_result():
    concept = "00d9cb0c-4aef-4614-ab38-a9978e3d62e1"
    drug = "07c2b995-5619-4d82-8b55-e4cdf96f94d1"
    tablet = "bd1e9059-62b4-4967-a804-a63eda4f8657"
    name = "ÁCIDO URSODESOXICÓLICO 250 mg - Tableta"
    rows = [
        ["310\t" + concept + "\t0\tDrug\tN/A"],
        ["en\tUrsodeoxycholic acid", "es\tÁCIDO URSODESOXICÓLICO"],
        ["410\t" + drug + "\t" + name + "\t0\t250 mg\t" + concept + "\t" + tablet + "\t0\t1"],
    ]
    response = {"results": [{"uuid": drug, "name": name, "display": "synthetic-private-display",
        "strength": "250 mg", "concept": {"uuid": concept, "display": "ÁCIDO URSODESOXICÓLICO"},
        "dosageForm": {"uuid": tablet, "display": "Tableta"}}]}
    return rows, response


def ocl_refresh_result():
    return [
        ["510\t3fb84698-488a-447d-acbc-72e8665cffdc\t0\tMisc\tN/A\t1:512"],
        ["511\td14f251d-82a1-4ecf-aa45-f17f57a193db\t0\tFinding\tN/A\tCuatro cruces"],
        ["512\t0fd3e744-6d2c-4cb3-9b7e-1f88899635d9\t0\t1"],
        [f"{610 + index}\t10000000-0000-4000-8000-{index:012d}\t{710 + index}"
         f"\t20000000-0000-4000-8000-{index:012d}\t0" for index in range(10)],
    ]


def vitamin_a_result():
    return "520\t" + harness.VITAMIN_A_DOSE_UUID + "\t1\t7\t0\t0\tNumeric\tQuestion\tUI\t0.0\t0"


def dispositions_result(configuration):
    """What a server that loaded the reviewed files stores and answers. Internal identifiers are synthetic."""
    with (configuration / harness.DISPOSITION_CONCEPTS_FILE).open(encoding="utf-8", newline="") as source:
        concepts = list(csv.DictReader(source))
    rows = {key: [] for key in harness.DISPOSITION_TABLES}

    def add(table, fields, owner, value):
        identifier = str(900 + len(rows[table]))
        rows[table].append("\t".join([identifier, f"synthetic-{table}-{identifier}", *fields, owner, value]))

    codes = {}
    for concept in concepts:
        owner = concept["Uuid"]
        add("concepts", ["4", "11", "0", "0"], owner, concept["Data class"] + "/" + concept["Data type"] + "/0")
        for column, table, width in (("Members", "sets", 3), ("Answers", "answers", 4)):
            for value in filter(None, concept[column].split(";")):
                add(table, ["1"] * width, owner, value)
        code = concept["Mappings|SAME-AS|org.openmrs.module.emrapi"]
        if code:
            codes[code] = owner
            add("mappings", ["1", "1", "1"], owner, "SAME-AS/" + code)
            add("terms", ["1", code, "0"], owner, code)
    answer = {"dispositions": json.loads((configuration / harness.DISPOSITIONS_FILE).read_text(encoding="utf-8"))}
    for code, path in harness.EMRAPI_CONCEPTS.items():
        target = answer
        for step in path[:-1]:
            target = target.setdefault(step, {})
        target[path[-1]] = {"uuid": codes[code], "display": "synthetic-private-display"}
    with (configuration / harness.METADATA_MAPPINGS_FILE).open(encoding="utf-8", newline="") as source:
        answer["admissionEncounterType"] = next({"uuid": row["Metadata Uuid"]} for row in csv.DictReader(source)
                                                if row["Mapping code"] == "emr.admissionEncounterType")
    return rows, [(200, answer), (200, {"results": []})]


def procedure_anatomy_result():
    """Synthetic database/search responses; no clinical data or persisted codes."""
    root_uuid = "90000000-0000-4000-8000-000000000000"
    expected, terms, members, mappings = {}, set(), [], []
    codes = ["ADB", "DELT", "ESO"] + ["synthetic-" + str(index) for index in range(130)]
    by_code = {}
    for index, code in enumerate(codes):
        identifier = f"10000000-0000-4000-8000-{index:012d}"
        mapping_uuid = f"20000000-0000-4000-8000-{index:012d}"
        by_code[code] = identifier
        expected[identifier] = ("Anatomy", "N/A", "Sitio sintético " + str(index))
        terms.add((identifier, code, mapping_uuid))
        members.append(f"{100 + index}\t30000000-0000-4000-8000-{index:012d}\t{500 + index}\t"
                       + identifier + "\t0\t" + "\t".join(expected[identifier]))
        mappings.append(f"{identifier}\t{code}\t{mapping_uuid}\t{900 + index}\t{1200 + index}")
    association = ("40000000-0000-4000-8000-000000000000", "50000000-0000-4000-8000-000000000000",
                   "http://terminology.hl7.org/CodeSystem/v2-0550")
    rows = [["50\t" + root_uuid + "\t0\t1"], members, mappings,
            ["60\t" + association[0] + "\t0\t70\t" + association[1] + "\tv2-0550\t0\t" + association[2]], ["0"]]
    responses = [(200, {"results": [{"uuid": by_code[code], "display": "Sitio sintético"}]})
                 for code in ("ADB", "DELT", "ESO")] + [(200, {"results": []})]
    return (root_uuid, expected, terms, association), rows, responses


class HarnessContracts(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="admission-harness-unit-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.runtime = object.__new__(harness.Harness)
        self.runtime.hospital_roles = []

    def test_unexpected_initializer_abort_reports_only_public_candidate_domains_and_still_fails(self):
        public_root = self.root / "public-source"
        self.runtime.candidate_config = self.root / "candidate"
        for name in ("locations", "roles", "liquibase", "ampathforms"):
            (public_root / "configuration" / name).mkdir(parents=True)
        for name in ("locations", "roles", "liquibase", "private-secret"):
            (self.runtime.candidate_config / name).mkdir(parents=True)
        self.runtime.remaining = Mock(return_value=30)
        self.runtime.owned = Mock(return_value={"State": {"Running": True}})
        self.runtime.bootstrap = Mock()
        self.runtime.lifecycle_logs = Mock()
        marker = "BEGINNING OF CSV FILE ERROR SUMMARY"
        private = "https://private.invalid/?token=synthetic-secret SELECT private_clinical_value"
        aborts = "\n".join("The loading of the '" + name + "' configuration file was aborted: " + private
                           for name in ("roles", "locations", "roles", "ampathforms", "private-secret", "../private-secret"))
        cases = ((aborts, False, False, ["locations", "roles"]),
                 (aborts + marker, False, True, ["locations", "roles"]),
                 (marker + private + harness.COMPLETION, False, True, []),
                 (harness.ABORT + harness.CHANGESET + aborts, True, False, ["liquibase", "locations", "roles"]))
        for logs, reject, csv_error, domains in cases:
            with self.subTest(csv_error=csv_error, reject=reject, domains=domains):
                self.runtime.lifecycle_logs.return_value = logs
                output = io.StringIO()
                with patch.object(harness, "ROOT", public_root), \
                     patch.object(harness.time, "monotonic", return_value=0), redirect_stdout(output), \
                     self.assertRaisesRegex(HarnessFailure, "^unexpected_initializer_abort$"):
                    self.runtime.wait_initializer("owned", "fresh_candidate", reject=reject)
                self.assertEqual(json.loads(output.getvalue()), {
                    "stage": "fresh_candidate", "status": "FAILED",
                    "csv_error_summary": csv_error, "aborted_domains": domains,
                })
                for forbidden in ("private", "synthetic-secret", "SELECT", "http", "ampathforms"):
                    self.assertNotIn(forbidden, output.getvalue())

    def test_expected_liquibase_rejection_does_not_emit_unexpected_abort_diagnostics(self):
        self.runtime.remaining = Mock(return_value=30)
        self.runtime.owned = Mock(return_value={"State": {"Running": True}})
        self.runtime.bootstrap = Mock()
        self.runtime.lifecycle_logs = Mock(return_value=harness.ABORT + harness.CHANGESET
            + "\nDisposing of ModuleClassLoader: {ModuleClassLoader: uid=1; initializer}")
        self.runtime.installation_has_errors = Mock(return_value=False)
        output = io.StringIO()
        with patch.object(harness.time, "monotonic", return_value=0), redirect_stdout(output):
            self.runtime.wait_initializer("owned", "reject", reject=True)
        records = [json.loads(line) for line in output.getvalue().splitlines()]
        self.assertEqual([record["status"] for record in records], ["WAITING", "PASSED"])
        self.assertTrue(all("aborted_domains" not in record for record in records))
        self.assertEqual(records[-1]["initializer_started"], False)

    def test_catalog_namespace_requires_every_source_and_the_candidate_versions(self):
        source = "/orgs/SIHSALUS/sources/anatomia-procedimientos/"
        url = guards.OCL_API_URL + source + "concepts/SYNTHETIC/"
        identifier = "10000000-0000-4000-8000-000000000001"
        self.runtime.ocl_items = {("CONCEPT", url): (identifier, url + "2/")}
        self.runtime.ocl_sources = {source}
        valid = "\t".join(["CONCEPT", url, identifier, url + "2/", "1", "0"])
        historical = valid.replace(guards.OCL_API_URL, "https://other-catalog.invalid")
        with patch.object(harness, "emit"):
            self.runtime.query = Mock(return_value=[valid, historical])
            self.runtime.check_ocl_namespace("owned", "upgrade")
            for rows in ([historical], [], [valid, valid],
                         [valid.replace(url + "2/", url + "1/")],
                         [valid.replace(identifier, "10000000-0000-4000-8000-000000000002")],
                         [valid.rsplit("\t", 2)[0] + "\t4\t1"],
                         [valid.rsplit("\t", 2)[0] + "\t5\t0"]):
                self.runtime.query.return_value = rows
                with self.subTest(rows=rows), self.assertRaises(HarnessFailure):
                    self.runtime.check_ocl_namespace("owned", "upgrade")

    def test_unchanged_exports_preserve_cached_namespace_but_changed_files_require_new_items(self):
        baseline = self.root / "baseline"
        (baseline / "ocl").mkdir(parents=True)
        (baseline / "globalproperties").mkdir()
        (baseline / "globalproperties/globalproperties-sihsalus.xml").write_text(
            '<config><globalProperty><property>openconceptlab.subscriptionUrl</property>'
            '<value>https://api.openconceptlab.org/orgs/SIHSALUS/sources/sihsalus/2026-07-16-02</value>'
            '</globalProperty></config>')
        configuration = harness.ROOT / "configuration"
        for path in (configuration / "ocl").glob("*_SIHSALUS_etnias_*.zip"):
            (baseline / "ocl" / path.name).write_bytes(path.read_bytes())
        items, sources = harness.Harness.ocl_item_contract(configuration, baseline)
        historical = [(kind, url) for kind, url in items if urlsplit(url).netloc == "api.openconceptlab.org"]
        self.assertEqual(len(items), harness.CATALOG_CONCEPTS + harness.CATALOG_MAPPINGS)
        self.assertEqual(len(sources), 18)
        self.assertEqual(len(historical), 62 + 122)
        self.assertTrue(all("/sources/etnias/" in url for _, url in historical))
        concepts = next((baseline / "ocl").glob("*_concepts_*.zip"))
        concepts.write_bytes(concepts.read_bytes() + b"different file checksum")
        changed, _ = harness.Harness.ocl_item_contract(configuration, baseline)
        historical = [(kind, url) for kind, url in changed if urlsplit(url).netloc == "api.openconceptlab.org"]
        self.assertEqual(len(historical), 122)
        self.assertTrue(all(kind == "MAPPING" for kind, _ in historical))
        fresh, _ = harness.Harness.ocl_item_contract(configuration)
        self.assertTrue(all(urlsplit(url).netloc == urlsplit(guards.OCL_API_URL).netloc for _, url in fresh))

    def test_ocl_upgrade_keeps_prior_checksum_files_and_only_updates_changed_content(self):
        self.runtime.baseline_config, self.runtime.candidate_config = self.root / "old", self.root / "new"
        for directory in (self.runtime.baseline_config, self.runtime.candidate_config):
            (directory / "ocl").mkdir(parents=True)
            (directory / "roles").mkdir()
            (directory / "roles/stable.csv").write_bytes(b"unchanged")
        (self.runtime.baseline_config / "ocl/old.zip").write_bytes(b"published")
        (self.runtime.candidate_config / "ocl/new.zip").write_bytes(b"candidate")
        before = self.runtime.configuration_checksums(self.runtime.baseline_config)
        after = {**before, **self.runtime.configuration_checksums(self.runtime.candidate_config)}
        self.runtime.runtime_configuration_checksums = lambda: self.runtime.configuration_checksums(self.runtime.candidate_config)
        self.runtime.check_retained_checksums(before, after)
        for removed in ("ocl/old.checksum", "ocl/new.checksum", "roles/stable.checksum"):
            invalid = dict(after)
            del invalid[removed]
            with self.subTest(removed=removed), self.assertRaises(HarnessFailure):
                self.runtime.check_retained_checksums(before, invalid)
        for key in after:
            with self.subTest(changed=key), self.assertRaises(HarnessFailure):
                self.runtime.check_retained_checksums(before, {**after, key: b"0" * 32})

    def test_changed_xml_checksum_uses_native_startup_output_and_rejects_raw_hash(self):
        self.runtime.baseline_config, self.runtime.candidate_config = self.root / "old", self.root / "new"
        for directory, value in ((self.runtime.baseline_config, b"old template"),
                                 (self.runtime.candidate_config, b"new template")):
            (directory / "globalproperties").mkdir(parents=True)
            (directory / "globalproperties/config.xml").write_bytes(value)
        before = self.runtime.configuration_checksums(self.runtime.baseline_config)
        raw = self.runtime.configuration_checksums(self.runtime.candidate_config)
        loaded = {"globalproperties/config.checksum": b"1" * 32}
        self.runtime.runtime_configuration_checksums = lambda: loaded
        self.runtime.check_retained_checksums(before, loaded)
        for invalid in (raw, before, {"globalproperties/config.checksum": b"0" * 32}):
            with self.subTest(invalid=invalid), self.assertRaises(HarnessFailure):
                self.runtime.check_retained_checksums(before, invalid)

    def test_expected_checksums_reuse_isolated_pinned_image_hook_on_copy(self):
        self.runtime.directory = self.root
        self.runtime.candidate_config = self.root / "candidate"
        original = self.runtime.candidate_config / "globalproperties/config.xml"
        original.parent.mkdir(parents=True)
        original.write_bytes(b"template")
        observed = {}

        def container(suffix, options, image, command):
            self.assertEqual(suffix, "checksum-input")
            self.assertEqual(image, self.runtime.backend_image)
            self.assertEqual(command, ["/fixture/configuration", "/fixture/checksums"])
            self.assertEqual(options[options.index("--network") + 1], "none")
            self.assertEqual(options[options.index("--env") + 1], "OMRS_OCL_TOKEN=")
            self.assertEqual(options[options.index("--entrypoint") + 1], "/usr/local/bin/configure-ocl-token.sh")
            observed["directory"] = Path(options[options.index("--mount") + 1].split("src=", 1)[1].split(",dst=", 1)[0])
            return "owned-helper"

        def start(*args, **kwargs):
            self.assertEqual(args, ("start", "--attach", "owned-helper"))
            (observed["directory"] / "configuration/globalproperties/config.xml").write_bytes(b"native output")

        self.runtime.container, self.runtime.docker = container, start
        self.runtime.remaining = lambda seconds: seconds
        self.runtime.remove_container = lambda name: self.assertEqual(name, "owned-helper")
        checksums = self.runtime.runtime_configuration_checksums()
        self.assertEqual(checksums, {"globalproperties/config.checksum": hashlib.md5(b"native output").hexdigest().encode()})
        self.assertEqual(original.read_bytes(), b"template")

    def test_etnias_checks_native_reference_identity_names_and_searches(self):
        self.runtime.candidate_config = harness.ROOT / "configuration"
        concepts, mappings = self.runtime.etnias_contract()
        rows = []
        for index, mapping in enumerate(mappings):
            concept = concepts[mapping["from_concept_url"]]
            rows.append("\t".join([str(1000 + index), mapping["external_id"], str(2000 + index),
                str(3000 + index), "1", str(3000 + index), f"10000000-0000-4000-8000-{index:012d}",
                "4000", mapping["to_concept_code"], "0", "4000", "20000000-0000-4000-8000-000000000000",
                "MINSA-ETNIAS", "0", concept["external_id"], "SAME-AS" if index % 2 else "SAME_AS"]))
        names = ["\t".join([c["external_id"], n["external_id"], n["name"], n["locale"],
                           str(int(n["locale_preferred"])), (n.get("name_type") or "NULL").upper().replace("-", "_")])
                 for c in concepts.values() for n in c["names"] if not n.get("retired")]
        by_code = {m["to_concept_code"]: concepts[m["from_concept_url"]]["external_id"] for m in mappings}
        by_name = {n["name"]: c["external_id"] for c in concepts.values() for n in c["names"]}

        def search(_backend, method, resource):
            self.assertEqual(method, "GET")
            query = parse_qs(urlsplit(resource).query)
            if "code" in query:
                self.assertEqual(query["source"], ["MINSA-ETNIAS"])
                identifier = by_code.get(query["code"][0])
            else:
                identifier = by_name.get(query["q"][0])
            results = [{"uuid": identifier}] if identifier else []
            if query.get("q") == ["Ticuna"]:
                results.append({"uuid": "90000000-0000-4000-8000-000000000000"})  # Separate language concept.
            return 200, {"results": results}

        def foreign_search(backend, method, resource):
            status, response = search(backend, method, resource)
            if parse_qs(urlsplit(resource).query).get("q") == ["Ticuna"]:
                response["results"] = response["results"][1:]
            return status, response

        self.runtime.query = Mock(side_effect=[rows, names])
        self.runtime.request = Mock(side_effect=search)
        with patch.object(harness, "emit"):
            additions = self.runtime.check_etnias("owned", "db", "fresh")
        self.assertEqual({key: len(value) for key, value in additions.items()},
                         {"mappings": 58, "terms": 58, "sources": 1})
        self.assertEqual(self.runtime.request.call_count, 11)
        for kind in ("duplicate", "code", "map_type", "retired", "uuid", "name", "search", "foreign_search"):
            invalid_rows, invalid_names = list(rows), list(names)
            fields = invalid_rows[0].split("\t")
            if kind == "duplicate":
                invalid_rows.append(invalid_rows[0])
            elif kind in ("code", "map_type", "retired", "uuid"):
                position, value = {"code": (8, "99999"), "map_type": (15, "NARROWER-THAN"),
                                   "retired": (9, "1"), "uuid": (11, "invalid")}[kind]
                fields[position] = value
                invalid_rows[0] = "\t".join(fields)
            elif kind == "name":
                invalid_names.pop()
            self.runtime.query = Mock(side_effect=[invalid_rows, invalid_names])
            self.runtime.request = Mock(return_value=(200, {"results": []}))
            if kind == "foreign_search":
                self.runtime.request = Mock(side_effect=foreign_search)
            with self.subTest(kind=kind), patch.object(harness, "emit"), self.assertRaises(HarnessFailure):
                self.runtime.check_etnias("owned", "db", "upgrade")

    def test_dispositions_are_stored_as_declared_and_emrapi_can_read_them(self):
        self.runtime.candidate_config = harness.ROOT / "configuration"
        rows, answers = dispositions_result(self.runtime.candidate_config)
        self.runtime.query = Mock(side_effect=list(rows.values()))
        self.runtime.request = Mock(side_effect=answers)
        with patch.object(harness, "emit") as emit:
            additions = self.runtime.check_dispositions("owned", "db", "upgrade")
        emit.assert_called_once_with("dispositions", "PASSED", phase="upgrade", concepts=9, dispositions=8)
        self.assertEqual({key: len(value) for key, value in additions.items()},
                         {"concepts": 9, "sets": 3, "answers": 9, "mappings": 6, "terms": 6})
        for key, (_table, columns) in harness.TERMINOLOGY_TABLES.items():
            for row in additions.get(key, ()):
                self.assertEqual(len(row.split("\t")), len(columns.split(",")))

        for table in harness.DISPOSITION_TABLES:
            for kind in ("missing", "duplicated", "different"):
                changed = {key: list(value) for key, value in rows.items()}
                if kind == "missing":
                    changed[table].pop()
                elif kind == "duplicated":
                    changed[table].append(changed[table][0])
                else:
                    changed[table][0] = changed[table][0].rsplit("\t", 1)[0] + "\tanother value"
                self.runtime.query = Mock(side_effect=list(changed.values()))
                self.runtime.request = Mock(side_effect=answers)
                with self.subTest(table=table, kind=kind), self.assertRaisesRegex(
                        HarnessFailure, "^disposition_" + table + "_not_stored_as_declared$"):
                    self.runtime.check_dispositions("owned", "db", "upgrade")

        configuration = answers[0][1]
        renamed = [{**configuration["dispositions"][0], "name": "Otro"}, *configuration["dispositions"][1:]]
        for changed, reason in (
                ([(500, None), answers[1]], "emrapi_configuration_unavailable"),
                # This is how the module answers when it cannot read the file or does not find a concept.
                ([(200, {**configuration, "dispositions": None}), answers[1]], "emrapi_cannot_read_dispositions"),
                ([(200, {**configuration, "dispositions": renamed}), answers[1]], "emrapi_cannot_read_dispositions"),
                ([(200, {**configuration, "dispositionDescriptor": None}), answers[1]], "emrapi_concept_not_found"),
                ([(200, {**configuration, "denyAdmissionConcept": None}), answers[1]], "emrapi_concept_not_found"),
                ([(200, {**configuration, "admissionEncounterType": {"uuid": "8993b43c-7878-4e80-9257-1da45e84a904"}}),
                  answers[1]], "emrapi_admission_encounter_type_not_updated"),
                ([answers[0], (200, None)], "emrapi_inpatient_requests_unavailable"),
                ([answers[0], (500, {"results": []})], "emrapi_inpatient_requests_unavailable")):
            self.runtime.query = Mock(side_effect=list(rows.values()))
            self.runtime.request = Mock(side_effect=changed)
            with self.subTest(reason=reason), self.assertRaisesRegex(HarnessFailure, "^" + reason + "$"):
                self.runtime.check_dispositions("owned", "db", "restart")

    def test_ocl_releases_are_stored_as_published(self):
        def concept(identifier, datatype="Coded", **extras):
            return {"external_id": identifier, "url": "/" + identifier + "/", "concept_class": "Question",
                    "datatype": datatype, "extras": extras}

        def mapping(identifier, **values):
            return {"external_id": identifier, "map_type": "Q-AND-A", "retired": False, "sort_weight": 2,
                    "from_concept_url": "/new/", "to_concept_url": "/old/", **values}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.runtime.baseline_config, self.runtime.candidate_config = root / "before", root / "after"

            def write(configuration, concepts, mappings):
                (configuration / "ocl").mkdir(parents=True, exist_ok=True)
                for kind, records in (("concepts", concepts), ("mappings", mappings)):
                    for source in harness.RELEASE_SOURCES:
                        path = configuration / "ocl" / f"1_SIHSALUS_{source}_{kind}_1.zip"
                        with zipfile.ZipFile(path, "w") as archive:
                            archive.writestr("export.json", json.dumps({kind: records if source == "sihsalus" else []}))
            old = [concept("old", "None"), concept("coma", "Numeric", units="puntos", hi_critical=15, low_critical=3)]
            corrected = [old[0], concept("coma", "Numeric", hi_absolute=15, low_critical=8)]
            write(self.runtime.baseline_config, old, [mapping("kept")])
            write(self.runtime.candidate_config, corrected + [concept("new")], [mapping("kept"), mapping("answer")])
            stored = [["9\tnew\t2\t7\t0\t0\tQuestion\tCoded"], ["5\tanswer\t9\t1\tNULL\t2\tnew\told"],
                      ["coma\tNULL\tNULL\t8\tNULL\t15"]]
            self.runtime.query = Mock(side_effect=stored)
            with patch.object(harness, "emit") as emit:
                additions = self.runtime.check_ocl_releases("db", "upgrade")
            self.assertEqual(additions, {"concepts": ("9\tnew\t2\t7\t0\t0",),
                                         "answers": ("5\tanswer\t9\t1\tNULL\t2",)})
            self.assertEqual(emit.call_args.kwargs, {"phase": "upgrade", "concepts": 1, "answers": 1, "corrected": 1})
            for index, wrong, reason in ((0, [], "concepts"), (1, [stored[1][0].replace("\t2\tnew", "\t3\tnew")], "answers"),
                                         (2, ["coma\tNULL\tNULL\t8\tNULL\tNULL"], "numeric")):
                self.runtime.query = Mock(side_effect=[*stored[:index], wrong, *stored[index + 1:]])
                with self.subTest(reason), self.assertRaisesRegex(HarnessFailure, reason + "_not_stored_as_published"):
                    self.runtime.check_ocl_releases("db", "upgrade")
            write(self.runtime.candidate_config, corrected[1:], [mapping("kept")])
            with self.assertRaisesRegex(HarnessFailure, "ocl_release_drops_records"):
                self.runtime.check_ocl_releases("db", "upgrade")

    def test_reviewed_additions_cannot_replace_old_ids_uuids_or_other_tables(self):
        baseline = {key: ("1\told-uuid\tunchanged",) for key in harness.TERMINOLOGY_TABLES}
        additions = {"mappings": ("2\tnew-uuid\tnew",)}
        expected = self.runtime.expected_insertions(baseline, additions, harness.ETHNICITY_TABLES)
        self.assertEqual(expected["mappings"], (*baseline["mappings"], *additions["mappings"]))
        self.assertEqual(expected["answers"], baseline["answers"])
        for invalid in ({"mappings": ("1\tnew-uuid\tnew",)}, {"mappings": ("2\told-uuid\tnew",)},
                        {"answers": ("2\tnew-uuid\tnew",)}):
            with self.subTest(invalid=invalid), self.assertRaises(HarnessFailure):
                self.runtime.expected_insertions(baseline, invalid, harness.ETHNICITY_TABLES)

    def test_birth_length_requires_native_decimal_metadata_with_the_existing_identity_and_unit(self):
        identifier = guards.BIRTH_LENGTH_UUID
        for decimal in (False, True):
            row = f"510\t{identifier}\t0\tNumeric\tcm\t{int(decimal)}"
            concept = {"uuid": identifier, "allowDecimal": decimal, "units": "cm"}
            self.runtime.query = Mock(return_value=[row])
            self.runtime.request = Mock(return_value=(200, concept))
            self.assertEqual(self.runtime.check_birth_length("owned", "db", decimal), "510")
            for rows in ([], [row, row], [row.replace("\tcm\t", "\tmm\t")],
                         [row.rsplit("\t", 1)[0] + "\t" + str(int(not decimal))]):
                self.runtime.query.return_value = rows
                with self.assertRaises(HarnessFailure):
                    self.runtime.check_birth_length("owned", "db", decimal)
            self.runtime.query.return_value = [row]
            self.runtime.request.return_value = (200, {**concept, "allowDecimal": not decimal})
            with self.assertRaisesRegex(HarnessFailure, "birth_length_rest_contract_invalid"):
                self.runtime.check_birth_length("owned", "db", decimal)

    def test_birth_length_observation_rejects_rounding_and_uses_the_native_rest_endpoint(self):
        person = "10000000-0000-4000-8000-000000000001"
        observation = "20000000-0000-4000-8000-000000000001"
        self.runtime.request = Mock(return_value=(201, {"uuid": observation}))
        row = f"30.1\t{guards.BIRTH_LENGTH_UUID}\t{person}\t0"
        self.runtime.query = Mock(side_effect=[[row], ["complete synthetic observation"]])
        self.assertEqual(self.runtime.create_birth_length_observation("owned", "db", person, 30.1),
                         ["complete synthetic observation"])
        request = self.runtime.request.call_args.args
        self.assertEqual(request[1:3], ("POST", "/obs"))
        self.assertEqual(request[3]["value"], 30.1)
        self.runtime.query = Mock(return_value=[row.replace("30.1", "30")])
        with self.assertRaisesRegex(HarnessFailure, "birth_length_observation_value_changed"):
            self.runtime.create_birth_length_observation("owned", "db", person, 30.1)

    def test_ocl_transition_compares_all_graph_edges_and_preserves_same_owned_volume(self):
        runtime = self.runtime
        runtime.nonce = "a" * 32
        runtime.baseline_config, runtime.candidate_config = self.root / "old", self.root / "new"
        runtime.role_md5, runtime.candidate_role_md5 = "old", "new"
        runtime.start_database = Mock(return_value="owned-db")
        runtime.start_backend = Mock(side_effect=[("baseline", "owned-volume"), ("upgrade", "owned-volume"),
                                                 ("restart", "owned-volume")])
        for name in ("wait_initializer", "assert_checksums", "check_retained_checksums", "check_ocl_namespace",
                     "docker", "remove_container"):
            setattr(runtime, name, Mock())
        runtime.check_birth_length = Mock(return_value="510")
        vitamin_a = "\t".join(vitamin_a_result().split("\t")[:6])
        runtime.check_vitamin_a_measurement = Mock(return_value=vitamin_a)
        runtime.check_etnias = Mock(return_value={})
        runtime.check_dispositions = Mock(return_value={})
        runtime.check_ocl_releases = Mock(return_value={})
        runtime.request = Mock(return_value=(201, {"uuid": "10000000-0000-4000-8000-000000000001"}))
        runtime.create_birth_length_observation = Mock(return_value=["original observation"])
        runtime.query = Mock(return_value=["original observation", "second observation"])
        runtime.history = Mock(return_value=["complete journal"])
        baseline = {key: () for key in harness.TERMINOLOGY_TABLES}
        baseline["concepts"] = ("510\tsynthetic-existing-concept\t1\t7\t0\t0",)
        baseline["answers"] = ("610\tsynthetic-private-uuid\t10\t20\tNULL\t1",)
        identities = {**baseline, "concepts": (*baseline["concepts"], vitamin_a)}
        changed_identities = {**identities, "answers": ("610\tsynthetic-private-uuid\t10\t20\tNULL\tNULL",)}
        runtime.terminology_identity_snapshot = Mock(return_value=identities,
            side_effect=[baseline, identities, identities, identities])
        runtime.checksum_snapshot = Mock(return_value={"ocl/a.checksum": b"existing checksum"})
        sequence = Mock()
        sequence.attach_mock(runtime.request, "request")
        sequence.attach_mock(runtime.start_backend, "start")
        with patch.object(harness, "emit"):
            runtime.ocl_transition_run(upgrade=True)
        self.assertEqual(runtime.check_birth_length.call_args_list,
                         [unittest.mock.call("baseline", "owned-db", decimal=False),
                          unittest.mock.call("upgrade", "owned-db", decimal=True),
                          unittest.mock.call("restart", "owned-db", decimal=True)])
        self.assertEqual([call.args[-1] for call in runtime.create_birth_length_observation.call_args_list],
                         [30, 30.1])
        self.assertEqual([call[0] for call in sequence.mock_calls], ["start", "request", "start", "start"])
        for call in runtime.start_backend.call_args_list[1:]:
            self.assertEqual(call.kwargs, {"data_volume": "owned-volume"})
        runtime.check_retained_checksums.assert_called_once()
        self.assertEqual([call.args[-1] for call in runtime.check_dispositions.call_args_list], ["upgrade", "restart"])
        self.assertEqual(runtime.check_vitamin_a_measurement.call_args_list,
                         [unittest.mock.call("owned-db"), unittest.mock.call("owned-db")])

        for method, changed, reason in (
                ("terminology_identity_snapshot", changed_identities, "identities_or_cross_references"),
                ("history", ["altered journal checksum"], "liquibase_history"),
                ("checksum_snapshot", {"ocl/a.checksum": b"reset checksum"}, "checksums"),
                ("query", ["modified observation"], "observations")):
            with self.subTest(method=method):
                runtime.start_backend.side_effect = [("baseline", "owned-volume"), ("upgrade", "owned-volume"),
                                                     ("restart", "owned-volume")]
                runtime.terminology_identity_snapshot.side_effect = [baseline, identities, identities, identities]
                target = getattr(runtime, method)
                target.side_effect = [baseline if method == "terminology_identity_snapshot" else target.return_value,
                                      target.return_value, target.return_value, changed]
                if method == "query":
                    target.side_effect = [target.return_value, changed]
                with patch.object(harness, "emit"), self.assertRaisesRegex(HarnessFailure, "ocl_restart_changed_" + reason):
                    runtime.ocl_transition_run(upgrade=True)
                target.side_effect = None

        runtime.start_backend.side_effect = [("baseline", "owned-volume"), ("upgrade", "owned-volume")]
        runtime.terminology_identity_snapshot.side_effect = [baseline, changed_identities]
        with patch.object(harness, "emit") as emit, self.assertRaisesRegex(
                HarnessFailure, "^ocl_upgrade_changed_identities_or_cross_references$"):
            runtime.ocl_transition_run(upgrade=True)
        self.assertEqual(emit.call_args_list[0].args, ("birth_length", "PASSED"))
        self.assertEqual(emit.call_args_list[0].kwargs,
                         {"phase": "upgrade", "concept_id_preserved": True, "allow_decimal": True})
        self.assertEqual(emit.call_args_list[1].args, ("terminology_snapshot", "FAILED"))

        runtime.check_vitamin_a_measurement.reset_mock()
        runtime.check_birth_length.reset_mock()
        runtime.start_backend.side_effect = [("fresh", "owned-volume"), ("restart", "owned-volume")]
        runtime.terminology_identity_snapshot.side_effect = None
        with patch.object(harness, "emit"):
            runtime.ocl_transition_run(upgrade=False)
        self.assertEqual(runtime.check_birth_length.call_args_list,
                         [unittest.mock.call("fresh", "owned-db", decimal=True),
                          unittest.mock.call("restart", "owned-db", decimal=True)])
        self.assertEqual(runtime.check_vitamin_a_measurement.call_args_list,
                         [unittest.mock.call("owned-db"), unittest.mock.call("owned-db")])

        runtime.ocl_baseline_version = guards.OCL_LATEST_BASELINE_VERSION
        runtime.start_backend.side_effect = [("baseline", "owned-volume"), ("upgrade", "owned-volume"),
                                             ("restart", "owned-volume")]
        runtime.terminology_identity_snapshot.side_effect = [identities] * 4
        runtime.expected_vitamin_a_insertion = Mock(side_effect=AssertionError("existing concept must be preserved"))
        runtime.expected_insertions = Mock(side_effect=lambda before, additions, tables: before)
        with patch.object(harness, "emit"):
            runtime.ocl_transition_run(upgrade=True)
        runtime.expected_vitamin_a_insertion.assert_not_called()
        # This baseline already has the ethnicity references: only the dispositions and the release are new.
        self.assertEqual([call.args[2] for call in runtime.expected_insertions.call_args_list],
                         [harness.DISPOSITION_TABLES, harness.RELEASE_TABLES])

    def test_terminology_drift_reports_only_fixed_columns_and_counts_without_accepting_changes(self):
        before = {key: () for key in harness.TERMINOLOGY_TABLES}
        before["answers"] = ("610\tsynthetic-private-uuid\t10\t20\tNULL\t1",)
        changes = (
            ("610\tsynthetic-private-uuid\t10\t20\tNULL\tNULL", True, True, {"sort_weight": 1}, {"sort_weight": 1}),
            ("610\tsynthetic-new-uuid\t10\t20\tNULL\t1", True, False, {"uuid": 1}, {}),
            ("611\tsynthetic-private-uuid\t10\t20\tNULL\t1", False, True, {}, {}),
            ("610\tsynthetic-private-uuid\t10\t21\tNULL\t1", True, True, {"answer_concept": 1}, {}),
        )
        for row, pk_preserved, uuid_preserved, columns, nulls in changes:
            with self.subTest(row=row):
                self.runtime.terminology_identity_snapshot = Mock(return_value={**before, "answers": (row,)})
                with patch.object(harness, "emit") as emit, self.assertRaisesRegex(
                        HarnessFailure, "^ocl_upgrade_changed_identities_or_cross_references$"):
                    self.runtime.assert_terminology_identity("owned", before, "upgrade")
                emit.assert_called_once_with("terminology_snapshot", "FAILED", phase="upgrade",
                    table="concept_answer", expected_rows=1, actual_rows=1, removed_rows=1, added_rows=1,
                    primary_keys_preserved=pk_preserved, uuids_preserved=uuid_preserved,
                    changed_columns=columns, became_null=nulls)
                self.assertNotIn("synthetic-private-uuid", str(emit.call_args))
                self.assertNotIn("synthetic-new-uuid", str(emit.call_args))

        self.runtime.terminology_identity_snapshot.return_value = before
        with patch.object(harness, "emit") as emit:
            self.runtime.assert_terminology_identity("owned", before, "restart")
        emit.assert_not_called()

    def test_procedure_anatomy_checks_native_search_and_preserves_database_identities(self):
        contract, rows, responses = procedure_anatomy_result()
        self.runtime.procedure_anatomy_contract = Mock(return_value=contract)
        self.runtime.query = Mock(side_effect=rows * 2)
        self.runtime.request = Mock(side_effect=responses * 2)
        with patch.object(harness, "emit"):
            previous = self.runtime.check_procedure_anatomy("owned", "db", "upgrade")
            self.assertEqual(self.runtime.check_procedure_anatomy("owned", "db", "restart", previous), previous)
        paths = [call.args[2] for call in self.runtime.request.call_args_list[:4]]
        self.assertIn("q=es%C3%B3fago", paths[2])
        self.assertTrue(all("memberOf=" + contract[0] in path and "name=" not in path for path in paths))
        contract, changed, responses = procedure_anatomy_result()
        changed[1][0] = "9999" + changed[1][0][changed[1][0].index("\t"):]
        self.runtime.query = Mock(side_effect=changed)
        self.runtime.request = Mock(side_effect=responses)
        with self.assertRaisesRegex(HarnessFailure, "procedure_anatomy_changed_on_restart"):
            self.runtime.check_procedure_anatomy("owned", "db", "restart", previous)

    def test_procedure_anatomy_rejects_incomplete_members_and_changed_hl7_mapping(self):
        for section in (1, 2):
            with self.subTest(section=section):
                contract, rows, responses = procedure_anatomy_result()
                rows[section].pop()
                self.runtime.procedure_anatomy_contract = Mock(return_value=contract)
                self.runtime.query = Mock(side_effect=rows)
                self.runtime.request = Mock(side_effect=responses)
                with self.assertRaisesRegex(HarnessFailure, "procedure_anatomy_(members|hl7_mappings)_invalid"):
                    self.runtime.check_procedure_anatomy("owned", "db", "fresh")

    def test_procedure_anatomy_rejects_changed_datatype_or_missing_spanish(self):
        for field, value in ((6, "Coded"), (7, "NULL")):
            with self.subTest(field=field):
                contract, rows, _ = procedure_anatomy_result()
                fields = rows[1][0].split("\t")
                fields[field] = value
                rows[1][0] = "\t".join(fields)
                self.runtime.procedure_anatomy_contract = Mock(return_value=contract)
                self.runtime.query = Mock(side_effect=rows)
                with self.assertRaisesRegex(HarnessFailure, "procedure_anatomy_member_metadata_invalid"):
                    self.runtime.check_procedure_anatomy("owned", "db", "fresh")

    def test_procedure_anatomy_rejects_accent_insensitive_spanish_collision(self):
        contract, rows, responses = procedure_anatomy_result()
        rows[-1] = ["1"]
        self.runtime.procedure_anatomy_contract = Mock(return_value=contract)
        self.runtime.query = Mock(side_effect=rows)
        self.runtime.request = Mock(side_effect=responses)
        with self.assertRaisesRegex(HarnessFailure, "procedure_anatomy_spanish_name_collision"):
            self.runtime.check_procedure_anatomy("owned", "db", "fresh")
        self.runtime.request.assert_not_called()

    def test_procedure_anatomy_rejects_search_results_outside_the_set(self):
        contract, rows, responses = procedure_anatomy_result()
        responses[-1] = (200, {"results": [{"uuid": "90000000-0000-4000-8000-999999999999"}]})
        self.runtime.procedure_anatomy_contract = Mock(return_value=contract)
        self.runtime.query = Mock(side_effect=rows)
        self.runtime.request = Mock(side_effect=responses)
        with self.assertRaisesRegex(HarnessFailure, "procedure_anatomy_search_membership_invalid"):
            self.runtime.check_procedure_anatomy("owned", "db", "fresh")

    def test_procedure_anatomy_rejects_missing_duplicate_or_incorrect_fhir_association(self):
        for defect in ("missing", "duplicate", "retired", "source", "url"):
            with self.subTest(defect=defect):
                contract, rows, responses = procedure_anatomy_result()
                if defect == "missing":
                    rows[3] = []
                elif defect == "duplicate":
                    rows[3] *= 2
                else:
                    fields = rows[3][0].split("\t")
                    field, value = {"retired": (2, "1"), "source": (4, "wrong-source"),
                                    "url": (7, "https://example.org/wrong-system")}[defect]
                    fields[field] = value
                    rows[3][0] = "\t".join(fields)
                self.runtime.procedure_anatomy_contract = Mock(return_value=contract)
                self.runtime.query = Mock(side_effect=rows)
                self.runtime.request = Mock(side_effect=responses)
                with self.assertRaisesRegex(HarnessFailure, "procedure_anatomy_fhir_source_invalid"):
                    self.runtime.check_procedure_anatomy("owned", "db", "fresh")
                self.runtime.request.assert_not_called()

    def test_procedure_anatomy_preserves_fhir_association_identity_on_restart(self):
        contract, rows, responses = procedure_anatomy_result()
        self.runtime.procedure_anatomy_contract = Mock(return_value=contract)
        self.runtime.query = Mock(side_effect=rows)
        self.runtime.request = Mock(side_effect=responses)
        with patch.object(harness, "emit"):
            previous = self.runtime.check_procedure_anatomy("owned", "db", "upgrade")
        rows[3][0] = "99" + rows[3][0][rows[3][0].index("\t"):]
        self.runtime.query = Mock(side_effect=rows)
        self.runtime.request = Mock(side_effect=responses)
        with self.assertRaisesRegex(HarnessFailure, "procedure_anatomy_changed_on_restart"):
            self.runtime.check_procedure_anatomy("owned", "db", "restart", previous)

    def test_vitamin_a_measurement_requires_native_numeric_units(self):
        valid = vitamin_a_result()
        self.runtime.query = Mock(return_value=[valid])
        self.assertEqual(self.runtime.check_vitamin_a_measurement("synthetic"),
                         "\t".join(valid.split("\t")[:6]))
        invalid = []
        for index, value in ((0, "0"), (1, "another-uuid"), (2, "0"), (3, "0"), (4, "1"),
                             (5, "1"), (6, "Text"), (7, "Drug"), (8, "mg"), (9, "-1"),
                             (9, "NULL"), (9, "nan"), (10, "1")):
            fields = valid.split("\t")
            fields[index] = value
            invalid.append(["\t".join(fields)])
        for rows in ([], [valid] * 2, ["too\tfew\tcolumns"], *invalid):
            with self.subTest(rows=rows):
                self.runtime.query.return_value = rows
                with self.assertRaises(HarnessFailure):
                    self.runtime.check_vitamin_a_measurement("synthetic")

    def test_ocl_upgrade_allows_only_the_verified_vitamin_a_insertion(self):
        baseline = {key: () for key in harness.TERMINOLOGY_TABLES}
        baseline["concepts"] = ("510\tsynthetic-existing-concept\t1\t7\t0\t0",)
        baseline["answers"] = ("610\tsynthetic-answer\t510\t511\tNULL\t1",)
        self.runtime.query = Mock(return_value=[vitamin_a_result()])
        expected = self.runtime.expected_vitamin_a_insertion("owned-db", baseline)
        inserted = "\t".join(vitamin_a_result().split("\t")[:6])
        self.assertEqual(expected, {**baseline, "concepts": (*baseline["concepts"], inserted)})
        self.runtime.terminology_identity_snapshot = Mock(return_value=expected)
        with patch.object(harness, "emit"):
            self.runtime.assert_terminology_identity("owned-db", expected, "upgrade")
            self.runtime.assert_terminology_identity("owned-db", expected, "restart")
        cases = [
            {**expected, "concepts": (*expected["concepts"], "521\tsynthetic-extra\t1\t7\t0\t0")},
            {**expected, "concepts": (baseline["concepts"][0].replace("510\t", "509\t"), inserted)},
            {**expected, "concepts": (baseline["concepts"][0].replace("\t1\t7\t", "\t2\t7\t"), inserted)},
            {**expected, "concepts": (*expected["concepts"], inserted.replace("520\t", "521\t"))},
            {**expected, "answers": (baseline["answers"][0].rsplit("\t", 1)[0] + "\tNULL",)},
            baseline,
        ]
        for key, (_table, columns) in harness.TERMINOLOGY_TABLES.items():
            if key != "concepts":
                extra = "\t".join(["900", "synthetic-extra-edge", *["0"] * (len(columns.split(",")) - 2)])
                cases.append({**expected, key: (*expected[key], extra)})
        for changed in cases:
            for phase in ("upgrade", "restart"):
                with self.subTest(changed=changed, phase=phase):
                    self.runtime.terminology_identity_snapshot.return_value = changed
                    with patch.object(harness, "emit"), self.assertRaises(HarnessFailure):
                        self.runtime.assert_terminology_identity("owned-db", expected, phase)
        for invalid_baseline in (
                expected,
                {**baseline, "concepts": ("520\tsynthetic-existing-concept\t1\t7\t0\t0",)}):
            with self.subTest(baseline=invalid_baseline), self.assertRaises(HarnessFailure):
                self.runtime.expected_vitamin_a_insertion("owned-db", invalid_baseline)

    def test_clinical_form_updates_preserve_history_and_require_loaded_criteria(self):
        self.runtime.candidate_config = self.root
        (self.root / "ampathforms").mkdir()
        (self.root / "conceptreferencerange").mkdir()
        schema = b' \t{"name":"Synthetic form","version":"2","published":true,"retired":false}\r\n'
        for filename in harness.REVIEWED_FORMS:
            (self.root / "ampathforms" / filename).write_bytes(schema)
        (self.root / "conceptreferencerange/conceptreferencerange_laboratory.csv").write_text(
            "Uuid,Criteria\n" + "".join(identifier + ",false\n" for identifier in harness.REVIEWED_RANGES))
        schema_hash = harness.hashlib.md5(b'{"name":"Synthetic form","version":"2","published":true,"retired":false}').hexdigest()
        criteria_hash = harness.hashlib.md5(b"false").hexdigest()
        previous = ["old-uuid\t10\t1\t0\told-schema-hash"]
        current = ["old-uuid\t10\t1\t1\told-schema-hash", f"new-uuid\t11\t2\t0\t{schema_hash}"]
        self.runtime.form_schema_snapshot = Mock(return_value=current)
        self.runtime.query = Mock(side_effect=lambda db, sql:
            [criteria_hash] if "concept_reference_range" in sql else [f"2\t1\t0\t{schema_hash}"])
        with patch.object(harness, "emit"):
            self.assertEqual(current, self.runtime.check_clinical_form_updates("synthetic", "upgrade", previous))
            self.runtime.form_schema_snapshot.return_value = [current[0].replace("old-schema-hash", "changed")]
            with self.assertRaisesRegex(HarnessFailure, "historical_form_identity_or_schema_changed"):
                self.runtime.check_clinical_form_updates("synthetic", "upgrade", previous)
            self.runtime.form_schema_snapshot.return_value = current
            self.runtime.query.side_effect = lambda db, sql: ["stale"] if "concept_reference_range" in sql else [f"2\t1\t0\t{schema_hash}"]
            with self.assertRaisesRegex(HarnessFailure, "clinical_reference_range_not_updated"):
                self.runtime.check_clinical_form_updates("synthetic", "upgrade", previous)

    def test_clinical_form_updates_honor_declarative_retirement(self):
        self.runtime.candidate_config = self.root
        (self.root / "ampathforms").mkdir()
        (self.root / "conceptreferencerange").mkdir()
        (self.root / "conceptreferencerange/conceptreferencerange_laboratory.csv").write_text("Uuid,Criteria\n")
        schema = b'{"name":"Retired synthetic form","version":"2","published":false,"retired":true}'
        (self.root / "ampathforms/retired.json").write_bytes(schema)
        schema_hash = harness.hashlib.md5(schema).hexdigest()
        current = [f"retired-uuid\t10\t2\t1\t{schema_hash}"]
        self.runtime.form_schema_snapshot = Mock(return_value=current)
        with patch.object(harness, "REVIEWED_FORMS", ("retired.json",)), \
             patch.object(harness, "REVIEWED_RANGES", ()), patch.object(harness, "emit"):
            self.runtime.query = Mock(return_value=[f"2\t0\t1\t{schema_hash}"])
            self.assertEqual(current, self.runtime.check_clinical_form_updates("synthetic", "restart", current))
            for published, retired in ((1, 1), (0, 0)):
                with self.subTest(published=published, retired=retired):
                    self.runtime.query.return_value = [f"2\t{published}\t{retired}\t{schema_hash}"]
                    with self.assertRaisesRegex(HarnessFailure, "clinical_form_schema_not_loaded"):
                        self.runtime.check_clinical_form_updates("synthetic", "restart", current)

    def test_rejection_preserves_prior_history_and_only_records_preparatory_noop(self):
        before = ["historical\tauthor\tchecksum"]
        preparatory = harness.OPERATIONAL_CHANGESET + "\tauthor\tchecksum"
        self.runtime.candidate_recorded = Mock(return_value=True)
        for rows, accepted in ((before + [preparatory], True), (before, False),
                               (before + [preparatory, "unexpected"], False),
                               (["historical\tchanged", preparatory], False)):
            with self.subTest(rows=rows):
                self.runtime.history = Mock(return_value=rows)
                if accepted:
                    self.runtime.assert_rejected_history("db", before)
                else:
                    with self.assertRaisesRegex(HarnessFailure, "^rejected_migration_changed_history$"):
                        self.runtime.assert_rejected_history("db", before)

    def test_arrival_payment_requires_one_active_optional_freetext_attribute(self):
        valid = "0\t0\t1\torg.openmrs.customdatatype.datatype.FreeTextDatatype"
        for rows in ([valid], [], [valid, valid], [valid.replace("0\t0", "1\t0")],
                     [valid.replace("0\t0", "0\t1")], [valid.replace("0\t1", "0\t2")],
                     [valid.replace("FreeText", "Integer")]):
            with self.subTest(rows=rows), patch.object(harness, "emit") as emit:
                self.runtime.query = Mock(return_value=rows)
                if rows == [valid]:
                    self.runtime.check_arrival_payment("db")
                    emit.assert_called_once()
                else:
                    with self.assertRaisesRegex(HarnessFailure, "^arrival_payment_metadata_invalid$"):
                        self.runtime.check_arrival_payment("db")
                    emit.assert_not_called()
                self.assertTrue(self.runtime.query.call_args.args[1].startswith("SELECT "))

    def test_assembly_rejects_changed_source_or_runtime_layout(self):
        assembly = (harness.ROOT / "assembly.xml").read_bytes()
        mutations = (
            (b"<outputDirectory>configuration/backend_configuration</outputDirectory>", b"", "output"),
            (b"<outputDirectory>configuration/backend_configuration", b"<outputDirectory>backend_configuration", "output"),
            (b"<includeBaseDirectory>false", b"<includeBaseDirectory>true", "output"),
            (b"${project.basedir}/configuration", b"${project.basedir}/docs", "directories"),
            (b"<include>**/*</include>", b"<include>roles/**/*</include>", "includes"),
        )
        for before, after, reason in mutations:
            with self.subTest(before=before), self.assertRaisesRegex(HarnessFailure, "unreviewed_assembly_" + reason):
                guards.validate_assembly(assembly.replace(before, after))

    def test_assembly_rejects_filters_moved_to_another_file_set(self):
        ns = {"a": "http://maven.apache.org/plugins/maven-assembly-plugin/assembly/1.1.3"}
        for kind in ("includes", "excludes"):
            with self.subTest(kind=kind):
                root = ET.fromstring((harness.ROOT / "assembly.xml").read_bytes())
                properties, metadata = root.findall("a:fileSets/a:fileSet", ns)
                filters = metadata.find("a:" + kind, ns)
                metadata.remove(filters)
                properties.append(filters)
                with self.assertRaisesRegex(HarnessFailure, "unreviewed_assembly_" + kind):
                    guards.validate_assembly(ET.tostring(root))

    def make_configuration(self, name, files):
        directory = self.root / name
        directory.mkdir()
        for relative, content in files.items():
            target = directory / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
        return directory

    def test_actual_assembly_and_csv_contracts_are_recognized(self):
        guards.validate_assembly((harness.ROOT / "assembly.xml").read_bytes())
        policy = guards.admission_privileges(harness.ROOT / guards.CONFIG_PREFIX, guards.CURRENT_ADMISSION_ADDITIONS)
        self.assertEqual(len(policy), 59)
        self.assertIn("Delete Relationships", policy)
        self.assertNotIn("Purge Relationships", policy)
        fixture = harness.ROOT / ".github/integration/admission-role-reconciliation/src/test/resources/admission-role-1.25.15.csv"
        historical = self.make_configuration("historical", {guards.ROLES_FILE: fixture.read_bytes()})
        baseline_policy = guards.admission_privileges(historical)
        self.assertEqual(len(baseline_policy), 58)
        self.assertEqual(policy, baseline_policy | {"app:home.libroAtenciones"})
        self.assertNotIn("app:home.libroAtenciones.editar", policy)
        changed = (harness.ROOT / "assembly.xml").read_bytes().replace(b"**/.gitkeep", b"**/extra")
        with self.assertRaisesRegex(HarnessFailure, "unreviewed_assembly_excludes"):
            guards.validate_assembly(changed)

    def history_snapshot(self, changes=None):
        row = {
            "ID": "sihsalusaudit-20260819-09-validate", "AUTHOR": "sihsalus", "FILENAME": "liquibase.xml",
            "DATEEXECUTED": "2026-09-23 12:00:00", "ORDEREXECUTED": "100", "EXECTYPE": "EXECUTED",
            "MD5SUM": "9:" + "a" * 32, "DESCRIPTION": "sql", "COMMENTS": "", "TAG": "NULL",
            "LIQUIBASE": "4.33.0", "CONTEXTS": "NULL", "LABELS": "NULL", "DEPLOYMENT_ID": "1234567890",
            "FUTURE_COLUMN": "retained",
        }
        row.update(changes or {})
        self.runtime.query = Mock(side_effect=lambda db, sql:
            ["\t".join(row.values())] if sql.startswith("SELECT *") else list(row))
        result = self.runtime.history("owned-db")
        self.runtime.query.assert_any_call(
            "owned-db", "SELECT * FROM liquibasechangelog ORDER BY ID,AUTHOR,FILENAME")
        return result

    def test_native_audit_runalways_preserves_history_despite_execution_metadata(self):
        for identifier in ("07-no-update", "08-no-delete", "09-validate", "10-mariadb-validate"):
            with self.subTest(identifier=identifier):
                original = {"ID": "sihsalusaudit-20260819-" + identifier}
                before = self.history_snapshot(original)
                after = self.history_snapshot({**original, "DATEEXECUTED": "2026-09-23 12:05:00",
                    "ORDEREXECUTED": "200", "EXECTYPE": "RERAN", "DEPLOYMENT_ID": "1234567900"})
                self.assertEqual(before, after)

    def test_history_keeps_checksums_identity_and_all_nonexecution_columns(self):
        before = self.history_snapshot()
        for column, value in {"ID": "other", "AUTHOR": "other", "FILENAME": "other.xml",
                "MD5SUM": "9:" + "b" * 32, "DESCRIPTION": "changed", "COMMENTS": "changed",
                "TAG": "changed", "LIQUIBASE": "changed", "CONTEXTS": "changed",
                "LABELS": "changed", "FUTURE_COLUMN": "changed"}.items():
            with self.subTest(column=column):
                self.assertNotEqual(before, self.history_snapshot({column: value}))

    def test_unrelated_and_content_history_preserve_every_execution_column(self):
        for identity in ({"ID": guards.CHANGESET}, {"ID": "sihsalusaudit-20260819-01-table"},
                         {"AUTHOR": "other"}, {"FILENAME": "other.xml"}):
            before = self.history_snapshot(identity)
            for column, value in {"DATEEXECUTED": "2026-09-23 12:05:00", "ORDEREXECUTED": "200",
                                  "EXECTYPE": "RERAN", "DEPLOYMENT_ID": "1234567900"}.items():
                with self.subTest(identity=identity, column=column):
                    self.assertNotEqual(before, self.history_snapshot({**identity, column: value}))

    def test_native_audit_history_rejects_failed_or_skipped_executions(self):
        for execution in ("FAILED", "SKIPPED", "MARK_RAN", "NULL", "unexpected"):
            with self.subTest(execution=execution), self.assertRaisesRegex(
                    HarnessFailure, "native_audit_execution_invalid"):
                self.history_snapshot({"EXECTYPE": execution})

    def test_native_trigger_preconditions_can_record_mark_ran(self):
        for suffix in ("07-no-update", "08-no-delete"):
            with self.subTest(suffix=suffix):
                identity = {"ID": "sihsalusaudit-20260819-" + suffix}
                self.assertEqual(self.history_snapshot(identity),
                                 self.history_snapshot({**identity, "EXECTYPE": "MARK_RAN"}))

    def test_upgrade_oracle_preserves_unrelated_multiplicity_and_audit_columns(self):
        columns = {
            "role": ["role", "description", "uuid"],
            "role_privilege": ["role", "privilege"],
            "user_role": ["user_id", "role"],
            "role_role": ["parent_role", "child_role"],
            "patientflags_tag_role": ["tag_id", "role"],
            "stockmgmt_user_role_scope": ["user_role_scope_id", "role", "uuid", "date_changed"],
        }
        self.runtime.query = Mock(side_effect=lambda db, sql: columns[sql.removeprefix("SHOW COLUMNS FROM ")])
        self.runtime.privileges = {"Approved", "Delete Relationships"}
        before = {
            "role": ["Admision\tkept-description\told", "SIHSALUS Admision\tlegacy\tcanonical", "Other\tkept\tother"],
            "role_privilege": ["Admision\tApproved", "SIHSALUS Admision\tApproved", "Other\tUnchanged"],
            "user_role": ["1\tSIHSALUS Admision", "2\tAdmision", "2\tSIHSALUS Admision", "3\tOther"],
            "role_role": ["Other\tAnother"],
            "patientflags_tag_role": [
                "1\tAdmision", "1\tAdmision", "1\tSIHSALUS Admision",
                "2\tSIHSALUS Admision", "2\tSIHSALUS Admision", "3\tOther", "3\tOther"],
            "stockmgmt_user_role_scope": ["7\tSIHSALUS Admision\tfixed-uuid\t2026-01-01", "8\tOther\tother-uuid\tNULL"],
        }
        # The operational upgrade has both the historical alias and its later
        # supplement. Retirement removes only the latter's reviewed rows.
        before["role"].append("SIHSALUS Admision Hospitalaria\tsupplement\tfixed-supplement")
        before["role_privilege"].append("SIHSALUS Admision Hospitalaria\tDelete Visits")
        before["user_role"].extend(["1\tSIHSALUS Admision Hospitalaria", "2\tSIHSALUS Admision Hospitalaria"])
        expected = self.runtime.expected_upgrade_state("owned-db", before)
        self.assertEqual(expected["role"], sorted(["Admision\tkept-description\t" + CANONICAL_UUID, "Other\tkept\tother"]))
        self.assertEqual(expected["role_privilege"], ["Admision\tApproved", "Admision\tDelete Relationships", "Other\tUnchanged"])
        self.assertEqual(expected["user_role"], ["1\tAdmision", "2\tAdmision", "3\tOther"])
        self.assertEqual(expected["role_role"], before["role_role"])
        self.assertEqual(expected["patientflags_tag_role"],
                         ["1\tAdmision", "1\tAdmision", "2\tAdmision", "3\tOther", "3\tOther"])
        self.assertEqual(expected["stockmgmt_user_role_scope"],
                         ["7\tAdmision\tfixed-uuid\t2026-01-01", "8\tOther\tother-uuid\tNULL"])
        self.assertEqual(before["stockmgmt_user_role_scope"][0].split("\t")[1], LEGACY_ROLE)

    def test_state_comparison_preserves_multiplicity_without_logging_rows(self):
        before = {"role_privilege": ["synthetic-private-grant"],
                  "patientflags_tag_role": ["synthetic-private-tag"] * 2}
        self.runtime.state = Mock(return_value={
            "role_privilege": ["synthetic-private-grant", "synthetic-private-extra"],
            "patientflags_tag_role": ["synthetic-private-tag"],
        })
        with patch.object(harness, "emit") as emit, self.assertRaisesRegex(HarnessFailure, "^unexpected_rbac$"):
            self.runtime.assert_state("owned-db", before, "unexpected_rbac")
        self.assertEqual(emit.call_count, 2)
        emit.assert_any_call("rbac_snapshot", "FAILED", table="role_privilege",
                             expected_present=True, actual_present=True, removed_rows=0, added_rows=1)
        emit.assert_any_call("rbac_snapshot", "FAILED", table="patientflags_tag_role",
                             expected_present=True, actual_present=True, removed_rows=1, added_rows=0)

    def test_hospital_role_upgrade_preserves_local_uuid_and_every_external_reference(self):
        self.runtime.hospital_roles = [{"Role name": "SIHSALUS Soporte", "Uuid": "canonical",
            "Description": "Reviewed support", "Inherited roles": "", "Privileges": "Get Patients;Manage Roles"}]
        self.runtime.query = Mock(side_effect=[["role", "description", "uuid"], ["role", "privilege"]])
        before = {"role": ["SIHSALUS Soporte\tOld\tlocal", "Other\tKeep\tother"],
            "role_privilege": ["SIHSALUS Soporte\tUnapproved", "Other\tKeep"],
            "role_role": ["Other\tSIHSALUS Soporte", "SIHSALUS Soporte\tChild"],
            "user_role": ["42\tSIHSALUS Soporte"], "patientflags_tag_role": ["1\tOther"] * 2,
            "stockmgmt_user_role_scope": ["7\tSIHSALUS Soporte\tuuid\t2026-01-01"]}
        actual = self.runtime.expected_hospital_role_state("owned", before)
        self.assertEqual(actual["role"], ["Other\tKeep\tother", "SIHSALUS Soporte\tReviewed support\tlocal"])
        self.assertEqual(actual["role_privilege"], ["Other\tKeep", "SIHSALUS Soporte\tGet Patients", "SIHSALUS Soporte\tManage Roles"])
        self.assertEqual(actual["role_role"], ["SIHSALUS Soporte\tChild"])
        for table in ("user_role", "patientflags_tag_role", "stockmgmt_user_role_scope"):
            self.assertEqual(actual[table], before[table])
        self.assertIn("SIHSALUS Soporte\tOld\tlocal", before["role"])

    def test_hospital_role_upgrade_rejects_canonical_uuid_owned_by_another_name(self):
        self.runtime.hospital_roles = [{"Role name": "SIHSALUS Soporte", "Uuid": "canonical",
            "Description": "Reviewed", "Inherited roles": "", "Privileges": "Get Patients"}]
        self.runtime.query = Mock(side_effect=[["role", "description", "uuid"], ["role", "privilege"]])
        with self.assertRaisesRegex(HarnessFailure, "hospital_role_uuid_collision"):
            self.runtime.expected_hospital_role_state("owned", {"role": ["Other\tKeep\tcanonical"],
                "role_privilege": [], "role_role": [], "user_role": []})

    def test_canonical_laboratory_delta_is_applied_only_with_current_roles_csv(self):
        self.runtime.hospital_roles = []
        laboratory = [{"Role name": "Laboratorio", "Uuid": "lab",
            "Description": "Laboratory", "Inherited roles": "", "Privileges": "Add Observations;Get Patient Programs"}]
        self.runtime.query = Mock(side_effect=[["role", "description", "uuid"], ["role", "privilege"]])
        before = {"role": ["Laboratorio\tLaboratory\tlab", "Other\tKeep\tother"],
            "role_privilege": ["Laboratorio\tAdd Observations", "Other\tKeep"],
            "role_role": [], "user_role": ["42\tLaboratorio"]}
        historical = self.runtime.expected_hospital_role_state("owned", before)
        self.assertEqual(historical, before)
        self.runtime.query.assert_not_called()
        current = self.runtime.expected_hospital_role_state("owned", before, laboratory)
        self.assertEqual(current["role_privilege"],
                         ["Laboratorio\tAdd Observations", "Laboratorio\tGet Patient Programs", "Other\tKeep"])
        for table in ("role", "role_role", "user_role"):
            self.assertEqual(current[table], before[table])
        self.assertNotIn("Laboratorio\tGet Patient Programs", before["role_privilege"])

    def test_current_core_role_additions_are_applied_only_when_reviewed(self):
        self.runtime.hospital_roles = []
        roles = [{"Role name": name, "Uuid": rule["uuid"], "Description": "Reviewed role",
                  "Inherited roles": "", "Privileges": ";".join(sorted(rule["privileges"]))}
                 for name, rule in guards.CURRENT_CORE_ROLE_ADDITIONS.items()]
        self.runtime.query = Mock(side_effect=[["role", "description", "uuid"], ["role", "privilege"]])
        before = {"role": ["Other\tKeep\tother"], "role_privilege": ["Other\tKeep"], "role_role": [], "user_role": []}
        actual = self.runtime.expected_hospital_role_state("owned", before, roles)
        self.assertEqual(set(actual["role"]), {
            "Other\tKeep\tother",
            "SIHSALUS Indicadores\tReviewed role\tda21e37c-246e-4a1f-8ace-ca17b03ff4b5",
            "SIHSALUS Indicadores editar\tReviewed role\t9437d70d-2195-4b93-84ed-a4e6e17558a9",
            "SIHSALUS Referencias\tReviewed role\t25fc9360-1002-4367-b6c4-61115e1c5bfb",
            "SIHSALUS Hospitalización\tReviewed role\t8f347e4c-12c2-4978-a66f-62aa4369790b",
            "SIHSALUS Caja\tReviewed role\t70037a32-6242-44b2-b695-d30489f4791c",
        })
        self.assertEqual(set(actual["role_privilege"]), {"Other\tKeep"} | {
            role + "\t" + privilege
            for role, rule in guards.CURRENT_CORE_ROLE_ADDITIONS.items()
            for privilege in rule["privileges"]
        })
        self.assertEqual(actual["role_role"], [])
        self.assertEqual(actual["user_role"], [])
        self.assertEqual(before["role"], ["Other\tKeep\tother"])

    def test_existing_role_additions_are_limited_to_the_reviewed_access(self):
        self.assertEqual(guards.CURRENT_EXISTING_ROLE_ADDITIONS, {"SIHSALUS Consulta Externa": frozenset(
            "app:hoja.clinica.cred." + area + suffix
            for area in ("antecedentes", "cursoVida", "estimulacionTemprana",
                         "inmunizaciones", "ninoSano", "nutricion")
            for suffix in ("", ".editar")) | {"app:referencias", "app:referencias.editar"},
            "Personal de Emergencia": frozenset({
                "Edit Patient Identifiers", "Get Concept Sources", "App: Can generate a Patient Identity Sticker"})})

    def test_emrapi_refresh_adds_only_declared_compatibility_and_then_is_stable(self):
        self.runtime.hospital_compatibility = {"app:home.editar"}
        with patch.object(harness, "CURRENT_EMRAPI_ADDITIONS", frozenset()):
            before = {"role_privilege": ["Other\tKeep", "Privilege Level: Full\tapp:home.editar"],
                      "user_role": ["42\tOther"], "patientflags_tag_role": ["1\tOther"] * 2}
            expected = self.runtime.expected_emrapi_refresh(before)
            self.assertEqual(expected["role_privilege"], ["Other\tKeep",
                "Privilege Level: Full\tapp:home.editar", "Privilege Level: High\tapp:home.editar"])
            self.assertEqual(expected["user_role"], before["user_role"])
            self.assertEqual(expected["patientflags_tag_role"], before["patientflags_tag_role"])
            self.assertEqual(self.runtime.expected_emrapi_refresh(expected), expected)
            self.assertEqual(len(before["role_privilege"]), 2)

    def test_emrapi_refresh_declares_the_current_revision_additions(self):
        self.runtime.hospital_compatibility = set()
        before = {"role_privilege": ["Other\tKeep", "Privilege Level: Full\tapp:indicadores.editar"],
                  "user_role": ["42\tOther"]}
        expected = self.runtime.expected_emrapi_refresh(before)
        self.assertEqual(expected["role_privilege"], ["Other\tKeep",
            "Privilege Level: Full\tapp:indicadores.editar",
            "Privilege Level: Full\tapp:referencias.editar",
            "Privilege Level: High\tapp:indicadores.editar",
            "Privilege Level: High\tapp:referencias.editar"])
        self.assertEqual(expected["user_role"], before["user_role"])
        self.assertEqual(self.runtime.expected_emrapi_refresh(expected), expected)
        self.assertEqual(harness.CURRENT_EMRAPI_ADDITIONS,
                         frozenset({"app:indicadores.editar", "app:referencias.editar"}))

    def test_state_comparison_distinguishes_missing_tables_and_ignores_row_order(self):
        self.runtime.state = Mock(return_value={"role": ["b", "a"]})
        with patch.object(harness, "emit") as emit:
            self.runtime.assert_state("owned-db", {"role": ["a", "b"]}, "unexpected_rbac")
            emit.assert_not_called()
            with self.assertRaisesRegex(HarnessFailure, "^unexpected_rbac$"):
                self.runtime.assert_state("owned-db", {"role": ["a", "b"], "user_role": []}, "unexpected_rbac")
        emit.assert_called_once_with("rbac_snapshot", "FAILED", table="user_role",
                                     expected_present=True, actual_present=False, removed_rows=0, added_rows=0)

    def test_clinical_drug_search_and_restart_require_the_same_persisted_entities(self):
        rows, response = clinical_drug_result()
        self.runtime.query = Mock(side_effect=rows * 2)
        self.runtime.request = Mock(return_value=(200, response))
        with patch.object(harness, "emit") as emit:
            previous = self.runtime.check_clinical_drug("owned", "db", "upgrade")
            self.assertEqual(self.runtime.check_clinical_drug("owned", "db", "idempotence", previous), previous)
        self.assertTrue(previous[0][0].startswith("310\t"))
        self.assertTrue(previous[1][0].startswith("410\t"))
        self.runtime.request.assert_called_with("owned", "GET",
            "/drug?q=URSODESOX&v=custom:(uuid,display,name,strength,dosageForm:(display,uuid),concept:(display,uuid))")
        emit.assert_any_call("clinical_drug", "PASSED", phase="idempotence", concepts=1,
                             presentations=1, search_http=200, restart_checked=True)
        for table in (0, 2):
            with self.subTest(recreated_table=table), patch.object(harness, "emit") as emit:
                changed, response = clinical_drug_result()
                changed[table][0] = "999" + changed[table][0][changed[table][0].index("\t"):]
                self.runtime.query = Mock(side_effect=changed)
                with self.assertRaisesRegex(HarnessFailure, "^clinical_drug_changed_on_restart$"):
                    self.runtime.check_clinical_drug("owned", "db", "idempotence", previous)
                emit.assert_not_called()

    def test_ocl_refresh_checks_active_concepts_and_preserves_all_catalog_identities_on_restart(self):
        self.runtime.query = Mock(side_effect=ocl_refresh_result() * 2)
        with patch.object(harness, "emit") as emit:
            previous = self.runtime.check_ocl_refresh("db", "upgrade")
            self.assertEqual(self.runtime.check_ocl_refresh("db", "idempotence", previous), previous)
        self.assertTrue(all(call.args[1].startswith("SELECT ") for call in self.runtime.query.call_args_list))
        emit.assert_any_call("ocl_refresh", "PASSED", phase="idempotence", concepts=2,
                             neighborhood_sets=1, neighborhood_members=10, restart_checked=True)
        for table, column, changed in ((0, 0, "999"), (1, 0, "999"), (2, 0, "999"),
                                      (3, 0, "999"), (3, 2, "999"),
                                      (3, 1, "30000000-0000-4000-8000-000000000000"),
                                      (3, 3, "30000000-0000-4000-8000-000000000000")):
            with self.subTest(table=table, column=column), patch.object(harness, "emit") as emit:
                rows = ocl_refresh_result()
                fields = rows[table][0].split("\t")
                fields[column] = changed
                rows[table][0] = "\t".join(fields)
                self.runtime.query = Mock(side_effect=rows)
                with self.assertRaisesRegex(HarnessFailure, "^ocl_refresh_changed_on_restart$"):
                    self.runtime.check_ocl_refresh("db", "idempotence", previous)
                emit.assert_not_called()

    def test_ocl_refresh_rejects_missing_or_duplicate_concepts_set_and_members(self):
        for table in range(4):
            for count in (0, 2):
                with self.subTest(table=table, count=count), patch.object(harness, "emit") as emit:
                    rows = ocl_refresh_result()
                    rows[table] *= count
                    self.runtime.query = Mock(side_effect=rows)
                    with self.assertRaisesRegex(HarnessFailure, "^ocl_refresh_"):
                        self.runtime.check_ocl_refresh("db", "fresh")
                    emit.assert_not_called()
        rows = ocl_refresh_result()
        rows[3][1] = rows[3][0]
        self.runtime.query = Mock(side_effect=rows)
        with self.assertRaisesRegex(HarnessFailure, "^ocl_refresh_neighborhood_members_invalid$"):
            self.runtime.check_ocl_refresh("db", "fresh")

    def test_ocl_refresh_rejects_retired_records_wrong_types_and_missing_spanish_names(self):
        cases = [(table, column, value) for table in (0, 1)
                 for column, value in ((1, "wrong-uuid"), (2, "1"), (3, "Test"),
                                       (4, "Coded"), (5, "NULL"))]
        cases.extend([(2, 1, "wrong-uuid"), (2, 2, "1"), (2, 3, "0"), (3, 4, "1")])
        for table, column, invalid in cases:
            with self.subTest(table=table, column=column), patch.object(harness, "emit") as emit:
                rows = ocl_refresh_result()
                fields = rows[table][0].split("\t")
                fields[column] = invalid
                rows[table][0] = "\t".join(fields)
                self.runtime.query = Mock(side_effect=rows)
                with self.assertRaisesRegex(HarnessFailure, "^ocl_refresh_.*invalid$"):
                    self.runtime.check_ocl_refresh("db", "fresh")
                emit.assert_not_called()

    def test_clinical_drug_rejects_missing_duplicate_retired_or_incorrect_metadata(self):
        cases = [(0, 1, "wrong-uuid"), (0, 2, "1"), (0, 3, "Test"), (0, 4, "Text"),
                 (2, 1, "wrong-uuid"), (2, 2, "Free text"), (2, 3, "1"), (2, 4, "500 mg"),
                 (2, 5, "wrong-concept"), (2, 6, "wrong-form"), (2, 7, "1"), (2, 8, "0")]
        for table, column, invalid in cases:
            with self.subTest(table=table, column=column):
                rows, _ = clinical_drug_result()
                fields = rows[table][0].split("\t")
                fields[column] = invalid
                rows[table][0] = "\t".join(fields)
                self.runtime.query = Mock(side_effect=rows)
                with self.assertRaisesRegex(HarnessFailure, "^clinical_drug_(concept|presentation)_invalid$"):
                    self.runtime.check_clinical_drug("owned", "db", "fresh")
        for table in (0, 2):
            for count in (0, 2):
                with self.subTest(table=table, count=count):
                    rows, _ = clinical_drug_result()
                    rows[table] *= count
                    self.runtime.query = Mock(side_effect=rows)
                    with self.assertRaisesRegex(HarnessFailure, "^clinical_drug_.*missing_or_duplicated$"):
                        self.runtime.check_clinical_drug("owned", "db", "fresh")
        rows, _ = clinical_drug_result()
        rows[1] = ["en\tUrsodeoxycholic acid"]
        self.runtime.query = Mock(side_effect=rows)
        with self.assertRaisesRegex(HarnessFailure, "^clinical_drug_concept_names_invalid$"):
            self.runtime.check_clinical_drug("owned", "db", "fresh")

    def test_clinical_drug_search_rejects_free_text_missing_and_malformed_results(self):
        _, duplicate = clinical_drug_result()
        duplicate["results"] *= 2
        invalid_bodies = [None, {}, {"results": None}, {"results": [None]}, {"results": []},
                          {"results": [{"display": "Free text"}]}, duplicate]
        for body in invalid_bodies:
            with self.subTest(body=body):
                rows, _ = clinical_drug_result()
                self.runtime.query = Mock(side_effect=rows)
                self.runtime.request = Mock(return_value=(200, body))
                with self.assertRaisesRegex(HarnessFailure, "^clinical_drug_search_"):
                    self.runtime.check_clinical_drug("owned", "db", "fresh")
        for field, invalid in (("name", "wrong"), ("strength", "500 mg"), ("display", " "),
                               ("concept", None), ("dosageForm", {"uuid": "wrong", "display": "Tablet"})):
            with self.subTest(field=field):
                rows, body = clinical_drug_result()
                body["results"][0][field] = invalid
                self.runtime.query = Mock(side_effect=rows)
                self.runtime.request = Mock(return_value=(200, body))
                with self.assertRaisesRegex(HarnessFailure, "^clinical_drug_search_entry_invalid$"):
                    self.runtime.check_clinical_drug("owned", "db", "fresh")
        rows, body = clinical_drug_result()
        self.runtime.query = Mock(side_effect=rows)
        self.runtime.request = Mock(return_value=(403, body))
        with self.assertRaisesRegex(HarnessFailure, "^clinical_drug_search_invalid$"):
            self.runtime.check_clinical_drug("owned", "db", "fresh")


if __name__ == "__main__":
    unittest.main(verbosity=2)
