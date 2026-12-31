# Pruebas

## Qué corre sin Navisworks

Casi todo, y es deliberado: la lógica que tuvo errores se escribió sin
referencias a Autodesk precisamente para poder probarla en un runner sin
licencia.

```bash
cd server && python -m pytest tests -q       # motor, seguridad, targeting, empaquetado
dotnet run --project addin/NavisCoord.Tests  # lógica pura del add-in
python scripts/build_artifacts.py            # wheel + sdist, verificados leyéndolos
claude plugin validate .                     # manifiestos, contra el validador real
```

### Engineering analysis acceptance

Run `python -m pytest server/tests/test_engineering.py server/tests/test_mcp_surface.py` from the source environment. These tests cover point calculations, tessellated distance witnesses, closed-mesh volume, clearance evidence, portable revisions, takeoff coverage, and authorized exports.

### Project management acceptance

Run `python -m pytest server/tests/test_project_management.py server/tests/test_quality_review.py server/tests/test_mcp_surface.py` from the source environment. This covers the project MCP schemas, manifest versioning, transform units and matrix convention, alignment fits, source lineage checks, signed download handling, and uncertain-write receipts.

Use the disposable visibility fixture described below, with `spatial_sets` as the second plugin argument. Copy `Architecture.nwc`, `MEP.nwc`, and `Structure.nwc` from the installed `Samples/Getting Started` directory into that fixture directory before launching it. Run `python scripts/project_acceptance.py <fixture-directory>`. The script pins the PID recorded by the fixture, verifies the expected STL sources, checks a mixed-unit transformed control point, saves a checkpoint, opens an NWC, creates an NWF, appends two sources, and verifies revision invalidation, idempotent replay, duplicate refusal, and the publication approval gate.

Use a separate approved operator and provider fixture for publication, destructive edits, native transform writes, BCF API synchronization and Autodesk remote writes. Record actual readback and reopen evidence per host and provider before enabling those workflows for project data. [Project management setup](PROJECT-MANAGEMENT.md)

### Engineering analysis live fixtures

Use a disposable model with the source add-in for live checks. Submit captures for the intended target, poll with `navis_job_status`, and inspect coverage and evidence status before using the result. Mesh measurements are opt-in and describe the Navisworks tessellation. Bounding boxes provide clearance lower bounds. An empty Clash Detective run alone cannot establish compliance.

On Manage 2026, open the installed `Samples/Quantification/Autodesk_Hospital_Sample.nwf` fixture to check the read-only workbook adapter. Inspect the summary, page the item, resource, and object tables, then request a row by ID to inspect the available variables. Export the captured result with `navis_analysis_export`.

### Advanced simulation acceptance

Run `python -m pytest server/tests/test_advanced_simulation.py server/tests/test_mcp_surface.py` for source validation, scenario isolation, schedule and cost semantics, keyframe interpolation, playback state, and sampled clash results.

Use the disposable Manage fixture below for live verification. Pin the fixture session, read TimeLiner, preview and apply a task and custom appearance, and verify the returned task ID after save and reopen. Attach a known leaf, capture a schedule with attachment evidence, and query that task by its item path. Evaluate a planned date and generate a 3840×2160 still and a short image sequence. Verify a managed source publication preview refuses apply before the local approval decision, then verify a reviewed publication and sync preserve native attachments and leave locally edited source-owned fields unchanged. Configure and run a native TimeLiner-linked test and inspect the simulation timestamps.

For motion, verify a scratch frame changes the rendered position and restores the original leaf override before the next frame. Check pause, seek, stop, invalidation after source replacement, and cancellation during batch export. Record the SDK build and test native operations on each targeted host before widening the support claim. See [Advanced simulation](ADVANCED-SIMULATION.md) for setup.

### Quality and review acceptance

Run the focused checks with `python -m pytest server/tests/test_quality_review.py server/tests/test_mcp_surface.py`. They exercise versioned rules, typed outcomes, revision matching, issue deduplication, requirement traceability, waiver history, report formats, complete schedules, handover completeness, and BCF archive validation. The BCF tests use the bundled buildingSMART XML 3.0 schemas. The exchange fixture was also reopened and saved using IfcOpenShell `bcf-client` 0.9.0.

Use a disposable Manage federation and set `NAVISCOORD_REVIEW_OPERATORS` in the environment from which Navisworks starts. Its entries are separated by semicolons and use `project=DOMAIN\account`. Inspect `navis_capabilities`, stage a proposal with `request_decision`, open **Review decisions** on the NavisCoord ribbon, then use `collect_decision` to capture the engineer's recorded action. The MCP contract exposes no direct engineering approval. Collect decisions before closing the approval session.

Run a ruleset with a project ID and submission revision. Inspect binding and coverage gaps before publishing selected failed findings. Verify the issue links, apply a visual preview, and confirm restoration of temporary working state. Use `navis_report_generate`, `navis_report_export_schedule`, and `navis_report_package` to reconcile the final artifact manifest with the stored run and issue register.

On each supported Manage build, check native comments on viewpoints, selection sets, search sets, and clashes through create, status edit, deletion, and save/reopen. Native comment fields are read-only in the Manage 2026 SDK, so edit previews require explicit permission for a replacement identity and retain the old record in the event audit. Portable viewpoint transfer reports review-data losses. Native viewpoint XML and Quantification workbook export are available through the Navisworks UI. The working-view redline JSON methods documented in 2026 and 2027 do not establish a native saved-viewpoint round trip. Captured MCP image annotations have separate artifact references.

### Live visibility acceptance

Build the fixture add-in separately. It starts the production bridge with a disposable STL federation that includes nested hidden items, named selection and search sets, sample discipline and system properties, and two clash tests. The fixture handles its own lifecycle and writes its output beside the copied files.

