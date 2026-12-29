"""Pure safety/packaging helpers. Importing this module never invokes Docker."""

import csv
import hashlib
import io
import json
import re
import shutil
import subprocess
import tarfile
import xml.etree.ElementTree as ET
from pathlib import Path, PurePosixPath

BACKEND = "ghcr.io/sihsalus/sihsalus-backend@sha256:ae9afe41f7632f25268203772ec74266fd0a5495ad7b9ab5e09c9e6a6df6fcd8"
DISTRO_SHA = "fb11da724dced859d00974c9ff2928aae135e704"
IMAGE_CONTENT_SHA = "762920145a806f989fd8876ab2938ef217f57aab"
IMAGE_CONTENT_VERSION = "1.25.26"
BASELINE_SHA = "8000b27f48bf124fe9a553d4ba41c678e9acc231"
# Keep the historical admission fixture unchanged. These separate immutable
# inputs exercise the currently published distribution and content release.
OCL_BACKEND = "ghcr.io/sihsalus/sihsalus-backend@sha256:72c0c4cedfd5ba4b3eb1a3fabd8d1f4e9222548ce49ba06dd7ac2c3a00282414"
OCL_DISTRO_SHA = "bdfa1bb78095e59fc24eb655bb39aa352fdf5681"
OCL_BASELINE_SHA = "b9e93638fd7ed9c8dffe8b48f2be868f3d9b1a10"
OCL_BASELINE_VERSION = "1.25.34"
OCL_LATEST_BASELINE_SHA = "0b9dd4fd6aeb07f8329cc79c925d71186ff137fc"
OCL_LATEST_BASELINE_VERSION = "1.25.41"
OCL_CORE_VERSION = "2.8.10-sihsalus.4"
OCL_MODULE_VERSION = "4.0.0"
OCL_API_URL = "https://api.gidis-terminology.duckdns.org"
BIRTH_LENGTH_UUID = "bf82beb1-d3b8-400e-8160-90869cad8136"
DATABASE_IMAGE = "mariadb:10.11.7"
DATABASE = "admission_initializer_ci"
OWNER_LABEL = "org.sihsalus.admission-initializer"
CANONICAL_ROLE = "Admision"
LEGACY_ROLE = "SIHSALUS Admision"
CANONICAL_UUID = "71dcb611-756a-4ad3-a9bb-73b6cfe28066"
EMRAPI_ROLES = {
    "Privilege Level: Full": "ab2160f6-0941-430c-9752-6714353fbd3c",
    "Privilege Level: High": "f089471c-e00b-468e-96e8-46aea1b339af",
}
CHANGESET = "reconcile-admission-role-20260907"
INITIALIZER_VERSION = "2.13.0-sihsalus.2"
CONFIG_PREFIX = "configuration"
LEGACY_CONFIG_PREFIX = "configuration/backend_configuration"
ROLES_FILE = "roles/roles-core.csv"
HCE_ROLES_FILE = "roles/roles_peru_hce.csv"
CURRENT_ADMISSION_ADDITIONS = frozenset({"app:home.libroAtenciones"})
# Privileges introduced by the current content revision. EMRAPI classifies every
# name that is not "App: " or "Task: " as an API privilege and grants it to its
# two module-owned privilege levels on the next startup, so each addition is
# sanctioned here instead of letting the restart change the RBAC snapshot
# unreviewed. An unsafe name would only reach "Privilege Level: Full".
CURRENT_EMRAPI_ADDITIONS = frozenset({"app:indicadores.editar", "app:referencias.editar"})
CURRENT_CORE_ROLE_ADDITIONS = {
    "SIHSALUS Indicadores": {
        "uuid": "da21e37c-246e-4a1f-8ace-ca17b03ff4b5",
        "privileges": frozenset({"app:indicadores", "Get Concepts", "Get Locations", "Get Encounter Types"}),
    },
    "SIHSALUS Indicadores editar": {
        "uuid": "9437d70d-2195-4b93-84ed-a4e6e17558a9",
        "privileges": frozenset({"app:indicadores", "app:indicadores.editar", "Get Concepts", "Get Locations", "Get Encounter Types"}),
    },
    "SIHSALUS Referencias": {
        "uuid": "25fc9360-1002-4367-b6c4-61115e1c5bfb",
        "privileges": frozenset({
            "app:referencias", "app:referencias.editar", "Get Concepts", "Get Encounter Types", "Get Encounters",
            "Get Identifier Types", "Get Locations", "Get Observations", "Get Patient Identifiers", "Get Patients",
            "Get People", "Get Person Attribute Types", "Get Providers", "Get Visit Types", "Get Visits",
            "Add Observations", "Edit Observations",
        }),
    },
    "SIHSALUS Hospitalización": {
        "uuid": "8f347e4c-12c2-4978-a66f-62aa4369790b",
        "privileges": frozenset({
            "app:home.hospitalizacion", "app:home.hospitalizacion.editar", "app:opciones.registrarAcompanante",
            "Get Admission Locations", "Edit Admission Locations", "Get Beds", "Assign Beds",
            "Add People", "View Metadata Via Mapping",
        }),
    },
    "SIHSALUS Caja": {
        "uuid": "70037a32-6242-44b2-b695-d30489f4791c",
        "privileges": frozenset({
            "app:home.facturacion", "app:home.facturacion.editar", "View Cashier Bills", "Manage Cashier Bills",
            "Manage Cashier Metadata",
        }),
    },
}
# Privileges added to a role that already existed in the historical baseline.
CURRENT_EXISTING_ROLE_ADDITIONS = {
    "SIHSALUS Consulta Externa": frozenset({
        "app:hoja.clinica.cred.antecedentes", "app:hoja.clinica.cred.antecedentes.editar",
        "app:hoja.clinica.cred.cursoVida", "app:hoja.clinica.cred.cursoVida.editar",
        "app:hoja.clinica.cred.estimulacionTemprana", "app:hoja.clinica.cred.estimulacionTemprana.editar",
        "app:hoja.clinica.cred.inmunizaciones", "app:hoja.clinica.cred.inmunizaciones.editar",
        "app:hoja.clinica.cred.ninoSano", "app:hoja.clinica.cred.ninoSano.editar",
        "app:hoja.clinica.cred.nutricion", "app:hoja.clinica.cred.nutricion.editar",
        "app:referencias", "app:referencias.editar",
    }),
    "Personal de Emergencia": frozenset({
        "Edit Patient Identifiers", "Get Concept Sources", "App: Can generate a Patient Identity Sticker",
    }),
}
ROLES_CHECKSUM = "configuration_checksums/roles/roles-core.checksum"
LIQUIBASE_CHECKSUM = "configuration_checksums/liquibase/liquibase.checksum"
UUID_PATTERN = re.compile(r"^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$")
ASSEMBLY_EXCLUDES = {
    "**/.DS_Store", "**/.gitkeep", "ampathforms/Readme",
    "ampathforms/_deprecated/**",
}
STRICT_JAVA = (
    "-Dfile.encoding=UTF-8 -server -Djava.security.egd=file:/dev/./urandom "
    "-Djava.awt.headless=true -Djava.awt.headlesslib=true "
    "-Dinitializer.startup.load=fail_on_error "
    "-Dinitializer.skip.checksums=false -Dinitializer.row.checksums.enabled=false "
    "-Dinitializer.logging.level=INFO "
    "-Dlog.level=org.openmrs.module.initializer:INFO,org.openmrs.module.ModuleClassLoader:DEBUG"
)


