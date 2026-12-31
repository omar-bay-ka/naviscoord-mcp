"""MCP server — `horizun-navis-mcp`.

Coordination tools use `navis_*` and carry the join keys a coordination
issue needs to survive outside this process: the authoring tool's element
id, and — when the profile declares one — the budget code. That is what
lets an issue found here be fixed in the authoring model and costed in a
dashboard without anyone retyping it.

Two design rules shape this file:

**The heavy data never reaches the model.** A clash export is tens of
megabytes; it is fetched, analysed and cached in this process, and only a
ranked summary crosses into the conversation. Tools that would return
thousands of rows return a path to a file instead.

**Writes identify their target.** Document mutations require its fingerprint.
Tools exposing dry_run provide a preview; execution and view operations state
their effects in their individual contracts. Responses distinguish attempted
changes from changes verified by re-reading the document.
"""

from __future__ import annotations

import functools
import inspect
import json
import threading
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any, Literal

try:
    # mcp >= 2.0
    from mcp.server.mcpserver import MCPServer as _Server
except ImportError:  # pragma: no cover - exercised by whichever mcp is present
    # mcp 1.x, where the same class was called FastMCP and lived elsewhere.
    # Both expose the identical surface this server uses — a name in the
    # constructor, a .tool() decorator that reads the signature and docstring,
    # and .run() defaulting to stdio — so supporting both is an import alias
    # rather than two code paths. Pinning to one would strand users on
    # whichever they already have.
    from mcp.server.fastmcp import FastMCP as _Server

from mcp.types import ToolAnnotations
from pydantic import Field, FiniteFloat

from . import __version__
from . import section_tools as section
from . import visibility_tools as visibility
from . import model_tools as model_tools
from . import visual_tools as visual
from . import appearance_profiles
from . import viewpoint_exchange
from . import interrogation_tools as interrogation
from . import spatial_tools as spatial
from . import set_tools as saved_sets
from . import engineering_clash as native_clash
from . import engineering_measure as engineering
from . import engineering_quantity as quantity
from . import engineering_results as engineering_results
from . import engineering_revisions as revisions
from . import quality_store as quality
from . import quality_validation as validation
from . import quality_review as review
from . import quality_visual as review_visual
from . import quality_reports as review_reports
from . import quality_bcf as review_bcf
from . import project_management as project
from . import project_transforms as transforms
from . import project_exchange as project_exchange
from . import external_projects as external
from . import external_writes
from . import rendering
from . import simulation
from . import timeliner
from .analysis import analyze, hotspots
from .bridge import BridgeError, CapabilityError
from .interop import write_handoff
from .model import ClashExport
from .paths import PathPolicyError
from .paths import policy as output_policy
from .profile import ProfileRejected, MAX_PROFILE_BYTES, Profile, canonical_text
from .profilesync import SyncVerdict, ensure_profile_in_sync
from .arguments import (
    CLASH_STATUSES,
    PRIORITIES,
    ArgumentError,
    Arguments,
)
from .sessions import TargetError
from .setmap import map_sets, plan_pairs
from .sessions import summary as session_summary
from .state import SessionState, StateError

def _server_with_version() -> Any:
    """Build the MCP server and stamp NavisCoord's version on the protocol.

    MCP 2 accepts a version in its high-level constructor; MCP 1 does not and
    leaves the low-level value at ``None``, which makes initialization fall
    back to the version of the *mcp dependency*.  That made NavisCoord 0.2.2
    introduce itself as, for example, 1.28.1.  Use each supported API and
    fail at import time if a future major removes both contracts instead of
    silently advertising the wrong product again.
    """
    parameters = inspect.signature(_Server).parameters
    server = (
        _Server("horizun-navis-mcp", version=__version__)
        if "version" in parameters
        else _Server("horizun-navis-mcp")
    )
    protocol = _protocol_server(server)
    if protocol is None or not hasattr(protocol, "version"):
        raise RuntimeError(
            "La biblioteca MCP instalada no permite declarar la versión de NavisCoord."
        )
    if getattr(protocol, "version", "") != __version__:
        try:
            protocol.version = __version__
        except (AttributeError, TypeError) as exc:
            raise RuntimeError(
                "La biblioteca MCP instalada rechazó la versión de NavisCoord."
            ) from exc
    return server


def _protocol_server(server: Any) -> Any:
    """Low-level protocol server under either supported MCP major."""
    for name in ("_mcp_server", "_lowlevel_server"):
        candidate = getattr(server, name, None)
        if candidate is not None:
            return candidate
    return server


# ---------------------------------------------------------------- anotaciones
#
# Cada tool declara su `title` y su hint de la especificación MCP. No es
# metadato decorativo: el cliente decide con ellos qué ejecuta sin preguntar y
# qué exige confirmación del usuario, y el directorio de Anthropic rechaza el
# servidor cuyas tools no los traigan. Un hint optimista es peor que ninguno,
# porque un `readOnlyHint` sobre una tool que escribe es una escritura que
# nadie confirmó.
#
# La regla, escrita para que la próxima tool no se anote a ojo:
#
#   · read-only   — no toca el documento, ni el disco, ni el estado de sesión.
#   · additive    — crea algo nuevo o cambia configuración de la sesión, pero
#                   nunca reemplaza ni borra lo que ya existía.
#   · destructive — puede reemplazar, borrar o sobrescribir: resultados de
#                   clash, apariencia del modelo, un archivo con `overwrite`,
#                   o la sesión de Navisworks entera.
#
# `idempotentHint` solo donde el complemento lo garantiza de verdad: las tools
# que aceptan `idempotency_key` y las que fijan un valor de sesión. Repetir un
# render o una corrida de clash no es idempotente y no se declara como tal.
#
# Las herramientas que consultan proveedores declaran openWorldHint=True.
#
# El título viaja dentro de ToolAnnotations y no en el parámetro `title=` de
# `mcp.tool()`, que solo existe en las versiones nuevas de la librería: el
# rango soportado arranca en mcp 1.14 (ver pyproject) y allí ese kwarg
# todavía no está — pasarlo rompería la instalación más vieja que decimos
# soportar.


def _read_only(title: str, *, external_provider: bool = False) -> ToolAnnotations:
    return ToolAnnotations(title=title, readOnlyHint=True, openWorldHint=external_provider)


def _additive(title: str, *, idempotent: bool = False, external_provider: bool = False) -> ToolAnnotations:
    return ToolAnnotations(
        title=title,
        readOnlyHint=False,
        destructiveHint=False,
        idempotentHint=idempotent,
        openWorldHint=external_provider,
    )


def _destructive(title: str, *, idempotent: bool = False) -> ToolAnnotations:
    return ToolAnnotations(
        title=title,
        readOnlyHint=False,
        destructiveHint=True,
        idempotentHint=idempotent,
        openWorldHint=False,
    )


mcp = _server_with_version()

# When this process imported its code. Anything on disk newer than this is a
# change the running server has not seen.
_BOOT_TIME = time.time()

STATE = SessionState()

# Kept in step with ProfileSchema.cs in the addin: one format, one version,
# read by both halves.
PROFILE_SCHEMA = "naviscoord.profile/v1"
# What a profile written before the format was versioned is read as.
LEGACY_PROFILE_SCHEMA = "naviscoord.profile/1"
ACCEPTED_PROFILE_SCHEMAS = (PROFILE_SCHEMA, LEGACY_PROFILE_SCHEMA)


def _version() -> str:
    return __version__


def _guard(fn):
    """Turns bridge failures into readable answers instead of stack traces.

    functools.wraps is load-bearing here, not tidiness. The MCP server builds
    each tool's JSON schema by inspecting the callable's signature, and a bare
    wrapper presents itself as (*args, **kwargs) — so every tool advertised a
    schema demanding two literal fields called "args" and "kwargs", and every
    call failed validation before reaching this code.

    The failure was invisible from the server side: the tools registered,
    listed and described themselves perfectly. Only calling one showed it.
    """

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except ArgumentError as exc:
            # Structured, per parameter, and raised before anything was
            # called: nothing reached the bridge and nothing touched the
            # in-memory state, which is what the caller most needs to know.
            return exc.to_json()
        except CapabilityError as exc:
            # Before BridgeError, which it subclasses. The fix is different
            # from every other failure — update the addin, not retry — and a
            # caller that cannot tell them apart chases the wrong problem.
            payload = exc.to_json()
            payload["error"] = "capability_unavailable"
            payload["detail"] = str(exc)
            return payload
        except (BridgeError, PathPolicyError, StateError) as exc:
            # Each already carries a message meant for a human plus a hint.
            return exc.to_json()
        except TargetError as exc:
            return exc.to_json()
        except Exception as exc:  # noqa: BLE001 - surfaced to the user verbatim
            return {"error": type(exc).__name__, "detail": str(exc)}

    return wrapper


# ---------------------------------------------------------------- session


@mcp.tool(annotations=_read_only("Estado del puente y del documento"))
@_guard
def navis_health() -> dict[str, Any]:
    """Estado del puente y del documento abierto en Navisworks.

    Llama esto PRIMERO. Reporta la versión de Navisworks, qué documento está
    activo, cuántos modelos tiene la federación y cuántos tests y resultados
    de clash existen. Todo lo demás actúa sobre ese documento.

    Si hay varias instancias de Navisworks abiertas, responde la seleccionada
    con navis_target o, si no elegiste ninguna, la más reciente — y lo dice.
    """
    health = STATE.bridge.health()
    document = health.get("document") or {}
    fingerprint = str(health.get("document_fingerprint") or document.get("fingerprint") or "")
    changed = STATE.bind(fingerprint, str(document.get("title") or ""))

    health["profile"] = STATE.profile.name
    health["profile_checksum"] = STATE.profile_id
    health["analysis_in_memory"] = STATE.result is not None
    health["state"] = STATE.stamp()
    if changed:
        health["state_invalidated"] = (
            "El documento activo cambió desde el último análisis: descarté el resultado "
            "en memoria en vez de responder con datos de otro modelo."
        )
    health["targeting"] = session_summary()
    health["server"] = _staleness()
    return health


def _staleness() -> dict[str, Any]:
    """Whether this process is running the code that is on disk.

    The MCP server is a subprocess started once at session boot, so editing
    the Python leaves it running the old copy — silently. That has already
    produced two rounds of "the fix does not work" where the fix was fine and
    the process was stale. Comparing the loaded module's timestamp against
    the files makes it visible instead of a guessing game.
    """
    from . import __version__

    try:
        newest = max(f.stat().st_mtime for f in Path(__file__).parent.rglob("*.py"))
    except ValueError:
        return {"version": __version__}

    stale = newest > _BOOT_TIME
    return {
        "version": __version__,
        "code_newer_on_disk": stale,
        "note": (
            "Hay cambios en el código posteriores al arranque de este servidor: "
            "reinicia Claude Code para cargarlos."
            if stale
            else "El servidor corre el código que está en disco."
        ),
        "loaded_at": datetime.fromtimestamp(_BOOT_TIME).isoformat(timespec="seconds"),
        "newest_source": datetime.fromtimestamp(newest).isoformat(timespec="seconds"),
    }


@mcp.tool(annotations=_additive("Cargar un perfil de proyecto", idempotent=True))
@_guard
def navis_load_profile(path: str = "") -> dict[str, Any]:
    """Carga un perfil de proyecto (pesos, tolerancias, reglas de disciplina).

    Sin argumento recarga el perfil por defecto. El perfil es la única fuente
    de criterio: cambiarlo cambia qué se considera grave, sin tocar código.

    El perfil se instala en LOS DOS lados: aquí y en el complemento, que lo
    recibe por el puerto autenticado y lo usa para `workflow/rules`,
    Configurar, los search sets y la matriz. Antes solo se cargaba aquí y el
    complemento seguía leyendo su propio archivo del disco, así que cargar un
    perfil y correr las reglas aplicaba criterios distintos sin decirlo.

    La respuesta trae `checksum`: el mismo valor a ambos lados identifica los
    criterios con los que se produjo un resultado.

    Cambiar de perfil INVALIDA el análisis en memoria: mueve severidad,
    tolerancias, reglas de disciplina y filtro de ruido a la vez, así que un
    resultado calculado con el anterior no está «algo desactualizado» —
    responde a otra pregunta.
    """
    try:
        profile = Profile.load(path or None)
    except ProfileRejected as refused:
        # The refusal now happens while reading rather than after: a truncated
        # file, a NaN, a duplicated key or an oversized body never becomes a
        # Profile object at all. Reported in the same shape as a validation
        # failure so callers keep one way to read "not installed".
        return {
            "ok": False,
            "installed": False,
            "error": refused.code,
            "problems": [refused.detail],
            "path": path or "",
        }
    problems = profile.validate()
    schema = str(profile.raw.get("$schema") or profile.raw.get("schema") or "")
    notes: list[str] = []
    if schema and schema not in ACCEPTED_PROFILE_SCHEMAS:
        problems.append(
            f"Versión de esquema no soportada: «{schema}». Este servidor lee "
            + ", ".join(ACCEPTED_PROFILE_SCHEMAS)
            + "."
        )
    if not schema:
        # A warning, not a problem. Every profile written before the format
        # was versioned lacks this key, and refusing them meant an upgrade
        # broke every deployment in the field against profiles that were
        # otherwise valid. A MISSING version migrates; an UNKNOWN one still
        # fails, because that is the case nobody can migrate.
        notes.append(
            f'El perfil no declara "$schema", así que se lee como {LEGACY_PROFILE_SCHEMA} '
            f'(el formato anterior a versionar). Añade "$schema": "{PROFILE_SCHEMA}" '
            "al inicio para fijarlo explícitamente."
        )

    if problems:
        # A profile that does not validate is not installed: swapping in a
        # broken one and reporting the problems separately is how a run ends
        # up scored by criteria nobody chose.
        return {
            "ok": False,
            "profile": profile.name,
            "schema": schema,
            "accepted_schemas": list(ACCEPTED_PROFILE_SCHEMAS),
            "problems": problems,
            "note": "El perfil NO se cargó: sigue vigente el anterior.",
            "active_profile": STATE.profile.name,
            "active_checksum": STATE.profile_id,
        }

    canonical = canonical_text(profile.raw)
    size = len(canonical.encode("utf-8"))
    if size > MAX_PROFILE_BYTES:
        return {
            "ok": False,
            "profile": profile.name,
            "problems": [
                f"El perfil ocupa {size} bytes y el máximo es {MAX_PROFILE_BYTES}. "
                "Un perfil es un archivo de criterios escrito a mano; algo así de grande "
                "suele ser un archivo equivocado."
            ],
            "note": "El perfil NO se cargó: sigue vigente el anterior.",
            "active_profile": STATE.profile.name,
            "active_checksum": STATE.profile_id,
        }

    changed = STATE.set_profile(profile)

    # Pushed to the addin so both ends judge by the same criteria. A failure
    # here is REPORTED, not swallowed: a caller who thinks the addin took
    # their profile and gets the plugin's default instead is exactly the
    # confusion this whole path exists to remove.
    addin: dict[str, Any] = {"synchronised": False}
    try:
        pushed = STATE.bridge.profile_load(canonical, STATE.profile_id)
        addin = {
            "synchronised": bool(pushed.get("ok")),
            "checksum": pushed.get("checksum", ""),
            "source": pushed.get("source", ""),
            "session_id": pushed.get("session_id", ""),
        }
        if not pushed.get("ok"):
            addin["error"] = pushed.get("error", "")
            addin["detail"] = pushed.get("detail", "")
            addin["problems"] = pushed.get("problems", [])
        elif pushed.get("checksum") != STATE.profile_id:
            # Both ends validated the same bytes and disagreed about their
            # identity: that is a canonicaliser drifting, and it must not be
            # rounded off to a warning.
            addin["synchronised"] = False
            addin["error"] = "checksum_mismatch"
            addin["detail"] = (
                f"El servidor calculó {STATE.profile_id} y el complemento "
                f"{pushed.get('checksum')} sobre el mismo contenido."
            )
    except BridgeError as exc:
        # No Navisworks connected is a normal state — the profile is loaded
        # here and will be pushed on the next connection.
        addin = {"synchronised": False, "error": "bridge_unavailable", "detail": str(exc)}

    return {
        "ok": True,
        "profile": profile.name,
        "schema": schema or LEGACY_PROFILE_SCHEMA,
        "warnings": notes,
        "checksum": STATE.profile_id,
        "bytes": size,
        "disciplines": sorted(profile.disciplines),
        "problems": [],
        "invalidated_analysis": changed,
        "addin": addin,
        "note": _load_note(changed, addin),
    }


def _load_note(changed: bool, addin: dict[str, Any]) -> str:
    if not addin.get("synchronised"):
        return (
            "El perfil quedó activo en el servidor, pero NO se pudo instalar en el "
            f"complemento ({addin.get('detail') or addin.get('error') or 'sin detalle'}). "
            "Los pasos que corren dentro de Navisworks seguirán usando el perfil del "
            "complemento; revisa 'addin' antes de fiarte del resultado."
        )
    if changed:
        return (
            "El perfil cambió en ambos lados: descarté el análisis en memoria y los "
            "overrides de disciplina."
        )
    return "Perfil recargado sin cambios de criterio, y sincronizado con el complemento."


@mcp.tool(annotations=_additive("Restablecer el perfil por defecto", idempotent=True))
@_guard
def navis_reset_profile() -> dict[str, Any]:
    """Devuelve el complemento a su perfil por defecto (el del disco).

    Deshace lo que hizo `navis_load_profile` en el complemento: a partir de
    aquí los pasos que corren dentro de Navisworks vuelven a usar el archivo
    que encuentre en disco, reportado como `plugin_default`. Útil para volver
    al perfil corporativo de la máquina tras probar uno alternativo.

    El servidor sigue con el perfil que tenga cargado; `navis_profile_info`
    muestra los dos lados.
    """
    result = STATE.bridge.profile_reset()
    result["server_profile"] = STATE.profile.name
    result["server_checksum"] = STATE.profile_id
    return result


# --------------------------------------------------------------- targeting


@mcp.tool(annotations=_read_only("Instancias de Navisworks activas"))
@_guard
def navis_sessions() -> dict[str, Any]:
    """Instancias de Navisworks activas, con su documento y su target_id.

    Un coordinador tiene a menudo dos abiertas —2024 con el modelo archivado
    y 2026 con el vivo, o dos proyectos a la vez—. Cada una publica su propia
    sesión: aquí se ven todas, con cuál está seleccionada.
    """
    payload = session_summary()
    payload["selected_target"] = STATE.bridge.target_id or ""
    return payload


@mcp.tool(annotations=_additive("Fijar la instancia destino", idempotent=True))
@_guard
def navis_target(target_id: str) -> dict[str, Any]:
    """Fija a qué instancia de Navisworks van las llamadas siguientes.

    Obligatorio para mutar cuando hay más de una abierta: elegir en silencio
    la última es cómo un plan calculado sobre Torre A termina escrito en
    Torre B. Los ids salen de navis_sessions.
    """
    session = STATE.bridge.pin(target_id)
    # A different instance means a different document: everything derived
    # from the previous one goes.
    STATE.forget_derived()
    STATE.target_id = session.target_id
    STATE.bind(session.document_fingerprint, session.document_title, session.target_id)
    return {
        "selected": session.to_json(),
        "note": "Descarté el análisis en memoria: pertenecía a la instancia anterior.",
    }


@mcp.tool(annotations=_read_only("Instancia seleccionada ahora"))
@_guard
def navis_current_target() -> dict[str, Any]:
    """Qué instancia y qué documento están seleccionados ahora mismo."""
    session = STATE.bridge.resolve()
    return {
        "target": session.to_json(),
        "pinned": bool(STATE.bridge.target_id),
        "state": STATE.stamp(),
        "note": (
            "Target fijado explícitamente."
            if STATE.bridge.target_id
            else "Sin target fijado: se resuelve en cada llamada y una mutación con varias "
                 "instancias abiertas será rechazada."
        ),
    }


@mcp.tool(annotations=_read_only("Capacidades del complemento"))
@_guard
def navis_capabilities(refresh: bool = False) -> dict[str, Any]:
    """Qué sabe hacer el complemento instalado, antes de pedírselo.

    Versión de contrato, rutas disponibles, operaciones soportadas, versión de
    Navisworks, si puede guardar y guardar como, si admite trabajos asíncronos
    y qué versión de esquema de perfil lee.

    El servidor MCP y el complemento se actualizan por separado, así que
    consultar esto es lo que convierte «unknown_route» en «actualiza el
    complemento a esta versión».
    """
    capabilities = STATE.bridge.capabilities(refresh=refresh)
    capabilities["server"] = {
        "version": _version(),
        "profile_schema": PROFILE_SCHEMA,
        "accepted_profile_schemas": list(ACCEPTED_PROFILE_SCHEMAS),
        "output_policy": output_policy().describe(),
        "review_exchange": {"formats": ["bcf_xml_3.0"], "scope": "local_files"},
    }
    return capabilities


# ------------------------------------------------------------ preparation


@mcp.tool(annotations=_read_only("Censo de la federación"))
@_guard
def navis_model_census(project_id: quality.Key | None = None,
                       submission_revision: quality.Key | None = None, detailed: bool = False,
                       target_id: project.Target | None = None, include_hash: bool = False,
                       offset: Annotated[int, Field(ge=0, le=10000)] = 0,
                       limit: engineering_results.PageSize = 50,
                       expected_model_revision: section.Name | None = None,
                       manifest: quality.Ref | None = None) -> dict[str, Any]:
    """Inventario de la federación: archivos, tamaños e histograma de categorías.

    Úsalo antes de armar la matriz de tests. El histograma de categorías por
    archivo es lo que permite decidir la disciplina de cada modelo con
    evidencia en lugar de adivinar por el nombre del archivo.
    """
    if detailed:
        if offset and not expected_model_revision:
            raise StateError("Continue the detailed inventory with its model revision.")
        return project.info(STATE, target_id, offset=offset, limit=limit, include_hash=include_hash,
                            expected_model_revision=expected_model_revision, manifest_project=project_id, manifest=manifest)
    if project_id is None and submission_revision is None:
        return STATE.bridge.census()
    session, capture = quality.observation_target(STATE, project_id, submission_revision)
    reply = STATE.bridge.call("census", {"category_sample": 20000}, session=session, mutating=False)
    return quality.record_observation(STATE, project_id, submission_revision, session, capture, "model_census", reply)


@mcp.tool(annotations=_read_only("Propuesta de disciplinas"))
@_guard
def navis_propose_disciplines() -> dict[str, Any]:
    """Propone el mapeo archivo → disciplina, para revisión humana.

    No aplica nada. Un mapeo equivocado envenena en silencio toda la
    priorización posterior y termina culpando al equipo incorrecto, así que
    la propuesta se confirma antes de usarse.
    """
    census = STATE.bridge.census()
    profile = STATE.profile
    proposals = []

    for model in census.get("models", []):
        source = model.get("source_file", "")
        by_name = profile.discipline_for_filename(source)

        votes: dict[str, int] = {}
        for category, count in (model.get("top_categories") or {}).items():
            code = profile.discipline_for_category(category)
            if code:
                votes[code] = votes.get(code, 0) + int(count)

        by_category = max(votes, key=votes.get) if votes else None
        total = sum(votes.values()) or 1
        share = votes.get(by_category, 0) / total if by_category else 0.0

        proposals.append(
            {
                "source_file": source,
                "by_filename": by_name or "",
                "by_category": by_category or "",
                "category_agreement": round(share, 2),
                "proposed": by_category or by_name or "OTRO",
                "agrees": bool(by_name and by_category and by_name == by_category),
                "item_count": model.get("item_count", 0),
            }
        )

    conflicts = [p for p in proposals if p["by_filename"] and p["by_category"] and not p["agrees"]]
    return {
        "proposals": proposals,
        "conflicts": conflicts,
        "note": (
            "Confirma o corrige con navis_set_disciplines antes de construir la matriz."
            if conflicts
            else "Nombre de archivo y categorías coinciden en todos los modelos."
        ),
    }


@mcp.tool(annotations=_additive("Fijar el mapeo de disciplinas", idempotent=True))
@_guard
def navis_set_disciplines(mapping: dict[str, str]) -> dict[str, Any]:
    """Fija el mapeo archivo → disciplina, sobrescribiendo la heurística.

    mapping: {"PROY-HVAC-T1.rvt": "HVAC", ...}
    """
    STATE.overrides = {k: v for k, v in mapping.items()}
    return {"overrides": STATE.overrides, "note": "Se aplicarán en el próximo navis_analyze."}


# ------------------------------------------------- envelope de las rutas crudas

#: Routes that mutate but answer with their own payload instead of the
#: addin's `MutationResult`. The envelope is assembled here from what the
#: document says afterwards, never from what the call claimed.
CONTRACT = "naviscoord.mutation/1"


def _status_for(*, dry_run: bool, requested: int, applied: int, verified: int,
                failed: int, errors: list[str]) -> str:
    """The shared status rule, kept identical to the addin's.

    `MutationContract.cs::Status()` is the source of truth; this mirrors it so
    a caller cannot tell whether a given operation happened to travel through
    the C# envelope or this one. Any change belongs in both, and the contract
    test compares the two tables rather than trusting this comment.
    """
    if dry_run:
        return "planned"
    if errors and verified == 0:
        return "failed"
    if applied == 0 and requested == 0:
        return "completed"
    if verified == 0 and applied > 0:
        return "failed"
    if verified < applied or failed > 0 or applied < requested:
        return "partial"
    return "completed"


def _envelope(
    operation: str,
    raw: dict[str, Any],
    *,
    dry_run: bool,
    requested: int,
    applied: int,
    verified: int,
    failed: int,
    fingerprint: str,
    idempotency_key: str,
    warnings: list[str] | None = None,
    errors: list[str] | None = None,
    **detail: Any,
) -> dict[str, Any]:
    """Wraps a raw route answer in the uniform mutation envelope.

    Field names copy the addin's exactly. The counts are the caller's
    responsibility to derive from a re-read; nothing here inspects how many
    calls succeeded, because a call that did not throw is not evidence that
    the document changed.
    """
    warn = list(warnings or [])
    err = list(errors or [])
    payload: dict[str, Any] = {
        "operation": operation,
        "contract": CONTRACT,
        "job_id": str(raw.get("job_id") or ""),
        "target_id": STATE.bridge.target_id,
        "idempotency_key": idempotency_key,
        "document_fingerprint_before": fingerprint,
        "document_fingerprint_after": raw.get("document_fingerprint_after") or fingerprint,
        "dry_run": dry_run,
        "requested": requested,
        "applied": applied,
        "verified": verified,
        "failed": failed,
        "status": _status_for(
            dry_run=dry_run, requested=requested, applied=applied,
            verified=verified, failed=failed, errors=err,
        ),
        "verification_source": "not_applicable" if dry_run else "document_reread",
        "warnings": warn,
        "errors": err,
    }
    payload.update(detail)
    return payload