```powershell
$fixture = Join-Path $env:TEMP ('NavisCoordVisibility-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $fixture | Out-Null
foreach ($part in 'a', 'b', 'c') {
    Copy-Item -LiteralPath 'scripts/fixtures/section-survey.stl' -Destination (Join-Path $fixture "visibility-$part.stl")
}
$targets = (Resolve-Path 'scripts/VisibilityFixture.targets').Path
$build = Join-Path $fixture 'bridge'
dotnet build addin/NavisCoord.Addin -c Release "-p:CustomAfterMicrosoftCommonTargets=$targets" "-p:AssemblyName=NavisCoordVisibilityFixture" "-p:OutDir=$build"
if ($LASTEXITCODE -ne 0) { throw 'Visibility fixture build failed.' }
$roamer = 'C:\Program Files\Autodesk\Navisworks Manage 2026\Roamer.exe'
$model = Join-Path $fixture 'visibility-a.stl'
$addin = Join-Path $build 'NavisCoordVisibilityFixture.dll'
$arguments = "-OpenFile `"$model`" -AddPluginAssembly `"$addin`" -ExecuteAddInPlugin VisibilityFixture.NCVP `"$fixture`""
Start-Process -FilePath $roamer -ArgumentList $arguments -WindowStyle Hidden
```

After the fixture writes `visibility-bridge.txt`, run `python scripts/visibility_acceptance.py "$fixture"` in the server Python environment. The test pins the fixture target, applies previews through the source MCP tools, saves a disposable NWF, reopens it, and checks the saved viewpoint's exact hidden and required flags. It closes the fixture instance when finished. Pass `--keep-open` to inspect that instance afterward.

For a large-model check, use an isolated add-in instance with copies of the installed Navisworks sample federation. Measure `visibility_get_state(capture=True, run_async=True)`, a source-model isolation preview and apply, and restoration. Record the node count, elapsed time, and job status response time. The SDK-free planner tests also cover a branch with 200,000 children.

On Navisworks Manage 2026, a federation of the Hospital Architectural, Hospital Structural, and Bathcity North samples contained 186,854 nodes. Capture took about 17 seconds, isolation preview and apply took 47 and 45 seconds, and restoration preview and apply took 26 and 49 seconds. Job status calls took at most 35 ms in that run. Isolation kept 20,158 geometry items visible by setting two root flags, and restoration returned to 86,015 visible geometry items.

### Live visual interaction acceptance

Start a fresh disposable visibility fixture from the instructions above. Append `visual` after the fixture directory in the plug-in arguments to include a reviewed viewpoint and a save/reopen check. Run `python scripts/visual_acceptance.py "$fixture"`. It pins the fixture bridge by PID and port, verifies camera fit, projection and orbit, restores working checkpoints, creates and activates a native camera viewpoint, exchanges a portable manifest, and applies and restores appearance. The fixture closes unless you pass `--keep-open`. Run independently against each applicable Navisworks SDK and record the exact host build. See the [visual interaction guide](VISUAL-INTERACTION.md) for tool and frame conventions.

### Live model search and selection acceptance

Launch the disposable fixture above, then run the search and selection
acceptance script before the visibility script. Each script starts from
the fixture's original state, so launch a fresh fixture for the second run.

```powershell
python scripts/model_search_acceptance.py "$fixture"
```

The fixture checks native measurement variants using declared source units,
compares metric and imperial diameter strings, and exercises the
chilled-water search, selection, isolation, coloring, and sectioning workflow.
The script selects the fixture by the PID in its marker and validates the
source model names before it applies changes.

For the benchmark, copy the Manage sample files
`Autodesk_Hospital_Architectural.nwc` and
`Autodesk_Hospital_Structural.nwc` from `Samples/Quantification` into
the fixture directory before launching it. Append `benchmark` to the
plug-in arguments after the fixture directory and run:

```powershell
python scripts/model_search_acceptance.py "$fixture" --benchmark
```

The benchmark reports node count, search time, result bytes, the observed
working-set change, and the maximum job-status round-trip time. It also
checks cancellation, complete-result selection, Revit Element ID lookup,
and native instance occurrences found in the sample. On Manage 2026, a
run over 83,598 nodes counted the federation in 3.2 seconds and found
5,272 keyword matches in 10.2 seconds. The first page used about 25 KiB,
status calls took at most 29 ms, and the observed working-set change was
50 MiB.

### Live model interrogation acceptance

Use the disposable visibility fixture build above. Append `interrogation` after the fixture directory in the plug-in arguments, then run the source acceptance script after `visibility-bridge.txt` appears.

```powershell
python scripts/interrogation_acceptance.py "$fixture"
```

This mode adds a local fixture property on an ancestor, one inert HTTPS reference and a translated geometry item. It tests native value decoding, scoped properties and schema, full-result table and statistics, missing-value filtering, ancestry, bounds, comparison, hyperlinks, stale revisions, and the clash-export handoff. Before applying fixture changes, it checks that interrogation preserved selection, visibility, clipping and the document’s modified flag. It then applies guarded selection, isolation, sectioning and appearance changes and saves a fixture viewpoint. The script closes the disposable process unless `--keep-open` is supplied.

For a larger read, launch the same fixture in the existing `benchmark` mode with copies of both Autodesk Hospital sample NWC files. Run the interrogation benchmark against that fixture.

```powershell
python scripts/interrogation_acceptance.py "$fixture" --benchmark
```

The script runs three projected table jobs against a complete search result and reports inspected objects, wall time, first-page bytes and the longest status call. A Manage 2026 run inspected 1,167 objects. The three jobs took 2.90 s, 0.59 s and 1.03 s. Status calls took at most 28 ms and the largest first page was about 10.3 KiB. Run benchmark trials on the release workstation before using them as thresholds.