class HarnessFailure(Exception):
    """Only static, non-sensitive reason codes may be reported."""


def require(condition, code):
    if not condition:
        raise HarnessFailure(code)


def validate_runner(env):
    require(
        env.get("GITHUB_ACTIONS") == "true" and env.get("CI") == "true"
        and env.get("RUNNER_ENVIRONMENT") == "github-hosted"
        and env.get("RUNNER_OS") == "Linux"
        and env.get("GITHUB_REPOSITORY") == "sihsalus/sihsalus-content"
        and env.get("ADMISSION_INITIALIZER_DISPOSABLE") == "github-runner-only",
        "github_hosted_disposable_runner_required",
    )
    require(not env.get("DOCKER_HOST"), "external_docker_host_forbidden")
    require(not env.get("DOCKER_CONTEXT"), "external_docker_context_forbidden")
    require(re.fullmatch(r"[0-9a-f]{40}", env.get("GITHUB_SHA", "")), "invalid_candidate_sha")
    directory = Path(env.get("RUNNER_TEMP", ""))
    require(directory.is_absolute() and directory.is_dir(), "runner_temp_required")
    require(directory.resolve() == directory and directory != Path("/"), "unsafe_runner_temp")
    return directory


def checked(args, *, data=None, timeout=60, cwd=None, env=None, allow_failure=False, operation="git"):
    try:
        result = subprocess.run(
            args, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            timeout=timeout, cwd=cwd, env=env, check=False,
        )
    except subprocess.TimeoutExpired:
        raise HarnessFailure(operation + "_timeout") from None
    except OSError:
        raise HarnessFailure(operation + "_unavailable") from None
    if result.returncode and not allow_failure:
        # Never print argv, raw stderr, HTTP bodies, SQL dumps, or environment.
        raise HarnessFailure(operation + "_exit_" + str(result.returncode))
    return result