@mcp.tool(annotations=_read_only("Conjuntos de búsqueda del documento"))
@_guard
def navis_list_search_sets(
    name: str | None = None,
    folder: saved_sets.SetRef | None = None,
    kind: saved_sets.Kind | None = None,
    limit: model_tools.PageLimit | None = None,
    cursor: str | None = None,
    expected_document_fingerprint: str = "",
) -> dict[str, Any]:
    """Lista los conjuntos de selección del documento. No modifica nada.

    Es la lectura con la que se comprueba lo que `navis_build_search_sets`
    dejó escrito, y la única de este grupo que no exige huella ni destino
    para mutar: sin escritura no hay nada que proteger.

    `item_count` solo es real para conjuntos explícitos. Un search set guarda
    la regla, no la lista, así que Navisworks no reporta un tamaño hasta
    reevaluarla — se devuelve `null` en vez de un cero que se leería como
    «vacío».
    """
    if any(value is not None for value in (name, folder, kind, limit, cursor)) or expected_document_fingerprint:
        return spatial.read(STATE, "sets/catalog", locals())
    session = STATE.bridge.resolve()
    raw = STATE.bridge.list_sets()

    sets: list[dict[str, Any]] = []
    for entry in raw.get("sets") or []:
        is_group = bool(entry.get("is_group"))
        count = entry.get("item_count")
        kind = entry.get("kind")
        if kind not in {"folder", "explicit", "search", "unknown"}:
            kind = "folder" if is_group else "search" if entry.get("is_search_set") else "explicit" if isinstance(count, (int, float)) else "unknown"
        sets.append(
            {
                "name": entry.get("name") or "",
                "guid": entry.get("guid") or "",
                "kind": kind,
                "item_count": int(count) if kind == "explicit" and isinstance(count, (int, float)) else None,
                **{field: entry[field] for field in ("display_name", "path", "parent_guid") if field in entry},
            }
        )

    warnings: list[str] = []
    unsized = sum(1 for s in sets if s["kind"] == "search")
    if unsized:
        warnings.append(
            f"{unsized} conjunto(s) guardan una regla, no una lista: su tamaño solo se "
            "conoce reevaluándola en el modelo, así que no se reporta."
        )

    return {
        "contract": CONTRACT,
        "target_id": session.target_id,
        "document_title": session.document_title,
        "document_fingerprint": session.document_fingerprint,
        "count": len(sets),
        "sets": sets,
        "warnings": warnings,
        **({"sets_revision": raw["sets_revision"]} if "sets_revision" in raw else {}),
    }