With both disposable sessions open, a cursor and an explicit path request from the first session were rejected on the second. A read job submitted to the second session was cancelled in read-only mode after retargeting the first. The Manage 2026 event probe logs revision observations in `interrogation-revision-events.txt`. Neither item transform overrides nor user-property edits advanced the revision in the fixture. Use a new initial call to see edits made after a timestamped capture. Additional release checks in the [implementation plan](MODEL-INTERROGATION-PLAN.md) cover the 2024 and 2025 builds, importer-specific property units, additional localizations, verified grid levels, and external property providers.

### Live spatial and native set acceptance

Use the disposable visibility fixture setup above and append `spatial_sets` after the fixture directory in the plug-in arguments. Run this check against the source server and the fixture's bridge.

```powershell
.venv-build/Scripts/python.exe scripts/spatial_sets_acceptance.py $fixture
```

The fixture opens copies of the survey STL, applies a rotated and scaled feet-based source transform, and checks the reported bounds in federation metres. The script checks nearest-result paging, spatial comparison, stale filtered membership, static creation from every page, native search creation and evaluation, verified membership updates, nested folders, rename and move, result-based isolation and appearance previews, section queries, live clash sides, dependency-blocked deletion, recursive deletion, and idempotent replay. Its native replacement probe verifies both explicit and search-set GUIDs, comments, and attached Clash Detective and TimeLiner sources after an explicit save and reopen of a disposable NWF.

Identity-preserving set replacement is enabled for Manage 2026 API file build `23.3.1460.83`. Repeat the native probe against the installed SDK and application before enabling any other build. The public route returns `migration_capability_unverified` on hosts without a verified replacement profile. Appearance Profiler and external dependencies are reported as unverified in delete previews.

Spatial reads use bounding boxes in federation world coordinates. Complete pages retain a shared `result_ref` for ten minutes within the cache budget. Consumers verify candidate membership and relevant bounds again before reuse, including changes that do not emit a model revision event. Continuation pages are pages of the captured snapshot. Broad scans can use `run_async=true`, with cooperative cancellation between native calls.

On Manage 2026, a top-five geometry scan evaluated 22,465 bounds in 1.90 s on the architectural Hospital sample and 42,623 bounds in 8.52 s on the architectural and structural federation. Job status calls took at most 28 ms. These are workstation observations. A separate detached comparison used 20 selective region queries each on 10k, 100k, and 500k synthetic boxes. The scan averaged 1.53, 16.78, and 79.56 ms per query. An in-memory R-tree took 65, 840, and 4,573 ms to build and at most 0.024 ms per query with exact post-filtering. The two paths agreed on every match. The add-in uses a scan and avoids index build and invalidation costs.

### Autopruebas de PowerShell

Los scripts de release llevan la suya dentro, porque son la parte del sistema
que toca la instalación del usuario y la que ningún runner sin licencia puede
ejercitar de otro modo:

```powershell
pwsh -File scripts\NavisworksSafety.ps1 -SelfTest       # compuerta de procesos (pura)
pwsh -File scripts\RestoreSafety.ps1 -SelfTest          # resolución de rutas de restauración
pwsh -File scripts\FindNavisworks.ps1 -SelfTest         # descubrimiento de instalaciones
pwsh -File scripts\Assert-PublicArtifacts.ps1 -SelfTest # detección de rutas filtradas
pwsh -File scripts\Test-SmokeRestore.ps1                # ciclo Backup/Install/Restore completo
```

`Test-SmokeRestore.ps1` es el que más se acerca a lo real: apunta `$env:APPDATA`
a un sandbox temporal único y corre el ciclo entero —incluida la sustitución del
DLL— **sin tocar ninguna instalación**, contra una versión inventada (9999) que
no existe en ninguna máquina. Demuestra tres cosas:

1. Un plugin de terceros sobrevive intacto al ciclo completo.
2. Un add-in que **no** estaba instalado antes desaparece tras `Restore`.
   Copiar de vuelta solo lo respaldado dejaba el DLL puesto para siempre
   mientras el script anunciaba «restaurado».
3. Un manifiesto manipulado —una fila cuyo `Original` apunta fuera de la raíz
   aprobada— aborta y **no** escribe en el destino que pedía. Antes, `Restore`
   copiaba exactamente ahí, porque leía `$row.Original` de un CSV que vive en
   `%TEMP%`. Ahora la ruta se **deriva** de la versión y de la ruta relativa
   validada; el CSV es dato, nunca autoridad.

La compuerta `Assert-NoNavisworks` **no admite excepciones**. Una versión
anterior de esta prueba escribía un marcador `.naviscoord-sandbox` que la
desactivaba, para poder correr con Navisworks abierto; eso convertía «cualquier
cosa capaz de crear un archivo en el directorio de plugins» en «cualquier cosa
capaz de apagar la única protección que impide sustituir un DLL en uso». Se
quitó. La compuerta ya no recibe parámetros: ni `-Force`, ni `-Skip`, ni
marcador, ni variable de entorno.

Lo que se prueba en su lugar está en `scripts\NavisworksSafety.ps1`, que separa
la **decisión** de la **observación**:

- `Test-NavisworksSafety` es pura: recibe una lista de procesos y devuelve
  `clear` / `blocked` / `indeterminate` con su evidencia. Las pruebas la llaman
  con listas inventadas —`Roamer`, `ROAMER`, `Roamer.exe`, una entrada sin
  nombre legible, una enumeración fallida— y por eso **ninguna prueba depende
  de que haya, o no haya, un Navisworks abierto**.
- `Get-NavisworksProcesses` es la única que mira el sistema, y distingue «no
  hay ninguno» de «no pude averiguarlo». Lo segundo bloquea: *fail-closed*.