def properties(data):
    result = {}
    for line in data.decode("utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith(("#", "!")) and "=" in line:
            key, value = line.split("=", 1)
            require(key.strip() not in result, "duplicate_runtime_property")
            result[key.strip()] = value.strip()
    return result


def packaged_path(relative):
    path = PurePosixPath(relative)
    return (
        path.name not in (".gitkeep", ".DS_Store")
        and relative != "ampathforms/Readme"
        and not relative.startswith("ampathforms/_deprecated/")
    )


def validate_assembly(data, *, legacy=False):
    """Recognize the current source layout or the fixed pre-relocation baselines."""
    root = ET.fromstring(data)
    ns = {"a": "http://maven.apache.org/plugins/maven-assembly-plugin/assembly/1.1.3"}
    file_sets = root.findall("a:fileSets/a:fileSet", ns)
    require(len(file_sets) == 2, "unreviewed_assembly_file_sets")
    excludes = {
        "backend_configuration/" + path if legacy and path.startswith("ampathforms/") else path
        for path in ASSEMBLY_EXCLUDES
    }
    require(
        [{node.text for node in fs.findall("a:excludes/a:exclude", ns)} for fs in file_sets]
        == [set(), excludes],
        "unreviewed_assembly_excludes",
    )
    require(
        [[node.text for node in fs.findall("a:includes/a:include", ns)] for fs in file_sets]
        == [["content.properties"], ["backend_configuration/**/*" if legacy else "**/*"]],
        "unreviewed_assembly_includes",
    )
    require(
        [node.findtext("a:directory", namespaces=ns) for node in file_sets]
        == ["${project.build.directory}", "${project.basedir}/configuration"],
        "unreviewed_assembly_directories",
    )
    require(
        [node.findtext("a:outputDirectory", namespaces=ns) for node in file_sets]
        == ["/", None if legacy else "configuration/backend_configuration"]
        and root.findtext("a:includeBaseDirectory", namespaces=ns) == "false"
        and [node.text for node in root.findall("a:formats/a:format", ns)] == ["zip"],
        "unreviewed_assembly_output",
    )
    return LEGACY_CONFIG_PREFIX if legacy else CONFIG_PREFIX


def extract_archive(data, destination, prefix, package=False):
    """Only regular files below a required prefix; no tar links or traversal."""
    destination.mkdir(parents=True, exist_ok=False)
    seen = set()
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:*") as archive:
        for item in archive:
            raw = item.name.rstrip("/")
            path = PurePosixPath(raw)
            require(
                not path.is_absolute() and ".." not in path.parts
                and raw == str(path) and "\\" not in raw,
                "unsafe_archive_path",
            )
            if item.isdir():
                # git archive also emits the ancestors of the selected subtree.
                require(
                    raw == prefix or raw.startswith(prefix + "/")
                    or prefix.startswith(raw + "/"), "archive_outside_prefix",
                )
                continue
            require(item.isfile(), "archive_links_or_special_files_forbidden")
            require(raw.startswith(prefix + "/"), "archive_outside_prefix")
            relative = raw[len(prefix) + 1:]
            require(relative and relative not in seen, "duplicate_archive_path")
            seen.add(relative)
            if package and not packaged_path(relative):
                continue
            target = destination / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            stream = archive.extractfile(item)
            require(stream is not None, "archive_file_unreadable")
            with target.open("xb") as output:
                shutil.copyfileobj(stream, output)
            target.chmod(0o644)
    require(seen, "empty_configuration_archive")
    for directory in [destination, *destination.rglob("*")]:
        if directory.is_dir():
            directory.chmod(0o755)


def single_file_archive(data, basename):
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:*") as archive:
        members = archive.getmembers()
        require(
            len(members) == 1 and members[0].isfile()
            and members[0].name == basename,
            "unexpected_single_file_archive",
        )
        return archive.extractfile(members[0]).read()


def manifest(directory):
    result = {}
    for path in sorted(directory.rglob("*")):
        require(not path.is_symlink(), "configuration_symlink_forbidden")
        if path.is_file():
            result[path.relative_to(directory).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    require(result, "empty_configuration")
    return result


def assemble(image, image_content, replacement, destination):
    """Remove only byte-verified owned old files; preserve all other image files."""
    image_files, old_files, new_files = map(manifest, (image, image_content, replacement))
    require(
        all(image_files.get(path) == digest for path, digest in old_files.items()),
        "image_content_manifest_does_not_match_pinned_source",
    )
    preserved = {path: digest for path, digest in image_files.items() if path not in old_files}
    require(
        all(path not in preserved or preserved[path] == digest for path, digest in new_files.items()),
        "replacement_collides_with_unowned_image_content",
    )
    shutil.copytree(image, destination)
    for path in old_files:
        (destination / path).unlink()
    for path in new_files:
        target = destination / path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(replacement / path, target)
        target.chmod(0o644)
    actual = manifest(destination)
    require(actual == {**preserved, **new_files}, "assembled_configuration_manifest_mismatch")
    return {"preserved_files": len(preserved), "candidate_files": len(new_files)}


def sql_string(value):
    return "CONVERT(0x" + value.encode("utf-8").hex() + " USING utf8mb4)"


def admission_privileges(configuration, additions=frozenset()):
    with (configuration / ROLES_FILE).open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    selected = [row for row in rows if row["Uuid"] == CANONICAL_UUID or row["Role name"] == CANONICAL_ROLE]
    require(len(selected) == 1, "canonical_csv_identity_missing")
    row = selected[0]
    require(
        row["Uuid"] == CANONICAL_UUID and row["Role name"] == CANONICAL_ROLE
        and not row["Inherited roles"], "canonical_csv_identity_changed",
    )
    privileges = set(row["Privileges"].split(";"))
    require(
        len(privileges) == 58 + len(additions) and additions <= privileges
        and "Delete Relationships" in privileges
        and "Purge Relationships" not in privileges, "unexpected_admission_policy",
    )
    return privileges