@mcp.tool(annotations=_destructive("Crear carpetas de search sets", idempotent=True))
@_guard
def navis_build_search_sets(
    folders: list[dict[str, Any]],
    dry_run: bool = True,
    replace_existing: bool = True,
    observe_categories: bool = False,
    run_async: bool = False,
    expected_document_fingerprint: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Crea carpetas de search sets definidos por criterio, no por lista.

    Complementa `navis_build_sets`, no lo reemplaza: aquel congela QUÉ
    elementos se probaron, para que dos corridas de la matriz sigan siendo
    comparables; éste guarda la REGLA, de modo que la plantilla sobreviva a
    una actualización del federado. Ancla: alcance por modelo
    (`scope_model_contains`) y la categoría de Revit. En un NWC exportado
    localmente desde Revit usa `{"tab": "Element", "property": "Category",
    "value": "Walls"}` con el nombre en el idioma del Revit que publicó;
    `CategoryId` solo existe en los agregados de ACC y en un NWC local captura
    cero. Navisworks une las condiciones de un set con Y: un set por valor.

    Un set que no captura nada se reporta en `empty_sets` con su causa
    probable y la llamada no sale `completed`. «created/updated/unchanged» se
    deciden releyendo el GUID de cada carpeta antes y después; una carpeta
    que no se pudo reemplazar sale en `blocked` y sus sets en `stale_sets`.

    `folders`: [{"folder": "MEP", "scope_model_contains": "-MEP-",
                 "sets": [{"name": "Tubería", ...criterios}]}]

    Con `replace_existing=False` una carpeta que ya existe se respeta en vez
    de recrearse: los clash tests la referencian, y recrearla rompería el
    enlace y borraría resultados corridos.
    """
    if not folders:
        return {
            "error": "argumento_invalido",
            "detail": "Se requiere 'folders' con al menos una carpeta de disciplina.",
        }

    fingerprint = STATE.require_mutable(expected_document_fingerprint)
    payload = {
        "folders": folders,
        "dry_run": dry_run,
        "replace_existing": replace_existing,
        "observe_categories": observe_categories,
        "expected_document_fingerprint": fingerprint,
        "idempotency_key": idempotency_key,
    }

    # The before-state comes from the document, by identity: a folder rebuilt
    # gets a new GUID, one left alone keeps it. Name alone cannot tell
    # "updated" from "untouched" — reporting every pre-existing folder as
    # updated is how a refused replacement was announced as done.
    before = _set_guids() if not dry_run else {}

    raw = STATE.bridge.run_route("sets/build_search", payload, run_async=run_async)
    if raw.get("job_id") and raw.get("state") in (None, "queued", "running"):
        return {"job_id": raw["job_id"], "state": raw.get("state") or "queued",
                "operation": "sets/build_search", "contract": CONTRACT,
                "note": "Consulta navis_job_status para el envelope final."}

    planned = raw.get("planned") or []
    errors = [
        f"{p.get('folder')}: {p.get('error')}"
        for p in planned
        if isinstance(p, dict) and p.get("error")
    ]
    warnings, empty = _empty_set_warnings(planned)

    if dry_run:
        requested = sum(len(p.get("sets") or []) for p in planned if isinstance(p, dict))
        return _envelope(
            "sets/build_search", raw, dry_run=True, requested=requested, applied=0, verified=0,
            failed=0, fingerprint=fingerprint, idempotency_key=idempotency_key,
            warnings=warnings, errors=errors, created=[], updated=[], unchanged=[], blocked=[],
            empty_sets=empty, planned=planned, observed_categories=raw.get("observed_categories"),
            precedence=_SEARCH_SET_PRECEDENCE,
        )

    after = _set_guids()
    folders = [str(p.get("folder")) for p in planned if isinstance(p, dict) and not p.get("error")]
    created = sorted(f for f in folders if f in after and f not in before)
    updated = sorted(f for f in folders if f in after and f in before and after[f] != before[f])
    unchanged = sorted(f for f in folders if f in after and f in before and after[f] == before[f])
    missing = sorted(f for f in folders if f not in after)
    blocked = [b for b in (raw.get("blocked") or []) if isinstance(b, dict)]
    blocked_names = {str(b.get("folder")) for b in blocked}
    for row in blocked:
        warnings.append(
            f"«{row.get('folder')}» NO se reemplazó: {row.get('reason')}. Conserva sus sets "
            "anteriores (mismo nombre, definición vieja)."
        )

    # Verified per set, against the document: present AND searching for what
    # was asked. Falls back to the folder listing for an older add-in.
    rows = raw.get("sets_in_document")
    if isinstance(rows, list):
        requested = len(rows)
        verified = sum(1 for r in rows if r.get("present") and r.get("current_definition"))
        stale = [str(r.get("set")) for r in rows if not (r.get("present") and r.get("current_definition"))]
    else:
        requested = sum(len(p.get("sets") or []) for p in planned if isinstance(p, dict))
        changed = set(created) | set(updated)
        verified = sum(
            len(p.get("sets") or []) for p in planned
            if isinstance(p, dict) and str(p.get("folder")) in changed
        )
        stale = [f for f in unchanged if f in blocked_names]
    if stale:
        warnings.append(
            f"{len(stale)} set(s) siguen en el documento con su definición anterior: "
            + ", ".join(stale[:8]) + ("…" if len(stale) > 8 else "")
            + ". Los conteos de 'planned' son de los criterios nuevos, no de lo que hay en el documento."
        )
    already_current = {
        str(u.get("folder")) for u in (raw.get("untouched") or []) if isinstance(u, dict)
    }
    settled_folders = set(created) | set(updated) | (set(unchanged) & already_current)
    if unchanged and not replace_existing:
        warnings.append("replace_existing=false: las carpetas existentes se respetaron sin tocarlas.")

    return _envelope(
        "sets/build_search",
        raw,
        dry_run=dry_run,
        requested=requested,
        # Applied = sets in folders the document shows were (re)written. A
        # blocked folder applied nothing, so it pulls the status to partial
        # instead of hiding behind a pre-existing name.
        # A folder left alone because it already matched counts as settled,
        # the way the add-in counts it.
        applied=sum(
            len(p.get("sets") or []) for p in planned
            if isinstance(p, dict) and str(p.get("folder")) in settled_folders
        ),
        verified=verified,
        # An empty set was written but configures nothing: it keeps the call
        # from reading `completed`.
        failed=len(errors) + len(missing) + len(empty),
        fingerprint=fingerprint,
        idempotency_key=idempotency_key,
        warnings=warnings,
        errors=errors + [f"{f}: no quedó en el documento" for f in missing],
        created=created,
        updated=updated,
        unchanged=unchanged,
        blocked=sorted(blocked_names),
        stale_sets=stale,
        empty_sets=empty,
        sets_in_document=rows if isinstance(rows, list) else None,
        verified_by="guid_reread",
        precedence=_SEARCH_SET_PRECEDENCE,
        planned=planned,
        observed_categories=raw.get("observed_categories"),
    )


_SEARCH_SET_PRECEDENCE = (
    "alcance por modelo (scope_model_contains) y luego los criterios de cada set; "
    "el modo que ganó por set viaja en planned[].sets[].match_mode"
)


def _set_guids() -> dict[str, str]:
    """Saved items by path, re-read from the document."""
    return {
        str(s.get("name") or ""): str(s.get("guid") or "")
        for s in (STATE.bridge.list_sets().get("sets") or [])
        if isinstance(s, dict)
    }


def _empty_set_warnings(planned: list[Any]) -> tuple[list[str], list[str]]:
    """One warning per set that captures nothing, with the add-in's diagnosis.

    An empty set is not a success: the clash test built on it runs, finds
    nothing and reads as a clean model. The «Comité de obra» profile captured
    zero elements in every set (CategoryId on a local NWC) and the call
    answered as if it had configured something.
    """
    warnings: list[str] = []
    empty: list[str] = []
    for folder in planned:
        if not isinstance(folder, dict):
            continue
        for entry in folder.get("sets") or []:
            if not isinstance(entry, dict) or float(entry.get("matches") or 0) > 0:
                continue
            path = f"{folder.get('folder')}/{entry.get('name')}"
            empty.append(path)
            hint = entry.get("hint") or "revisa pestaña, propiedad y valor tal como los muestra Navisworks"
            warnings.append(f"«{path}» no captura ningún elemento: {hint}")
    if empty and len(empty) == sum(
        len(f.get("sets") or []) for f in planned if isinstance(f, dict)
    ):
        warnings.insert(0, "NINGÚN set capturó elementos: los clash tests sobre ellos darán cero y "
                           "eso NO significa un modelo limpio. Corrige el perfil antes de seguir.")
    return warnings, empty


@mcp.tool(annotations=_destructive("Aplicar reglas de triaje a los cruces", idempotent=True))
@_guard
def navis_apply_clash_rules(
    pairs: list[dict[str, Any]],
    sets_index: dict[str, Any],
    status: str = "Approved",
    only_new: bool = True,
    dry_run: bool = True,
    run_async: bool = False,
    expected_document_fingerprint: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Marca con un estado los cruces cuyos dos lados casan un par a ignorar.

    Es el triaje explícito: el llamador nombra los pares y sus conjuntos, a
    diferencia de `navis_run_rules_workflow`, que los deriva del perfil.

    `sets_index`: {"EST": {"scope_model_contains": "-EST-",
                           "category_ids": ["-2000011"]}, ...}
    `pairs`: [{"test": "EST vs HID", "a": "EST", "b": "HID"}]

    Un par casa en cualquiera de los dos sentidos. Con `only_new=True` solo
    toca los cruces en estado New, que es lo que hace la repetición inocua:
    lo ya aprobado no se vuelve a tocar.
    """
    if not pairs or not sets_index:
        return {
            "error": "argumento_invalido",
            "detail": "Se requieren 'pairs' y 'sets_index'; sin ambos no hay regla que aplicar.",
        }
    unknown = sorted(
        {side for p in pairs for side in (p.get("a"), p.get("b")) if side not in sets_index}
    )
    if unknown:
        return {
            "error": "argumento_invalido",
            "detail": f"Los pares nombran conjuntos ausentes de sets_index: {', '.join(unknown)}.",
        }

    fingerprint = STATE.require_mutable(expected_document_fingerprint)
    payload = {
        "pairs": pairs,
        "sets_index": sets_index,
        "status": status,
        "only_new": only_new,
        "dry_run": dry_run,
        "expected_document_fingerprint": fingerprint,
        "idempotency_key": idempotency_key,
    }
    raw = STATE.bridge.run_route("clash/apply_rules", payload, run_async=run_async)
    if raw.get("job_id") and raw.get("state") in (None, "queued", "running"):
        return {"job_id": raw["job_id"], "state": raw.get("state") or "queued",
                "operation": "clash/apply_rules", "contract": CONTRACT,
                "note": "Consulta navis_job_status para el envelope final."}

    per_test = raw.get("tests") or []
    evaluated = sum(int(t.get("results_total") or 0) for t in per_test)
    matched = int(raw.get("matched") or 0)
    changed = int(raw.get("edited") or 0)

    checked = raw.get("verified_in_document") or {}
    verified = int(raw.get("verified_edited") or 0)
    mismatch = sum(int(v.get("mismatch") or 0) for v in checked.values())

    by_rule: dict[str, int] = {}
    for entry in per_test:
        for rule, hits in (entry.get("by_rule") or {}).items():
            by_rule[rule] = by_rule.get(rule, 0) + int(hits or 0)

    warnings: list[str] = []
    if matched and not changed and not dry_run:
        warnings.append(
            f"{matched} cruce(s) casaron pero ninguno aceptó el cambio de estado."
        )
    errors = [f"{t.get('test')}: {t.get('error')}" for t in per_test if t.get("error")]

    return _envelope(
        "clash/apply_rules",
        raw,
        dry_run=dry_run,
        requested=matched,
        applied=changed,
        verified=verified,
        failed=mismatch + len(errors),
        fingerprint=fingerprint,
        idempotency_key=idempotency_key,
        warnings=warnings,
        errors=errors,
        evaluated=evaluated,
        matched=matched,
        status_changed=changed,
        mismatch=mismatch,
        status_applied=raw.get("status_applied") or status,
        only_new=only_new,
        rules_applied=by_rule,
        per_test=per_test,
        verified_in_document=checked,
    )


@mcp.tool(annotations=_destructive("Paso 4 — aplicar las reglas del perfil", idempotent=True))
@_guard
def navis_run_rules_workflow(
    run_async: bool = True,
    expected_document_fingerprint: str = "",
    idempotency_key: str = "",
    dry_run: bool = True,
) -> dict[str, Any]:
    """Paso 4 — aplica las reglas residuales que declara el PERFIL.

    Compone dos cosas y nada más: corre todos los tests **solo si** el bloque
    de reglas del perfil lo pide con `run_tests`, y luego aplica esos pares
    con `clash/apply_rules`. No agrupa, no colorea y no vuelve a construir
    sets; si ya corriste los tests, deja `run_tests` en falso en el perfil
    para no repetirlos.

    La diferencia con `navis_apply_clash_rules` es de dónde salen los pares:
    aquí del perfil, allí del llamador. Con un perfil sin bloque de reglas el
    paso no es un error — devuelve «nada que aprobar», que con el estándar
    actual es el estado normal, porque las exclusiones ya viven en las
    selecciones de cada test.

    **El perfil que usa este paso es el que tengas cargado.** Si lo enviaste
    con `navis_load_profile`, ese es; si no, el complemento usa el suyo de
    disco y lo declara como `plugin_default`. La respuesta trae
    `profile_checksum` y `profile_source`, tanto en la vía síncrona como en el
    resultado del job, así que se puede comprobar en vez de suponerlo.

    Antes este paso leía SIEMPRE el archivo del complemento e ignoraba
    en silencio el perfil cargado por MCP. `navis_profile_info` responde de un
    vistazo si los dos lados coinciden.
    """
    fingerprint = STATE.require_mutable(expected_document_fingerprint)
    out = _workflow(
        "rules",
        run_async,
        {
            "expected_document_fingerprint": fingerprint,
            "idempotency_key": idempotency_key,
            "dry_run": dry_run,
        },
    )
    return out


@mcp.tool(annotations=_additive("Crear conjuntos por disciplina"))
@_guard
def navis_build_sets(
    dry_run: bool = True, prefix: str = "NC", expected_document_fingerprint: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Crea un conjunto de selección explícito por disciplina.

    Conjuntos explícitos y no de búsqueda, a propósito: un search set se
    reevalúa cuando cambia el modelo, y entonces dos corridas de la matriz
    dejan de ser comparables. Un conjunto explícito es una declaración
    congelada y auditable de qué se probó.

    Con dry_run=True (por defecto) solo reporta cuántos elementos caerían en
    cada disciplina.
    """
    disciplines = []
    for code, rule in STATE.profile.disciplines.items():
        if code == "OTRO":
            continue
        sources = [f for f, d in STATE.overrides.items() if d == code]
        categories = sorted(rule.selected_categories or rule.categories)
        if not categories and not sources:
            continue
        disciplines.append(
            {
                "discipline": code,
                "categories": categories,
                "source_files": sources,
            }
        )
    if not disciplines:
        # Refused here, with the reason, instead of sending an empty list the
        # add-in rejects with a bare 500 «Se requiere 'disciplines'».
        return {
            "error": "argumento_invalido",
            "detail": (
                "El perfil activo no define disciplinas con categorías ni hay un mapeo "
                "archivo→disciplina (navis_set_disciplines): no hay con qué armar sets."
            ),
            "profile": STATE.profile.name,
            "hint": "Carga un perfil con 'disciplines' o con 'sets.folders', o fija el mapeo con navis_set_disciplines.",
        }
    fingerprint = STATE.require_mutable(expected_document_fingerprint)
    payload = STATE.bridge.build_sets(disciplines, prefix, dry_run, fingerprint, idempotency_key)
    payload.setdefault("document_fingerprint_before", fingerprint)
    return payload


@mcp.tool(annotations=_destructive("Generar la matriz de clash"))
@_guard
def navis_build_clash_matrix(
    dry_run: bool = True,
    prefix: str = "NC",
    replace_existing: bool = False,
    expected_document_fingerprint: str = "",
    idempotency_key: str = "",
    pairs: Annotated[list[saved_sets.ClashPair], Field(min_length=1, max_length=128)] | None = None,
) -> dict[str, Any]:
    """Genera la suite completa de tests disciplina contra disciplina.

    Cada par recibe el tipo (Hard / HardConservative / Clearance) y la
    tolerancia que dicta el perfil — estructura contra instalaciones a 1 mm,
    holguras de mantenimiento a 50 mm.

    Usa los conjuntos de selección que YA tiene el documento, emparejando el
    nombre de cada uno con una especialidad. Un equipo que coordina ya los
    tiene hechos, y construir otros paralelos obliga a recorrer el modelo
    entero — que es lento y no hace falta. Si existe un conjunto `<prefijo> -
    <CÓDIGO>` se usa ese y se ignoran los del proyecto para esa especialidad.

    Los pares que no se pueden armar salen en `skipped` con el motivo: que no
    se comparara estructura contra sanitaria y que no haya sanitaria en el
    modelo son cosas distintas.
    """
    # `clash_matrix.pairs` (this server's format) or `clash.pairs` (the
    # add-in's, the one navis_configure applies): the same profile must not
    # be accepted by one step and refused by the next.
    if pairs is not None:
        session = STATE.bridge.resolve(for_mutation=True)
        STATE.bridge.require("sets/catalog", since="the explicit clash-set add-in", session=session)
        fingerprint = STATE.require_mutable(expected_document_fingerprint, session=session)
        specs = [{
            "name": pair.name,
            "sets_a_guids": [item.guid for item in pair.sets_a],
            "sets_b_guids": [item.guid for item in pair.sets_b],
            "type": "Duplicate" if pair.type == "Duplicates" else pair.type,
            "tolerance_m": pair.tolerance_m,
        } for pair in pairs]
        return STATE.bridge.build_matrix(specs, prefix, dry_run, replace_existing, fingerprint, idempotency_key, session=session)
    pairs = STATE.profile.clash_pairs()
    if not pairs:
        return {
            "error": "argumento_invalido",
            "detail": "El perfil no define pares de choque: ni clash_matrix.pairs ni clash.pairs.",
        }

    # The guard first, before anything reaches the bridge. Reading the sets
    # is harmless in itself, but doing it ahead of the target check means an
    # ambiguous session has already been touched by the time the refusal
    # arrives — and "it only read" is the argument that erodes the rule.
    fingerprint = STATE.require_mutable(expected_document_fingerprint)

    names = [
        str(entry.get("name", ""))
        for entry in (STATE.bridge.list_sets().get("sets") or [])
        if isinstance(entry, dict) and not entry.get("is_group")
    ]
    mapping = map_sets(names, STATE.profile, prefix)
    buildable, skipped = plan_pairs(pairs, mapping)
    if not buildable:
        return {
            "error": "Ningún par se puede armar con los conjuntos del documento.",
            "sets_seen": names,
            "set_mapping": mapping.to_json(),
            "skipped": skipped,
        }

    payload = STATE.bridge.build_matrix(buildable, prefix, dry_run, replace_existing, fingerprint, idempotency_key)
    payload.setdefault("document_fingerprint_before", fingerprint)
    payload["set_mapping"] = mapping.to_json()
    payload["skipped_pairs"] = skipped
    return payload


@mcp.tool(annotations=_read_only("Tests de clash del documento"))
@_guard
def navis_list_tests(
    test_guid: native_clash.Guid | None = None, native: bool = False,
    limit: engineering_results.PageSize = 50, cursor: str | None = None,
) -> dict[str, Any]:
    """List clash tests. Request the native catalog or a test GUID for full settings and review counts."""
    if native or test_guid is not None or cursor is not None:
        return native_clash.test_list(STATE, test_guid, limit, cursor)
    return STATE.bridge.list_tests()


@mcp.tool(annotations=_destructive("Correr tests de clash"))
@_guard
def navis_run_tests(
    tests: list[str] | None = None, expected_document_fingerprint: str = "", idempotency_key: str = "",
    test_guids: Annotated[list[native_clash.Guid], Field(min_length=1, max_length=128)] | None = None,
    run_async: bool = False,
) -> dict[str, Any]:
    """Corre los tests indicados, o todos si no se especifica ninguno.

    Reporta el conteo de resultados antes y después de cada test, para que un
    test que no encontró nada se distinga de uno que no llegó a correr.

    Correr un test escribe sus resultados dentro del documento, así que pasa
    por el mismo guardia que el resto de las mutaciones aunque no tenga
    dry_run: no hay ensayo posible de una corrida de clash.
    """
    if test_guids is not None or run_async:
        from uuid import uuid4
        if test_guids is not None and tests is not None:
            return engineering_results.invalid("Supply test names or test GUIDs.")
        session = STATE.bridge.resolve(for_mutation=True)
        if test_guids is not None:
            STATE.bridge.require("clash/native", session=session)
        fingerprint = STATE.require_mutable(expected_document_fingerprint, session=session)
        request = {"expected_document_fingerprint": fingerprint, "target_id": session.target_id,
                   "idempotency_key": idempotency_key or uuid4().hex}
        if test_guids is not None:
            request["test_guids"] = test_guids
        if tests is not None:
            request["tests"] = tests
        if run_async:
            return STATE.bridge.submit_job("clash/run", request, target_id=session.target_id, session=session)
        return STATE.bridge.call("clash/run", request, mutating=True, session=session)
    fingerprint = STATE.require_mutable(expected_document_fingerprint)
    payload = STATE.bridge.run_tests(tests, fingerprint, idempotency_key)
    payload.setdefault("document_fingerprint_before", fingerprint)
    return payload


# ------------------------------------------------------------- analysis


#: Held while one navis_analyze is inside this process. The MCP library runs
#: synchronous tools on worker threads, so a client that times out and
#: retries does NOT wait for the first call: it starts a second one beside it,
#: and each sent its own full export to Navisworks' single UI thread. That
#: queue is what left Navisworks unresponsive in the «Comité de obra» run.
_ANALYZE_LOCK = threading.Lock()

#: How long navis_analyze waits for the export job before handing back its
#: id. Below the 60 s most MCP clients allow a call, with room to analyse.
ANALYZE_WAIT_SECONDS = 40.0

_TERMINAL_JOB_STATES = ("completed", "partial", "failed", "cancelled")


@mcp.tool(annotations=_read_only("Analizar las interferencias"))
@_guard
def navis_analyze(
    tests: list[str] | None = None,
    limit: int = 0,
    top: int = 15,
    job_id: str = "",
    wait_seconds: float = ANALYZE_WAIT_SECONDS,
) -> dict[str, Any]:
    """Extrae los cruces de Navisworks y corre el motor de coordinación.

    Este es el comando central. Filtra ruido, colapsa cruces redundantes en
    problemas reales, puntúa cada uno con justificación, detecta causas raíz
    sistémicas y pliega los problemas que una sola decisión cierra.

    Devuelve un resumen compacto — nunca la lista cruda — con los problemas
    mejor puntuados y las causas raíz. El resultado completo queda en memoria
    para navis_issue_detail, navis_apply_groups y el resto.

    **Federaciones grandes.** La extracción corre en Navisworks como trabajo
    (`clash/export`). Esta llamada espera hasta `wait_seconds` (40 s por
    defecto, por debajo del límite de 60 s del cliente); si el trabajo no ha
    terminado responde `state: "running"` con `job_id` y su avance. Entonces:
    `navis_job_status(job_id)` para ver el avance, `navis_cancel_job(job_id)`
    para detenerlo, y `navis_analyze(job_id=...)` para recoger el análisis
    cuando termine. NO repitas navis_analyze sin `job_id` mientras tanto: se
    une al trabajo en curso en vez de encolar otra extracción completa.
    """
    args = Arguments()
    names = args.id_list("tests", tests or [], max_items=500)
    # limit=0 significa "todos"; negativo NO significa "todos menos uno", que
    # es lo que haría un slice de Python en silencio.
    cap = args.count("limit", limit, minimum=0, maximum=1000000)
    head = args.count("top", top, minimum=1, maximum=1000)
    wait = args.positive("wait_seconds", wait_seconds or 0.001, maximum=50.0)
    args.raise_if_invalid()

    if not _ANALYZE_LOCK.acquire(blocking=False):
        return {
            "error": "analysis_in_progress",
            "detail": (
                "Ya hay un navis_analyze en curso en este servidor. No lancé otro: cada "
                "uno encola una extracción completa en el único hilo de Navisworks."
            ),
            "job_id": STATE.analysis_job.get("job_id", ""),
            "hint": "Consulta navis_job_status con el job_id, o espera y llama navis_analyze(job_id=...).",
        }
    try:
        return _analyze_locked(tests, limit, top, job_id.strip(), wait)
    finally:
        _ANALYZE_LOCK.release()


def _analyze_locked(
    tests: list[str] | None, limit: int, top: int, job_id: str, wait: float
) -> dict[str, Any]:
    properties = list(STATE.profile.section("interop").get("harvest_properties", []))
    # The discovered key has to travel with the export or the tagger cannot
    # see it. Assumed lists never include a property nobody knew existed.
    if STATE.group_key and STATE.group_key not in properties:
        properties.append(STATE.group_key)

    if job_id:
        # Collecting a job started earlier. It was bound to its document
        # when it was submitted; the fingerprint the export carries is
        # checked against that binding below.
        known = STATE.analysis_job
        if known and known.get("job_id") != job_id:
            return {
                "error": "unknown_analysis_job",
                "detail": f"El trabajo de análisis en curso es {known.get('job_id')}, no {job_id}.",
                "job_id": known.get("job_id", ""),
            }
        if not known:
            known = {"job_id": job_id, "top": top, "limit": limit}
        started = time.monotonic()
    else:
        # Bind BEFORE analysing: the result must record which document it
        # came from, so a later tool can refuse to answer about a different one.
        fingerprint, title = STATE.live_fingerprint()
        STATE.bind(fingerprint, title)
        payload = STATE.bridge.export_payload(
            properties=properties, tests=tests, limit=limit,
            penetration_categories=STATE.profile.noise_param("pass_through_categories", []),
            penetration_keywords=STATE.profile.noise_param("pass_through_keywords", []),
        )
        started = time.monotonic()
        running = STATE.analysis_job
        if running and running.get("fingerprint") == fingerprint and not _job_finished(running):
            # A retry of a call that timed out: join the export already queued.
            known = running
        elif STATE.bridge.supports_job("clash/export"):
            submitted = STATE.bridge.submit_job("clash/export", payload)
            if not submitted.get("job_id"):
                return {"error": "job_not_accepted", "detail": submitted}
            known = {
                "job_id": str(submitted["job_id"]),
                "fingerprint": fingerprint,
                "title": title,
                "tests": list(tests or []),
                "limit": limit,
                "top": top,
            }
            STATE.analysis_job = known
        else:
            # An add-in older than the export job: the synchronous route.
            raw = STATE.bridge.export_clashes(**payload)
            return _finish_analysis(raw, title, limit, top, started)

    status = _wait_for_job(known["job_id"], wait)
    state = str(status.get("state") or "")
    if state not in _TERMINAL_JOB_STATES:
        return {
            "state": state or "queued",
            "job_id": known["job_id"],
            "phase": status.get("phase", ""),
            "message": status.get("message", ""),
            "progress": status.get("progress", {}),
            "waited_s": round(time.monotonic() - started, 1),
            "note": (
                "La extracción sigue en Navisworks. Consulta navis_job_status(job_id), "
                "cancélala con navis_cancel_job(job_id) o recoge el análisis con "
                "navis_analyze(job_id=...) cuando termine. No repitas navis_analyze sin job_id."
            ),
        }

    STATE.analysis_job = {}
    if state != "completed":
        return {
            "error": "export_" + state,
            "job_id": known["job_id"],
            "state": state,
            "detail": (status.get("error") or {}).get("detail")
            or status.get("message")
            or "La extracción no terminó: no hay análisis nuevo y el anterior no se tocó.",
        }
    raw = STATE.bridge.checked_export(status.get("result") or {})
    title = str(known.get("title") or STATE.document_title)
    summary = _finish_analysis(raw, title, int(known.get("limit") or 0), int(known.get("top") or top), started)
    summary["job_id"] = known["job_id"]
    return summary


def _job_finished(job: dict[str, Any]) -> bool:
    try:
        return str(STATE.bridge.job_status(job["job_id"]).get("state") or "") in _TERMINAL_JOB_STATES
    except BridgeError:
        # The add-in no longer knows the job — restarted or evicted. Nothing
        # to join; a new export is the honest next step.
        return True


def _wait_for_job(job_id: str, wait: float) -> dict[str, Any]:
    """Polls job/status, which the add-in answers off the UI thread."""
    deadline = time.monotonic() + wait
    delay = 0.25
    while True:
        status = STATE.bridge.job_status(job_id)
        if str(status.get("state") or "") in _TERMINAL_JOB_STATES or time.monotonic() >= deadline:
            return status
        time.sleep(min(delay, max(0.0, deadline - time.monotonic())))
        delay = min(delay * 2, 2.0)


def _finish_analysis(raw: dict[str, Any], title: str, limit: int, top: int, started: float) -> dict[str, Any]:
    exported_from = str(raw.get("document_fingerprint") or "")
    if exported_from and STATE.document_fingerprint and exported_from != STATE.document_fingerprint:
        STATE.forget_derived()
        raise StateError(
            "La extracción vino de un documento distinto del que estaba enlazado; no la analicé.",
            hint="Corre navis_analyze de nuevo sobre el documento abierto.",
        )
    analysed_at = time.monotonic()
    export = ClashExport.from_json(raw)
    result = analyze(
        export,
        STATE.profile,
        discipline_overrides=STATE.overrides,
        group_key=STATE.group_key,
        group_roles=STATE.group_roles,
    )

    STATE.bind(exported_from or STATE.document_fingerprint, title)
    STATE.analysis_revision = str(raw.get("analysis_revision") or "")
    STATE.export_model_revision = str(raw.get("model_revision") or "")
    STATE.export_target_id = str(raw.get("target_id") or raw.get("session_id") or STATE.target_id)
    STATE.bridge.analysis_revision = STATE.analysis_revision
    STATE.export = export
    STATE.result = result

    summary = result.summary(limit=top)
    summary["provenance"] = STATE.stamp()
    # Where the time went, measured rather than guessed: the 2026-10-01 run
    # blamed the discipline mapping for a minute that was all extraction.
    summary["timings"] = {
        "navisworks_export": raw.get("timings") or {},
        "engine_ms": round((time.monotonic() - analysed_at) * 1000),
        "total_s": round(time.monotonic() - started, 1),
    }
    if raw.get("truncated"):
        summary.setdefault("warnings", []).append(
            f"La extracción se truncó en {limit} cruces: el análisis es parcial."
        )
    return summary


@mcp.tool(annotations=_read_only("Detalle de un problema"))
@_guard
def navis_issue_detail(issue_id: str) -> dict[str, Any]:
    """Detalle completo de un problema: elementos, propiedades, por qué puntúa así."""
    issue = STATE.issue(issue_id)
    export = STATE.export
    payload = issue.to_json()

    elements: list[dict[str, Any]] = []
    if export is not None:
        index = {c.a.path_id: c.a for c in export.clashes}
        index.update({c.b.path_id: c.b for c in export.clashes})
        for side, paths in (("a", issue.elements_a), ("b", issue.elements_b)):
            for path in paths:
                element = index.get(path)
                if element is None:
                    continue
                elements.append(
                    {
                        "side": side,
                        "path_id": element.path_id,
                        "name": element.display_name,
                        "category": element.category,
                        "discipline": element.discipline,
                        "source_file": element.source_file,
                        "props": element.props,
                    }
                )

    payload["elements"] = elements
    payload["clash_guids"] = issue.clash_ids
    if STATE.export_model_revision:
        payload["item_reference_context"] = {
            "target_id": STATE.export_target_id,
            "document_fingerprint": STATE.document_fingerprint,
            "model_revision": STATE.export_model_revision,
        }
    return payload


@mcp.tool(annotations=_read_only("Causas raíz"))
@_guard
def navis_root_causes(limit: int = 10) -> dict[str, Any]:
    """Patrones sistémicos detectados: cota errada, pasos faltantes, detalle repetido, zonas saturadas.

    Esto es lo que comprime un ciclo de coordinación. Una causa raíz con
    cuarenta problemas debajo se cierra con una decisión, no con cuarenta.

    Devuelve las `limit` más grandes más un conteo por tipo. Un modelo real
    genera decenas de causas del mismo tipo —48 sistemas mal trazados, 19
    zonas saturadas— y volcarlas todas son 61 KB de texto casi repetido.
    """
    args = Arguments()
    limit = args.count("limit", limit, minimum=1, maximum=10000)
    args.raise_if_invalid()

    result = STATE.require_fresh_result()
    causes = sorted(result.root_causes, key=lambda c: (-c.clash_count, -c.confidence))

    by_kind: dict[str, dict[str, int]] = {}
    for cause in causes:
        entry = by_kind.setdefault(cause.kind, {"causes": 0, "clashes": 0, "issues": 0})
        entry["causes"] += 1
        entry["clashes"] += cause.clash_count
        entry["issues"] += cause.affected_count

    return {
        "total_causes": len(causes),
        "by_kind": by_kind,
        "top": [cause.to_json() for cause in causes[:limit]],
        "issues": len(result.issues),
        "decisions": len(result.decisions),
        "note": (
            f"Mostrando {min(limit, len(causes))} de {len(causes)}. "
            "El resumen por tipo cubre todas."
        ),
    }


@mcp.tool(annotations=_read_only("Zonas de mayor severidad"))
@_guard
def navis_hotspots(cell_size_m: float = 5.0, limit: int = 10) -> dict[str, Any]:
    """Zonas del modelo con más severidad acumulada, para recorrerlas en orden.

    `cell_size_m` discretiza el modelo en una rejilla, así que es un divisor:
    con cero, el motor falla varias llamadas más adentro y el error no señala
    al argumento que lo causó.
    """
    args = Arguments()
    cell = args.positive("cell_size_m", cell_size_m, maximum=10000.0)
    count = args.count("limit", limit, minimum=1, maximum=10000)
    args.raise_if_invalid()

    result = STATE.require_fresh_result()
    return {"hotspots": hotspots(result, cell_size=cell, limit=count)}


@mcp.tool(annotations=_read_only("Decisiones a tomar"))
@_guard
def navis_decisions(limit: int = 20, priority: str = "") -> dict[str, Any]:
    """Los problemas a atacar, ya sin los que otra decisión cierra.

    Filtra opcionalmente por prioridad: critical, high, medium, low.
    """
    args = Arguments()
    limit = args.count("limit", limit, minimum=1, maximum=10000)
    priority = args.choice("priority", priority, PRIORITIES)
    args.raise_if_invalid()

    result = STATE.require_fresh_result()
    issues = result.decisions
    if priority:
        issues = [i for i in issues if i.priority == priority.lower()]
    return {
        "total": len(issues),
        "issues": [issue.to_json() for issue in issues[:limit]],
    }


# ------------------------------------------------------------ entregables


@mcp.tool(annotations=_read_only("Estructura real del modelo"))
@_guard
def navis_discover(sample: int = 30000, project_id: quality.Key | None = None,
                   submission_revision: quality.Key | None = None) -> dict[str, Any]:
    """Lee cómo está estructurado ESTE modelo, sin asumir nada.

    Muestrea el modelo y reporta cada propiedad que existe con su cobertura
    real, detecta sistemas de clasificación por la FORMA de los valores
    (OmniClass, Uniclass, MasterFormat, UniFormat, IFC, códigos corporativos) —no por
    el nombre del parámetro, que cambia según quién armó el modelo— y evalúa
    qué propiedad separa de verdad las especialidades.

    La prueba clave: una llave de disciplina agrupa por QUÉ SON las cosas; una
    de nivel agrupa por DÓNDE ESTÁN. Se mide con información mutua contra la
    categoría, así que funciona en cualquier idioma.

    Después infiere el rol de cada grupo por su CONTENIDO, no por su nombre:
    un grupo lleno de ductos es ventilación se llame como se llame.
    """
    args = Arguments()
    # Un muestreo desproporcionado no es más preciso: es una espera larga con
    # el hilo de Navisworks ocupado.
    sample = args.count("sample", sample, minimum=1, maximum=2000000)
    args.raise_if_invalid()

    from .discovery import discover, infer_group_roles

    # Any grouping already in memory belongs to whatever was open last. If
    # this call finds nothing confident, that stale key must not survive.
    STATE.clear_grouping()
    capture_target = (quality.observation_target(STATE, project_id, submission_revision)
                      if project_id is not None or submission_revision is not None else None)
    schema = (STATE.bridge.call("model/schema", {"sample": sample, "stride": 0},
                                session=capture_target[0], mutating=False) if capture_target else
              STATE.bridge.model_schema(sample=sample))
    if "error" in schema:
        return schema
    report = discover(schema)
    payload = report.to_json()
    payload["text"] = report.summary()
    if "property_catalog" in schema:
        payload["property_catalog"] = schema["property_catalog"]

    if report.recommended:
        roles = infer_group_roles(report.recommended, STATE.profile)
        payload["proposed_roles"] = [r.to_json() for r in roles]
        STATE.discovery = report
        # Applied whenever the key is a real property, whatever kind it was
        # classified as. Keying on kind == "property" discarded the best
        # answer this tool produces: a "Source File" property gets
        # reclassified to kind "source_file" by its value shape, so the
        # recommendation was made, reported, and then silently ignored.
        # The gate is per group, not all-or-nothing. An earlier version
        # discarded the whole grouping when confident roles covered less than
        # 70% of elements — which on a real five-file federation threw away
        # four good roles because the fifth file scored 54%. The tagger
        # already falls back to the element category PER ELEMENT whenever its
        # group has no role, so partial roles are strictly better than none:
        # apply every confident one, let the rest resolve by category, and
        # say exactly that.
        confident = [r for r in roles if r.confidence >= 0.6 and r.role != "OTRO"]
        covered = sum(r.items for r in confident)
        total = sum(r.items for r in roles) or 1

        if not report.recommended.synthetic and confident:
            STATE.group_key = report.recommended.name
            STATE.group_roles = {r.value: r.role for r in confident}
        else:
            # Cleared, not left alone. A grouping key inherited from a
            # previous model is worse than none: the tagger silently keys on
            # a property this model does not publish, every group comes back
            # empty, and the run reports a clean project.
            STATE.clear_grouping()
            STATE.discovery = report

        uncovered = [r.value for r in roles if r not in confident]
        payload["applied"] = {
            "group_key": STATE.group_key or "(categoría del elemento)",
            "groups_with_role": len(STATE.group_roles),
            "elements_covered": f"{covered / total:.0%}",
            "why": (
                (
                    f"{len(confident)} grupos con rol confirmado por su contenido"
                    + (
                        f"; {', '.join(uncovered[:3])} se resuelven por categoría elemento a elemento."
                        if uncovered
                        else "."
                    )
                )
                if STATE.group_roles
                else "Ningún grupo tiene rol confiable; todo se resuelve por la categoría del elemento."
            ),
        }
    if capture_target:
        session, capture = capture_target
        return quality.record_observation(STATE, project_id, submission_revision, session, capture, "model_discovery",
                                          payload, sampled=True)
    return payload


@mcp.tool(annotations=_read_only("Informe redactado"))
@_guard
def navis_narrative_report() -> dict[str, Any]:
    """El informe redactado: qué le pasa a este modelo, en prosa.

    Separa lo que es problema de DISEÑO (decisiones que no se tomaron), de
    MODELADO (el modelo no representa el alcance real) y de COORDINACIÓN (dos
    especialidades que no han hablado) — que es la distinción que una lista de
    cruces nunca hace y de la que depende a quién se le pide qué.

    Emite además un veredicto de si el modelo está en condiciones de
    coordinarse punto por punto.
    """
    from .matrix import build_matrix
    from .narrative import compose

    result = STATE.require_fresh_result()
    matrix = build_matrix(result, STATE.profile)
    narrative = compose(
        result,
        matrix,
        STATE.profile,
        document_title=STATE.export.document_title if STATE.export else "",
        discovery=STATE.discovery,
        grouping_basis=STATE.group_key,
    )
    return narrative.to_json()


@mcp.tool(annotations=_read_only("Plan de trabajo"))
@_guard
def navis_work_plan(limit: int = 15, session_max: int = 25) -> dict[str, Any]:
    """El plan de trabajo: las decisiones agrupadas en paquetes ejecutables.

    Mil decisiones ordenadas no son un plan. Nadie trabaja una lista de 1.375
    ítems, y entregarla es como termina un informe de coordinación sin leer:
    correcto, completo e inútil.

    Esto devuelve paquetes. Primero los SISTÉMICOS —una decisión que cierra
    cientos, como aprobar el listado de pasos— porque al aterrizar encogen
    todo lo demás. Después SESIONES: una pareja de especialidades, una zona,
    dimensionada para que quepa en una reunión, con un responsable. El resto
    queda contado como cola, no listado, porque fingir que es accionable
    infla el plan de vuelta a mil filas.
    """
    args = Arguments()
    limit = args.count("limit", limit, minimum=1, maximum=10000)
    # session_max divide el plan en sesiones; cero produciría paquetes vacíos
    # o una división por cero según el camino.
    session_max = args.count("session_max", session_max, minimum=1, maximum=1000)
    args.raise_if_invalid()

    from .plan import build_plan

    result = STATE.require_fresh_result()
    plan = build_plan(result, STATE.profile, session_max=session_max)
    payload = plan.to_json(limit=limit)
    payload["text"] = plan.text(STATE.profile, limit=limit)
    return payload


@mcp.tool(annotations=_read_only("Matriz de coordinación"))
@_guard
def navis_coordination_matrix() -> dict[str, Any]:
    """Matriz de coordinación: decisiones abiertas por cruce de disciplinas.

    Responde una pregunta distinta a la lista priorizada. La lista dice qué
    abrir primero; la matriz dice **qué dos equipos tienen que sentarse**, que
    es lo que decide a quién se convoca a la reunión.
    """
    from .matrix import build_matrix, render_text

    result = STATE.require_fresh_result()
    matrix = build_matrix(result, STATE.profile)
    payload = matrix.to_json()
    payload["text"] = render_text(matrix, STATE.profile)
    return payload


def _image_options(overrides: dict[str, Any]) -> "ImageOptions":
    """Builds the option set, ignoring anything the caller left unset.

    Every visual argument defaults to `None` at the tool boundary rather than
    to its value, so "not mentioned" and "explicitly set to the default" stay
    distinguishable and the defaults can move without rewriting saved calls.
    """
    from .imaging import ImageOptions

    supplied = {key: value for key, value in overrides.items() if value is not None}
    return ImageOptions(**supplied).normalised()


def _capture_fetcher(options: "ImageOptions"):
    """Binds the bridge into the capture loop for one report run."""
    from .imaging import capture

    def fetch(guid: str, payload: dict[str, Any]) -> dict[str, Any]:
        return STATE.bridge.clash_image(guid, options=payload)

    def for_issue(issue) -> Any:
        return capture(
            fetch,
            issue.image_clash_id(),
            options,
            discipline_a=issue.discipline_a,
            discipline_b=issue.discipline_b,
            responsible=issue.responsible,
            caption=_caption(issue),
        )

    return for_issue


def _caption(issue) -> str:
    """What gets burned into the picture.

    Images leave reports: they are pasted into a chat, printed, pinned to a
    wall. At that point the page carrying the issue id and the level is gone,
    and an unlabelled render of a plenum is indistinguishable from any other
    render of any other plenum.
    """
    parts = [issue.issue_id]
    if issue.level:
        parts.append(issue.level)
    if issue.priority:
        parts.append(issue.priority.upper())
    return "  ·  ".join(p for p in parts if p)


@mcp.tool(annotations=_destructive("Informe PDF de coordinación"))
@_guard
def navis_pdf_report(
    path: str,
    max_issues: int = 25,
    with_images: bool = True,
    overwrite: bool = False,
    camera_mode: str | None = None,
    margin_percent: float | None = None,
    min_distance: float | None = None,
    max_distance: float | None = None,
    image_width: int | None = None,
    image_height: int | None = None,
    background_color: str | None = None,
    hide_unrelated_geometry: bool | None = None,
    colorize_by_discipline: bool | None = None,
    show_clash_marker: bool | None = None,
    show_level: bool | None = None,
    show_grid: bool | None = None,
    render_quality: str | None = None,
    min_screen_fraction: float | None = None,
    min_pixel_fraction: float | None = None,
    max_attempts: int | None = None,
    keep_rejected: bool | None = None,
) -> dict[str, Any]:
    """Genera el informe PDF de coordinación.

    Portada con el resumen y las causas raíz, la matriz de coordinación con
    la agenda sugerida, y **una página por interferencia** con su imagen 3D
    renderizada por Navisworks, la ubicación, quién mueve, por qué importa y
    qué hacer.

    **Las imágenes se verifican, no se asumen.** De cada una se comprueba que
    los dos elementos en conflicto están dentro del encuadre (proyectando sus
    cajas por la cámara que se aplicó de verdad) y que ambos aparecen en los
    píxeles, que es lo único que detecta que un muro tapaba el cruce. La que no
    pasa se vuelve a tomar más abierta o aislando la geometría de por medio, y
    si aun así no sirve se descarta contándolo, en vez de publicar una foto que
    no muestra el problema. El resultado trae el recuento de pedidas,
    generadas, fallidas y descartadas, con el motivo de cada descarte.

    Todos los argumentos visuales son opcionales: sin ninguno, el informe sale
    igual que siempre pero con el encuadre nuevo.

    - `camera_mode`: `closeup` (por defecto), `context` o `plan`.
    - `margin_percent`: aire alrededor del cruce, 25 por defecto.
    - `min_distance` / `max_distance`: metros; acotan la cámara sin cambiar lo
      que entra en el cuadro.
    - `hide_unrelated_geometry`: aísla los dos elementos ocultando lo demás;
      se restaura al terminar cada captura.
    - `colorize_by_discipline`: un color estable por disciplina (por defecto).
      Con `False`, rojo es quien mueve y azul quien no se toca.
    - `render_quality`: `draft`, `standard` (por defecto) o `high`.

    Las imágenes se piden una por una y Navisworks tiene que posicionar cámara
    y renderizar cada vez, así que 25 problemas tardan algo. Usa
    with_images=False para un borrador rápido.
    """
    from .report import build_report

    result = STATE.require_fresh_result()

    options = _image_options({
        "camera_mode": camera_mode,
        "margin_percent": margin_percent,
        "min_distance": min_distance,
        "max_distance": max_distance,
        "image_width": image_width,
        "image_height": image_height,
        "background_color": background_color,
        "hide_unrelated_geometry": hide_unrelated_geometry,
        "colorize_by_discipline": colorize_by_discipline,
        "show_clash_marker": show_clash_marker,
        "show_level": show_level,
        "show_grid": show_grid,
        "render_quality": render_quality,
        "min_screen_fraction": min_screen_fraction,
        "min_pixel_fraction": min_pixel_fraction,
        "max_attempts": max_attempts,
        "keep_rejected": keep_rejected,
    })

    payload = build_report(
        path,
        result,
        STATE.profile,
        document_title=STATE.export.document_title if STATE.export else "",
        max_issues=max_issues,
        capture_fetcher=_capture_fetcher(options) if with_images else None,
        overwrite=overwrite,
    )
    payload["image_options"] = options.to_json()
    return payload


@mcp.tool(annotations=_read_only("Find model items in a spatial region"))
@_guard
def navis_spatial_search_region(
    region: spatial.Region | None = None,
    relation: spatial.RegionRelation | None = None,
    padding: spatial.Length | None = None,
    contact: spatial.Contact | None = None,
    scope: model_tools.Scope | None = None,
    where: model_tools.Where | None = None,
    granularity: model_tools.Granularity | None = None,
    case_sensitive: bool | None = None,
    include_bounds: bool | None = None,
    tolerance: spatial.Length | None = None,
    up_vector: section.Vec3 | None = None,
    limit: model_tools.PageLimit | None = None,
    cursor: str | None = None,
    expected_document_fingerprint: str = "",
    expected_model_revision: str | None = None,
    run_async: bool = False,
) -> dict[str, Any]:
    """Screen world-space bounds against XYZ, item-union bounds, or an elevation slab.

    Accepts typed property filters and model scopes. Defaults to inclusive overlap.
    Room and shaft results use approximate bounds. Use a cursor to page or a complete
    result_ref to pass the entire result to another tool.
    """
    return spatial.read(STATE, "model/spatial", locals(), operation="region")


@mcp.tool(annotations=_read_only("Find nearby or nearest model items"))
@_guard
def navis_spatial_find_nearby(
    reference: spatial.Reference | None = None,
    max_distance: spatial.Length | None = None,
    top_n: spatial.TopN | None = None,
    metric: spatial.Metric | None = None,
    group_by: Literal["combined", "reference"] | None = None,
    exclude_reference: bool | None = None,
    scope: model_tools.Scope | None = None,
    where: model_tools.Where | None = None,
    granularity: model_tools.Granularity | None = None,
    case_sensitive: bool | None = None,
    include_bounds: bool | None = None,
    tolerance: spatial.Length | None = None,
    up_vector: section.Vec3 | None = None,
    limit: model_tools.PageLimit | None = None,
    cursor: str | None = None,
    expected_document_fingerprint: str = "",
    expected_model_revision: str | None = None,
    run_async: bool = False,
) -> dict[str, Any]:
    """Return elements within a distance, the nearest N, or both.

    Each reference is measured independently. The default metric is minimum AABB
    distance in federation metres. Use Clash Detective to verify physical clearance.
    """
    return spatial.read(STATE, "model/spatial", locals(), operation="nearby")


@mcp.tool(annotations=_read_only("Find model items by spatial relationship"))
@_guard
def navis_spatial_find_by_relation(
    references: spatial.Items | None = None,
    relation: spatial.Relation | None = None,
    max_gap: spatial.Length | None = None,
    min_distance: spatial.Length | None = None,
    max_distance: spatial.Length | None = None,
    metric: spatial.Metric | None = None,
    contact: spatial.Contact | None = None,
    exclude_reference: bool | None = None,
    scope: model_tools.Scope | None = None,
    where: model_tools.Where | None = None,
    granularity: model_tools.Granularity | None = None,
    case_sensitive: bool | None = None,
    include_bounds: bool | None = None,
    tolerance: spatial.Length | None = None,
    up_vector: section.Vec3 | None = None,
    limit: model_tools.PageLimit | None = None,
    cursor: str | None = None,
    expected_document_fingerprint: str = "",
    expected_model_revision: str | None = None,
    run_async: bool = False,
) -> dict[str, Any]:
    """Find candidates above, below, beside, overlapping, or separated from references.

    Directly above or below requires positive horizontal projection overlap. Results
    contain occurrence paths and reference evidence for AABB screening.
    """
    return spatial.read(STATE, "model/spatial", locals(), operation="relation")


@mcp.tool(annotations=_read_only("Compare world-space item bounds"))
@_guard
def navis_spatial_compare_items(
    path_ids: spatial.ComparisonPaths | None = None,
    up_vector: section.Vec3 | None = None,
    tolerance: spatial.Length | None = None,
    limit: model_tools.PageLimit | None = None,
    cursor: str | None = None,
    expected_document_fingerprint: str = "",
    expected_model_revision: str | None = None,
) -> dict[str, Any]:
    """Compare pairs of explicit occurrence paths from the same document revision.

    Reports bounding-box centers, offsets, distances, intersection and containment.
    A comparison page contains pairs and does not represent a selectable result.
    """
    return spatial.read(STATE, "model/spatial", locals(), operation="compare")


@mcp.tool(annotations=_read_only("Inspect a saved Navisworks set"))
@_guard
def navis_get_set(
    set_ref: saved_sets.SetRef | None = None,
    limit: model_tools.PageLimit | None = None,
    cursor: str | None = None,
    expected_document_fingerprint: str = "",
) -> dict[str, Any]:
    """Read saved-item metadata and stored explicit members or native search criteria."""
    return spatial.read(STATE, "sets/get", locals())


@mcp.tool(annotations=_read_only("Evaluate a saved Navisworks set"))
@_guard
def navis_evaluate_set(
    set_ref: saved_sets.SetRef | None = None,
    where: model_tools.Where | None = None,
    case_sensitive: bool | None = None,
    limit: model_tools.PageLimit | None = None,
    cursor: str | None = None,
    expected_document_fingerprint: str = "",
    run_async: bool = False,
) -> dict[str, Any]:
    """Evaluate current membership without changing selection. A complete result_ref covers every page."""
    return spatial.read(STATE, "sets/evaluate", locals())


@mcp.tool(annotations=_additive("Create a native set or folder", idempotent=True))
@_guard
def navis_create_set(
    name: str | None = None,
    definition: saved_sets.Definition | None = None,
    parent_guid: str | None = None,
    allow_empty: bool | None = None,
    dry_run: bool = True,
    plan_id: str | None = None,
    expected_document_fingerprint: str = "",
    expected_model_revision: str | None = None,
    idempotency_key: str | None = None,
    run_async: bool = False,
) -> dict[str, Any]:
    """Preview creation of one native static set, dynamic search set, or folder.

    Static sets accept current selection, occurrence paths, evaluated sets, or a
    complete result_ref. Apply using the preview plan and an idempotency key.
    """
    return saved_sets.mutate(STATE, "create", locals())


@mcp.tool(annotations=_destructive("Update native saved-set contents", idempotent=True))
@_guard
def navis_update_set(
    set_ref: saved_sets.GuidRef | None = None,
    change: saved_sets.ContentChange | None = None,
    allow_empty: bool | None = None,
    dry_run: bool = True,
    plan_id: str | None = None,
    expected_document_fingerprint: str = "",
    expected_model_revision: str | None = None,
    idempotency_key: str | None = None,
    run_async: bool = False,
) -> dict[str, Any]:
    """Preview a membership edit or replacement search definition.

    Applying requires a host with verified identity-preserving replacement support.
    """
    return saved_sets.mutate(STATE, "update", locals())


@mcp.tool(annotations=_destructive("Rename or move a native saved item", idempotent=True))
@_guard
def navis_organize_set(
    set_ref: saved_sets.GuidRef | None = None,
    change: saved_sets.Organization | None = None,
    dry_run: bool = True,
    plan_id: str | None = None,
    expected_document_fingerprint: str = "",
    idempotency_key: str | None = None,
    run_async: bool = False,
) -> dict[str, Any]:
    """Preview one native rename or move. Omit the destination GUID to move to the Sets root."""
    return saved_sets.mutate(STATE, "organize", locals())


@mcp.tool(annotations=_destructive("Delete one native saved set or folder", idempotent=True))
@_guard
def navis_delete_set(
    set_ref: saved_sets.GuidRef | None = None,
    recursive: bool | None = None,
    acknowledge_unverified_dependencies: bool | None = None,
    dry_run: bool = True,
    plan_id: str | None = None,
    expected_document_fingerprint: str = "",
    idempotency_key: str | None = None,
    run_async: bool = False,
) -> dict[str, Any]:
    """Preview deletion, inspect dependency coverage, then apply using the bound plan.

    Nonempty folders require recursive=true. Known dependencies block deletion.
    """
    return saved_sets.mutate(STATE, "delete", locals())


@mcp.tool(annotations=_read_only("Search model items"))
@_guard
def navis_search_items(
    filter: visibility.Filter | None = None,
    limit: model_tools.PageLimit = 50,
    cursor: str | None = None,
    count_only: bool | None = None,
    where: model_tools.Where | None = None,
    scope: model_tools.Scope | None = None,
    granularity: model_tools.Granularity = "node",
    project: model_tools.Projection | None = None,
    case_sensitive: bool = False,
    expected_model_revision: str | None = None,
    run_async: bool = True,
) -> dict[str, Any]:
    """Search using typed conditions in where or the existing visibility filter.

    Property names default to exact internal names with a fallback to unique display labels in the selected sources.

    Read a job with navis_job_status and pass next_cursor to page. Search
    includes hidden items by default. Supply a threshold unit for measurements
    and a verified source_unit for native measurement properties. Pass result_ref
    to selection tools when you want every item in a complete result.
    """
    values = locals().copy()
    values.pop("run_async")
    if all(value is None for value in (filter, where, scope, cursor)):
        return {"error": "invalid_arguments", "detail": "Supply where, a legacy filter, or an explicit scope."}
    return model_tools.call_search(STATE, values, run_async=run_async)


@mcp.tool(annotations=_read_only("Quick search model items"))
@_guard
def navis_quick_search(
    keyword: str | None = None,
    match: Literal["exact", "partial"] = "partial",
    fields: Annotated[list[model_tools.QuickField], Field(min_length=1, max_length=4)] | None = None,
    scope: model_tools.Scope | None = None,
    case_sensitive: bool = False,
    limit: model_tools.PageLimit = 50,
    cursor: str | None = None,
    run_async: bool = True,
) -> dict[str, Any]:
    """Find keyword matches in model item names, source names, and property names or values. Results include match evidence and a continuation cursor."""
    values = locals().copy()
    values.pop("run_async")
    if keyword is None and cursor is None:
        return {"error": "invalid_arguments", "detail": "Supply keyword or cursor."}
    return model_tools.call_search(STATE, values, run_async=run_async, operation="quick")


@mcp.tool(annotations=_read_only("Find model items by identifier"))
@_guard
def navis_find_by_id(
    identifier: model_tools.Identifier | None = None,
    scope: model_tools.Scope | None = None,
    expected_model_revision: str | None = None,
    limit: model_tools.PageLimit = 50,
    cursor: str | None = None,
    run_async: bool | None = None,
) -> dict[str, Any]:
    """Find every occurrence with an identifier. Use source scoping for file-local IDs and a live property binding for custom, IFC, or Revit unique IDs. Path IDs require a current model revision."""
    values = locals().copy()
    values.pop("run_async")
    if identifier is None and cursor is None:
        return {"error": "invalid_arguments", "detail": "Supply identifier or cursor."}
    asynchronous = run_async if run_async is not None else identifier is not None and identifier.kind != "path_id"
    return model_tools.call_search(STATE, values, run_async=asynchronous)


@mcp.tool(annotations=_read_only("Find similar model items"))
@_guard
def navis_find_similar_items(
    reference: model_tools.Reference | None = None,
    bindings: model_tools.Projection | None = None,
    mode: Literal["properties", "repeated_instance"] | None = None,
    properties: Literal["all", "any"] | None = None,
    references: Literal["union", "intersection"] | None = None,
    include_references: bool | None = None,
    scope: model_tools.Scope | None = None,
    case_sensitive: bool = False,
    limit: model_tools.PageLimit = 50,
    cursor: str | None = None,
    run_async: bool = True,
) -> dict[str, Any]:
    """Match verified properties or native instance relationships against explicit reference nodes. Property matching defaults to all bindings per reference and union across references."""
    values = locals().copy()
    values.pop("run_async")
    if reference is None and cursor is None:
        return {"error": "invalid_arguments", "detail": "Supply reference or cursor."}
    return model_tools.call_search(STATE, values, run_async=run_async, operation="similar")


@mcp.tool(annotations=_read_only("Read details"))
@_guard
def navis_get_item_details(
    scope: interrogation.Scope | None = None,
    options: interrogation.DetailOptions | None = None,
    granularity: model_tools.Granularity | None = None,
    expected_document_fingerprint: str | None = None,
    expected_model_revision: str | None = None,
    cursor: str | None = None,
    limit: model_tools.PageLimit | None = None,
    run_async: bool | None = None,
) -> dict[str, Any]:
    """Read selected or referenced item identity, source, node flags and optional evidence-backed engineering context.

    Use next_cursor to continue this tool, or navis_job_status for an accepted job.
    """
    return interrogation.call(STATE, "details", **locals())


@mcp.tool(annotations=_read_only("Read properties"))
@_guard
def navis_get_item_properties(
    scope: interrogation.Scope | None = None,
    options: interrogation.DefinitionOptions | None = None,
    granularity: model_tools.Granularity | None = None,
    expected_document_fingerprint: str | None = None,
    expected_model_revision: str | None = None,
    cursor: str | None = None,
    limit: model_tools.PageLimit | None = None,
    run_async: bool | None = None,
) -> dict[str, Any]:
    """Read typed properties and their origin paths. Filter by exact catalog bindings or categories and opt into ancestor or internal properties.

    Use next_cursor to continue this tool, or navis_job_status for an accepted job.
    """
    return interrogation.call(STATE, "properties", **locals())


@mcp.tool(annotations=_read_only("Inspect schema"))
@_guard
def navis_get_property_schema(
    scope: interrogation.Scope | None = None,
    options: interrogation.SchemaOptions | None = None,
    granularity: model_tools.Granularity | None = None,
    expected_document_fingerprint: str | None = None,
    expected_model_revision: str | None = None,
    cursor: str | None = None,
    limit: model_tools.PageLimit | None = None,
    run_async: bool | None = None,
) -> dict[str, Any]:
    """Inspect a scoped property's observed definitions, types, units, coverage and sample values.

    Use next_cursor to continue this tool, or navis_job_status for an accepted job.
    """
    return interrogation.call(STATE, "schema", **locals())


@mcp.tool(annotations=_read_only("Read hierarchy"))
@_guard
def navis_get_item_hierarchy(
    scope: interrogation.Scope | None = None,
    options: interrogation.HierarchyOptions | None = None,
    granularity: model_tools.Granularity | None = None,
    expected_document_fingerprint: str | None = None,
    expected_model_revision: str | None = None,
    cursor: str | None = None,
    limit: model_tools.PageLimit | None = None,
    run_async: bool | None = None,
) -> dict[str, Any]:
    """Read bounded model-tree relationships and return canonical paths without changing the selection.

    Use next_cursor to continue this tool, or navis_job_status for an accepted job.
    """
    return interrogation.call(STATE, "hierarchy", **locals())


@mcp.tool(annotations=_read_only("Read bounds"))
@_guard
def navis_get_item_bounds(
    scope: interrogation.Scope | None = None,
    options: interrogation.BoundsOptions | None = None,
    granularity: model_tools.Granularity | None = None,
    expected_document_fingerprint: str | None = None,
    expected_model_revision: str | None = None,
    cursor: str | None = None,
    limit: model_tools.PageLimit | None = None,
    run_async: bool | None = None,
) -> dict[str, Any]:
    """Read approximate axis-aligned item or combined bounds in federation world metres, with elevation where up is defined.

    Use next_cursor to continue this tool, or navis_job_status for an accepted job.
    """
    return interrogation.call(STATE, "bounds", **locals())


@mcp.tool(annotations=_read_only("Project table"))
@_guard
def navis_get_property_table(
    scope: interrogation.Scope | None = None,
    options: interrogation.TableOptions | None = None,
    columns: interrogation.Columns | None = None,
    granularity: model_tools.Granularity | None = None,
    expected_document_fingerprint: str | None = None,
    expected_model_revision: str | None = None,
    cursor: str | None = None,
    limit: model_tools.PageLimit | None = None,
    run_async: bool | None = None,
) -> dict[str, Any]:
    """Project named columns over a complete scope with typed cells, missing states and coverage.

    Use next_cursor to continue this tool, or navis_job_status for an accepted job.
    """
    return interrogation.call(STATE, "table", **locals())


@mcp.tool(annotations=_read_only("Calculate statistics"))
@_guard
def navis_get_property_statistics(
    scope: interrogation.Scope | None = None,
    options: interrogation.StatisticsOptions | None = None,
    columns: interrogation.Columns | None = None,
    granularity: model_tools.Granularity | None = None,
    expected_document_fingerprint: str | None = None,
    expected_model_revision: str | None = None,
    cursor: str | None = None,
    limit: model_tools.PageLimit | None = None,
    run_async: bool | None = None,
) -> dict[str, Any]:
    """Calculate counts, frequencies and compatible numeric summaries over a complete scope or an explicit sample.

    Use next_cursor to continue this tool, or navis_job_status for an accepted job.
    """
    return interrogation.call(STATE, "statistics", **locals())


@mcp.tool(annotations=_read_only("Compare item properties"))
@_guard
def navis_compare_item_properties(
    scope: interrogation.Scope | None = None,
    options: interrogation.ComparisonOptions | None = None,
    columns: interrogation.Columns | None = None,
    granularity: model_tools.Granularity | None = None,
    expected_document_fingerprint: str | None = None,
    expected_model_revision: str | None = None,
    cursor: str | None = None,
    limit: model_tools.PageLimit | None = None,
    run_async: bool | None = None,
) -> dict[str, Any]:
    """Compare the same exact bindings on two or more resolved items. Tolerances apply only to verified compatible values.

    Use next_cursor to continue this tool, or navis_job_status for an accepted job.
    """
    return interrogation.call(STATE, "compare", **locals())


@mcp.tool(annotations=_read_only("Read links"))
@_guard
def navis_get_item_links(
    scope: interrogation.Scope | None = None,
    options: interrogation.LinkOptions | None = None,
    granularity: model_tools.Granularity | None = None,
    expected_document_fingerprint: str | None = None,
    expected_model_revision: str | None = None,
    cursor: str | None = None,
    limit: model_tools.PageLimit | None = None,
    run_async: bool | None = None,
) -> dict[str, Any]:
    """Read native attached links and explicitly mapped reference properties as inert metadata.

    Use next_cursor to continue this tool, or navis_job_status for an accepted job.
    """
    return interrogation.call(STATE, "links", **locals())


@mcp.tool(annotations=_read_only("Read current selection"))
@_guard
def navis_get_selection(
    limit: model_tools.PageLimit = 50,
    cursor: str | None = None,
    project: model_tools.Projection | None = None,
    capture: bool | None = None,
) -> dict[str, Any]:
    """Read explicit nodes from the live selection. Request capture for a restore state ID. Continue with next_cursor while the selection and document match."""
    route = "selection/get"
    body = section.payload({"limit": limit, "cursor": cursor, "project": project, "capture": capture})
    session = STATE.bridge.snapshot()
    STATE.bridge.require(route, since="the selection-reading add-in", session=session)
    return model_tools.dispatch(STATE.bridge, route, body, mutating=False, session=session)


@mcp.tool(annotations=_destructive("Change current selection"))
@_guard
def navis_select_items(
    mode: model_tools.SelectionMode | None = None,
    path_ids: model_tools.PathIds | None = None,
    dry_run: bool = True,
    plan_id: str | None = None,
    expected_document_fingerprint: str = "",
    expected_model_revision: str | None = None,
    result_ref: str | None = None,
    scope: model_tools.Scope | None = None,
    where: model_tools.Where | None = None,
    granularity: model_tools.Granularity | None = None,
    expected_selection_state: str | None = None,
    idempotency_key: str | None = None,
    run_async: bool = False,
) -> dict[str, Any]:
    """Preview changes to live selection using paths, complete results or a scoped query. Select all and invert require explicit scope and granularity. Apply with the preview identifiers and an idempotency key."""
    return model_tools.call_selection(STATE, locals())


@mcp.tool(annotations=_destructive("Expand current selection"))
@_guard
def navis_expand_selection(
    expansion: model_tools.Expansion | None = None,
    dry_run: bool = True,
    plan_id: str | None = None,
    expected_document_fingerprint: str = "",
    expected_selection_state: str | None = None,
    idempotency_key: str | None = None,
    run_async: bool = False,
) -> dict[str, Any]:
    """Preview replacing each selected node with related hierarchy nodes. Unresolved mappings retain their input. Apply using the returned preview identifiers."""
    return model_tools.call_selection(STATE, locals(), mode="expand")


@mcp.tool(annotations=_destructive("Restore previous selection"))
@_guard
def navis_restore_selection(
    state_id: str | None = None,
    dry_run: bool = True,
    plan_id: str | None = None,
    expected_document_fingerprint: str = "",
    expected_selection_state: str | None = None,
    idempotency_key: str | None = None,
    run_async: bool = False,
) -> dict[str, Any]:
    """Preview restoring a captured selection or undoing the latest successful selection change. Apply using the returned preview identifiers."""
    return model_tools.call_selection(STATE, locals(), mode="restore")


@mcp.tool(annotations=_read_only("Read model visibility"))
@_guard
def visibility_get_state(
    path_ids: Annotated[list[visibility.Name], Field(min_length=1, max_length=256)] | None = None,
    capture: bool = False,
    run_async: bool = False,
) -> visibility.StateOutput:
    """Read explicit hidden flags and visibility through ancestors. Capture an optional restore ID scoped to this document and session."""
    return visibility.call(STATE, "get_state", locals())


@mcp.tool(annotations=_destructive("hide items"))
@_guard
def visibility_hide_items(
    targets: visibility.TargetSelector,
    dry_run: bool = True,
    expected_document_fingerprint: str = "",
    plan_id: visibility.Name | None = None,
    idempotency_key: visibility.Name | None = None,
    run_async: bool = False,
) -> visibility.MutationOutput:
    """Hide live model items by path, current selection, or a discovered property filter.

    Apply with dry_run=False and the plan_id and document_fingerprint returned by the preview.
    Set run_async=True for larger models and retrieve the result with navis_job_status.
    """
    return visibility.call(STATE, "hide_items", locals())


@mcp.tool(annotations=_destructive("show items"))
@_guard
def visibility_show_items(
    targets: visibility.TargetSelector,
    dry_run: bool = True,
    expected_document_fingerprint: str = "",
    plan_id: visibility.Name | None = None,
    idempotency_key: visibility.Name | None = None,
    run_async: bool = False,
) -> visibility.MutationOutput:
    """Reveal target items and open hidden ancestors while preserving the effective visibility of unrelated branches.

    Apply with dry_run=False and the plan_id and document_fingerprint returned by the preview.
    Set run_async=True for larger models and retrieve the result with navis_job_status.
    """
    return visibility.call(STATE, "show_items", locals())


@mcp.tool(annotations=_destructive("isolate items"))
@_guard
def visibility_isolate_items(
    targets: visibility.IsolateSelector,
    mode: visibility.Mode = "replace",
    dry_run: bool = True,
    expected_document_fingerprint: str = "",
    plan_id: visibility.Name | None = None,
    idempotency_key: visibility.Name | None = None,
    run_async: bool = False,
    expected_model_revision: visibility.Name | None = None,
) -> visibility.MutationOutput:
    """Keep paths, a complete query result, or current selection visible across all loaded models. Replace can reveal previously hidden targets. Refine retains only visible target geometry.

    Apply with dry_run=False and the plan_id and document_fingerprint returned by the preview.
    Set run_async=True for larger models and retrieve the result with navis_job_status.
    """
    return visibility.call(STATE, "isolate_items", locals())


@mcp.tool(annotations=_destructive("unhide all"))
@_guard
def visibility_unhide_all(
    dry_run: bool = True,
    expected_document_fingerprint: str = "",
    plan_id: visibility.Name | None = None,
    idempotency_key: visibility.Name | None = None,
    run_async: bool = False,
) -> visibility.MutationOutput:
    """Clear all model hidden flags. Use visibility_restore to recover the prior flags.

    Apply with dry_run=False and the plan_id and document_fingerprint returned by the preview.
    Set run_async=True for larger models and retrieve the result with navis_job_status.
    """
    return visibility.call(STATE, "unhide_all", locals())


@mcp.tool(annotations=_destructive("restore"))
@_guard
def visibility_restore(
    state_id: visibility.Name | None = None,
    dry_run: bool = True,
    expected_document_fingerprint: str = "",
    plan_id: visibility.Name | None = None,
    idempotency_key: visibility.Name | None = None,
    run_async: bool = False,
) -> visibility.MutationOutput:
    """Restore a captured visibility state. Omit state_id to undo the most recent visibility change in this document and session.

    Apply with dry_run=False and the plan_id and document_fingerprint returned by the preview.
    Set run_async=True for larger models and retrieve the result with navis_job_status.
    """
    return visibility.call(STATE, "restore", locals())


@mcp.tool(annotations=_destructive("isolate by filter"))
@_guard
def visibility_isolate_by_filter(
    filter: visibility.Filter,
    mode: visibility.Mode = "replace",
    dry_run: bool = True,
    expected_document_fingerprint: str = "",
    plan_id: visibility.Name | None = None,
    idempotency_key: visibility.Name | None = None,
    run_async: bool = False,
) -> visibility.MutationOutput:
    """Preview or isolate items with OR groups of AND criteria. Use internal names or unique display labels from navis_discover's property_catalog. Preview reports resolved internal bindings and match counts by model.

    Apply with dry_run=False and the plan_id and document_fingerprint returned by the preview.
    Set run_async=True for larger models and retrieve the result with navis_job_status.
    """
    return visibility.call(STATE, "isolate_by_filter", locals())


@mcp.tool(annotations=_destructive("isolate by set"))
@_guard
def visibility_isolate_by_set(
    sets: visibility.SetRefs,
    mode: visibility.Mode = "replace",
    dry_run: bool = True,
    expected_document_fingerprint: str = "",
    plan_id: visibility.Name | None = None,
    idempotency_key: visibility.Name | None = None,
    run_async: bool = False,
) -> visibility.MutationOutput:
    """Isolate the union of existing explicit or dynamic search sets. Resolve names using exact folder paths or use GUIDs from navis_list_search_sets.

    Apply with dry_run=False and the plan_id and document_fingerprint returned by the preview.
    Set run_async=True for larger models and retrieve the result with navis_job_status.
    """
    return visibility.call(STATE, "isolate_by_set", locals())


@mcp.tool(annotations=_destructive("isolate clash"))
@_guard
def visibility_isolate_clash(
    clash: visibility.ClashRef,
    mode: visibility.Mode = "replace",
    dry_run: bool = True,
    expected_document_fingerprint: str = "",
    plan_id: visibility.Name | None = None,
    idempotency_key: visibility.Name | None = None,
    run_async: bool = False,
) -> visibility.MutationOutput:
    """Isolate both sides of a clash or all clashes in a group. An exact display name such as Clash 124 must resolve uniquely in the specified test scope.

    Apply with dry_run=False and the plan_id and document_fingerprint returned by the preview.
    Set run_async=True for larger models and retrieve the result with navis_job_status.
    """
    return visibility.call(STATE, "isolate_clash", locals())


@mcp.tool(annotations=_destructive("save viewpoint"))
@_guard
def visibility_save_viewpoint(
    name: visibility.Name,
    folder_path: visibility.FolderPath | None = None,
    dry_run: bool = True,
    expected_document_fingerprint: str = "",
    plan_id: visibility.Name | None = None,
    idempotency_key: visibility.Name | None = None,
    run_async: bool = False,
) -> visibility.MutationOutput:
    """Save the current view with Hide/Required attributes. Reopen the new viewpoint to verify both attributes and restore the working view. The result is an in-document saved item.

    Apply with dry_run=False and the plan_id and document_fingerprint returned by the preview.
    Set run_async=True for larger models and retrieve the result with navis_job_status.
    """
    return visibility.call(STATE, "save_viewpoint", locals())


@mcp.tool(annotations=_read_only("Read the active camera"))
@_guard
def navis_camera_get_state(capture: bool = False) -> visual.CameraStateOutput:
    """Read the active 3D camera in federation-world metres. Optionally keep a restore snapshot for this view."""
    return visual.call(STATE, "camera/get_state", locals())


@mcp.tool(annotations=_additive("Set camera pose"))
@_guard
def navis_camera_set_pose(
    position: visual.Point | None = None,
    orientation: visual.Orientation | None = None,
    projection: visual.Projection | None = None,
    vertical_fov_deg: visual.Positive | None = None,
    ortho_height_m: visual.Positive | None = None,
    focal_point: visual.Point | None = None,
    preserve_framing: bool = True,
    display: visual.Display | None = None,
    expected_camera_state_id: visual.Name | None = None,
    expected_document_fingerprint: str = "",
) -> visual.CameraOutput:
    """Place or orient a 3D camera. Position, look-at target and projection can be set independently. Presets use federation axes."""
    return visual.call(STATE, "camera/set_pose", locals(), write=True)


@mcp.tool(annotations=_additive("Fit the camera to a target"))
@_guard
def navis_camera_fit(
    target: visual.Target,
    orientation: visual.Orientation | None = None,
    margin: visual.Margin = 0.10,
    include_hidden: bool | None = None,
    bounds_mode: Literal["unclipped", "section_intersection"] = "unclipped",
    expected_camera_state_id: visual.Name | None = None,
    expected_document_fingerprint: str = "",
    run_async: bool = False,
) -> visual.CameraOutput:
    """Frame live bounds with a per-edge margin. Use selection, a saved set, a complete result, a clash or world bounds."""
    return visual.call(STATE, "camera/fit", locals(), write=True)


@mcp.tool(annotations=_additive("Translate, pan or zoom the camera"))
@_guard
def navis_camera_move(
    motion: visual.Motion, expected_camera_state_id: visual.Name | None = None,
    expected_document_fingerprint: str = "",
) -> visual.CameraOutput:
    """Move in federation or camera axes, pan parallel to the image plane, or magnify by a positive zoom factor."""
    return visual.call(STATE, "camera/move", locals(), write=True)


@mcp.tool(annotations=_additive("Orbit around a camera pivot"))
@_guard
def navis_camera_orbit(
    pivot: visual.Target | Literal["focal_point"],
    azimuth_deg: visual.FiniteFloat = 0,
    elevation_deg: visual.FiniteFloat = 0,
    mode: Literal["world_up", "free"] = "world_up",
    world_up: visual.Vec3 | None = None,
    expected_camera_state_id: visual.Name | None = None,
    expected_document_fingerprint: str = "",
) -> visual.CameraOutput:
    """Rotate around live target bounds or the current focal point at a fixed distance. Angles are in degrees."""
    return visual.call(STATE, "camera/orbit", locals(), write=True)


@mcp.tool(annotations=_additive("Restore a camera state"))
@_guard
def navis_camera_restore(
    previous: bool = False, snapshot_id: visual.Name | None = None,
    expected_camera_state_id: visual.Name | None = None, expected_document_fingerprint: str = "",
) -> visual.CameraOutput:
    """Restore the previous MCP camera or a captured snapshot in the current active view."""
    return visual.call(STATE, "camera/restore", locals(), write=True)


@mcp.tool(annotations=_read_only("List native saved viewpoints"))
@_guard
def navis_viewpoint_list(
    folder: visual.ViewpointRef | None = None, recursive: bool = False,
    name_contains: visual.Name | None = None, types: list[visual.ViewpointType] | None = None,
    limit: visual.PageLimit = 50, cursor: visual.Name | None = None,
) -> visual.ViewpointListOutput:
    """List native saved items under a folder, including item types, references and the current saved association."""
    return visual.call(STATE, "viewpoint/list", locals())


@mcp.tool(annotations=_read_only("Read a saved viewpoint"))
@_guard
def navis_viewpoint_get(ref: visual.ViewpointRef, include_comments: bool = False) -> visual.ViewpointGetOutput:
    """Read the saved viewpoint camera, metadata and native visibility and appearance flags. Resolve by GUID or qualified reference."""
    return visual.call(STATE, "viewpoint/get", locals())


@mcp.tool(annotations=_additive("Create native camera viewpoints", idempotent=True))
@_guard
def navis_viewpoint_create(
    specs: Annotated[list[visual.ViewpointSpec], Field(min_length=1, max_length=32)] | None = None,
    dry_run: bool = True, plan_id: visual.Name | None = None, idempotency_key: visual.Name | None = None,
    expected_document_fingerprint: str = "",
) -> visibility.MutationOutput:
    """Preview camera viewpoint creation from the current camera, a detached pose, a fit target or a native clash camera. Apply the preview by plan ID."""
    return visual.call(STATE, "viewpoint/create", locals(), write=True, planned=True)


@mcp.tool(annotations=_additive("Apply a saved viewpoint camera"))
@_guard
def navis_viewpoint_activate(
    ref: visual.ViewpointRef | None = None, mode: Literal["camera", "selective", "full"] = "camera", preserve_working: bool = True,
    expected_document_fingerprint: str = "",
    components: list[visual.ViewpointComponent] | None = None, dry_run: bool = True,
    plan_id: visual.Name | None = None, idempotency_key: visual.Name | None = None,
) -> visual.CameraOutput | visibility.MutationOutput:
    """Apply the saved camera immediately, or preview selective activation of supported native viewpoint attributes."""
    if mode == "camera" and components is None and plan_id is None:
        if ref is None:
            return engineering_results.invalid("Select an existing saved viewpoint.")
        return visual.call(STATE, "viewpoint/activate", {"ref": ref, "mode": "camera", "preserve_working": preserve_working,
                           "expected_document_fingerprint": expected_document_fingerprint}, write=True)
    if dry_run and (ref is None or (mode != "full" and not components) or mode == "full" and components):
        return engineering_results.invalid("Preview with a viewpoint and either full mode or explicit components.")
    if not dry_run and (ref is not None or components):
        return engineering_results.invalid("Apply with only the preview plan ID and document guards.")
    request = None if not dry_run else {"ref": ref.model_dump(mode="json", exclude_none=True), "full": True} if mode == "full" else {
        "ref": ref.model_dump(mode="json", exclude_none=True), "components": components,
    }
    return visual.call(STATE, "viewpoint/activate_components", {"request": request, "dry_run": dry_run, "plan_id": plan_id,
                       "idempotency_key": idempotency_key, "expected_document_fingerprint": expected_document_fingerprint},
                       write=True, planned=True)


@mcp.tool(annotations=_destructive("Update a saved viewpoint", idempotent=True))
@_guard
def navis_viewpoint_update(
    request: visual.ViewpointUpdate | None = None, dry_run: bool = True,
    plan_id: visual.Name | None = None, idempotency_key: visual.Name | None = None,
    expected_document_fingerprint: str = "",
) -> visibility.MutationOutput:
    """Preview a selective update from the current view or a supplied camera. Verify saved viewpoint identity and review data."""
    return visual.call(STATE, "viewpoint/update", locals(), write=True, planned=True)


@mcp.tool(annotations=_destructive("Organize native saved viewpoints", idempotent=True))
@_guard
def navis_viewpoint_organize(
    operations: Annotated[list[visual.ViewpointOrganization], Field(min_length=1, max_length=1)] | None = None,
    dry_run: bool = True, plan_id: visual.Name | None = None, idempotency_key: visual.Name | None = None,
    expected_document_fingerprint: str = "",
) -> visibility.MutationOutput:
    """Preview one native folder creation, rename, move, reorder or delete. Recursive deletion requires explicit scope in the preview."""
    return visual.call(STATE, "viewpoint/organize", locals(), write=True, planned=True)


@mcp.tool(annotations=_destructive("Transfer portable saved viewpoints"))
@_guard
def navis_viewpoint_transfer(
    request: visual.ViewpointTransfer | None = None, dry_run: bool = True, plan_id: visual.Name | None = None,
    idempotency_key: visual.Name | None = None, expected_document_fingerprint: str = "",
) -> dict[str, Any]:
    """Export a camera and metadata manifest or preview importing its cameras into an aligned federation. Apply an import with the returned plan ID."""
    if isinstance(request, visual.ExportViewpoints):
        return viewpoint_exchange.export(STATE, request)
    values = {"dry_run": dry_run, "plan_id": plan_id, "idempotency_key": idempotency_key,
              "expected_document_fingerprint": expected_document_fingerprint}
    if dry_run:
        if not isinstance(request, visual.ImportViewpoints):
            return {"error": "invalid_arguments", "detail": "Select a NavisCoord viewpoint manifest to preview."}
        specs, skipped, fidelity = viewpoint_exchange.import_specs(request)
        result = visual.call(STATE, "viewpoint/create", {**values, "specs": specs}, write=True, planned=True)
        result["imported_attributes"] = ["camera", "viewpoint_parent_folders"]
        result["non_camera_entries"] = skipped
        result["transfer_fidelity"] = viewpoint_exchange.transfer_fidelity(result.get("plan_id"), fidelity)
        return result
    if request is not None:
        return {"error": "invalid_arguments", "detail": "Apply the approved import using only its plan ID and document guard."}
    result = visual.call(STATE, "viewpoint/create", values, write=True, planned=True)
    result["imported_attributes"] = ["camera", "viewpoint_parent_folders"] if result.get("status") == "completed" else []
    result["transfer_fidelity"] = viewpoint_exchange.transfer_fidelity(plan_id)
    return result


@mcp.tool(annotations=_read_only("Inspect live geometry appearance"))
@_guard
def navis_appearance_get_state(
    target: visual.ItemTarget, limit: visual.PageLimit = 50, cursor: visual.Name | None = None,
) -> dict[str, Any]:
    """Read original, permanent and active geometry materials. Transparency is the fourth component, from zero to one."""
    return visual.call(STATE, "appearance/get_state", locals())


@mcp.tool(annotations=_destructive("Apply scoped appearance rules", idempotent=True))
@_guard
def navis_appearance_apply(
    rules: Annotated[list[visual.AppearanceRule], Field(min_length=1, max_length=64)] | None = None,
    profile_id: appearance_profiles.ProfileId | None = None,
    dry_run: bool = True, plan_id: visual.Name | None = None, idempotency_key: visual.Name | None = None,
    expected_document_fingerprint: str = "", run_async: bool = False,
) -> visibility.MutationOutput:
    """Preview permanent appearance rules or reevaluate a saved profile. Higher priority wins per channel and later rules win ties."""
    values = dict(locals())
    del values["profile_id"]
    if profile_id is not None:
        if rules is not None or not dry_run:
            return {"error": "invalid_arguments", "detail": "Use a profile ID by itself for preview. Apply only the returned plan."}
        profile = appearance_profiles.STORE.read(profile_id)
        values["rules"] = profile.rules
    result = visual.call(STATE, "appearance/apply", values, write=True, planned=True)
    if profile_id is not None:
        result["appearance_profile_id"] = profile.profile_id
        result["appearance_profile_revision"] = profile.revision
    return result


@mcp.tool(annotations=_destructive("Reset or restore scoped appearance", idempotent=True))
@_guard
def navis_appearance_reset(
    request: visual.ResetRequest | None = None, confirm_global: bool | None = None, dry_run: bool = True,
    plan_id: visual.Name | None = None, idempotency_key: visual.Name | None = None,
    expected_document_fingerprint: str = "", run_async: bool = False,
) -> visibility.MutationOutput:
    """Preview clearing selected permanent materials or restoring an appearance operation. Confirm a federation-wide reset in both calls."""
    return visual.call(STATE, "appearance/reset_scoped", locals(), write=True, planned=True)


@mcp.tool(annotations=_read_only("List local appearance profiles"))
@_guard
def navis_appearance_profile_list(
    profile_id: appearance_profiles.ProfileId | None = None, offset: Annotated[int, Field(ge=0)] = 0,
    limit: visual.PageLimit = 50,
) -> dict[str, Any]:
    """List stored rule profiles or inspect a profile's current rules and revision."""
    return appearance_profiles.STORE.catalog(profile_id, offset, limit)


@mcp.tool(annotations=_destructive("Manage local appearance profiles"))
@_guard
def navis_appearance_profile_manage(
    request: appearance_profiles.Request | None = None, dry_run: bool = True, plan_id: visual.Name | None = None,
) -> dict[str, Any]:
    """Preview create, update, duplicate, delete, import or export of an independent appearance rule profile. Apply with the plan ID."""
    return appearance_profiles.STORE.manage(request, dry_run, plan_id)


@mcp.tool(annotations=_read_only("Capture a working visual state"))
@_guard
def navis_visual_capture(
    components: list[Literal["camera", "clipping", "selection", "active_viewpoint", "visibility", "appearance"]] | None = None,
    run_async: bool = False,
    appearance_target: visual.ItemTarget | None = None,
) -> visual.CheckpointOutput:
    """Capture the working view. Supply an explicit appearance target to capture scoped effective permanent materials."""
    return visual.call(STATE, "visual_state/capture", locals())


@mcp.tool(annotations=_destructive("Restore a working visual state", idempotent=True))
@_guard
def navis_visual_restore(
    snapshot_id: visual.Name | None = None,
    components: list[Literal["camera", "clipping", "selection", "visibility", "appearance", "active_viewpoint"]] | None = None,
    dry_run: bool = True, plan_id: visual.Name | None = None, idempotency_key: visual.Name | None = None,
    expected_document_fingerprint: str = "",
    run_async: bool = False,
) -> visibility.MutationOutput:
    """Preview restoration of a working view checkpoint. Apply by plan ID. Conflicting manual changes require a new inspection."""
    return visual.call(STATE, "visual_state/restore", locals(), write=True, planned=True)


@mcp.tool(annotations=_read_only("Get state"))
@_guard
def navis_section_get_state() -> section.StateOutput:
    """Return the active Navisworks view’s live clipping state and a session-scoped restore ID."""
    return section.call(STATE, "get_state", locals())


@mcp.tool(annotations=_destructive("Set enabled"))
@_guard
def navis_section_set_enabled(
    enabled: bool,
    dry_run: bool = True,
    expected_document_fingerprint: str = '',
    expected_state_id: section.Name | None = None,
    idempotency_key: section.Name | None = None,
) -> section.MutationOutput:
    """Temporarily disable sectioning or enable its stored plane or box configuration."""
    return section.call(STATE, "set_enabled", locals(), write=True)


@mcp.tool(annotations=_destructive("Set planes"))
@_guard
def navis_section_set_planes(
    planes: Annotated[list[section.Plane | section.PlanePatch], Field(min_length=1, max_length=6)],
    mode: Literal['replace', 'patch'] = 'replace',
    dry_run: bool = True,
    expected_document_fingerprint: str = '',
    expected_state_id: section.Name | None = None,
    idempotency_key: section.Name | None = None,
) -> section.MutationOutput:
    """Replace clipping planes or patch individual slots. Define each plane with a world point in metres, direction and retained side."""
    return section.call(STATE, "set_planes", locals(), write=True)


@mcp.tool(annotations=_destructive("Set box"))
@_guard
def navis_section_set_box(
    bounds: section.Bounds | None = None,
    center: section.Vec3 | None = None,
    dimensions: section.Dimensions | None = None,
    orientation: section.Orientation | None = None,
    dry_run: bool = True,
    expected_document_fingerprint: str = '',
    expected_state_id: section.Name | None = None,
    idempotency_key: section.Name | None = None,
) -> section.MutationOutput:
    """Clip to a box defined by min and max coordinates or by center and full dimensions in metres. Supply an axis and angle in degrees for a rotated box."""
    return section.call(STATE, "set_box", locals(), write=True)


@mcp.tool(annotations=_destructive("Transform"))
@_guard
def navis_section_transform(
    target: Literal['box'] | Annotated[list[section.Slot], Field(min_length=1, max_length=6)],
    operation: section.Transform,
    dry_run: bool = True,
    expected_document_fingerprint: str = '',
    expected_state_id: section.Name | None = None,
    idempotency_key: section.Name | None = None,
) -> section.MutationOutput:
    """Move, rotate, resize or flip existing sectioning. Pass two opposing slots to move a slice without changing its thickness."""
    return section.call(STATE, "transform", locals(), write=True)


@mcp.tool(annotations=_destructive("Clear"))
@_guard
def navis_section_clear(
    dry_run: bool = True,
    expected_document_fingerprint: str = '',
    expected_state_id: section.Name | None = None,
    idempotency_key: section.Name | None = None,
) -> section.MutationOutput:
    """Reset the active view to an unclipped state. Use set_enabled to temporarily disable clipping and keep the configuration."""
    return section.call(STATE, "clear", locals(), write=True)


@mcp.tool(annotations=_destructive("Restore"))
@_guard
def navis_section_restore(
    state_id: section.Name,
    dry_run: bool = True,
    expected_document_fingerprint: str = '',
    expected_state_id: section.Name | None = None,
    idempotency_key: section.Name | None = None,
) -> section.MutationOutput:
    """Apply a previously captured clipping state from the same document, view and bridge session."""
    return section.call(STATE, "restore", locals(), write=True)


@mcp.tool(annotations=_destructive("Around items"))
@_guard
def navis_section_around_items(
    current_selection: Literal[True] | None = None,
    path_ids: Annotated[list[section.Name], Field(min_length=1)] | None = None,
    set_guid: section.Name | None = None,
    padding_m: section.Nonnegative = 0,
    axis_padding_m: section.Padding | None = None,
    orientation: section.Orientation | None = None,
    dry_run: bool = True,
    expected_document_fingerprint: str = '',
    expected_state_id: section.Name | None = None,
    idempotency_key: section.Name | None = None,
    expected_model_revision: section.Name | None = None,
    result_ref: section.Name | None = None,
) -> section.MutationOutput:
    """Fit a context box around the current selection, occurrence paths, a saved set, or a complete query result. Padding is in metres."""
    return section.call(STATE, "around_items", locals(), write=True)


@mcp.tool(annotations=_destructive("Around clash"))
@_guard
def navis_section_around_clash(
    clash_guid: section.Name,
    test_guid: section.Name | None = None,
    scope: Literal['location', 'elements'] = 'location',
    padding_m: section.Nonnegative | None = None,
    dimensions: section.Dimensions | None = None,
    dry_run: bool = True,
    expected_document_fingerprint: str = '',
    expected_state_id: section.Name | None = None,
    idempotency_key: section.Name | None = None,
) -> section.MutationOutput:
    """Clip around an existing clash or clash group by GUID. Location scope uses actual clash centers and defaults to one metre of padding."""
    return section.call(STATE, "around_clash", locals(), write=True)


@mcp.tool(annotations=_destructive("Slice"))
@_guard
def navis_section_slice(
    thickness_m: section.Positive,
    center: section.Vec3 | None = None,
    elevation_m: FiniteFloat | None = None,
    direction: section.Direction = 'up',
    keep_existing: bool = False,
    dry_run: bool = True,
    expected_document_fingerprint: str = '',
    expected_state_id: section.Name | None = None,
    idempotency_key: section.Name | None = None,
) -> section.MutationOutput:
    """Keep a band of the specified thickness centered at a world point or elevation. Opt in to keeping compatible clipping planes."""
    return section.call(STATE, "slice", locals(), write=True)


@mcp.tool(annotations=_read_only("List references"))
@_guard
def navis_section_list_references() -> section.ReferencesOutput:
    """List current grid systems, actual building levels, line labels, and source models. Use the returned IDs to disambiguate names."""
    return section.call(STATE, "list_references", locals())


@mcp.tool(annotations=_destructive("At level"))
@_guard
def navis_section_at_level(
    level: section.Name,
    grid_system: section.Name | None = None,
    source_model_index: section.ModelIndex | None = None,
    type: Literal['cut', 'floor_slice'] = 'cut',
    offset_m: FiniteFloat | None = None,
    retained_side: section.Side | None = None,
    lower_offset_m: FiniteFloat | None = None,
    upper_offset_m: FiniteFloat | None = None,
    upper_level: section.Name | None = None,
    dry_run: bool = True,
    expected_document_fingerprint: str = '',
    expected_state_id: section.Name | None = None,
    idempotency_key: section.Name | None = None,
) -> section.MutationOutput:
    """Cut at a verified level or isolate a floor using measured level boundaries. Offsets are measured in metres along system up."""
    return section.call(STATE, "at_level", locals(), write=True)


@mcp.tool(annotations=_destructive("At grid"))
@_guard
def navis_section_at_grid(
    line: section.Name,
    grid_system: section.Name | None = None,
    source_model_index: section.ModelIndex | None = None,
    retained_side: section.Side | None = None,
    offset_m: FiniteFloat = 0,
    thickness_m: section.Positive | None = None,
    dry_run: bool = True,
    expected_document_fingerprint: str = '',
    expected_state_id: section.Name | None = None,
    idempotency_key: section.Name | None = None,
) -> section.MutationOutput:
    """Cut along a verified straight grid line, or use a thickness to retain a band along it. Requires reliable source geometry."""
    return section.call(STATE, "at_grid", locals(), write=True)


@mcp.tool(annotations=_read_only("Query items"))
@_guard
def navis_section_query_items(
    relation: section.Relation | None = None,
    model_indices: list[section.ModelIndex] | None = None,
    properties: list[section.PropertyFilter] | None = None,
    exclude_hidden: bool = True,
    cursor: section.Name | None = None,
    limit: Annotated[int, Field(ge=1, le=200)] = 50,
    scope: model_tools.Scope | None = None,
    where: model_tools.Where | None = None,
    granularity: model_tools.Granularity | None = None,
    case_sensitive: bool | None = None,
    expected_document_fingerprint: str = "",
    expected_model_revision: section.Name | None = None,
) -> section.QueryOutput:
    """Find bounding-box candidates relative to the active section. Read the first page with navis_job_status, then use its cursor for subsequent pages."""
    return section.query(STATE, locals())


@mcp.tool(annotations=_additive("Save viewpoint"))
@_guard
def navis_section_save_viewpoint(
    name: section.Name,
    folder_path: list[section.Name] | None = None,
    dry_run: bool = True,
    expected_document_fingerprint: str = '',
    expected_state_id: section.Name | None = None,
    idempotency_key: section.Name | None = None,
) -> section.ViewpointOutput:
    """Create a new in-document viewpoint from the active section and camera. Supply an existing folder path or save at the root."""
    return section.call(STATE, "save_viewpoint", locals(), write=True)


@mcp.tool(annotations=_additive("Capture image"))
@_guard
def navis_section_capture_image(
    image_width: Annotated[int, Field(ge=160, le=2400)] = 900,
    image_height: Annotated[int, Field(ge=120, le=1800)] = 600,
    file_name: section.Name | None = None,
    expected_state_id: section.Name | None = None,
) -> section.ImageOutput:
    """Render the active section into a PNG in the approved exports directory and return its local path."""
    return section.capture(STATE, locals())


@mcp.tool(annotations=_destructive("Imagen de una interferencia"))
@_guard
def navis_clash_image(
    issue_id: str = "",
    clash_guid: str = "",
    save_to: str = "",
    camera_mode: str | None = None,
    margin_percent: float | None = None,
    min_distance: float | None = None,
    max_distance: float | None = None,
    image_width: int | None = None,
    image_height: int | None = None,
    background_color: str | None = None,
    hide_unrelated_geometry: bool | None = None,
    colorize_by_discipline: bool | None = None,
    show_clash_marker: bool | None = None,
    show_level: bool | None = None,
    show_grid: bool | None = None,
    render_quality: str | None = None,
    min_screen_fraction: float | None = None,
    min_pixel_fraction: float | None = None,
    max_attempts: int | None = None,
    keep_rejected: bool | None = None,
    overwrite: bool = False,
) -> dict[str, Any]:
    """Renderiza UNA interferencia y dice si la imagen sirve.

    Para afinar el encuadre antes de gastar veinticinco renders en un PDF, y
    para comprobar una que salió mal. Devuelve las métricas completas —qué
    cámara se usó, qué fracción de la pantalla ocupa cada elemento, cuántos
    píxeles de cada color se contaron, qué intentos hubo y por qué— sin meter
    la imagen en la conversación.

    Con `save_to` escribe el PNG (dentro de las rutas autorizadas); sin él solo
    informa. La imagen nunca se devuelve en base64 al modelo: son cientos de
    kilobytes que no aportan nada a la decisión.

    Para inspeccionar por qué se descartó una imagen, `keep_rejected=True`
    guarda igualmente el mejor intento: mirar el encuadre rechazado es lo único
    que distingue «el muro tapaba el tubo» de «el control se pasó de estricto».
    """
    from .imaging import capture
    from .paths import policy as path_policy

    result = STATE.require_fresh_result()

    issue = None
    if issue_id:
        issue = STATE.issue(issue_id)
        guid = issue.image_clash_id()
    elif clash_guid:
        guid = clash_guid
    else:
        raise ValueError("Indica 'issue_id' o 'clash_guid'.")
    if not guid:
        raise ValueError(f"El problema {issue_id} no tiene ningún cruce que fotografiar.")

    options = _image_options({
        "camera_mode": camera_mode,
        "margin_percent": margin_percent,
        "min_distance": min_distance,
        "max_distance": max_distance,
        "image_width": image_width,
        "image_height": image_height,
        "background_color": background_color,
        "hide_unrelated_geometry": hide_unrelated_geometry,
        "colorize_by_discipline": colorize_by_discipline,
        "show_clash_marker": show_clash_marker,
        "show_level": show_level,
        "show_grid": show_grid,
        "render_quality": render_quality,
        "min_screen_fraction": min_screen_fraction,
        "min_pixel_fraction": min_pixel_fraction,
        "max_attempts": max_attempts,
        "keep_rejected": keep_rejected,
    })

    def fetch(target: str, payload: dict[str, Any]) -> dict[str, Any]:
        return STATE.bridge.clash_image(target, options=payload)

    shot = capture(
        fetch,
        guid,
        options,
        discipline_a=issue.discipline_a if issue else "",
        discipline_b=issue.discipline_b if issue else "",
        responsible=issue.responsible if issue else "",
        caption=_caption(issue) if issue else guid[:8],
    )

    payload = shot.to_json()
    payload["issue_id"] = issue.issue_id if issue else ""
    payload["document_title"] = STATE.export.document_title if STATE.export else ""

    if save_to and shot.png:
        authorised = path_policy().resolve_file(save_to, overwrite=overwrite)
        with authorised.staged_write() as staging:
            staging.write_bytes(shot.png)
        payload["path"] = str(authorised.path)
        payload["allowed_root"] = str(authorised.root)
    elif save_to:
        payload["path"] = ""
        payload["detail"] = "No se escribió nada: no hubo imagen que guardar."

    # `result` is read to enforce the freshness guard; naming it here keeps
    # that intent visible rather than looking like an unused local.
    payload["analysis_profile"] = result.profile_name
    return payload


# ------------------------------------------------------------ write-back


@mcp.tool(annotations=_additive("Escribir los problemas como grupos de clash", idempotent=True))
@_guard
def navis_apply_groups(
    limit: int = 30,
    dry_run: bool = True,
    expected_document_fingerprint: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Escribe los problemas calculados como grupos de clash en Navisworks.

    Es lo que hace que el análisis aterrice en el .nwf que el equipo abre, en
    vez de quedarse en un reporte aparte. Los nombres llevan prioridad y
    responsable para que la lista sea legible dentro de Clash Detective.

    Idempotente: el complemento reutiliza un grupo que ya exista con el mismo
    nombre en lugar de duplicarlo, y `idempotency_key` hace que un reintento
    devuelva el resultado original sin volver a tocar el documento.
    """
    fingerprint = STATE.require_mutable(expected_document_fingerprint)
    result = STATE.require_fresh_result()
    groups = []
    for issue in result.execution_issues(limit):
        pair = "×".join(d for d in issue.discipline_pair if d)
        groups.append(
            {
                "name": f"[{issue.priority.upper()}] {issue.issue_id} {pair} → {issue.responsible}",
                "clash_guids": issue.clash_ids,
            }
        )
    payload = STATE.bridge.apply_groups(
        groups, dry_run, fingerprint=fingerprint, idempotency_key=idempotency_key
    )
    payload.setdefault("document_fingerprint_before", fingerprint)
    return payload


@mcp.tool(annotations=_destructive("Marcar el estado de los cruces", idempotent=True))
@_guard
def navis_set_status(
    issue_ids: list[str],
    status: str = "Reviewed",
    dry_run: bool = True,
    expected_document_fingerprint: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Marca los cruces de esos problemas con un estado (New/Active/Reviewed/Approved/Resolved)."""
    fingerprint = STATE.require_mutable(expected_document_fingerprint)
    STATE.require_fresh_result()
    guids: list[str] = []
    for issue_id in issue_ids:
        guids.extend(STATE.issue(issue_id).clash_ids)
    payload = STATE.bridge.set_status(
        guids, status, dry_run, fingerprint=fingerprint, idempotency_key=idempotency_key
    )
    payload.setdefault("document_fingerprint_before", fingerprint)
    return payload


@mcp.tool(annotations=_additive("Guardar un viewpoint por problema", idempotent=True))
@_guard
def navis_save_viewpoints(
    limit: int = 20,
    dry_run: bool = True,
    expected_document_fingerprint: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Guarda un viewpoint por problema, para recorrerlos dentro de Navisworks."""
    fingerprint = STATE.require_mutable(expected_document_fingerprint)
    result = STATE.require_fresh_result()
    viewpoints = []
    for issue in result.execution_issues(limit):
        if not issue.clash_ids:
            continue
        viewpoints.append(
            {
                "clash_guid": issue.representative_clash_id or issue.clash_ids[0],
                "name": f"{issue.issue_id} [{issue.priority}] {issue.responsible}",
            }
        )
    payload = STATE.bridge.save_viewpoints(
        viewpoints, dry_run, fingerprint=fingerprint, idempotency_key=idempotency_key
    )
    payload.setdefault("document_fingerprint_before", fingerprint)
    return payload


@mcp.tool(annotations=_destructive("Colorear elementos del modelo"))
@_guard
def navis_color_items(
    color: str,
    use_current_selection: bool = False,
    path_ids: list[str] | None = None,
    item_name: str | None = None,
    dry_run: bool = True,
    expected_document_fingerprint: str = "",
    idempotency_key: str = "",
    expected_model_revision: section.Name | None = None,
    result_ref: section.Name | None = None,
) -> dict[str, Any]:
    """Aplica un color #RRGGBB a elementos del documento abierto, sin guardarlo.

    Indica exactamente un selector entre use_current_selection=true, path_ids
    o item_name. El nombre es el del árbol del modelo y debe coincidir completo
    sin distinguir mayúsculas. Si hay varios candidatos, elige por path_ids.
    Para colorear por nombre o selección, previsualiza primero y usa los
    path_ids devueltos junto con document_fingerprint_before al aplicar con
    dry_run=false. Un grupo incluye su geometría descendiente. Reutiliza una
    idempotency_key solo para reintentar la misma aplicación.
    """
    args = Arguments()
    use_current_selection = args.flag("use_current_selection", use_current_selection)
    dry_run = args.flag("dry_run", dry_run)
    paths = args.id_list("path_ids", path_ids, required=path_ids is not None)
    name = args.text("item_name", item_name, required=item_name is not None).strip()
    key = args.text("idempotency_key", idempotency_key).strip()
    args.raise_if_invalid()

    if (not isinstance(color, str) or len(color) != 7 or color[0] != "#"
            or any(char not in "0123456789abcdefABCDEF" for char in color[1:])):
        raise ArgumentError([{"parameter": "color", "detail": "debe usar el formato #RRGGBB"}])
    if sum((use_current_selection, bool(paths), bool(name), bool(result_ref))) != 1:
        raise ArgumentError([{
            "parameter": "target",
            "detail": "indica exactamente uno de use_current_selection, path_ids, item_name o result_ref",
        }])

    fingerprint = STATE.require_mutable(expected_document_fingerprint)
    return STATE.bridge.color_items(
        color.upper(), use_current_selection=use_current_selection, path_ids=paths,
        item_name=name, dry_run=dry_run, fingerprint=fingerprint, idempotency_key=key,
        **({"expected_model_revision": expected_model_revision} if expected_model_revision is not None else {}),
        **({"result_ref": result_ref} if result_ref is not None else {}),
    )


@mcp.tool(annotations=_destructive("Colorear el modelo por prioridad"))
@_guard
def navis_color_by_priority(limit: int = 50, expected_document_fingerprint: str = "") -> dict[str, Any]:
    """Colorea en el modelo los elementos de los problemas más graves.

    Rojo crítico, naranja alto, amarillo medio. Colorea el lado que DEBE
    MOVERSE, que es el que alguien tiene que encontrar.

    Qué lado es se resuelve por la disciplina del propio elemento, no
    comparando el responsable contra la pareja ordenada de disciplinas: esa
    inferencia acertaba aproximadamente la mitad de las veces y pintaba la
    estructura inamovible en rojo mientras el tubo que había que correr
    quedaba gris.
    """
    args = Arguments()
    limit = args.count("limit", limit, minimum=1, maximum=100000)
    args.raise_if_invalid()

    fingerprint = STATE.require_mutable(expected_document_fingerprint)
    result = STATE.require_fresh_result()
    palette = {"critical": (220, 30, 30), "high": (240, 130, 20), "medium": (230, 210, 40)}
    buckets: dict[str, list[str]] = {}
    unresolved: list[str] = []
    skipped: Counter[str] = Counter()

    for issue in result.execution_issues(limit):
        if issue.priority not in palette:
            skipped[issue.priority] += 1
            continue
        movable = issue.movable_elements()
        if not issue.elements_of(issue.responsible):
            # Both sides are the same trade, or an override retagged them:
            # everything involved gets coloured, and the issue is named so
            # nobody reads the colour as "this side must move".
            unresolved.append(issue.issue_id)
        buckets.setdefault(issue.priority, []).extend(movable)

    applied = []
    for priority, paths in buckets.items():
        unique = sorted(set(paths))
        if not unique:
            continue
        applied.append({priority: STATE.bridge.color(unique, palette[priority])})

    payload: dict[str, Any] = {
        "applied": applied,
        "document_fingerprint": fingerprint,
        "coloured": "el lado responsable de moverse",
    }
    if skipped:
        payload["skipped_by_priority"] = dict(skipped.most_common())
    if not applied:
        # An empty `applied` used to be the entire answer, which reads as a
        # failure when it is usually the opposite: nothing reached medium.
        # The operator stares at an uncoloured model with nothing to explain
        # it, so say which bucket everything fell into.
        detail = ", ".join(f"{n} {band}" for band, n in skipped.most_common())
        payload["note"] = (
            "No se coloreó nada: la paleta solo cubre crítico, alto y medio"
            + (f", y los problemas quedaron en {detail}." if detail else " y no hubo problemas.")
            + " Baja las bandas de prioridad en el perfil si querías verlos."
        )
    if unresolved:
        payload["ambiguous_issues"] = unresolved
        ambiguous = (
            f"En {len(unresolved)} problemas el responsable no se pudo localizar en un solo lado "
            "(misma disciplina en ambos, o retagueado por override): se colorearon TODOS sus "
            "elementos en vez de adivinar la mitad."
        )
        # Both conditions can hold at once; the second note must not erase the
        # first, or the caller loses half the explanation.
        prior = payload.get("note")
        payload["note"] = f"{prior} {ambiguous}" if prior else ambiguous
    return payload


@mcp.tool(annotations=_destructive("Quitar los colores aplicados"))
@_guard
def navis_reset_appearance(expected_document_fingerprint: str = "") -> dict[str, Any]:
    """The legacy empty reset is disabled. Select a scope with navis_appearance_reset."""
    return {"error": "missing_argument", "status": "failed",
            "detail": "Use navis_appearance_reset to preview a scoped appearance reset."}


# --------------------------------------------------------- flujo operativo


def _workflow(step: str, run_async: bool, payload: dict[str, Any]) -> dict[str, Any]:
    """Runs a ribbon step, synchronously or as a job.

    The same route either way: `job/submit` wraps it so the HTTP connection
    is not held open for the minutes a real federation takes, and the caller
    polls `navis_job_status` instead of watching a socket time out.
    """
    route = f"workflow/{step}"
    STATE.bridge.require(route)

    # Checked BEFORE running, not mentioned afterwards. After a Navisworks
    # restart the add-in comes back on its own on-disk default while this
    # server still holds the profile the operator loaded, and the step would
    # apply one set of criteria while the report cited the other's checksum.
    if step in _PROFILE_STEPS:
        verdict = _ensure_profile_sync()
        if not verdict.may_run:
            return verdict.to_json()

    if run_async:
        return STATE.bridge.submit_job(route, payload)
    result = STATE.bridge.call(route, payload)
    if step in _PROFILE_STEPS and verdict.resynced:
        result["profile_resynced"] = verdict.to_json()
    return result


# The ribbon steps whose behaviour is decided by the profile. Audit and run
# read the document and the tests; they have no criteria to disagree about.
_PROFILE_STEPS = frozenset({"configure", "rules", "group_levels"})


def _ensure_profile_sync() -> SyncVerdict:
    """Reconciles the two ends before a profile-dependent step."""
    return ensure_profile_in_sync(
        server_checksum=STATE.profile_id,
        canonical=canonical_text(STATE.profile.raw),
        read_addin=STATE.bridge.profile_info,
        push=STATE.bridge.profile_load,
        active_job=_active_job_id,
    )


def _active_job_id() -> str:
    """The add-in's in-flight job, or empty. Never raises."""
    try:
        jobs = STATE.bridge.call("job/list")
    except Exception:  # noqa: BLE001 - an unreachable bridge is not a job
        return ""
    return str(jobs.get("active") or "")


@mcp.tool(annotations=_read_only("Paso 0 — auditar los modelos anexados"))
@_guard
def navis_audit_models(run_async: bool = False, project_id: quality.Key | None = None,
                       submission_revision: quality.Key | None = None) -> dict[str, Any]:
    """Paso 0 — audita los modelos anexados ANTES de coordinar.

    Comprueba co-ubicación por caja envolvente (un modelo publicado sin las
    coordenadas compartidas correctas queda a kilómetros y TODOS sus tests dan
    cero: el falso verde más peligroso de la coordinación), la nomenclatura
    BEP, y la pureza de cada vista de coordinación — muros dentro del modelo
    eléctrico delatan una plantilla de vista sin filtrar en el Revit de origen.

    No modifica nada.
    """
    if project_id is None and submission_revision is None:
        return _workflow("audit_models", run_async, {})
    session, capture = quality.observation_target(STATE, project_id, submission_revision)
    bridge = STATE.bridge
    route = "workflow/audit_models"
    bridge.require(route, session=session)

    def work(check):
        if not run_async:
            result = bridge.call(route, {}, session=session, mutating=False)
        else:
            from time import sleep

            job = bridge.submit_job(route, {}, target_id=session.target_id, session=session)
            if "error" in job:
                return job
            while True:
                try:
                    check("Collecting federation audit evidence")
                except engineering_results.Cancelled:
                    bridge.call("job/cancel", {"job_id": job["job_id"]}, session=session, mutating=False)
                    raise
                status = bridge.call("job/status", {"job_id": job["job_id"]}, session=session, mutating=False)
                if status.get("error"):
                    return status
                if status.get("state") == "completed":
                    result = status.get("result") or {}
                    break
                if status.get("state") in {"failed", "cancelled", "partial"}:
                    return {"error": "audit_incomplete", "state": status["state"]}
                sleep(0.25)
        return quality.record_observation(STATE, project_id, submission_revision, session, capture, "federation_audit", result)

    return engineering_results.JOBS.submit("federation_audit", work) if run_async else work(lambda note: None)


@mcp.tool(annotations=_destructive("Paso 1 — configurar sets y matriz", idempotent=True))
@_guard
def navis_configure(
    run_async: bool = False,
    expected_document_fingerprint: str = "",
    idempotency_key: str = "",
    dry_run: bool = True,
) -> dict[str, Any]:
    """Paso 1 — crea los search sets por disciplina y la matriz de clash.

    Lee el perfil corporativo y aplica exactamente lo mismo que el botón
    «1. Configurar» de la cinta: no hay dos implementaciones que puedan
    discrepar. Nunca destruye resultados ya corridos en silencio; un test con
    definición cambiada pero con resultados se conserva y se reporta como
    desactualizado, para que la decisión sea humana.

    Los conteos se releen del documento: `sets.matches` suma solo los sets
    que quedaron con la definición pedida; los de una carpeta conservada
    salen en `sets.stale_sets` (con `planned_matches` aparte) y bajan el
    estado a `partial`. Un test SIN resultados que esta misma configuración
    rehace ya no congela los sets viejos que usaba. `tests_not_in_profile` y
    `folders_not_in_profile` nombran lo que el documento trae y el perfil no.
    """
    fingerprint = STATE.require_mutable(expected_document_fingerprint)
    return _workflow(
        "configure",
        run_async,
        {
            "expected_document_fingerprint": fingerprint,
            "idempotency_key": idempotency_key,
            "dry_run": dry_run,
        },
    )


@mcp.tool(annotations=_destructive("Paso 2 — correr todos los tests", idempotent=True))
@_guard
def navis_run(
    run_async: bool = True,
    expected_document_fingerprint: str = "",
    idempotency_key: str = "",
    dry_run: bool = True,
) -> dict[str, Any]:
    """Paso 2 — corre todos los clash tests (equivale a Run All).

    Por defecto asíncrono: en un federado real esto retiene el hilo de UI de
    Navisworks durante minutos, y esperar en la conexión HTTP solo consigue
    que expire. Consulta el avance con navis_job_status.

    El progreso se reporta por FASE, no por porcentaje: TestsRunAllTests es
    una sola llamada atómica del API y cualquier barra sería inventada.
    """
    fingerprint = STATE.require_mutable(expected_document_fingerprint)
    return _workflow(
        "run",
        run_async,
        {
            "expected_document_fingerprint": fingerprint,
            "idempotency_key": idempotency_key,
            "dry_run": dry_run,
        },
    )


@mcp.tool(annotations=_destructive("Paso 3 — agrupar los resultados por nivel", idempotent=True))
@_guard
def navis_group_levels(
    run_async: bool = True,
    expected_document_fingerprint: str = "",
    idempotency_key: str = "",
    dry_run: bool = True,
) -> dict[str, Any]:
    """Paso 3 — agrupa los resultados de cada test por nivel.

    Es la organización con la que se preparan las incidencias en ACC. Solo
    toca resultados sueltos: lo ya agrupado, por una corrida anterior o a
    mano, se respeta, así el paso es re-ejecutable tras cada Update All.

    Además renombra los choques con nombre por defecto (Clash 1, Conflicto 2)
    a «NNN · elemento vs elemento» y detecta interferencias-tipo repetidas en
    tres o más niveles, para abrir UNA incidencia por serie en vez de una por
    piso. Recuerda guardar: nada de esto queda en disco hasta hacerlo.
    """
    fingerprint = STATE.require_mutable(expected_document_fingerprint)
    return _workflow(
        "group_levels",
        run_async,
        {
            "expected_document_fingerprint": fingerprint,
            "idempotency_key": idempotency_key,
            "dry_run": dry_run,
        },
    )


@mcp.tool(annotations=_read_only("Perfil vigente"))
@_guard
def navis_profile_info() -> dict[str, Any]:
    """Qué perfil usará de verdad el complemento en el próximo paso.

    Reporta esquema, checksum, nombre, cuándo se cargó, la sesión a la que
    pertenece y de dónde salió: `explicit_mcp` si lo enviaste con
    `navis_load_profile`, `plugin_default` o `packaged_default` si el
    complemento lo encontró en disco.

    Trae también el perfil del servidor, para que la pregunta «¿los dos lados
    están usando el mismo?» se responda con dos checksums en la misma
    respuesta en vez de con dos llamadas y una suposición.
    """
    info = STATE.bridge.profile_info()
    info["server"] = {
        "profile": STATE.profile.name,
        "checksum": STATE.profile_id,
    }
    info["in_sync"] = bool(info.get("checksum")) and info.get("checksum") == STATE.profile_id
    return info


# ----------------------------------------------------------------- trabajos


@mcp.tool(annotations=_read_only("Estado de un trabajo"))
@_guard
def navis_job_status(job_id: str) -> dict[str, Any]:
    """Estado, fase y avance de un trabajo en curso.

    Se responde sin tocar el documento, así que sigue contestando mientras
    Navisworks está ocupado con el trabajo. El avance es honesto: cuando el
    paso recorre unidades reporta unidades y porcentaje; cuando es una sola
    llamada atómica del API dice «indeterminate» y la fase, en vez de inventar
    una barra.
    """
    return engineering_results.JOBS.status(job_id) if job_id.startswith("engineering-") else STATE.bridge.job_status(job_id)


@mcp.tool(annotations=_read_only("Trabajos de la sesión"))
@_guard
def navis_jobs() -> dict[str, Any]:
    """Los trabajos de esta sesión del puente, con el que esté activo."""
    engineering_jobs = engineering_results.JOBS.list()
    try:
        reply = STATE.bridge.job_list()
    except BridgeError:
        if not engineering_jobs:
            raise
        reply = {}
    if engineering_jobs:
        reply["engineering_jobs"] = engineering_jobs
    return reply


@mcp.tool(annotations=_additive("Cancelar un trabajo en curso", idempotent=True))
@_guard
def navis_cancel_job(job_id: str) -> dict[str, Any]:
    """Cancela un trabajo, cuando cancelarlo es realmente seguro.

    Uno que sigue en cola no ha tocado el documento: se descarta y ya. Uno en
    curso está dentro de una llamada del API en el hilo de UI y no existe
    interrupción soportada — abortar el hilo corrompe el documento en vez de
    detener el trabajo. Si el paso recorre unidades, se detiene en el próximo
    límite seguro y reporta «partial»; si es atómico, se te dice que no se
    puede y que terminará solo.
    """
    return engineering_results.JOBS.cancel(job_id) if job_id.startswith("engineering-") else STATE.bridge.job_cancel(job_id)


# ----------------------------------------------------------------- guardado


@mcp.tool(annotations=_destructive("Guardar el documento"))
@_guard
def navis_save(
    expected_document_fingerprint: str = "",
    run_async: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Guarda el documento abierto en su propia ruta.

    Todo lo que produce el flujo —sets, matriz, resultados, grupos, nombres—
    vive solo en memoria hasta que alguien guarda: cerrar Navisworks sin
    hacerlo descarta una corrida entera.

    Exige `expected_document_fingerprint` (léelo de navis_health): guardar es
    irreversible y no voy a escribir sobre un documento distinto del que
    creías. Si el archivo viene de ACC (.nwfacc) esto se rechaza con la razón
    — guardar encima NO publica nada en la nube y el siguiente sync de Desktop
    Connector puede reemplazarlo: usa navis_save_as a un .nwf local.
    """
    fingerprint = STATE.require_mutable(expected_document_fingerprint)
    payload = {"expected_document_fingerprint": fingerprint, "dry_run": dry_run}
    if run_async:
        return STATE.bridge.submit_job("document/save", payload)
    return STATE.bridge.save(fingerprint, dry_run=dry_run)


@mcp.tool(annotations=_destructive("Guardar una copia del documento"))
@_guard
def navis_save_as(
    path: str,
    expected_document_fingerprint: str = "",
    overwrite: bool = False,
    run_async: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Guarda una copia del documento en otra ruta (.nwf o .nwd).

    Es la salida correcta para un archivo de ACC: un .nwfacc es la cara local
    de un documento cuyo maestro vive en la nube, no un .nwf con otro nombre.
    Guardar como .nwfacc se rechaza; guarda a un .nwf local y publica desde
    Desktop Connector.

    La ruta pasa por la política de salida del complemento (raíces
    autorizadas, sin UNC ni rutas de dispositivo) y `overwrite` es false por
    defecto. Después de escribir se verifica releyendo: que el archivo exista,
    que tenga bytes, que la marca de tiempo se haya movido, que el documento
    apunte al destino y que Navisworks ya no lo marque como modificado.
    """
    fingerprint = STATE.require_mutable(expected_document_fingerprint)
    payload = {
        "path": path,
        "expected_document_fingerprint": fingerprint,
        "overwrite": overwrite,
        "dry_run": dry_run,
    }
    if run_async:
        return STATE.bridge.submit_job("document/save_as", payload)
    return STATE.bridge.save_as(path, fingerprint, overwrite=overwrite, dry_run=dry_run)


@mcp.tool(annotations=_destructive("Cerrar el documento"))
@_guard
def navis_close_document(
    disposition: str,
    expected_document_fingerprint: str,
    dry_run: bool = True,
) -> dict[str, Any]:
    """Cierra el documento sin dejar una decisión de guardado a un diálogo.

    `disposition` es obligatorio: `save` guarda en la ruta actual antes de
    cerrar, `discard` descarta los cambios de forma explícita y
    `require_clean` se niega si queda algo sin guardar. Exige la huella del
    documento y por defecto solo muestra el plan (`dry_run=true`). Para un
    archivo sin destino local, usa primero `navis_save_as`.
    """
    fingerprint = STATE.require_mutable(expected_document_fingerprint)
    result = STATE.bridge.close_document(
        disposition,
        fingerprint,
        dry_run=dry_run,
    )
    if not dry_run and result.get("status") == "completed":
        STATE.forget_derived()
    return result


@mcp.tool(annotations=_destructive("Cerrar el documento y salir de Navisworks"))
@_guard
def navis_exit(
    disposition: str,
    expected_document_fingerprint: str,
    dry_run: bool = True,
    verify_timeout: float = 45.0,
) -> dict[str, Any]:
    """Cierra el documento y sale de Navisworks de forma verificable.

    Usa las mismas disposiciones explícitas de `navis_close_document`. El
    puente responde antes de solicitar WM_CLOSE y este servidor comprueba que
    el PID terminó. Si Navisworks sigue abierto —por ejemplo, por un diálogo
    de otro complemento— devuelve `partial`, nunca un falso `completed`.
    Con `dry_run=true` no cierra nada.

    Espera hasta `verify_timeout` segundos (45 por defecto, máximo 50; en la
    prueba en vivo del comité Navisworks tardó 36 s en terminar el proceso):
    descargar un federado tarda, y con 15 s un cierre en curso se reportaba
    como rechazado. Si el proceso sigue vivo pero el puente ya no responde,
    lo dice (`exit_in_progress: true`) en vez de sugerir un diálogo bloqueado.
    """
    session = STATE.bridge.resolve(for_mutation=True)
    fingerprint = ""
    if session.document_open:
        fingerprint = STATE.require_mutable(expected_document_fingerprint)
    elif expected_document_fingerprint.strip():
        raise StateError(
            "La instancia elegida no tiene un documento abierto, pero se recibió una huella."
        )
    result = STATE.bridge.exit_application(
        disposition,
        fingerprint,
        dry_run=dry_run,
        verify_timeout=verify_timeout,
    )
    if not dry_run and result.get("application_exit_verified"):
        STATE.forget_derived()
    return result


@mcp.tool(annotations=_additive("Seleccionar un problema en Navisworks", idempotent=True))
@_guard
def navis_select_issue(issue_id: str, expected_document_fingerprint: str = "") -> dict[str, Any]:
    """Selecciona en Navisworks los elementos de un problema.

    Cambiar la selección es una mutación del documento, aunque no se guarde: se
    exige la huella y se valida el target, como cualquier otra. Antes no lo
    hacía, así que después de cerrar Torre A y abrir Torre B esta herramienta
    mandaba los path id del análisis anterior y el complemento seleccionaba lo
    que esos identificadores nombraran en el modelo nuevo.
    """
    # Freshness first: `issue` now goes through `require_fresh_result`, so un
    # análisis de otro documento se descarta en vez de resolverse.
    issue = STATE.issue(issue_id)

    # And the fingerprint the add-in will check, resolved against the live
    # document rather than taken on faith from the caller.
    fingerprint = STATE.require_mutable(expected_document_fingerprint)
    return STATE.bridge.select(
        issue.elements_a + issue.elements_b,
        expected_document_fingerprint=fingerprint,
    )


# ------------------------------------------------------------- ecosystem


@mcp.tool(annotations=_additive("Generar los artefactos de traspaso"))
@_guard
def navis_handoff(directory: str, request: project_exchange.HandoffRequest | None = None) -> dict[str, Any]:
    """Genera los artefactos que consumen las herramientas que consumen la coordinación.

    Escribe:
      · coordination_handoff.json — el contrato compartido, con los problemas
        resueltos hasta ElementId de Revit y código de presupuesto
      · revit_worklist.json — el trabajo agrupado por modelo de autoría, listo
        para que el MCP de Revit lo ejecute modelo por modelo
      · fct_issues.csv + brg_issue_elements.csv + dimensiones — esquema
        estrella para Power BI, unido por el mismo código de presupuesto que
        ya usa el tablero

    Reporta cuántos problemas son rastreables hasta Revit; los que no lo son
    se declaran en 'caveats' en vez de desaparecer.

    La carpeta se resuelve contra la política de salida (navis_output_policy).
    """
    if request is not None:
        return project_exchange.handoff(directory, request)
    result = STATE.require_fresh_result()
    if STATE.export is None:
        raise RuntimeError("No hay export en memoria. Corre navis_analyze primero.")
    return write_handoff(Path(directory), result, STATE.export, STATE.profile)


@mcp.tool(annotations=_destructive("Guardar el export crudo en disco"))
@_guard
def navis_save_export(path: str, overwrite: bool = False) -> dict[str, Any]:
    """Guarda el export crudo en disco, para reanalizar sin abrir Navisworks.

    Útil para afinar el perfil: cambias un peso, corres `python -m naviscoord
    analyze` sobre el archivo y ves moverse el ranking.

    La ruta se resuelve contra la política de salida: solo se escribe bajo
    las raíces autorizadas (`navis_output_policy` las lista) y nunca se
    reemplaza un archivo existente sin overwrite=true.
    """
    if STATE.export is None:
        raise RuntimeError("No hay export en memoria. Corre navis_analyze primero.")
    authorised = output_policy().resolve_file(path, overwrite=overwrite)
    raw = STATE.bridge.export_clashes(
        properties=STATE.profile.section("interop").get("harvest_properties", []),
        penetration_categories=STATE.profile.noise_param("pass_through_categories", []),
        penetration_keywords=STATE.profile.noise_param("pass_through_keywords", []),
    )
    # Reserved atomically and published by rename: an export is tens of MB and
    # a run that dies halfway must not leave a truncated file that looks
    # analysable.
    authorised.write_text(json.dumps(raw, ensure_ascii=False))
    return {
        **authorised.to_json(),
        "clashes": len(raw.get("clashes", [])),
    }


@mcp.tool(annotations=_read_only("Política de salida"))
@_guard
def navis_output_policy() -> dict[str, Any]:
    """Dónde puede escribir este servidor, y cómo autorizar otra carpeta.

    Toda salida —PDF, handoff, CSV, export, save_as— se resuelve contra esta
    política. Una ruta fuera de las raíces permitidas se rechaza con el
    motivo, en vez de escribirse en cualquier sitio que pida quien llama.
    """
    return output_policy().describe()


@mcp.tool(annotations=_read_only("Revisión del modelo y frescura del análisis"))
@_guard
def navis_analysis_state(
    scope: project.Scope | None = None, project_id: quality.Key | None = None,
    result_ids: Annotated[list[engineering_results.ResultId], Field(max_length=100)] | None = None,
) -> dict[str, Any]:
    """Lee la revisión del documento; identifica si el análisis cacheado necesita repetirse."""
    if result_ids is not None:
        if scope is None:
            raise StateError("Supply the current document and model revision to classify stored evidence.")
        return project.stored_freshness(STATE, project_id, scope, result_ids)
    current = STATE.bridge.analysis_state()
    return {**current, "analyzed_revision": STATE.analysis_revision,
            "fresh": bool(STATE.analysis_revision and current.get("analysis_revision") == STATE.analysis_revision)}


@mcp.tool(annotations=_additive("Guardar una revisión de análisis"))
@_guard
def navis_snapshot(path: str, overwrite: bool = False, mode: Literal["issues", "native"] = "issues") -> dict[str, Any]:
    """Guarda todas las incidencias con IDs persistentes, perfil y revisión del modelo."""
    if mode == "native":
        engineering_results.writes_allowed()
        output_policy().resolve_file(path, overwrite=overwrite, create_parents=False)
        result = native_clash.snapshot(STATE)
        return engineering_results.export(result["result_id"], path, "json", overwrite)
    from .history import snapshot
    result = STATE.require_fresh_result()
    data = snapshot(result, STATE.stamp())
    target = output_policy().resolve_file(path, overwrite=overwrite)
    with target.staged_write() as staging:
        staging.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"path": str(target.path), "issues": len(data["issues"]), "provenance": data["provenance"]}


@mcp.tool(annotations=_read_only("Comparar entregas de coordinación"))
@_guard
def navis_compare_snapshot(path: str, mode: Literal["issues", "native"] = "issues") -> dict[str, Any]:
    """Compara una revisión guardada con el análisis vigente: nuevos, persistentes y cambios."""
    if mode == "native":
        return native_clash.compare_snapshot(STATE, path)
    from .history import snapshot, compare, load_snapshot
    previous = load_snapshot(path)
    return compare(previous, snapshot(STATE.require_fresh_result(), STATE.stamp()))


@mcp.tool(annotations=_read_only("Measure explicit or native 3D points"))
@_guard
def navis_measure_points(
    operation: engineering.PointOperation,
    points: Annotated[list[engineering.PointReference], Field(min_length=2, max_length=1000)],
    frame: engineering.CoordinateFrame, length_unit: engineering.LengthUnit = "m",
    planarity_tolerance_m: Annotated[FiniteFloat, Field(ge=0)] = 0,
    expected_document_fingerprint: str = "",
) -> dict[str, Any]:
    """Measure distance, coordinate differences, route length, angle, slope or planar polygon area in a declared frame."""
    return engineering.measure_points(STATE, operation, points, frame, length_unit, planarity_tolerance_m,
                                      expected_document_fingerprint)


@mcp.tool(annotations=_read_only("Measure model dimensions and geometric quantities"))
@_guard
def navis_measure_geometry(request: engineering.GeometryRequest, run_async: bool = True) -> dict[str, Any]:
    """Return bounding extents, bound nominal properties and optional metrics on supported loaded tessellation."""
    return engineering.geometry(STATE, request, run_async)


@mcp.tool(annotations=_read_only("Measure separation between items"))
@_guard
def navis_measure_item_distance(request: engineering.DistanceRequest, run_async: bool = True) -> dict[str, Any]:
    """Screen two scopes or a point against a scope, optionally refining surface distances against loaded tessellation."""
    return engineering.distances(STATE, request, run_async)


@mcp.tool(annotations=_read_only("Evaluate engineering clearances"))
@_guard
def navis_measure_clearances(request: engineering.ClearanceRequest, run_async: bool = True) -> dict[str, Any]:
    """Screen a caller-supplied minimum clearance across two live scopes and retain pair-level evidence."""
    return engineering.distances(STATE, request, run_async)


@mcp.tool(annotations=_additive("Inspect a measurement in the active model"))
@_guard
def navis_measure_visualize(
    result_id: engineering_results.ResultId, row_number: Annotated[int, Field(ge=1)] = 1,
    dry_run: bool = True, expected_document_fingerprint: str = "",
    focus: bool = True, image_path: str | None = None, highlight: bool = False,
    save_viewpoint_name: visual.Name | None = None,
) -> dict[str, Any]:
    """Inspect a witness row by framing its endpoints, highlighting involved elements, saving a viewpoint or generating an annotated PNG."""
    from itertools import islice
    manifest = engineering_results.STORE.manifest(result_id)
    if manifest["kind"] not in {"measurement", "clearance"}:
        return engineering_results.invalid("Select a measurement or clearance result.")
    row = next(islice(engineering_results.STORE.rows(result_id), row_number - 1, row_number), None)
    if row is None:
        return engineering_results.invalid("The requested witness row does not exist.")
    evidence = manifest["evidence"]
    capture = evidence.get("capture_b", evidence.get("capture", evidence))
    a, b = row.get("witness_a_m"), row.get("witness_b_m")
    if a is None or b is None:
        return {"error": "witness_unavailable", "detail": "This evidence row has no measured endpoint pair."}
    if not capture.get("document_fingerprint") or not capture.get("target_id"):
        return {"error": "frame_unverified", "detail": "This measurement does not reference a live federation."}
    padding = max(0.01, (row["distance_m"] or 0) * 0.10)
    target = {"kind": "box", "min": [min(x, y) - padding for x, y in zip(a, b)],
              "max": [max(x, y) + padding for x, y in zip(a, b)], "unit": "m"}
    paths = sorted({path for key in ("first_path_id", "second_path_id") if (path := row.get(key))})
    if highlight and not paths:
        return engineering_results.invalid("This witness has no captured model elements to highlight.")
    if not any((focus, image_path, highlight, save_viewpoint_name)):
        return engineering_results.invalid("Select at least one inspection action.")
    detail = {"result_id": result_id, "row_number": row_number, "witness": row, "camera_target": target,
              "planned_focus": focus, "planned_image_path": image_path, "planned_highlight_paths": paths if highlight else [],
              "planned_viewpoint_name": save_viewpoint_name}
    if dry_run:
        return {**detail, "status": "preview"}
    if expected_document_fingerprint != capture["document_fingerprint"]:
        return engineering_results.invalid("Apply with the captured document fingerprint.")
    session = STATE.bridge.resolve_target(capture["target_id"])
    caps = STATE.bridge.capabilities(refresh=True, session=session)
    if caps.get("model_search_selection", {}).get("model_revision") != capture["model_revision"]:
        return {"error": "model_revision_changed", "detail": "Recompute this witness on the current model revision."}
    authorised = None
    if image_path is not None:
        engineering_results.writes_allowed()
        if Path(image_path).suffix.lower() != ".png":
            return engineering_results.invalid("The measurement inspection image must use a .png destination.")
        authorised = output_policy().resolve_file(image_path)
        STATE.bridge.require("engineering/inspection_image", session=session)
    response = {"status": "completed"}
    if focus or highlight or save_viewpoint_name:
        fingerprint = STATE.require_mutable(expected_document_fingerprint, session=session)
    completed = []
    planned = []
    if highlight:
        planned.append(("selection/change", {"mode": "add", "path_ids": paths, "expected_model_revision": capture["model_revision"]}))
    if save_viewpoint_name:
        planned.append(("viewpoint/create", {"specs": [{"name": save_viewpoint_name,
            "source": {"kind": "fit", "fit": {"target": target, "margin": 0.10}}}]}))
    for route, _ in planned:
        STATE.bridge.require(route, session=session)
    if focus:
        STATE.bridge.require("camera/fit", session=session)
        response = STATE.bridge.call("camera/fit", {"target": target, "margin": 0.10, "bounds_mode": "unclipped",
                                                   "expected_document_fingerprint": fingerprint, "target_id": session.target_id},
                                     session=session, mutating=True)
        if response.get("error") or response.get("status") != "completed":
            return {**response, **detail}
        completed.append("camera")
    for route, request in planned:
        try:
            applied = engineering.apply_inspection_plan(STATE.bridge, session, route, request, fingerprint)
            if applied.get("status") != "completed":
                return {**response, **detail, "status": "partial" if completed else "failed", "action_error": applied}
            completed.append(route)
            detail["selection" if route == "selection/change" else "viewpoint"] = applied
        except BridgeError as error:
            return {**response, **detail, "status": "partial" if completed else "failed", "action_error": error.to_json()}
    if authorised:
        try:
            image = STATE.bridge.call("engineering/inspection_image", {
                "expected_document_fingerprint": expected_document_fingerprint,
                "expected_model_revision": capture["model_revision"], "points_m": [a, b],
            }, session=session, mutating=False)
            if "error" in image:
                return {**response, **detail, "image_error": image, "status": "partial" if completed else "failed"}
            detail["image"] = engineering.write_inspection(authorised, image, row)
        except (BridgeError, StateError, OSError, ValueError) as error:
            return {**response, **detail, "status": "partial" if completed else "failed", "image_error": str(error)}
    return {**response, **detail}


@mcp.tool(annotations=_destructive("Manage a native clash test", idempotent=True))
@_guard
def navis_clash_manage_test(
    request: native_clash.TestRequest | None = None, dry_run: bool = True,
    plan_id: visual.Name | None = None, idempotency_key: visual.Name | None = None,
    expected_document_fingerprint: str = "",
) -> dict[str, Any]:
    """Preview or apply one native test creation, edit, rename, duplication, move, deletion, reset or compaction."""
    return native_clash.write(STATE, "clash/manage_test", **locals())


@mcp.tool(annotations=_read_only("Query native clash results"))
@_guard
def navis_clash_query_results(
    filters: native_clash.ResultFilters | None = None, result_id: engineering_results.ResultId | None = None,
    limit: engineering_results.PageSize = 50, cursor: str | None = None, run_async: bool = True,
) -> dict[str, Any]:
    """Capture and page native individual clashes and groups directly by their GUIDs, scope and result attributes."""
    return native_clash.query(STATE, filters, result_id, limit, cursor, run_async)


@mcp.tool(annotations=_destructive("Edit identified native clash results", idempotent=True))
@_guard
def navis_clash_update_results(
    request: native_clash.ResultsPatch | None = None, dry_run: bool = True,
    plan_id: visual.Name | None = None, idempotency_key: visual.Name | None = None,
    expected_document_fingerprint: str = "",
) -> dict[str, Any]:
    """Preview or apply explicit native result changes. Approval, resolution and propagation to group children require explicit intent."""
    return native_clash.write(STATE, "clash/update_results", **locals())


@mcp.tool(annotations=_destructive("Manage native clash groups", idempotent=True))
@_guard
def navis_clash_manage_groups(
    request: native_clash.GroupRequest | None = None, dry_run: bool = True,
    plan_id: visual.Name | None = None, idempotency_key: visual.Name | None = None,
    expected_document_fingerprint: str = "",
    candidates_result_id: engineering_results.ResultId | None = None, candidate_by: native_clash.Grouping | None = None,
    proximity_radius_m: Annotated[FiniteFloat, Field(gt=0)] | None = None,
) -> dict[str, Any]:
    """Preview or apply native group creation, rename, membership changes, merge, split or ungroup within one test."""
    if candidates_result_id is not None or candidate_by is not None or proximity_radius_m is not None:
        if not (candidates_result_id and candidate_by and dry_run and request is None and plan_id is None):
            return engineering_results.invalid("Provide a native query result and candidate basis without a document edit.")
        return native_clash.suggest_groups(candidates_result_id, candidate_by, proximity_radius_m)
    return native_clash.write(STATE, "clash/manage_groups", request, dry_run, plan_id, idempotency_key,
                              expected_document_fingerprint)


@mcp.tool(annotations=_destructive("Inspect or enable native clash exclusions", idempotent=True))
@_guard
def navis_clash_manage_rules(
    test_guid: native_clash.Guid | None = None, request: native_clash.RuleRequest | None = None, dry_run: bool = True,
    plan_id: visual.Name | None = None, idempotency_key: visual.Name | None = None,
    expected_document_fingerprint: str = "",
) -> dict[str, Any]:
    """Inspect one test's native detection exclusions or preview and apply an existing rule's enabled state."""
    if test_guid:
        if request or plan_id or not dry_run:
            return engineering_results.invalid("Use the test GUID by itself to inspect rules.")
        return native_clash.capture(STATE, "rules", test_guid)
    return native_clash.write(STATE, "clash/manage_rules", request, dry_run, plan_id, idempotency_key,
                              expected_document_fingerprint)


@mcp.tool(annotations=_read_only("Capture a model revision inventory"))
@_guard
def navis_model_capture_snapshot(request: revisions.CaptureRequest, run_async: bool = True) -> dict[str, Any]:
    """Capture source-scoped identities, hierarchy, bounds, transforms and projected properties as a reusable revision."""
    return revisions.capture_snapshot(STATE, request, run_async)


@mcp.tool(annotations=_read_only("Compare two model revisions"))
@_guard
def navis_model_compare_revisions(request: revisions.CompareRequest, run_async: bool = True) -> dict[str, Any]:
    """Compare live or saved inventories, preserving evidence about source alignment and ambiguous element identity."""
    return revisions.compare(STATE, request, run_async)


@mcp.tool(annotations=_read_only("Query model revision changes"))
@_guard
def navis_model_query_changes(
    result_id: engineering_results.ResultId, filters: revisions.ChangeFilters | None = None,
    change_id: visual.Name | None = None, limit: engineering_results.PageSize = 50, cursor: str | None = None,
    publish_result_ref: bool = False,
) -> dict[str, Any]:
    """Page filtered model changes or explain one change ID with its before/after evidence."""
    return revisions.query_changes(STATE, result_id, filters, change_id, limit, cursor, publish_result_ref)


@mcp.tool(annotations=_destructive("Manage local engineering quantity profiles"))
@_guard
def navis_quantity_manage_profile(
    request: quantity.ProfileRequest | None = None, dry_run: bool = True,
    plan_id: engineering_results.ResultId | None = None, limit: engineering_results.PageSize = 50,
    offset: Annotated[int, Field(ge=0)] = 0,
) -> dict[str, Any]:
    """Read quantity profiles or preview and apply versioned profile creation, updates, duplication, import, export and deletion."""
    return quantity.manage_profile(request, dry_run, plan_id, limit, offset)


@mcp.tool(annotations=_read_only("Calculate a quantity takeoff"))
@_guard
def navis_quantity_takeoff(
    profile_id: engineering_results.ResultId, profile_revision: Annotated[int, Field(ge=1)] | None = None,
    target: engineering.LiveScope | None = None, run_async: bool = True,
) -> dict[str, Any]:
    """Apply a quantity profile to a live model scope and retain grouped totals and element-level contributions."""
    return quantity.takeoff(STATE, profile_id, profile_revision, target, run_async)


@mcp.tool(annotations=_read_only("Query quantity takeoff evidence"))
@_guard
def navis_quantity_query(
    result_id: engineering_results.ResultId, filters: quantity.QuantityFilters | None = None,
    limit: engineering_results.PageSize = 50, cursor: str | None = None, publish_result_ref: bool = False,
) -> dict[str, Any]:
    """Page grouped and individual contributions, missing values and excluded elements."""
    return quantity.query(STATE, result_id, filters, limit, cursor, publish_result_ref)


@mcp.tool(annotations=_read_only("Validate quantity takeoff evidence"))
@_guard
def navis_quantity_validate(
    result_id: engineering_results.ResultId, validation_id: engineering_results.ResultId | None = None,
    limit: engineering_results.PageSize = 50, cursor: str | None = None,
) -> dict[str, Any]:
    """Validate a takeoff or page the findings from an existing validation ID."""
    if validation_id:
        manifest = engineering_results.STORE.manifest(validation_id, "quantity_validation")
        if manifest["evidence"]["takeoff_id"] != result_id:
            return engineering_results.invalid("The validation belongs to a different takeoff.")
        return engineering_results.STORE.page(validation_id, "quantity_validation", limit, cursor, {}, lambda row: True)
    return quantity.validate(result_id)


@mcp.tool(annotations=_read_only("Compare compatible quantity takeoffs"))
@_guard
def navis_quantity_compare(baseline: quantity.TakeoffSource, current: quantity.TakeoffSource) -> dict[str, Any]:
    """Compare previous and current totals, line items and uniquely matched quantity contributions."""
    return quantity.compare(baseline, current)


@mcp.tool(annotations=_destructive("Export engineering analysis evidence"))
@_guard
def navis_analysis_export(
    result_id: engineering_results.ResultId | None = None, path: str = "", format: engineering_results.ExportFormat = "json",
    overwrite: bool = False, project_id: quality.Key | None = None, dataset: project_exchange.Dataset | None = None,
) -> dict[str, Any]:
    """Export an engineering result with provenance and evidence to an authorized JSON, CSV or XLSX file."""
    if dataset is not None:
        if result_id or not project_id:
            raise StateError("Supply a project ID and dataset request without a separate result ID.")
        return project_exchange.dataset(project_id, dataset, path, format, overwrite)
    if not result_id:
        raise StateError("Supply a result ID or a dataset request.")
    return engineering_results.export(result_id, path, format, overwrite, project_id)


@mcp.tool(annotations=_read_only("Inspect the native Quantification workbook"))
@_guard
def navis_quantification_workbook(
    operation: quantity.WorkbookOperation = "summary", row_id: Annotated[int, Field(ge=1, le=2147483647)] | None = None,
    result_id: engineering_results.ResultId | None = None, cursor: str | None = None,
    limit: engineering_results.PageSize = 50, run_async: bool = True,
) -> dict[str, Any]:
    """Read an initialized native Quantification workbook on verified hosts. Page catalogs and object records or inspect a row's quantities and formulas."""
    return quantity.workbook(STATE, operation, row_id, result_id, cursor, limit, run_async)


@mcp.tool(annotations=_additive("Manage a project validation ruleset", idempotent=True))
@_guard
def navis_validation_manage_ruleset(
    project_id: quality.Key, operation: Literal["list", "get", "preview", "apply", "export"] = "list",
    ruleset_id: quality.Key | None = None, version: quality.Version | None = None,
    request: validation.RulesetChange | None = None, plan_id: engineering_results.ResultId | None = None,
    path: quality.FilePath | None = None, overwrite: bool = False, filters: review.RegisterFilters | None = None,
    limit: engineering_results.PageSize = 50, cursor: str | None = None,
) -> dict[str, Any]:
    """List or inspect ruleset versions, preview and apply an edit, import JSON, or export an effective ruleset."""
    if operation == "export":
        if not ruleset_id or not path:
            raise StateError("Specify a ruleset and JSON destination.")
        record = quality.REGISTRY.get(project_id, "ruleset", ruleset_id, version)
        return validation.write_json(path, {"schema": "naviscoord.ruleset/1", "ruleset": record["definition"]}, overwrite)
    return quality.dispatch(project_id, "ruleset", operation, record_id=ruleset_id, version=version, plan_id=plan_id,
                            filters=filters.model_dump(exclude_none=True) if filters else None, limit=limit, cursor=cursor,
                            build=lambda: validation.ruleset_changes(project_id, request))


@mcp.tool(annotations=_read_only("Preflight a model validation ruleset"))
@_guard
def navis_validation_preflight(project_id: quality.Key, request: validation.RunRequest,
                               run_async: bool = True) -> dict[str, Any]:
    """Resolve model scope, property bindings, rule readiness and engineering inputs before running validation."""
    return validation.execute(STATE, project_id, request, True, run_async)


@mcp.tool(annotations=_additive("Run project model validation"))
@_guard
def navis_validation_run(project_id: quality.Key, request: validation.RunRequest,
                          run_async: bool = True) -> dict[str, Any]:
    """Evaluate an explicit ruleset version and model scope, then retain the immutable run and its evidence."""
    return validation.execute(STATE, project_id, request, False, run_async)


@mcp.tool(annotations=_read_only("Query immutable validation evidence"))
@_guard
def navis_validation_query(
    project_id: quality.Key, result_id: engineering_results.ResultId | None = None,
    filters: validation.FindingFilters | None = None, limit: engineering_results.PageSize = 50,
    cursor: str | None = None, publish_result_ref: bool = False,
) -> dict[str, Any]:
    """List validations and comparisons or page one result by rule, finding, outcome or engineering context."""
    return validation.query(STATE, project_id, result_id, filters, limit, cursor, publish_result_ref)


@mcp.tool(annotations=_additive("Compare two validation runs"))
@_guard
def navis_validation_compare(project_id: quality.Key, request: validation.Comparison,
                              run_async: bool = True) -> dict[str, Any]:
    """Compare stored validation runs using verified source and element correspondence and explicit coverage changes."""
    return validation.compare(project_id, request, run_async)


@mcp.tool(annotations=_additive("Manage project validation waivers", idempotent=True))
@_guard
def navis_validation_manage_waivers(
    project_id: quality.Key,
    operation: Literal["list", "get", "preview", "apply", "request_decision", "collect_decision", "snapshot"] = "list",
    waiver_id: quality.Key | None = None, version: quality.Version | None = None,
    request: review.WaiverChange | None = None, plan_id: engineering_results.ResultId | None = None,
    decision: review.DecisionRequest | None = None, status: quality.Key | None = None,
    limit: engineering_results.PageSize = 50, cursor: str | None = None,
) -> dict[str, Any]:
    """Record waiver requests and local engineer decisions. Waivers leave original validation results intact."""
    if operation in {"request_decision", "collect_decision"}:
        return review.decision(STATE, project_id, "waiver", operation, decision)
    if operation in {"list", "snapshot"}:
        rows = [{**row, "effective_status": review.effective_waiver(row)} for row in quality.REGISTRY.current(project_id, "waiver")]
        rows = [row for row in rows if not status or row["effective_status"] == status]
        if operation == "snapshot":
            engineering_results.writes_allowed()
            return quality.create_result(project_id, "validation_waivers", {"status_filter": status}, rows)
        return quality.page(rows, [project_id, status, [(row["id"], row["version"], row["effective_status"]) for row in rows]],
                            limit, cursor)
    reply = quality.dispatch(project_id, "waiver", operation, record_id=waiver_id, version=version, plan_id=plan_id,
                             limit=limit, cursor=cursor, build=lambda: review.waiver_changes(project_id, request))
    if "record" in reply:
        reply["record"]["effective_status"] = review.effective_waiver(reply["record"])
    return reply


@mcp.tool(annotations=_additive("Manage a project requirements register", idempotent=True))
@_guard
def navis_requirements_manage_register(
    project_id: quality.Key, register_id: quality.Key = "requirements",
    operation: Literal["list", "get", "preview", "apply", "export", "request_decision", "collect_decision"] = "list",
    requirement_id: quality.Key | None = None, version: quality.Version | None = None,
    request: review.RequirementChange | None = None, plan_id: engineering_results.ResultId | None = None,
    decision: review.DecisionRequest | None = None, filters: review.RegisterFilters | None = None,
    path: quality.FilePath | None = None, overwrite: bool = False,
    limit: engineering_results.PageSize = 50, cursor: str | None = None,
) -> dict[str, Any]:
    """List and manage structured requirements and source references. Capture approval in the local Navisworks review dialog."""
    if operation in {"request_decision", "collect_decision"}:
        if decision is None or quality.REGISTRY.get(project_id, "requirement", decision.record.id)["register_id"] != register_id:
            raise StateError("Choose a requirement in this register.")
        return review.decision(STATE, project_id, "requirement", operation, decision)
    if operation == "export":
        if not path:
            raise StateError("Specify the register export path.")
        return review.export_requirements(project_id, register_id, path, overwrite)
    if operation == "get" and quality.REGISTRY.get(project_id, "requirement", requirement_id, version)["register_id"] != register_id:
        raise StateError("The requirement belongs to another register.")
    selected = {**(filters.model_dump(exclude_none=True) if filters else {}), "register_id": register_id}
    return quality.dispatch(project_id, "requirement", operation, scope=register_id,
        record_id=requirement_id, version=version, plan_id=plan_id, filters=selected, limit=limit, cursor=cursor,
        build=lambda: review.requirement_changes(project_id, register_id, request))


@mcp.tool(annotations=_additive("Map an approved requirement to validation rules", idempotent=True))
@_guard
def navis_requirements_map(
    project_id: quality.Key,
    operation: Literal["list", "get", "preview", "apply", "request_decision", "collect_decision"] = "preview",
    request: review.MappingRequest | None = None, requirement_id: quality.Key | None = None,
    version: quality.Version | None = None, plan_id: engineering_results.ResultId | None = None,
    decision: review.DecisionRequest | None = None, limit: engineering_results.PageSize = 50, cursor: str | None = None,
) -> dict[str, Any]:
    """Propose explicit rule mappings for approved criteria and retrieve engineer-reviewed versions."""
    if operation in {"request_decision", "collect_decision"}:
        return review.decision(STATE, project_id, "mapping", operation, decision)
    return quality.dispatch(project_id, "mapping", operation, record_id=requirement_id, version=version, plan_id=plan_id,
                            limit=limit, cursor=cursor, build=lambda: review.mapping_changes(project_id, request))


@mcp.tool(annotations=_additive("Build a project requirement coverage matrix"))
@_guard
def navis_requirements_traceability(project_id: quality.Key, request: review.TraceRequest) -> dict[str, Any]:
    """Join requirements to approved mappings, selected evidence, waiver dispositions and review issues."""
    return review.trace(project_id, request)


@mcp.tool(annotations=_read_only("Query native Navisworks review comments"))
@_guard
def navis_review_query_comments(
    project_id: quality.Key, filters: review_visual.CommentFilters | None = None,
    result_id: engineering_results.ResultId | None = None, limit: engineering_results.PageSize = 50,
    cursor: str | None = None, run_async: bool = True,
) -> dict[str, Any]:
    """Capture or page native comments on viewpoints, sets and clashes. Resolve owners and report unsupported sources."""
    return review_visual.comment_query(STATE, project_id, filters, result_id, limit, cursor, run_async)


@mcp.tool(annotations=_destructive("Manage identified native review comments", idempotent=True))
@_guard
def navis_review_manage_comments(
    project_id: quality.Key, request: review_visual.CommentChange | None = None, dry_run: bool = True,
    plan_id: visual.Name | None = None, idempotency_key: visual.Name | None = None,
    expected_document_fingerprint: str = "",
) -> dict[str, Any]:
    """Preview and apply a native comment addition, explicit replacement or deletion, with a verified reread."""
    return review_visual.comment_manage(STATE, project_id, request, dry_run, plan_id, idempotency_key,
                                        expected_document_fingerprint)


@mcp.tool(annotations=_additive("Query the engineering issue register"))
@_guard
def navis_review_query_issues(
    project_id: quality.Key, filters: review.IssueFilters | None = None, issue_id: quality.Key | None = None,
    version: quality.Version | None = None, limit: engineering_results.PageSize = 50, cursor: str | None = None,
    snapshot: bool = False,
) -> dict[str, Any]:
    """Find review issues, comments, history and linked evidence, or create an exportable register snapshot."""
    if snapshot:
        engineering_results.writes_allowed()
        rows = review.issues(project_id, filters)
        if issue_id:
            raise StateError("Use the detail operation to inspect one issue or snapshot a filtered register.")
        return quality.create_result(project_id, "review_issue_register", {
            "submission_revision": filters.submission_revision if filters else None,
            "groups": quality.grouped(rows, ("status", "discipline", "severity")),
        }, rows)
    return review.issue_query(project_id, issue_id, version, filters, limit, cursor)


@mcp.tool(annotations=_additive("Manage engineering review issues", idempotent=True))
@_guard
def navis_review_manage_issues(
    project_id: quality.Key, operation: Literal["preview", "apply", "request_decision", "collect_decision"] = "preview",
    request: review.IssueChange | None = None, plan_id: engineering_results.ResultId | None = None,
    decision: review.DecisionRequest | None = None,
) -> dict[str, Any]:
    """Preview or apply issue creation, finding publication and workflow changes. Request human resolution verification."""
    if operation in {"request_decision", "collect_decision"}:
        return review.decision(STATE, project_id, "issue", operation, decision)
    return quality.dispatch(project_id, "issue", operation, plan_id=plan_id,
                            build=lambda: review.issue_changes(project_id, request))


@mcp.tool(annotations=_destructive("Present a review issue in Navisworks", idempotent=True))
@_guard
def navis_review_visualize_issue(
    project_id: quality.Key, request: review_visual.PresentRequest | None = None,
    dry_run: bool = True, plan_id: engineering_results.ResultId | None = None,
) -> dict[str, Any]:
    """Preview and present guarded issue evidence, optionally saving a viewpoint and capturing an annotated image."""
    return review_visual.present(STATE, project_id, request, dry_run, plan_id)


@mcp.tool(annotations=_additive("Capture or annotate engineering review images"))
@_guard
def navis_capture_image(
    project_id: quality.Key, request: review_visual.CaptureRequest | None = None,
    operation: Literal["capture", "get", "annotate"] = "capture", result_id: engineering_results.ResultId | None = None,
    run_async: bool = True, limit: engineering_results.PageSize = 50, cursor: str | None = None,
) -> dict[str, Any]:
    """Capture a PNG or JPEG from a live or saved evidence view. Inspect stored images or render a new annotation version."""
    return review_visual.capture(STATE, project_id, operation, request, result_id, run_async, limit, cursor)


@mcp.tool(annotations=_additive("Inspect and capture TimeLiner schedules"))
@_guard
def navis_timeliner_get_state(
    project_id: quality.Key, operation: Literal["inspect", "capture"] = "inspect",
    target_id: visual.Name | None = None, include_attachments: bool = False, run_async: bool = True,
) -> dict[str, Any]:
    """Inspect TimeLiner sources, tasks, dates, appearances, and coverage, or retain an immutable schedule snapshot."""
    return timeliner.get_state(STATE, project_id, operation, target_id, include_attachments, run_async)


@mcp.tool(annotations=_destructive("Manage construction schedule sources"))
@_guard
def navis_timeliner_manage_source(
    project_id: quality.Key, mode: Literal["list", "inspect", "preview", "preview_remove", "request_approval", "read_approval", "apply",
                                          "preview_publish", "apply_publish"] = "list",
    source_id: quality.Key | None = None, spec: timeliner.SourceSpec | None = None,
    plan_id: quality.Key | None = None, scope: timeliner.WriteScope | None = None,
    approval: timeliner.Approval | None = None,
    idempotency_key: visual.Name | None = None,
) -> dict[str, Any]:
    """Review and synchronize a CSV or JSON source, then preview or publish its approved snapshot as a native TimeLiner subtree."""
    if mode in {"preview_publish", "apply_publish"}:
        return timeliner.publish_source(STATE, project_id, scope, source_id,
                                       "preview" if mode == "preview_publish" else "apply", plan_id, approval, idempotency_key)
    if mode in {"request_approval", "read_approval"} and plan_id is None:
        return timeliner.native_change(STATE, project_id, mode, scope, None, None, approval, None)
    return timeliner.manage_source(STATE, project_id, mode, source_id, spec, plan_id, scope, approval)


@mcp.tool(annotations=_additive("Query TimeLiner tasks"))
@_guard
def navis_timeliner_query_tasks(
    project_id: quality.Key, filters: timeliner.Filters | None = None, target_id: visual.Name | None = None,
    result_id: engineering_results.ResultId | None = None, limit: engineering_results.PageSize = 50,
    cursor: visual.Name | None = None, run_async: bool = True,
) -> dict[str, Any]:
    """Query current native tasks or an immutable schedule by hierarchy, mapped fields, dates, activity, and attachments."""
    return timeliner.query(STATE, project_id, target_id, filters, result_id, limit, cursor, run_async)


ScheduleEditMode = Literal["preview", "request_approval", "read_approval", "apply"]


@mcp.tool(annotations=_destructive("Edit native TimeLiner tasks"))
@_guard
def navis_timeliner_manage_task(
    project_id: quality.Key, scope: timeliner.WriteScope, mode: ScheduleEditMode = "preview",
    request: timeliner.TaskChange | None = None, plan_id: quality.Key | None = None,
    approval: timeliner.Approval | None = None, idempotency_key: visual.Name | None = None,
) -> dict[str, Any]:
    """Preview and apply a native task edit. Deletion and changes to source-owned tasks require local operator approval."""
    return timeliner.native_change(STATE, project_id, mode, scope,
                                  request.model_dump(exclude_unset=True, exclude_none=False) if request else None,
                                  plan_id, approval, idempotency_key)


@mcp.tool(annotations=_destructive("Manage TimeLiner attachments"))
@_guard
def navis_timeliner_manage_attachments(
    project_id: quality.Key, scope: timeliner.WriteScope | None = None,
    mode: Literal["preview", "request_approval", "read_approval", "apply", "propose_mapping", "audit_rebind"] = "preview",
    request: timeliner.AttachmentChange | None = None, plan_id: quality.Key | None = None,
    approval: timeliner.Approval | None = None, idempotency_key: visual.Name | None = None,
    analysis: timeliner.BindingAnalysis | None = None, result_id: engineering_results.ResultId | None = None,
    limit: engineering_results.PageSize = 50, cursor: visual.Name | None = None, run_async: bool = True,
) -> dict[str, Any]:
    """Inspect mapping proposals, audit rebinding against a new model revision, or preview and apply native attachments."""
    if mode in {"propose_mapping", "audit_rebind"}:
        if analysis is not None and bool(analysis.rules) != (mode == "propose_mapping"):
            return engineering_results.invalid("Provide rules for property mappings and omit rules for authoring-ID rebinding.")
        return timeliner.binding_analysis(STATE, project_id, analysis, result_id, limit, cursor, run_async)
    return timeliner.native_change(STATE, project_id, mode, scope, {"operation": "attach", **request.model_dump()} if request else None,
                                  plan_id, approval, idempotency_key)


@mcp.tool(annotations=_destructive("Manage native TimeLiner task types and appearances"))
@_guard
def navis_timeliner_manage_task_type(
    project_id: quality.Key, scope: timeliner.WriteScope, mode: ScheduleEditMode = "preview",
    request: timeliner.StyleChange | None = None, plan_id: quality.Key | None = None,
    approval: timeliner.Approval | None = None, idempotency_key: visual.Name | None = None,
) -> dict[str, Any]:
    """Preview native task type and appearance updates. Use TimeLiner state to inspect the existing types and styles."""
    return timeliner.native_change(STATE, project_id, mode, scope, request.model_dump(exclude_none=True) if request else None,
                                  plan_id, approval, idempotency_key)


@mcp.tool(annotations=_additive("Analyze construction schedules"))
@_guard
def navis_timeliner_analyze(
    project_id: quality.Key, request: timeliner.AnalysisRequest | None = None,
    result_id: engineering_results.ResultId | None = None, limit: engineering_results.PageSize = 50,
    cursor: visual.Name | None = None, run_async: bool = True,
) -> dict[str, Any]:
    """Validate, evaluate, compare, or report costs for captured schedules. Hypothetical edits leave the original schedule intact."""
    return timeliner.analyze(project_id, request, result_id, limit, cursor, run_async)


@mcp.tool(annotations=_read_only("List animation sources"))
@_guard
def navis_animation_list(
    project_id: quality.Key, source: Literal["managed", "native_viewpoints", "native_task_references"] = "managed",
    target_id: visual.Name | None = None, limit: engineering_results.PageSize = 50, offset: Annotated[int, Field(ge=0)] = 0,
) -> dict[str, Any]:
    """List managed scenes, native saved viewpoint animations, or native animation references exposed on TimeLiner tasks."""
    return simulation.list_scenes(STATE, project_id, source, target_id, limit, offset)


@mcp.tool(annotations=_destructive("Manage simulation scenes"))
@_guard
def navis_animation_manage_scene(
    project_id: quality.Key, mode: Literal["inspect", "preview", "apply", "audit_rebind"] = "inspect",
    request: simulation.SceneChange | None = None,
    reference: quality.Ref | None = None, plan_id: quality.Key | None = None,
    live_scope: engineering.LiveScope | None = None, source_pairs: dict[native_clash.Guid, native_clash.Guid] | None = None,
    run_async: bool = True,
) -> dict[str, Any]:
    """Version managed object, camera, and section tracks, their keyframes, and their links to retained TimeLiner tasks."""
    if mode == "audit_rebind":
        return simulation.rebind_scene(STATE, project_id, reference, live_scope, source_pairs or {}, run_async)
    return simulation.manage_scene(project_id, mode, request, reference, plan_id, state=STATE)


@mcp.tool(annotations=_additive("Evaluate managed animation"))
@_guard
def navis_animation_evaluate(
    project_id: quality.Key, scene: quality.Ref | None = None, times: simulation.Range = simulation.Range(),
    result_id: engineering_results.ResultId | None = None, limit: engineering_results.PageSize = 50,
    cursor: visual.Name | None = None, include_bounds: bool = False,
) -> dict[str, Any]:
    """Evaluate world-space motion, camera, appearance, and section keyframes without editing the working federation."""
    return simulation.evaluate(project_id, scene, times, result_id, limit, cursor, state=STATE, include_bounds=include_bounds)


@mcp.tool(annotations=_additive("Control managed simulation playback"))
@_guard
def navis_simulation_control(
    project_id: quality.Key,
    operation: Literal["prepare", "status", "play", "pause", "resume", "stop", "seek", "step_forward", "step_backward", "reset"],
    playback_id: engineering_results.ResultId | None = None, request: simulation.PlaybackRequest | None = None,
    position_s: simulation.Seconds | None = None,
) -> dict[str, Any]:
    """Control the managed timeline and inspect its current evaluated frame. Playback leaves the live document untouched."""
    return simulation.control(project_id, operation, playback_id, request, position_s)


@mcp.tool(annotations=_additive("Analyze sampled simulation clashes"))
@_guard
def navis_simulation_clash_analyze(
    project_id: quality.Key, request: simulation.ClashRequest | None = None,
    result_id: engineering_results.ResultId | None = None, limit: engineering_results.PageSize = 50,
    cursor: visual.Name | None = None, run_async: bool = True,
) -> dict[str, Any]:
    """Check sampled object motion and concurrent work packages using transformed bounds or loaded tessellation distances."""
    return simulation.clash(STATE, project_id, request, result_id, limit, cursor, run_async)


@mcp.tool(annotations=_read_only("Inspect scene rendering"))
@_guard
def navis_render_get_state(target_id: visual.Name | None = None) -> dict[str, Any]:
    """Inspect the current camera, render mode, lighting, scene image formats, and managed encoder availability."""
    return rendering.get_state(STATE, target_id)


@mcp.tool(annotations=_destructive("Configure scene rendering"))
@_guard
def navis_render_configure(
    display: visual.Display, preview: bool = True, target_id: visual.Name | None = None,
    expected_camera_state_id: visual.Name | None = None, expected_document_fingerprint: str = "",
) -> dict[str, Any]:
    """Preview or apply working-view render and lighting settings against the observed camera state."""
    return rendering.configure(STATE, target_id, display, preview, expected_camera_state_id, expected_document_fingerprint)


@mcp.tool(annotations=_additive("Export scene image and video sequences"))
@_guard
def navis_render_export_sequence(
    project_id: quality.Key, request: rendering.SequenceRequest | None = None,
    result_id: engineering_results.ResultId | None = None, limit: engineering_results.PageSize = 50,
    cursor: visual.Name | None = None, run_async: bool = True,
) -> dict[str, Any]:
    """Export an ordered set of viewpoints, milestones, camera scenes, or evidence images. An optional local encoder creates MP4."""
    return rendering.export_sequence(STATE, project_id, request, result_id, limit, cursor, run_async)


@mcp.tool(annotations=_additive("Manage engineering report templates", idempotent=True))
@_guard
def navis_report_manage_template(
    project_id: quality.Key,
    operation: Literal["list", "get", "preview", "apply", "export", "request_decision", "collect_decision"] = "list",
    template_id: quality.Key | None = None, version: quality.Version | None = None,
    request: review_reports.TemplateChange | None = None, plan_id: engineering_results.ResultId | None = None,
    decision: review.DecisionRequest | None = None, path: quality.FilePath | None = None, overwrite: bool = False,
    limit: engineering_results.PageSize = 50, cursor: str | None = None,
) -> dict[str, Any]:
    """List approved built-in templates and versioned project templates, or preview changes and request approval."""
    if operation in {"request_decision", "collect_decision"}:
        return review.decision(STATE, project_id, "template", operation, decision)
    if operation == "list":
        rows = [review_reports.default_template(f"builtin:{family}") for family in review_reports.FAMILIES]
        rows.extend(quality.REGISTRY.current(project_id, "template"))
        return quality.page(rows, [project_id, [(row["id"], row["version"]) for row in rows]], limit, cursor)
    if operation == "get" and template_id and template_id.startswith("builtin:"):
        return {"record": review_reports.get_template(project_id, quality.Ref(id=template_id, version=version or 1))}
    if operation == "export":
        if not path or not template_id:
            raise StateError("Specify a template and export destination.")
        record = (review_reports.get_template(project_id, quality.Ref(id=template_id, version=version or 1))
                  if template_id.startswith("builtin:") else quality.REGISTRY.get(project_id, "template", template_id, version))
        return validation.write_json(path, {"schema": "naviscoord.report-template/1", "template": record["definition"]}, overwrite)
    return quality.dispatch(project_id, "template", operation, record_id=template_id, version=version, plan_id=plan_id,
                            limit=limit, cursor=cursor, build=lambda: review_reports.template_changes(project_id, request))


@mcp.tool(annotations=_additive("Generate an engineering report from stored results"))
@_guard
def navis_report_generate(project_id: quality.Key, request: review_reports.ReportRequest,
                          run_async: bool = True) -> dict[str, Any]:
    """Generate a report with an approved template and stored model, validation, review or engineering evidence."""
    return review_reports.report(project_id, request, run_async)


@mcp.tool(annotations=_additive("Export a complete engineering schedule"))
@_guard
def navis_report_export_schedule(project_id: quality.Key, request: review_reports.ScheduleRequest,
                                 run_async: bool = True) -> dict[str, Any]:
    """Project complete property or quantity data into a versioned schedule with values, units and missing-value states."""
    return review_reports.schedule(STATE, project_id, request, run_async)


@mcp.tool(annotations=_additive("Package an engineering review handover"))
@_guard
def navis_report_package(project_id: quality.Key, request: review_reports.PackageRequest,
                         run_async: bool = True) -> dict[str, Any]:
    """Build a folder or ZIP handover and manifest with verified artifact references and explicit incomplete exports."""
    return review_reports.package(project_id, request, run_async)


@mcp.tool(annotations=_additive("Exchange local BCF 3.0 review issues", idempotent=True))
@_guard
def navis_review_exchange(
    project_id: quality.Key, operation: Literal["capabilities", "export", "preview_import", "apply_import"] = "capabilities",
    request: review_bcf.ExchangeRequest | None = None, plan_id: engineering_results.ResultId | None = None,
) -> dict[str, Any]:
    """Exchange local BCF XML 3.0 topics, comments, cameras, snapshots and verified IFC references."""
    if operation == "capabilities":
        return {"format": "bcf_xml", "versions": ["3.0"], "transport": "local_file",
                "supported": ["topics", "comments", "cameras", "snapshots", "verified_ifc_global_ids"],
                "validation": "buildingSMART BCF XML 3.0 schemas"}
    if operation == "apply_import" and plan_id and request is None:
        return review_bcf.apply_import(STATE, project_id, plan_id)
    if operation == "export" and request:
        return review_bcf.export(project_id, request)
    if operation == "preview_import" and request:
        return review_bcf.preview_import(STATE, project_id, request)
    raise StateError("Supply an exchange request or an import preview plan ID.")


ProjectMode = Literal["preview", "request_approval", "read_approval", "apply"]


@mcp.tool(annotations=_read_only("Inspect the active coordination document"))
@_guard
def navis_document_get_info(target_id: project.Target | None = None) -> dict[str, Any]:
    """Read the Phase 5 document generation, file format, dirty state, model revision, and operation limits."""
    return project.info(STATE, target_id)


@mcp.tool(annotations=_destructive("Open or create a coordination document"))
@_guard
def navis_document_manage(
    project_id: quality.Key, scope: project.Scope, mode: ProjectMode = "preview",
    request: project.DocumentRequest | None = None, apply: project.Apply | None = None,
    approval: project.Approval | None = None,
) -> dict[str, Any]:
    """Preview open or creation in one pinned session. Apply via a job after handling any unsaved work explicitly."""
    return project.native(STATE, project_id, scope, mode, operation=request.operation if request else None,
                          request=request, apply=apply, approval=approval)


@mcp.tool(annotations=_destructive("Inspect or change a model federation"))
@_guard
def navis_federation_manage(
    project_id: quality.Key, scope: project.Scope, mode: Literal["inspect", "preview", "request_approval", "read_approval", "apply"] = "inspect",
    request: project.FederationRequest | None = None, apply: project.Apply | None = None,
    approval: project.Approval | None = None, baseline_manifest: quality.Ref | None = None,
) -> dict[str, Any]:
    """Inspect sources or preview and apply a capability-gated federation change. Refresh acts on the full document."""
    if mode == "inspect":
        if request is None or request.operation == "refresh":
            return project.refresh_inspection(STATE, scope, baseline_manifest, project_id)
        if isinstance(request, project.Relink):
            return project.inspect_relink(STATE, scope, request)
        return {"status": "inspected", "operation": request.operation, **project.inventory(STATE, scope)}
    operation = request.operation if request else None
    if mode == "preview" and isinstance(request, project.Merge):
        request = project.inspect_merge(STATE, scope, request)
    if mode == "preview" and isinstance(request, project.Relink):
        request = project.prepare_relink(request)
    result = project.native(STATE, project_id, scope, mode, operation=operation,
                            request=request, apply=apply, approval=approval)
    if mode == "preview" and operation in {"refresh", "replace", "remove", "merge", "relink"} and "error" not in result:
        result["managed_animation_impact"] = simulation.scene_impact(project_id, scope.target_id, scope.expected_model_revision)
    return result


@mcp.tool(annotations=_additive("Manage expected project federation sources"))
@_guard
def navis_federation_manifest(
    project_id: quality.Key,
    operation: Literal["list", "inspect", "export", "preview_import", "apply_import", "compare", "validate", "propose_changes"] = "list",
    request: project.ManifestRequest | None = None, scope: project.Scope | None = None,
    plan_id: engineering_results.ResultId | None = None,
) -> dict[str, Any]:
    """Store versioned federation expectations and compare them with a pinned inventory. Import changes the register only."""
    return project.manifest_tool(STATE, project_id, operation, request, scope, plan_id)


@mcp.tool(annotations=_destructive("Publish a native NWD snapshot"))
@_guard
def navis_document_publish(
    project_id: quality.Key, scope: project.Scope, mode: ProjectMode = "preview",
    request: project.Publish | None = None, apply: project.Apply | None = None,
    approval: project.Approval | None = None,
) -> dict[str, Any]:
    """Preview publication options and require the project operator's decision before native NWD publication."""
    if mode == "preview" and request is not None and request.readiness_manifest is not None:
        manifest = request.readiness_manifest
        readiness = project.manifest_tool(STATE, project_id, "validate",
                                         project.ManifestRequest(manifest_id=manifest.id, version=manifest.version),
                                         scope, None)
        if not readiness["coverage"]["loaded_inventory_complete"] or any(
                row["severity"] == "error" for row in readiness["findings"]):
            return {"status": "blocked", "error": "federation_not_ready", "readiness": readiness}
    return project.native(STATE, project_id, scope, mode, operation="publish", request=request,
                          apply=apply, approval=approval)


@mcp.tool(annotations=_read_only("Read model transformation state"))
@_guard
def navis_transform_get_state(
    scope: project.Scope, model_guid: section.Name | None = None,
    path_ids: project_exchange.Paths | None = None,
) -> dict[str, Any]:
    """Read source-model transforms or original and effective transforms for revision-bound leaf geometry items."""
    if path_ids:
        if model_guid:
            raise StateError("Select either a source model or explicit geometry item paths.")
        return project.info(STATE, scope.target_id, limit=1, path_ids=path_ids,
                            expected_document_fingerprint=scope.expected_document_fingerprint,
                            expected_model_revision=scope.expected_model_revision)
    result = project.inventory(STATE, scope)
    if model_guid:
        result["source_models"] = [model for model in result["source_models"]
                                   if model["model_guid"].lower() == model_guid.lower()]
        if not result["source_models"]:
            raise StateError("The model GUID was not present in the observed federation.")
    return result


@mcp.tool(annotations=_read_only("Convert coordinates between explicit frames"))
@_guard
def navis_transform_convert_coordinates(
    source: transforms.Frame, destination: transforms.Frame,
    conversions: Annotated[list[transforms.Conversion], Field(min_length=1, max_length=1000)],
    scope: project.Scope | None = None,
) -> dict[str, Any]:
    """Convert points, vectors, or normalized directions using explicitly calibrated or verified native frames."""
    return transforms.convert(STATE, source, destination, conversions, scope)


@mcp.tool(annotations=_read_only("Check or propose coordination model alignment"))
@_guard
def navis_transform_alignment(
    operation: Literal["check", "propose"], request: transforms.Alignment, scope: project.Scope | None = None,
) -> dict[str, Any]:
    """Compare frame axes and trusted control points, or fit a proposed transform with residuals and coverage."""
    return transforms.assess(STATE, operation, request, scope)


@mcp.tool(annotations=_destructive("Preview, apply, or restore model placement"))
@_guard
def navis_transform_manage(
    project_id: quality.Key, scope: project.Scope, mode: ProjectMode = "preview",
    request: transforms.TransformRequest | None = None, apply: project.Apply | None = None,
    approval: project.Approval | None = None,
) -> dict[str, Any]:
    """Preview a supported native placement edit. Apply after the project operator approves the same preview."""
    if mode == "preview" and isinstance(request, transforms.Placement):
        request = transforms.placed_model(STATE, scope, request)
    return project.native(STATE, project_id, scope, mode, operation=request.operation if request else None,
                          request=request, apply=apply, approval=approval)


@mcp.tool(annotations=_read_only("Resolve an element to its authoring source"))
@_guard
def navis_integration_resolve_source(
    scope: project.Scope, path_ids: project_exchange.Paths, mappings: interrogation.ContextMappings | None = None,
    verify_uniqueness: bool = False,
) -> dict[str, Any]:
    """Return observed authoring identifiers and their provenance. Optional uniqueness verification is source-scoped."""
    return project_exchange.resolve_source(STATE, scope, path_ids, mappings, unique=verify_uniqueness)


@mcp.tool(annotations=_read_only("Prepare authoring application navigation"))
@_guard
def navis_integration_switchback(
    scope: project.Scope, path_ids: project_exchange.Paths, destination_application: section.Name,
    mappings: interrogation.ContextMappings | None = None,
) -> dict[str, Any]:
    """Resolve navigation targets and produce a structured handoff when no authorized application adapter is available."""
    resolved = project_exchange.resolve_source(STATE, scope, path_ids, mappings, unique=True)
    return {**resolved, "status": "handoff_ready", "destination_application": destination_application,
            "requested_action": "navigate_or_select", "destination_verification": "adapter_unavailable"}


@mcp.tool(annotations=_additive("Reconcile an external engineering handoff"))
@_guard
def navis_integration_reconcile_handoff(
    project_id: quality.Key, operation: Literal["preview", "apply"] = "preview",
    request: project_exchange.Return | None = None, plan_id: engineering_results.ResultId | None = None,
    scope: project.Scope | None = None,
) -> dict[str, Any]:
    """Import returned work against the original handoff. Preserve external claims for subsequent engineering review."""
    return project_exchange.reconcile(project_id, operation, request, plan_id, state=STATE, live_scope=scope)


@mcp.tool(annotations=_destructive("Inspect or manage external coordination links"))
@_guard
def navis_integration_manage_links(
    project_id: quality.Key, operation: Literal["list", "preview", "request_approval", "read_approval", "apply"] = "list",
    request: project_exchange.Link | None = None, plan_id: engineering_results.ResultId | None = None,
    source_id: quality.Key | None = None,
    scope: project.Scope | None = None, native_path_id: section.Name | None = None,
    native_request: project_exchange.NativeLink | None = None, native_apply: project.Apply | None = None,
    approval: project.Approval | None = None,
) -> dict[str, Any]:
    """Read or edit native and project-register links. Treat external references as inert metadata."""
    if scope is not None:
        if operation == "list" and native_path_id:
            return project.info(STATE, scope.target_id, limit=1, link_path_id=native_path_id,
                                expected_document_fingerprint=scope.expected_document_fingerprint,
                                expected_model_revision=scope.expected_model_revision)
        return project.native(STATE, project_id, scope, operation, operation="edit_links", request=native_request,
                              apply=native_apply, approval=approval)
    return project_exchange.links(project_id, operation, request, plan_id, source_id)


@mcp.tool(annotations=_read_only("Inspect configured external connections", external_provider=True))
@_guard
def navis_external_connections(connection_id: quality.Key | None = None, probe: bool = False) -> dict[str, Any]:
    """Inspect configuration, authorization evidence, project scopes, and enabled operations."""
    return external.status(connection_id, probe)


@mcp.tool(annotations=_read_only("Browse Autodesk projects, documents, and versions", external_provider=True))
@_guard
def navis_acc_documents(request: external.DocumentQuery) -> dict[str, Any]:
    """Browse configured Autodesk projects and folders, or compare verified staged and provider versions."""
    return external.documents(request)


@mcp.tool(annotations=_additive("Stage a selected Autodesk document version", external_provider=True))
@_guard
def navis_acc_download_model(request: external.Download, run_async: bool = True) -> dict[str, Any]:
    """Stage one authorized version, verify the downloaded file, and record its source lineage."""
    engineering_results.writes_allowed()
    if run_async:
        return engineering_results.JOBS.submit("acc_download_model", lambda _: external.download(request))
    return external.download(request)


@mcp.tool(annotations=_read_only("Query Autodesk project issues", external_provider=True))
@_guard
def navis_acc_query_issues(request: external.IssueQuery) -> dict[str, Any]:
    """Read issues using the configured Forma or BIM 360 project API."""
    return external.issue_query(request)


@mcp.tool(annotations=_additive("Plan or create Autodesk issues", external_provider=True))
@_guard
def navis_acc_manage_issues(
    request: external.IssueProposal | None = None,
    mode: Literal["inspect", "preview", "request_approval", "read_approval", "apply"] = "inspect",
    project_id: quality.Key | None = None, scope: project.Scope | None = None,
    plan_id: engineering_results.ResultId | None = None,
) -> dict[str, Any]:
    """Inspect issue proposals or apply approved creation and additive comments on a configured Forma connection."""
    if mode in {"inspect", "preview"} and request:
        proposal = external_writes.issue_preview(request)
        if mode == "preview" and proposal.get("write_support") == "configured_approval_required":
            if scope is None or (project_id is not None and project_id != request.local_project):
                raise StateError("Supply the current Navisworks scope and matching local review project.")
            return external_writes.prepare(STATE, request.local_project, scope, "forma_create_issues", request, proposal)
        return proposal
    if mode in {"apply", "request_approval", "read_approval"} and project_id and plan_id and request is None:
        return external_writes.execute(STATE, project_id, "forma_create_issues", mode, plan_id)
    raise StateError("Supply an issue proposal or the local project and approved preview ID.")


@mcp.tool(annotations=_read_only("Query cloud model coordination", external_provider=True))
@_guard
def navis_acc_query_coordination(request: external.CoordinationQuery) -> dict[str, Any]:
    """Read cloud coordination space model sets, selected versions, and available clash test summaries."""
    return external.coordination(request)


@mcp.tool(annotations=_additive("Plan or upload approved artifacts to Autodesk", external_provider=True))
@_guard
def navis_acc_publish_deliverables(
    request: external.Delivery | None = None,
    mode: Literal["inspect", "preview", "request_approval", "read_approval", "apply"] = "inspect",
    project_id: quality.Key | None = None, scope: project.Scope | None = None,
    plan_id: engineering_results.ResultId | None = None, run_async: bool = True,
) -> dict[str, Any]:
    """Inspect delivery intent or upload approved documents and explicit versions through a configured Forma connection."""
    if mode in {"inspect", "preview"} and request:
        proposal = external.plan_delivery(request)
        conn, _ = external.connection(request.connection_id, request.project_id)
        upload_capability = "forma_upload_version" if request.mode == "new_version" else "forma_upload_new"
        if conn.provider == "forma" and upload_capability in conn.write_operations:
            proposal["write_support"] = "configured_approval_required"
            if mode == "preview":
                if not project_id or scope is None:
                    raise StateError("Supply the local project and live document scope for operator approval.")
                return external_writes.prepare(STATE, project_id, scope, "forma_upload_new", request, proposal)
        return proposal
    if mode in {"apply", "request_approval", "read_approval"} and project_id and plan_id and request is None:
        if mode == "apply" and run_async:
            engineering_results.writes_allowed()
            return engineering_results.JOBS.submit("acc_upload_deliverables",
                    lambda _: external_writes.execute(STATE, project_id, "forma_upload_new", mode, plan_id))
        return external_writes.execute(STATE, project_id, "forma_upload_new", mode, plan_id)
    raise StateError("Supply an upload proposal or the local project and approved preview ID.")


@mcp.tool(annotations=_additive("Inspect or pull BCF server topic evidence", external_provider=True))
@_guard
def navis_bcf_sync(
    connection_id: quality.Key, project_id: quality.Key, remote_project_id: section.Name,
    direction: Literal["pull", "push"], topic_guid: section.Name | None = None,
    mode: Literal["inspect", "preview", "request_approval", "read_approval", "apply"] = "inspect",
    submission_revision: quality.Key | None = None, scope: project.Scope | None = None,
    plan_id: engineering_results.ResultId | None = None, issue: quality.Ref | None = None,
    topic_type: section.Name | None = None, topic_status: section.Name | None = None,
) -> dict[str, Any]:
    """Inspect topics or preview and approve a pull into the local review register, preserving local review decisions."""
    if mode == "inspect":
        return external.bcf_inspect(connection_id, project_id, remote_project_id, topic_guid, direction)
    if mode == "preview" and direction == "push":
        if not (issue and topic_type and topic_status and scope):
            raise StateError("Select a local issue version, destination BCF type and status, and the current document.")
        request = external.BcfPush(connection_id=connection_id, remote_project_id=remote_project_id,
                                   issue=issue, topic_type=topic_type, topic_status=topic_status)
        _, _, proposal = external.bcf_push_payload(project_id, request)
        return external_writes.prepare(STATE, project_id, scope, "bcf_push", request, proposal)
    if mode == "preview" and direction == "pull" and topic_guid and submission_revision and scope:
        request = external.BcfPull(connection_id=connection_id, remote_project_id=remote_project_id,
                                  topic_guid=topic_guid, submission_revision=submission_revision)
        proposal = external.bcf_pull(project_id, request)
        if proposal["status"] == "unchanged":
            return proposal
        return external_writes.prepare(STATE, project_id, scope, "bcf_pull", request, proposal)
    if mode in {"apply", "request_approval", "read_approval"} and plan_id:
        return external_writes.execute(STATE, project_id, "bcf_push" if direction == "push" else "bcf_pull", mode, plan_id)
    raise StateError("Supply a revision-bound BCF topic or the approved pull preview ID.")


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