- La autoprueba comprueba estructuralmente que la decisión no consulta el
  disco ni el entorno, y que la compuerta no expone ningún parámetro.

La consecuencia es honesta: con Navisworks abierto, `Test-SmokeRestore.ps1`
**omite** las fases que mutan el árbol y lo dice. Lo que sí corre siempre es el
rechazo del manifiesto manipulado, porque el plan de restauración se construye
antes de la compuerta.

### Concurrencia, con procesos de verdad

`test_runtime_lock.py` levanta **procesos reales**, no hilos: dos hilos no
demuestran exclusión entre procesos. Todos esperan a un mismo instante de reloj
antes de competir, porque sin esa barrera la prueba medía el arranque del
intérprete y no el lock.

Dos preguntas distintas:

- **Solo uno construye**, con la contención garantizada por la barrera.
- **Los intervalos de tenencia son disjuntos**, que es la propiedad que el lock
  promete y no depende del planificador ni de la carga. Todo rechazo, además,
  tiene que demostrar que agotó su plazo: uno que llegue antes es un defecto
  distinto y no vuelve a leerse igual que un plazo vencido.

Esa segunda prueba encontró tres defectos que la primera no podía ver:

| Defecto | Síntoma |
|---|---|
| Lock ilegible tratado como corrupción | `O_EXCL` crea el archivo **vacío** y el contenido se escribe después; un competidor que mire en medio leía cero bytes y recibía «revísalo a mano» al instante, sin respetar su timeout |
| `release()` mentía | Un `unlink()` dentro de `except OSError: pass`; en Windows, un lector con el archivo abierto impedía el borrado, y el lock sobrevivía a todos los procesos que sabían de él |
| Reparse comprobado tarde | `resolve()` **sigue** un junction, así que la comprobación miraba el destino y autorizaba borrarlo |

`lock_denied` es un desenlace legítimo y está contemplado: en Windows un archivo
marcado para borrado responde `ACCESS_DENIED` en vez de «ya existe».

### Python

| Archivo | Cubre |
|---|---|
| `test_engine.py` | Motor: filtro, clustering, severidad, causas raíz |
| `test_levels.py` | Normalización de niveles |
| `test_discovery.py` | Detección de estructura del modelo |
| `test_interop.py` | Handoff, worklist, tablas de Power BI |
| `test_safety.py` | Escapado de markup, inyección CSV, política de rutas |
| `test_regressions.py` | Los dos bugs funcionales, con el fallo antiguo asertado |
| `test_targeting.py` | Sesiones, targeting, estado por documento, capacidades |
| `test_packaging.py` | Launcher degradado, runtime, manifiestos, versiones |
| `test_mcp_surface.py` | Inventario de herramientas y sus esquemas |
| `test_imaging.py` | Opciones de imagen, control de calidad por píxeles, escalera de reintentos, recuento del PDF |

### C#

`NavisCoord.Tests` es un runner de consola, no un framework: todo lo probable
fuera del hilo de UI no tiene dependencias NuGet, y añadir xunit sería un
grafo de paquetes para aserciones que caben en dos archivos. `dotnet run` es
el comando y un exit distinto de cero es la señal.

Cubre precedencia de reglas, operadores de búsqueda, nombres de nivel, series
repetidas, pureza de vistas, envelope de mutación, idempotencia, máquina de
estados de trabajos, política de rutas, formatos de guardado, esquema de
perfil, registro de sesiones, capacidades y **el encuadre de las imágenes de
interferencia** (`FramingTests.cs`).

El encuadre está ahí y no en Python por la misma razón que todo lo demás de
esa lista: un encuadre malo **no lanza excepción**, renderiza. El único sitio
donde el fallo es visible son las coordenadas, así que la aritmética se
escribió sin una sola referencia a Autodesk para poder afirmarlas sin licencia.
Cada caso es una imagen que salió mal en un modelo real, reducida a los números
que la produjeron; la aserción recurrente no es «la cámara está a 4,2 m» sino
«las dos cajas caen dentro de [-1, 1] en pantalla».

### Lo que se asserta y suele olvidarse

- Que el escapado funciona **según ReportLab**: se parsea el resultado y se
  comprueba que el texto renderizado es igual al payload — y en paralelo, que
  **sin** escapar ReportLab sí interpreta la etiqueta, para que el guardia no
  se pruebe a sí mismo.
- Que una coordenada negativa **no** se neutraliza en el CSV.
- Que el bug del color existía: el test calcula la inferencia antigua y
  comprueba que daba el lado contrario.
- Que cerrar una sesión no borra la otra.
- Que un `Dictionary` reordenado no cambia el veredicto de disciplina.

## Lo que NO puede correr aquí

Requiere Navisworks Manage abierto con un federado real. Estas comprobaciones
no están automatizadas y deben repetirse antes de cada release que cambie el
add-in; la evidencia histórica del final de este documento no sustituye esa
corrida.

### Guardado

- [ ] `navis_save_as` a un `.nwf` local: escribe, y cerrar/reabrir conserva
      sets, tests, resultados y grupos.
- [ ] La verificación post-guardado detecta un no-op: apuntar a un archivo de
      solo lectura y comprobar que reporta `failed`, no `completed`.
- [ ] Con un `.nwfacc` de ACC abierto: `navis_save` se rechaza con la razón
      correcta y `navis_capabilities` lo declara **antes**.
- [ ] `navis_save_as` desde un documento de ACC emite el aviso de que subir a
      la nube es un paso manual.

### Multiinstancia

- [ ] Dos Navisworks abiertas: dos archivos de sesión, dos puertos.
- [ ] Cerrar una: la otra sigue funcionando y el puntero de compatibilidad se
      repunta a la viva.
- [ ] Una mutación sin `navis_target` se rechaza con ambas listadas.

### Trabajos

- [ ] `navis_run(run_async=True)` sobre un federado grande, y comprobar que
      `navis_health` y `navis_job_status` **responden durante** la corrida.
- [ ] Cancelar un `workflow/group_levels` a mitad: reporta `partial` con lo
      verificado.
- [ ] Cancelar un `workflow/run`: dice que no puede y por qué.

### Cierre y salida

- [x] `navis_close_document(disposition="require_clean")` rechaza un documento
      modificado sin abrir el cuadro de guardado (Navisworks 2026, 2026-08-15).
- [x] `disposition="save"` guarda, verifica y deja un documento vacío;
      `disposition="discard"` solo descarta cuando se pidió explícitamente
      (Navisworks 2026, 2026-08-15).
- [x] `navis_exit` entrega primero la respuesta HTTP y después cierra la
      aplicación; el MCP solo devuelve `completed` al desaparecer el PID.
- [x] Forzar un diálogo desde otro complemento: la primera implementación de
      `navis_exit` agotó su plazo y devolvió `partial`, no un éxito falso. El
      mismo tercero también puede mostrar UI después de `MainDocument.Clear()`;
      ver [SAVING.md](SAVING.md).

### Cinta

- [ ] Con el complemento instalado aparece la pestaña propia **«NavisCoord»**,
      con el panel «Puente» y **un solo** botón, «Estado del puente». Los seis
      anteriores vivían en «Tool add-ins» y duplicaban herramientas MCP.
- [ ] El botón informa antes de actuar: muestra versión y CORRIENDO con puerto
      o DETENIDO, y pregunta con «No» por defecto. Pulsarlo y responder «No»
      deja el puente **como estaba** — consultarlo no puede matarlo.
- [ ] La pestaña aparece con su icono propio, no con la llave genérica. Si
      falta la pestaña entera, el sospechoso es `NavisCoordRibbon.xaml`: un
      namespace equivocado no da error, simplemente no dibuja nada.

### Permisos

- [ ] Confirmar la DACL real de `%LOCALAPPDATA%\NavisCoord\sessions` con
      `icacls` tras un arranque limpio.
- [ ] Aflojar los permisos a mano y comprobar que el aviso aparece en
      `bridge.log`.

### Imágenes de interferencia

- [ ] Repetir la corrida de encuadre sobre un federado distinto al usado en el
      registro de abajo, y comprobar que ninguna imagen se descarta por
      `clash_not_contained` con los dos elementos visibles en ella.
- [ ] `hide_unrelated_geometry` sobre un modelo con importación CAD: comprobar
      que el aviso `isolation_level_too_wide` aparece en vez de colgar el hilo
      de UI.
- [x] Modo `plan` sobre un cruce real de MEP denso: **verificado en píxeles**
      (2026-08-16). De `0,0 % / 0,0 %` rechazado a `1,06 % / 0,81 %` aceptado
      sobre el mismo cruce, con dos causas distintas —proyección ortográfica y
      recorte por sobreexposición— medidas por separado.
- [x] `hide_unrelated_geometry`: **corregido y confirmado en vivo**
      (2026-08-16, Navisworks Manage 2025, bathcity). El antes y el después,
      sobre el mismo cruce:

      | | antes | después |
      |---|---|---|
      | `unreadable` | **140** | **0** |
      | `hidden_items` | **0** | **136** |

      Los 154 hermanos se reparten ahora sin residuo: 14 supervivientes,
      4 duplicados y 136 ocultados. La imagen resultante muestra los dos
      elementos con el contexto fuera, que es lo que el aislamiento promete.

      Dos hipótesis cayeron por el camino, y las tumbó la propia
      instrumentación:

      | Medición | Qué descartó |
      |---|---|
      | `items=2 ancestors=20 siblings=3474 hiding=0` | items desprendidos del árbol: uno desprendido no tiene ancestros, y aquí se recorrieron 20 |
      | `skipped[survivor=14 hidden=0 duplicate=0 null=0 unreadable=140]` | **140 de 154 hermanos ilegibles**: `ModelItem.IsHidden` LANZA sobre lo que devuelve `ancestor.Children` |

      No estaban ocultos ni eran supervivientes: la propiedad por elemento
      reventaba y el `catch` los saltaba en silencio. La consulta a nivel de
      documento (`Models.IsHidden`) sí los resuelve, y es la que se usa ahora,
      con la propiedad como respaldo y `null` —«nadie sabe»— como tercer caso.

      La lección va con el arreglo: **un `catch` que continúa sin contar
      convierte un fallo en un silencio**. El contador por motivo es lo que
      cerró esto en una sola corrida después de dos hipótesis equivocadas.
- [ ] `background_color` con `background_restore_color`: comprobar visualmente
      que el fondo vuelve al que estaba. No se puede automatizar — el API de
      2026 escribe el fondo y no lo lee.

### Corrección del color

- [x] Comprobado dentro de Navisworks 2026 sobre cruces reales (2026-08-14).
      Ver «Ejecutado dentro de Navisworks» más abajo.
- [ ] Confirmación **visual** de que lo rojo es lo que debe moverse. Sigue
      abierta y no se puede automatizar: la API 2026 no expone ningún getter
      de apariencia, así que el píxel solo lo verifica un ojo humano.

## Imágenes de interferencia, dentro de Navisworks (2026-08-16)

Federado de coordinación real abierto en limpio: 1 documento, 2.701 resultados
de choque en 13 tests entre disciplinas. **Solo lectura**: no se creó ningún
set, test ni grupo, y no se guardó nada. El complemento probado es el compilado
de esta rama, instalado temporalmente en lugar del que había y **restaurado
verificando el hash** al terminar.

| Qué | Evidencia |
|---|---|
| Encuadre | 6 de 6 imágenes aceptadas **al primer intento**; los dos elementos dentro del cuadro y el volumen de interferencia contenido en las seis, por proyección de las ocho esquinas de cada caja |
| Los dos elementos, en píxeles | lado A entre 4,0 % y 5,7 % del cuadro; lado B entre 0,08 % y 0,40 %, contados por matiz sobre el color que el complemento reportó haber aplicado |
| Huella del documento | idéntica antes y después (`9acf68b0…`) |
| Recuento del informe | `requested 6 / generated 6 / embedded 4 / failed 0 / rejected 2`, con `side_b_not_visible` como motivo de los dos descartes, impreso en su página |
| Encuadre demasiado ancho | corregido: la vecindad crecía 1,5 anchos de cruce por cara. Un cruce de 10 m se encuadraba a **87 m** con el elemento pequeño en el 1,5 % del cuadro; con la fracción correcta, **24 m** |
| Falso rechazo por velado | corregido: el clasificador por proporción de canales midió un tubo rojo claramente visible en **0,01 %** del cuadro y descartó 6 imágenes buenas. Por matiz: 0,40 %. Piso de saturación medido en el propio render — elementos 0,49/0,58, cielo y contexto 0,15/0,09 |
| Contención en perspectiva | corregido: la cara cercana de la caja del cruce se salía del cuadro que la aritmética afín aprobaba; daba `clash_not_contained` sobre imágenes correctas y gastaba dos renders de más. Tras el arreglo el informe pasó de 2 a 4 imágenes embebidas de 6 |
| Aislamiento sobre items desprendidos | corregido: `hide_unrelated_geometry` lanzaba «Only valid for ModelItem in a document» y tiraba la captura entera; ahora salta el item, lo nombra y sigue |
| Modo `plan` | corregido y verificado: la ortográfica metía el forjado y todo lo de arriba delante del cruce con el velo multiplicándose, y el recorte por sobreexposición perdía el otro lado. `0,0 % / 0,0 %` → `1,06 % / 0,81 %` sobre el mismo cruce |
| Sobreexposición | corregido: un conducto (245,166,35) renderizado de canto y muy iluminado sale como (255,255,140) —matiz 37° → 60°— y se contaban 7.704 píxeles suyos como fondo. El clasificador modela la exposición hacia adelante |
| Diagnósticos del complemento | corregido: `visual` y `notes` llegaban al servidor y no al llamante, así que la investigación del aislamiento leía `null` mientras la respuesta traía el motivo |
| **Documento marcado como modificado** | **no evitable.** Recién abierto `false`; tras `clash/export` `false`; una imagen con color, aislamiento, rejilla y fondo desactivados —única mutación, la cámara— `false` → `true`. Navisworks renderiza la vista actual y no expone cámara fuera de pantalla. Nada se guarda, la huella no cambia y todo se restaura; el informe lo avisa en `images.document_note` |

Lo que **no** se pudo ejercitar en esta corrida: el modo `plan` sobre un cruce
real devolvió un render sin ninguno de los dos colores mientras los modos en
perspectiva del mismo cruce salieron bien. Queda en la lista de arriba.

## Ejecutado dentro de Navisworks (2026-08-14)

Escenario temporal levantado con copias de samples de Autodesk y un perfil
desechable, sobre Navisworks Manage 2026. Nada de esto corre en CI; queda
aquí como registro de lo que se comprobó de verdad y con qué evidencia.

| Qué | Evidencia |
|---|---|
| Cruces reales | 5 resultados en un test creado por `clash/matrix`, tras `build_sets` verificado releyendo (13 799 / 43 402 / 13 935 elementos) |
| `source_file` en el export | `north.nwd` y `west.nwd` en los 10 elementos; 0 % sin clasificar tras el arreglo (antes: 100 %) |
| Color por responsable | Los elementos pintados son **exactamente** los de la disciplina responsable, contrastados contra `elements_by_discipline`; intersección 0 con el lado inamovible. La regla anterior pintaba el lado equivocado en **4 de 4** |
| `group_levels` | 1.ª pasada: 5 sueltos → 1 grupo, `moved 5`, `verified 5`, `failed 0`. 2.ª y 3.ª: `requested 0`, sin grupos duplicados. `result_count` constante en 5 |
| Resultados sin nivel | Agrupados bajo `SIN NIVEL`, la clasificación explícita — no se pierde ninguno |
| `clash/apply_rules` | Match positivo 5/5; token de modelo distinto → 0; categoría inexistente → 0; aplicación real `verified 5 / mismatch 0` releyendo; `only_new` no reincide; reversible a `New` |
| `RefreshSession` | El archivo de sesión lleva la huella real del documento al abrirlo, por evento y sin sondeo |
| `GET /health` anónimo | Exactamente `ok`, `version`, `pid`, `busy`; ningún campo sensible |
| Sesión muerta | Un proceso terminado a la fuerza queda como obsoleto y no se ofrece como destino |

**No se pudo probar con estos samples** (geometría CAD sin muros, tubos ni
manguitos): detección de pasos sin definir. Se cubre con un test de
integración que entra por `ClashExport.from_json` con un payload copiado de
una respuesta real del bridge —
`TestPenetrationEvidenceSurvivesFiltering::test_whole_pipeline_from_a_bridge_payload`—
que prueba el contrato de ingesta, **no** que el detector acierte en un
edificio concreto.

## Las cuatro tools de paridad, dentro de Navisworks (2026-08-14)

Mismo montaje temporal, con el MCP corriendo **desde el wheel instalado en un
venv limpio** —no desde el árbol— para que lo probado sea lo que se publica.
`tools/list` desde ese paquete: **46 herramientas**, las cuatro presentes.

> El conteo es el de esa fecha y no se actualiza: este apartado es el registro
> de una corrida, no el inventario vigente. En 0.3.0 son **50** —`navis_clash_image`
> entre ellas—, y el número exacto lo dice `tools/list`, no este documento.

El perfil usado es el desechable. En esa corrida el paso de reglas todavía
leía el perfil del complemento desde disco en vez del cargado por MCP, así
que se redirigió `LOCALAPPDATA` del proceso de Navisworks a una carpeta
temporal: **el perfil corporativo no interviene en ninguna de estas pruebas.**

Ese comportamiento cambió después de esta corrida: `navis_load_profile` envía
ahora el perfil al complemento y es el que se aplica (ver «Un solo perfil, de
verdad» en el CHANGELOG). La redirección de `LOCALAPPDATA` sigue siendo la
forma correcta de aislar la prueba, pero ya no es lo único que separa el
perfil corporativo de una corrida de verificación.

| Qué | Evidencia |
|---|---|
| `navis_build_search_sets` en seco | `status=planned`, `requested=2`, `applied=0`, `verification_source=not_applicable` |
| …real | `status=completed`, `verified=2`, `failed=0`, `created=[TMP-ALFA, TMP-ZONA]`, `document_reread` |
| Precedencia del alcance | el mismo criterio bajo `west`/`north`/`east` resuelve `west.nwd`/`north.nwd`/`east.nwd` respectivamente |
| Alcance que no casa | `failed=1`, `requested=0`, con el motivo explícito en `errors` |
| Idempotencia de sets | repetir con `replace_existing=False` → `created=[]`, `unchanged=[TMP-ALFA, TMP-ZONA]`, sin carpetas duplicadas |
| `navis_list_search_sets` | relee lo escrito; `kind` distingue carpeta / explícito / búsqueda; solo una llamada y ninguna escritura |
| `navis_apply_clash_rules` positivo | 5 de 5 en seco, `changed=0` |
| …negativo | otro token de modelo → 0 de 5 |
| …real | `matched=5`, `changed=5`, `verified=5`, `mismatch=0`, `document_reread` |
| …idempotencia | repetir con `only_new=True` → `matched=0`, `changed=0` |
| …reversión | vuelta a `New`, 5 de 5, dentro del documento temporal |
| `navis_run_rules_workflow` | job `queued → completed`; `requested=5`, `applied=5`, `verified=5`, `failed=0`, `document_reread`; pares tomados del perfil (`SET-ZONA VS SET-ALFA`) |
| …idempotencia | repetir → `requested=0`, `applied=0` |
| Autenticación | las cuatro rutas nuevas responden **401** sin token |
| Regresión de `/health` | sigue devolviendo exactamente `ok`, `version`, `pid`, `busy` |
| Regresión de `RefreshSession` | tras `save_as` la huella cambia y el archivo de sesión la sigue |

## Los cuatro arreglos de endurecimiento, dentro de Navisworks (2026-08-14)

Navisworks Manage 2026, add-in público 2026 instalado temporalmente sobre una
copia de `bathcity` en `%TEMP%`, con `NAVISCOORD_OUTPUT_ROOTS` apuntando a una
carpeta temporal. Se habla HTTP directamente con el complemento, no a través
del servidor MCP, para que lo ejercitado sea el binario público recién
compilado. **47 comprobaciones, 0 fallos.**

| Qué | Evidencia |
|---|---|
| Perfil: mismo checksum en ambos lados | Python calculó `e0bca9adfbc48aeb` para el perfil A y el complemento devolvió `e0bca9adfbc48aeb` sobre el contenido recibido |
| El perfil corporativo NO se usa | Sin perfil enviado, `profile/info` responde `profile_not_found`; el perfil de empresa que había junto al DLL nunca aparece, porque no se llama `naviscoord-profile.json` y el complemento público no lo busca |
| `workflow/rules` usa el perfil ENVIADO | Sella el resultado con el checksum de A, y con el de B tras cargar B; `profile_source: explicit_mcp` |
| Cambiar de perfil cambia lo aplicado | Con B, Configurar crea la carpeta `BETA` y el test `BETA VS BETA`; con A no aparece ninguna |
| Checksum mentiroso | `profile_checksum_mismatch`, y sigue vigente el perfil anterior |
| Perfil congelado durante una mutación | `profile/load` y `profile/reset` responden `profile_locked` mientras corre un job; el job recuerda su `profile_checksum` |
| Límite de cuerpo en bytes | 700 000 caracteres `ñ` = 1 400 016 bytes → **413**; el listener sigue respondiendo `health` después |
| Cuerpo truncado | `{"canonical": "sin cerrar` → **400**. Antes daba 200: el lector permisivo lo reparaba y el handler actuaba sobre medio payload. **Este defecto lo encontró esta prueba, no la suite** |
| Junction que escapa | `…\nvc-smoke-out\escapa\robado.nwf` (junction a `…\nvc-smoke-outside`) rechazado nombrando el enlace y el destino real; `applied 0` |
| Ruta normal | Aceptada, `status: planned`, sin errores |
| Cancelación honesta | Un `workflow/configure` en curso responde `cannot_cancel_running`, **sin** marcar `cancel_requested`; repetirlo no inventa otro veredicto |
| `GET /health` anónimo | Exactamente `ok`, `version`, `pid`, `busy` |
| Sin token | 401 en toda ruta autenticada |

Restauración verificada: **29/29 archivos con hash idéntico**, los demás
plugins de terceros de la máquina intactos, ninguna sesión fantasma, y los
temporales de la prueba eliminados por ruta literal.

## Guardado, cierre y salida del binario 0.2.3 (2026-08-15)

Navisworks Manage 2026 abierto mediante su API de Automation, con el DLL
público 0.2.3 cargado desde una carpeta temporal y un sample NWD de Autodesk.
Los complementos instalados se apartaron por ruta literal y se restauraron al
terminar; el archivo NWF de salida volvió a la carpeta temporal de la prueba.

| Qué | Evidencia |
|---|---|
| `require_clean`, ensayo | `planned`, `would_close_document=true` |
| Documento modificado | un set real con 9 elementos; `require_clean` devolvió `failed=1` y mantuvo el documento abierto |
| `discard` | `completed`, `applied=1`, `verified=1`; segunda lectura: `document_open=false` |
| `save_as` | `.nwf` local escrito y verificado |
| `save` al cerrar | set real con 9 elementos; guardado anidado `completed/verified=1`; documento vacío después |
| Diálogo de tercero | con un complemento de gestión de conjuntos cargado apareció «No hay plugin que abra (null)» después de `Clear()`; sin él, la misma ruta quedó silenciosa |
| `navis_exit`, primera implementación | la instancia Automation tenía `Process.MainWindowHandle=0`; respuesta `partial`, PID todavía vivo —sin éxito falso |
| `navis_exit`, corregido | `Application.Gui.MainWindow.Handle` + `WM_CLOSE`; `completed`, `application_exit_verified=true`, PID ausente |

## Guardia de documento del binario 0.3.1 (2026-08-16)

Navisworks Manage 2026 lanzado dos veces desde disco, cada instancia con su
documento. El DLL instalado se respaldó con `Smoke-AddinSwap.ps1 -Mode Backup`,
se sustituyó por el de `dist\addin\2026\` y se restauró al terminar: 21
archivos con hash idéntico, 0 discrepancias. Los modelos son los avatares que
Navisworks trae (`Dummy01`, `Construction Worker 01`), copiados a una carpeta
temporal — ningún modelo de cliente participó, y lo que se mide aquí es a qué
documento va la escritura, no qué contiene.

Las dos sesiones publicaron `addin_version: 0.3.1.0`, así que lo que se probó
es el binario del release y no el compilado del árbol.

Una precisión: el DLL ejercitado aquí es anterior al arreglo del veredicto
—«Falló: sin detalle»— que esta misma corrida destapó y que entró después en
la 0.3.1. Ese cambio vive en `WorkflowText`, que es presentación y no toca el
guardia de documento ni ninguna ruta de escritura, así que las filas de abajo
siguen valiendo; pero el binario que se publique no es, byte a byte, el que
abrió estas dos instancias.

| Qué | Evidencia |
|---|---|
| Dos instancias, huellas distintas | `aa0f784b24a2d27c` (TORRE-A) y `04fbeb130f8945a4` (TORRE-B); `navis_sessions` → `count=2` |
| La vía de lectura elige sola | sin target, `navis_current_target` resolvió a la instancia **más reciente** y lo advirtió en `note` |
| Las cuatro del fallo | `build_sets`, `build_clash_matrix`, `run_tests`, `reset_appearance` → `target_ambiguous`, ninguna llegó al puente |
| Las tres ya guardadas en 0.3.0 | `apply_groups`, `set_status`, `save_viewpoints` → `target_ambiguous` |
| El ensayo también | `dry_run=true` de `build_sets` y `build_clash_matrix` → rechazado |
| Rechaza la ambigüedad, no la escritura | con TORRE-A elegida la misma llamada pasó, con `document_fingerprint_before=aa0f784b24a2d27c` |
| `expected_document_fingerprint` | declarando la huella de TORRE-B con TORRE-A activa → `stale_state`, «No se tocó nada» |
| Con rastro observable | `save_as` sin target y con huella ajena no creó archivo; con la huella correcta escribió el `.nwf` (3.303 B) |
| Perfil a ambos lados | `navis_load_profile` → `addin.synchronised=true`, mismo checksum `1af3ac155ff10059` |
| Asíncrono no bloquea | durante `navis_run(run_async=True)`, `navis_health` respondió en 4–45 ms |
| Test vacío no da verde falso | el avatar trae un test con selecciones vacías: `workflow/run` devolvió `failed` con la advertencia «siguen en New», no `completed` |
| `require_clean` con cambios | `failed`, `applied=0`, error explícito, documento **abierto** después |
| `save` al cerrar | `completed`, `was_modified=true`, `document_open_after=false` |
| `discard` | dentro de `navis_exit`: `was_modified=true` y advertencia de que se descartó por elección explícita |
| `navis_exit` | `completed`, `application_exit_verified=true`, `verification_source=process_liveness`; PID ausente |
| Sesión muerta | tras matar el proceso, `navis_sessions` → `count=0` y la sesión listada en `stale` |
| Pestaña en la cinta | **NavisCoord** visible con su icono, junto a las demás pestañas (captura) |

Lo que esta corrida **no** cubrió, y sigue pendiente:

- **ACC**: no hay ningún `.nwfacc` en esta máquina, así que el rechazo de
  `navis_save` sobre un documento de nube no se probó.
- **«Estado del puente»**: la pestaña se confirmó por captura, pero el diálogo
  no se abrió a mano. Que informa sin alterar se apoya en `StatusReport()`
  —sin efectos secundarios por construcción— y en las pruebas de C#.
- **`save_as` con reapertura**: se verificó que el `.nwf` se escribe; no se
  cerró y reabrió para confirmar que sets, tests y grupos siguen ahí.
- El flujo 0-1-2-3 corrió sobre un avatar de un solo modelo, así que
  `build_sets` planificó cero conjuntos: el enrutamiento se comprobó por la
  huella que reporta cada comando, no por un conjunto creado.

## Cobertura

No se persigue un porcentaje. La regla es más estrecha y más útil: **toda
corrección de un bug llega con una prueba que falla con el código anterior**.
Si no se puede escribir, se dice en el PR y se explica por qué.
