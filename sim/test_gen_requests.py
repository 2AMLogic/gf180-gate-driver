#!/usr/bin/env python3
"""Every `klt sim` request generator still reproduces its committed bytes.

Stdlib-only, no ``klt``, no PDK, no ngspice -- runs on the PDK-free CI runner
alongside the other generator self-tests (``.github/workflows/ci.yml``). It reads
the committed request set from the tracked tree with ``git ls-files``, so it runs
from a git checkout of the repository.

Why this exists (issue #424): ``gen_requests.request()`` gained three parameters
when the item-5 requests were sharded to carry the ratified DR-0016 / DR-0020
corner bounds (``9721e39``), and ``pex/gen_pex_requests.py`` -- which imports and
calls it -- kept the old 4-argument call for two weeks. Nothing noticed: no test
imported either generator, and the ``verification/signoff/README.md`` item-7
reproduction command whose *first line* is that script was never executed in CI.
The committed requests are the inputs of cited, append-only sign-off evidence, so
the failure mode is not a crash in production -- it is that the documented way to
regenerate graded evidence silently stops working.

The check is deliberately byte-level rather than structural. Every generator
writes ``json.dumps(..., indent=2) + "\\n"`` straight into the committed tree, so
a reformat is indistinguishable from a content change once it lands; pinning the
bytes means a regenerated request that differs from the one the evidence was
measured against fails here instead of being committed as if nothing moved.

Issue #441 widened this in two directions. It covers **all three** generators now
-- ``sim/uvlo-trip-verification/klt/gen_requests.py`` owns the four requests
behind the graded item-5 UVLO and drive-rail rows and had the identical exposure
with nothing guarding it -- and all three now take their process axis and request
envelope from ``sim/harness/klt_request.py`` instead of each carrying a hand-typed
copy, so this byte comparison is also what pins the shared module (and, through
it, ``harness/corners.py``'s five MOS bundles) against the committed requests.
Issue #556 added a fourth, ``sim/uvlo-reference-study/klt/gen_startup_requests.py``
(the DR-0024 gate-3 startup grid), over the same shared scaffolding, so the same
pinning covers its twelve committed request files. Issue #624 closed the last
gap: that generator also emits the four trip requests beside them (the #412 /
#457 / #555 studies' hand-copied ``request-*trip*.json``) from the trip
generator's own ``trip()``, which it loaded by path, so every committed request
file under ``sim/*/klt/`` is generator-backed and pinned here.

Issue #750 removed that by-path load: the trip builder and the UVLO corner
assembly live in ``harness/klt_uvlo.py``, both UVLO generators import it
directly, and the byte comparison below runs each generator from a sandbox
holding the harness package and its own script alone, so a generator that
reaches into another testbench's ``klt/`` fails on its own merits.

Issue #560 added the two post-layout drive generators (nominal and 6 V stretch
requests for the no-RC and RC extracted DUTs of both drive facets) and, with
them, a second check class: the requests' effective limits are compared
against each facet's ``testbench/tb.json`` ``checks`` -- every check carried
at its tier-appropriate bound, the 45 nominal and 15 stretch PVT points
covered exactly once -- so a bound that drifts from its manifest fails here
even when the generator still reproduces its own committed bytes.

Issue #686 closed the gap that second check class left open: both post-layout
drive generators re-typed every bound in Python, so a manifest edit moved the
manifest comparison but regenerated the same bytes. They now read their
bounds from their own manifests at generate time (as the oxide-safety
generator already did), both drive manifests are mirrored into the sandbox,
and a third drive test class edits a sandbox manifest, regenerates, and reads
the bound back off the regenerated request.

Issue #727 moved the three DR-0001 bounds both UVLO entry points score with
(``FALLING_RANGE`` / ``RISING_RANGE`` / ``RESPONSE_MAX_S``) into the
constants-only ``harness/uvlo_limits.py``, imported by the runner and the trip
generator alike. A fourth UVLO check class pins the import itself -- the
runner's names are the shared module's own objects, the generator's requests
carry the shared values, and neither entry point re-types a bound -- because
until then the committed-byte comparison alone was what held two separate
literal copies in agreement.

Issue #744 did the same for the two levels both paths *measure* at -- the
lockout crossing and the OUT-low proxy, now ``harness/uvlo_levels.py`` --
which the runner and the trip generator had each defined under their own
names with nothing comparing the two. The fifth UVLO check class pins that
import the same way, and additionally re-loads all three entry points with the
shared module's levels replaced to show the standalone extractors, the trip
and response requests and the startup hold limits all move with them while the
generator's own response trigger stays put.

Issue #745 moved the two sweep axes both UVLO entry points traverse onto
``harness/corners.py``: ``run_uvlo_trip.py`` had re-typed the five MOS
``.lib`` sections and the three temperatures, ``klt/gen_requests.py`` re-typed
the temperatures again, and the reference-study generator's default grid
follows that copy. A sixth UVLO check class pins the read -- the runner's
tables are the harness module's own objects, both entry points' axes equal the
harness's, the runner hands exactly those to its campaign, and neither entry
point re-types an axis.

Issue #718 turned the claim above -- every committed request file under
``sim/*/klt/`` is pinned here -- from a hand-list into a check. The committed
requests a generator owns are no longer typed out beside ``SCRIPTS``: they are
the ``request-*.json`` files ``git ls-files`` tracks in the generator's own
directory, and the generator must write exactly that set in its sandbox. A
request a generator writes but nobody commits fails, so does a committed request
its generator no longer writes, and so does a ``request-*.json`` tracked under
``sim/`` beside no generator in ``SCRIPTS``.

Issue #731 moved the unsharded drive requests' sweep grid -- the PEX pair and
both post-layout facets' nominal / stretch requests -- onto the harness's own
axes (``harness/corners.py``'s MOS corner set, default temperatures, tied
nominal rail points and opt-in stretch point), read through
``harness/klt_drive.py``. Neither the byte comparison nor the typed-out axes
of the drive tests can tell a generator that *reads* the grid from one that
restates it, so a fourth drive test class edits the sandbox harness grid on
every axis, regenerates, and reads the axes back off the requests.

Issue #755 finished #731 for the oxide-safety postlayout generator, the one it
left on four typed-out axes: this facet's checks are tier-independent, so each
of its requests carries the whole grid, the nominal and the stretch rail
points together. The harness-grid edit class reads that concatenation back
off them too.

Issue #737 reads back, off the committed startup requests, the measurement
parity the reference-study generator now builds in: its settled core-alive row
and its two below-window output checks are each one definition, so every
stimulus that carries the row carries the same one.

Issue #754 pinned the one claim the committed bytes cannot show about
``harness/klt_uvlo.py``: its builders hand out containers of their own. Until
then ``base()`` aliased the module's ``TEMPS`` and the caller's ``temps`` /
``supply_v`` straight into a request (``klt_request`` only shallow-copies the
mapping), so every request built in one process shared one temperature-axis
list -- and a copy renders identically, which is why the byte comparison
never saw it either way.

Issue #761 moved the drive requests' transient command onto the same footing.
Both drive builders typed out ``"0.1n 700n"`` while each facet's manifest
carried that command as the one ``analyses`` entry the harness simulates, so a
facet that lengthened its local sweep went on submitting 700 ns requests and no
comparison could see it. ``harness/klt_drive.py`` now translates the manifest's
single ``tran`` command into the request's ``analysis``, and a fifth drive test
class edits a sandbox manifest's stop time, regenerates, and reads ``analysis``
back off the requests -- one with-uvlo facet's edit against the other
post-layout bench's committed bytes through the #686 class's single-facet run,
since #942, and every drive request and the attribution controls through the
#784 class's combined runs, since #913 and #925. The class's own in-process
check of the shared parser -- the two builders called directly under a
patched ``transient_analysis``, their call list held exactly -- went with
#956, which reads the parser's mark off the 17 requests the combined run
emits instead.
``GeneratorsRejectMalformedTransientCommands`` checks missing, bare, and
duplicate ``tran`` commands across the drive and oxide-safety CLIs.

Issue #766 did the same for the one sweep the #731 work left restated: the
item-5 drive-rail assertion. ``uvlo-trip-verification/klt/gen_requests.py``
typed the three nominal points and the stretch point out beside the Sec.3
limits they are graded against, so a change to the harness's ``vdrv`` rail
moved every other request that sweeps the drive rail and left the assertion
exercising its old voltages. The two rail requests now take the named rail's
nominal points through ``corners.supply_points`` and its stretch values from
``extra_v`` -- their limits stay the spec's, so a stimulus outside the band
still fails -- and a UVLO rail test class edits the sandbox rail, regenerates,
and reads the stimulus back off the two rail requests with the limits and
the supply-free trip and response requests held where they were, and fails
generation on a rail with no stretch point.

Issue #768 did the same for the ``tran`` step and stop of the two UVLO
experiments. ``run_uvlo_trip.py`` typed ``tran 10n 40u`` and ``tran 0.05n
2000n`` into the two control blocks it composes itself, while
``harness/klt_uvlo.py``'s trip builder -- behind the sign-off trip request
and the reference study's four -- and the sign-off generator's response row
typed the same two argument strings as ``analysis.args``, and nothing
compared the standalone decks with the requests that restate them. The four
places now read ``harness/uvlo_transient.py``, and a UVLO transient test
class pins the import and moves the shared step sizes to read the command
back off both decks and all twenty committed UVLO requests: the five trip
and one response requests move in ``analysis.args`` alone, the twelve
startup and two rail requests keep their bytes.

Issue #760 did the same for the two post-layout drive generators. The
with-UVLO one loaded the plain one from its sibling testbench's ``klt/`` by
file path to reach its four-file writer (issue #584), so moving the plain
script, or changing what it imports at import time, broke with-UVLO
regeneration, and the byte comparison's sandbox copied that sibling in as a
special case. The measurement assembly, request builder and writer now live
in ``harness/klt_drive.py``; both CLIs import the writer and pass their own
directory (the with-UVLO CLI adding its three 200 ns probes), the sibling
allowlist is back to the PEX generator alone, the classes that called the
plain CLI in-process now call the harness module, and a sixth drive test
class pins that the CLIs bind the shared writer and that the committed
requests are it over each body.

Issue #778 did the same for the schematic drive bench's two item-7 entry
points. ``pex/gen_pex_requests.py`` imported the item-5 CLI
``../gen_requests.py`` as a module, by putting its directory on ``sys.path``,
and ``gen_attribution_requests.py`` imported the builder and the probe filter
from that CLI out of the script directory, so the #424 breakage was one item-5
signature change away from repeating, and the byte comparison's sandbox
copied the CLI in as its last sibling exception. The schematic request builder
(``schematic_request``) and PEX probe filter (``pex_measurements``) now live
in ``harness/klt_drive.py``. The committed-byte comparison runs the PEX
generator with its harness and manifest in a sandbox without the item-5 CLI
(#783).

Issue #781 did the same for the oxide-safety requests' `wave` step, the one
transient command #761 left typed out: the step-based facet takes its
``analysis`` per step, and its generator wrote ``"20p 200n"`` there while the
facet's own manifest carried that command as the one ``analyses`` entry the
harness simulates. The step now takes it through
``harness/klt_drive.transient_analysis`` like the drive requests, and
``OxideSafetyRequestsFollowTheManifestTransientCommand`` checked that binding
in process until #871 moved the check off the generator's import style onto
its output. Since #934, ``OxideSafetyRequestsFollowTheManifestMeasCards``
edits a sandbox manifest's stop time, regenerates, and reads ``analysis`` back off
both requests' `wave` steps with every other field held where it was.

Issue #789 did the same for the five timing and sample cards of that same
`wave` step, the measurements #781 left typed out beside its transient: the
two TRIG/TARG delay cards and the three ``FIND ... AT=`` samples were
Python literals in the generator while the facet's own manifest carried
them as the ``meas tran`` lines behind ``t_plh``, ``t_phl``,
``vout_hi_abs``, ``vout_lo_abs`` and ``vdrv_now`` -- the lines the harness
renders into every local deck -- so a sample time or a trigger level edited
in the manifest moved the local sweep and left both requests on the old
one. The generator now reads each card off its manifest command and renders
it under the step's name (``hi`` / ``lo`` / ``drv`` for the three samples),
and ``OxideSafetyRequestsFollowTheManifestMeasCards`` edits all five sandbox
commands, regenerates, and reads the cards back off both requests with
every other field held where it was -- beside the #781 class's stop time in
one sandbox since #934 -- and fails generation on a card with no, two, or
not a transient command of its kind behind its name.

Issue #784 did the same for the UVLO probes every drive request with UVLO
carries. ``harness/klt_drive.uvlo_probes`` typed the three ``FIND`` commands
out at 200 ns and took the lockout node from each caller, while both
with-uvlo manifests carried those commands as the ``meas tran`` lines
``measure`` aliases the probes to -- the lines the harness renders into every
local deck -- so a manifest's sample time could move and leave the requests
reporting the same measurement names for a different instant of the input
pulse. The helper now reads each probe's command through its manifest alias,
and a seventh drive test class edits a sandbox sample time per bench,
regenerates, and reads the probes back off the seven shards, the PEX pair,
the four attribution controls and the four extracted requests with every
other field identical -- through one sandbox with the #761 class's stop
time since #925 and the schematic manifest's source-current bound edit
since #932 -- and fails generation on a probe with no, two, or not a FIND
command behind its alias.

Issue #792 generated the attribution controls once for the checks that use
the ordinary checkout.
``test_attribution_changes_only_the_dut_at_the_stretch_corner`` compared them
with the committed stretch PEX request, and
``SchematicDriveGeneratorsShareTheHarnessBuilder`` ran the same CLI into a
second temporary directory to compare each request with the shared builder
byte for byte, so a generator failure failed twice and the setup was kept
twice. Both comparisons now read the one run's files, each leg under its own
``subTest``; the comparison of all nine outputs with and without the item-5
CLI stayed its own test, as it did for #783.

Issue #793 closed the gap #784's helper left between a CLI and the writer
it feeds. Both post-layout drive CLIs write through the harness's one writer
(#760), but the with-UVLO CLI read its ``testbench/tb.json`` once itself for
its three probe rows while ``write_requests`` reopened the same file for the
transient command and the bounds, so one invocation read the manifest twice
and a manifest saved in between wrote four valid-looking requests that each
mixed two revisions of the testbench: the probes of the first read, the
sweep duration of the second. The writer now takes the manifest its caller
parsed; each CLI loads its own once and passes that one object on.
``PostlayoutDriveClisReadTheirManifestOnceAndBuildEachTierOnce`` --
``PostlayoutDriveClisReadTheirManifestOnce`` until #1072 -- loads each CLI
under a manifest loader that returns a later revision on a second call, and
reads all four requests back as the first revision throughout.

Issue #796 retired the two source-shape checks that #768's transient class
opened with, on the operator's ruling: that the entry points' names are the
shared module's own objects, and that no entry point's source types a
``tran`` argument. A comment quoting the default command in the runner failed
the scan while changing no deck or request, and a render site hardcoded to
today's value already fails one of the class's two behavioural tests, which
read the command back off the decks and requests and do not care how a module
imports or documents it. The committed-output check and both behavioural
tests stay, and hold the four places to the one definition.

Issue #798 made one fixture of the setup the manifest-edit classes each kept
a copy of. ``DriveRequestsFollowTheManifestTransientCommand`` (#761),
``OxideSafetyRequestsFollowTheManifestTransientCommand`` (#781),
``DriveRequestsFollowTheManifestUvloProbes`` (#784) and
``OxideSafetyRequestsFollowTheManifestMeasCards`` (#789) each mirrored the
generator inputs into a temporary tree, rewrote their ``tb.json`` and ran a
generator script with an invocation and a success message of their own, so a
change to how an edited manifest is isolated, run or reported had four places
to move. All four now stand on ``EditedManifestSandbox``: one ``_sandbox``
that gives each call a fresh mirror with the named manifests edited, and one
generator invocation with its one success diagnostic. The per-class edits and
assertions, the two calls that run the attribution CLI itself -- with its
output-directory argument, from the repo root -- and the byte comparison's
one-generator sandbox are where they were.

Issue #800 stood ``PostlayoutDriveGeneratorsReadTheirManifests`` (#686) on
the same fixture. It had kept its own ``_sandbox``, ``_generate`` and
``_generate_ok`` beside the four classes #798 unified, so a change to how an
edited manifest is isolated, run or reported still had a second place to
move. It now hands its one (facet, edit) pair to the inherited ``_sandbox``
and its generators' paths, relative to the mirrored ``sim/``, to the
inherited runner; its edits and assertions are where they were.

Issue #809 moved the ratified typical falling trip (``FALLING_TYP``, 3.6 V,
DR-0001 Decision 4) into ``harness/uvlo_limits.py`` alongside the three
scored bounds (#727). ``run_uvlo_trip.py`` had defined ``FALLING_TYP`` for
its target paragraph (``DR0001_TARGETS_PROSE``, #454) and
``uvlo-trip-verification/klt/gen_requests.py`` repeated the same 3.6 V
literal as ``RESPONSE_TRIG_V``, so updating that ratified target took two
source edits. Both now read ``harness/uvlo_limits.py`` while keeping the
documented extraction distinction (the standalone runner times response from
each corner's own measured falling trip; KLT uses the fixed typical value).
``UvloTypicalFallingTripHasOneDefinition`` verifies this behaviourally:
moving the shared ``FALLING_TYP`` (3.6 V -> 3.7 V) moves the runner's target
paragraph and ``request-response.json``'s trigger clause while leaving the
runner's per-corner response extraction and the other three UVLO requests
unchanged.

Issue #814 regenerated under the edited default key once for both groups of
``DefaultProcessSetHasOneDefinition``'s assertions. Since #757 two tests had
each called ``_regenerate_under_full``, which stages the same sandbox, edits
the same key and launches all seven generators to check the same output
inventory: one held every default-following request to the ``full`` axis, and
the other held the seven schematic shards byte for byte and the startup
control to ``tt``, so a generator failure failed twice and the sandbox was
kept twice. One test now makes the one run and keeps every assertion, each
request under its own ``subTest``.

Issue #813 narrowed what the attribution sandbox stages. ``_mirror_attribution``
copied ``layout/`` and ``design/netlist/`` whole -- with them every historical
DRC, LVS and ERC report, so ordinary signoff work grew the disk this test
needs, by about 18 MiB per sandbox and two sandboxes at once in the
sibling-CLI isolation check -- until the copy hit ``ENOSPC`` on a runner with a
nearly full 512 MiB ``/tmp``. It now stages ``ATTRIBUTION_INPUTS``: the layout
module and the two modules it imports, the schematic it reads and the two
committed extracted DUTs its bodies include by path, each at its
repository-relative path, about 0.6 MiB in all. A dependency the generator
gains is staged there explicitly; an unstaged import or read fails in the
sandbox on its own merits.

Issue #812 retired the two source-shape checks that #744's measurement-level
class opened with, on the operator's ruling: that the four modules bind
``LOCKOUT_LEVEL_V`` / ``OUT_LOW_V`` as the shared module's own objects, and
that no entry point's source assigns those names. Importing
``harness.uvlo_levels`` and assigning
``LOCKOUT_LEVEL_V = uvlo_levels.LOCKOUT_LEVEL_V`` reads the shared value and
emits identical requests yet failed the assignment scan, and reading the
levels through the module directly failed the attribute-identity check.
``UvloMeasurementLevelsHaveOneDefinition`` now covers every startup row that
depends on the shared levels (below-window holds, slow-ramp assert and
release, settled lockout, 5 V hold lockout, brownout OUT and re-release, and
graded dead-init) beside the standalone extraction checks and the trip and
response requests, while keeping the generator's fixed response trigger
independent.

Issue #829 replaced the last source-shape check in
``UvloRecordProseRendersTheRatifiedTargets`` with an output one, on the ruling
#796 and #812 made: the check located the DR-0001 target paragraph by the
literal assignment ``DR0001_TARGETS_PROSE = (`` and its closing line, so an
ordinary type annotation on that assignment failed CI while the rendered
paragraph -- which the byte comparison pins -- was unchanged. The paragraph is
now rendered by ``run_uvlo_trip.py``'s ``_dr0001_targets_prose()``, the
function ``build_record`` calls, and the class edits each target on the runner
and renders again: the rising and hysteresis typicals, either end of both trip
ranges, and each of the response limit's two occurrences must move their own
phrase and nothing else. The typical falling trip stays with
``UvloTypicalFallingTripHasOneDefinition``'s edit of the shared module.

Issue #831 retired the source scan #745's sweep-axis class closed with, on
the same ruling: it located the literal ``SECTIONS = `` / ``TEMPS = ``
spelling in two modules and required the right-hand side to name
``harness/corners.py`` without a digit, and forbade either UVLO generator to
assign an axis at all. A type annotation on the runner's ``TEMPS`` failed it
while the value, every deck and every request stayed as they were, and a
scan keyed on two assignment names cannot see a re-typed axis assigned under
another name. ``UvloSweepAxesHaveOneDefinition`` now makes the one check
that can tell an axis *read* off the harness from a re-typed copy that
agrees with it today: a sandbox harness gets its default temperatures
replaced and its ordered ``mos`` set reversed, the standalone runner is
loaded out of that tree with the campaign replaced, both UVLO generators run
in it, and the runner's two campaign axes and every written request's grid
are read back -- with the study's explicit ``tt`` / 27 C negative control
keeping its single point. The identity and equality checks, the
committed-byte comparison and the other UVLO classes stay, and hold the
entry points to the one definition.

Issue #836 took the exact assignment match out of the transient class's
generator edit, on the same ruling. ``_regenerate`` located each constant's
literal ``NAME: str = "value"`` in the sandbox copy of
``harness/uvlo_transient.py`` and required it exactly once, so switching the
trip constant to single quotes failed the generator regression before either
generator ran, while no deck or request moved. It now appends the two
overrides to that copy, as ``UvloTypicalFallingTripHasOneDefinition`` appends
its ``FALLING_TYP``, and reads the same twenty requests back: the five trip
and one response requests move in ``analysis.args`` alone, the twelve startup
and two rail requests keep their bytes.

Issue #840 took the exact source match out of the two harness-grid edits, on
the same ruling. ``UvloSweepAxesHaveOneDefinition`` and
``UnshardedDriveRequestsFollowTheHarnessGrid`` each located the literal
``(-40.0, 27.0, 125.0)`` and ``"mos": (...)`` text in the sandbox copy of
``harness/corners.py`` and required each exactly once, so switching the MOS
table to single quotes failed both fixtures before either exercised a
consumer, while no request moved. Both now append their edited axes to that
copy, as ``UvloTypicalFallingTripHasOneDefinition`` appends its
``FALLING_TYP``, and read the same axes back: the runner's campaign axes and
every UVLO request's grid, and every unsharded request's process,
temperature and supply axes -- the unsharded edit in
``DefaultProcessSetHasOneDefinition``'s sandbox since #963.

Issue #824 retired the two structural tests that #760's drive class opened
with, on the operator's ruling: that both post-layout CLIs bind
``write_requests`` -- and the with-UVLO CLI its ``uvlo_probes`` -- as the
shared module's own objects, and that neither CLI's source defines a
``measurements`` / ``request`` / ``write_requests`` function or mentions
``importlib``. A with-UVLO CLI that imported the harness by name and
delegated through a forwarding function reproduced every request byte yet
failed both. The isolated CLI regeneration already refuses a CLI that
reaches for its sibling's script, the builder comparison holds every
committed request to ``harness.klt_drive.request()`` byte for byte until
#959 below, the probe order and bounds check holds the with-UVLO rows to
their manifest until #1157 below, and
``PostlayoutDriveClisReadTheirManifestOnceAndBuildEachTierOnce`` (#793)
fails a second manifest read; the class's in-process CLI loader went with
the two tests.

Issue #959, on the operator's ruling, took that drive class's builder
comparison off the committed bytes: it serialized the builder's dictionary
with a second two-space formatter, the production writer's formatting
specified independently, so a formatting edit of
``klt_request.write_request`` failed all eight builder subtests even once
the isolated CLI regeneration reproduced the regenerated bytes. The
builder's output now takes a JSON round trip, which turns its
temperature tuple into the file's array, and is compared with the parsed
committed request -- every field, nested rows and list order. The exact
bytes, indentation and key order included, stay pinned by the isolated CLI
regeneration alone.

After #832, ``SchematicDriveGeneratorsShareTheHarnessBuilder`` compares the
seven committed item-5 shards and both PEX requests with the shared builder's
output, and verifies that attribution generates identical files with and
without the item-5 CLI. Since #875 the same test also holds the bare tree's
attribution requests against the builder's output (#792) and checks their
bodies and the derived DUT.

Issue #835 retired the two structural checks #727's grading-limit class
opened with, on the operator's ruling: that the runner's names are the shared
module's own objects, and that no entry point's source re-types a bound -- a
scan that located the literal ``FALLING_LIMITS = `` / ``RISING_LIMITS = `` /
``RELEASE_FLOOR_V = `` spellings and required the first line of each to carry
no digit. Annotating the derived mapping failed the scan while emitting
identical requests, and a bound copied into a ``dict()`` call across several
lines passed it. ``UvloGradingLimitsHaveOneDefinition`` now makes the one
check that can tell a limit *read* off the harness from a stale copy that
agrees with it today: editing each trip minimum, trip maximum and the
response maximum independently fails its runner verdict on a passing
synthetic corner. With all three limits patched together, the JSON written by
both generators carries the edited trip windows, sign-off response maximum and
study release floors. The test also checks those files with the committed limits.

Issue #842 retired the identity check #745's sweep-axis class opened with, on
the operator's ruling: that the runner's ``CORNERS`` / ``CORNER_SETS`` /
``DEFAULT_TEMPERATURES_C`` and ``harness/klt_uvlo.py``'s
``DEFAULT_TEMPERATURES_C`` be the shared module's own objects. A consumer
reaching the same tables through the ``corners`` module reads the same axes
and emits identical requests yet failed the attribute-identity check.
``UvloSweepAxesHaveOneDefinition`` now pins the read by behaviour alone: beside
the two axis edits, the sandbox ``corners.py`` gets the first MOS section of
its ``tt`` bundle replaced, and that section is read back off the runner's
campaign arguments and the ``tt`` entry of every written request -- which is
what refuses a runner that takes the ``mos`` order off the harness but its
sections out of a private table, without constraining import style.

Issue #864 made one helper of the isolated CLI run three classes each kept a
copy of. ``GeneratorsReproduceCommittedRequests``'s byte comparison (#441)
ran each generator through ``_run_in_sandbox`` -- a temporary mirror holding
the harness and that script alone, the generator subprocess and its failure
message -- while ``UvloTypicalFallingTripHasOneDefinition`` (#809) and
``UvloTransientArgumentsHaveOneDefinition`` (#836) repeated the same
lifecycle around an edit each appends to a mirrored harness module before
the launch. ``_run_in_sandbox`` is module-level now and takes that edit as a
callback, so cleanup, script isolation and failure reporting have one
implementation; the trip and reference-study CLIs still run in separate
mirrors, and ``UvloRailRequestsTakeTheHarnessRailStimulus`` (#766) kept its
own fixture, whose missing-stretch refusal case needs the unchecked exit,
until #1137.

Issue #875 made the isolation check's bare tree the one run of the attribution
CLI. Since #792 ``test_attribution_changes_only_the_dut_at_the_stretch_corner``
had generated the four controls from the ordinary checkout for its request,
body and derived-netlist assertions, while
``SchematicDriveGeneratorsShareTheHarnessBuilder`` ran the same CLI in two
scratch trees, with and without the item-5 CLI, to compare the nine outputs
byte for byte, so the controls were generated three times and a generator
failure failed both tests. The isolation check keeps both runs and the
nine-file parity; the outputs of its bare tree, which holds no generator
script, now feed the content assertions, with the expected switch include and
DUT read off that tree, and the committed stretch PEX request stays the
independent comparison.

Issue #897 stood the manifest edit of
``GeneratorsReproduceCommittedRequests`` (#721) on the same fixture.
``test_shard_and_pex_limits_follow_the_schematic_manifest`` had kept its own
mirror, ``tb.json`` rewrite and two ``check=True`` generator launches beside
the classes on ``EditedManifestSandbox``, so a change to how an edited
manifest is isolated, run or reported still had a sixth place to move, and a
failing generator raised a bare ``CalledProcessError`` instead of the
fixture's diagnostic, which names the script with its captured stdout and
stderr. It handed its one (facet, edit) pair to ``_sandbox`` and the
schematic generators' paths, relative to the mirrored ``sim/``, to
``_generate_ok``; the edit, the committed-request check and the independent
comparison over all nine regenerated outputs were where they were, until
#932 moved the edit into ``DriveRequestsFollowTheManifestUvloProbes``'s
combined run and left the test the committed-request check alone.

Issue #896 stood the standalone UVLO record classes on one synthetic fixture
and moved the DR-0001 target checks onto the rendered record.
``UvloRecordStatesThisRunsVerdict`` (#662) and
``UvloDecksAndRecordReuseTheHarnessReltol`` (#736) each built the same
fifteen nominal results and the same record metadata, and the target classes
read the paragraph off ``run_uvlo_trip.py``'s private
``_dr0001_targets_prose()`` instead of the record ``build_record`` writes --
so deleting the line that inserts the paragraph into the results section left
all 85 tests green. ``SyntheticUvloRecord`` renders ``build_record`` over a
passing grid once for the verdict, tolerance, target and typical-falling-trip
classes; ``_targets_paragraph`` requires the DR-0001 paragraph exactly once
in the rendered body, which the byte comparison, #829's target mutations and
#809's runner mutation now read. The presence check #809 opened with went
with its two halves: the runner mutation already requires the committed
phrase once, the KLT mutation the committed trigger once.

Issue #913 ran the attribution controls' two manifest edits through one CLI
run. The #761 class staged the attribution sandbox to lengthen the schematic
manifest's sweep and read ``analysis`` back off the four controls, and the
#784 class staged it again to resample its probes and read the probe rows
back; each run also compared the engine, models, options and measurement
rows with the committed stretch PEX request and checked the one ss / 27 C
stretch corner, so a setup failure failed both tests and the comparisons
were kept twice. ``DriveRequestsFollowTheManifestUvloProbes`` now applies
both edits to the one sandbox manifest and runs the CLI once through
``_generate_attribution``; the stop time and the probe command are output
fields of their own, so each is still asserted on its own for every leg
beside the shared comparisons.

Issue #925 ran the four drive generators' two valid manifest edits through
one sandbox. The #761 class staged the harness and the four drive entry
points to lengthen all three manifests and held the 17 requests to their
committed documents with ``analysis`` put back; the #784 class staged the
same four to resample both with-uvlo manifests and held the same 17 to
them with the probe commands blanked, so the pair cost two sandboxes and
eight generator launches and compared every request twice.
``DriveRequestsFollowTheManifestUvloProbes`` now applies both edits to the
one sandbox -- the stop time on all three manifests, the sample time per
bench -- and runs the four generators once: each request's ``analysis``
and probes are asserted on their own, then the whole request is held to
its committed document under the two edits. The #761 class keeps the
one-facet isolation check.

Issue #932 ran the schematic manifest's source-current bound edit through
that one sandbox too. ``test_shard_and_pex_limits_follow_the_schematic_manifest``
had staged a second mirror of the harness and the two schematic generators
to tighten the manifest's ``ipeak_source_a`` -- a 0.6 A nominal floor, a
1.1 A stretch floor, a 2.0 A ceiling -- and read the graded rows of the
nine regenerated requests back against the edited manifest: the same nine
requests the #925 run regenerates from the same generators, so the pair
cost two sandboxes and six generator launches.
``DriveRequestsFollowTheManifestUvloProbes`` now tightens that bound on the
sandbox's schematic manifest beside the stop time and the sample time, and
the one run holds each of the 17 requests to its committed document under
the three edits: the nine schematic requests with the tightened
``ipeak_source_a`` row at their tier, typed out beside the probes,
DR-0020's shard keeping its 0.45 A floor under the ceiling and DR-0016's
hot slow shard its 0.85 A sink floor; the eight post-layout requests with
their committed bounds, their manifests being unedited. The #721 test keeps
the check of the committed requests against the committed manifest alone.

Issue #934 ran the oxide-safety generator's two valid manifest edits through
one sandbox. The #781 class staged the harness and the generator to
lengthen the manifest's sweep and held both requests to their committed
documents with ``analysis`` put back; the #789 class staged the same inputs
to move the five cards and held the same two to them with the cards put
back; and each restored the manifest and launched the generator a second
time to compare the same two files byte for byte, so the pair cost two
sandboxes and four generator launches and compared every request twice.
``OxideSafetyRequestsFollowTheManifestMeasCards`` now applies both edits to
the one sandbox -- the stop time to 250 ns, each card to its moved command
-- and runs the generator once: each request's ``analysis`` and cards are
asserted on their own, then the whole request is held to its committed
document under the two edits; the manifest restored in that sandbox, the
one second launch reproduces both committed requests byte for byte. The
#781 class kept the in-process helper check until #871.

Issue #942 ran the post-layout benches' two single-facet edits through one
sandbox. The #686 class staged the harness and the two post-layout entry
points to tighten the with-uvlo manifest's ``n3_max_v`` ceiling and read
the bound back off the four with-uvlo requests, the drive facet's four
held byte for byte; the #761 class staged the same two to lengthen that
manifest's sweep and read ``analysis`` back off the same four, the same
four drive requests held the same way, so the pair cost two sandboxes and
four generator launches for one facet's isolation. The #686 test now
applies both edits to the one sandbox manifest and runs each generator
once: each with-uvlo request's ``analysis`` and ``n3_max_v`` ceiling are
asserted on their own, beside the adjacent, opposite-side and probe
bounds, and the drive facet's four are held to their committed bytes. The
edit -- ``COMMITTED``, ``MOVED`` and ``_lengthen`` -- moved onto
``DriveTransientEdit``, the fixture the #686 and #761 classes stand on,
since the #686 class precedes the #761 class and cannot alias it. The #761
class keeps the in-process helper check and ``COMMITTED``; the refusals,
which restate each drive manifest from that line, are
``GeneratorsRejectMalformedTransientCommands``'s since #938.

Issue #946 gave the two stop-time edits -- the drive manifests' and the
oxide-safety manifest's, which each carried a ``_retran`` of their own --
to ``EditedManifestSandbox._restated``, the one-line restatement the
refusals and the measurement cards already ran, and stood the #784 class
on ``DriveTransientEdit`` as the #686 class is, rather than on the #761
class's attributes. Both edits keep their own stop times and expected
``analysis``: 700 ns -> 800 ns and 200 ns -> 250 ns.

Issue #943 built the 2 V dead-init case and its MKICK-deleted negative
control from one request definition. ``gen_startup_requests.py`` typed the
same transient, graded measurements and initial condition into two
``base()`` calls, each pinned to its own committed bytes above, so an edit
and a regeneration moved the case and left the control on the old stimulus
with every test green. ``StartupDeadInitPairSharesOneRequestDefinition``
reads the parity off the committed pair -- the netlist, and the control's
single point, are their only differences -- and regenerates in a sandbox
with the pair's shared step at 5 ns: the two move in ``analysis`` alone and
the other fourteen requests keep their bytes. Since issue #958 that class
also holds the study's startup grid and initial-condition checks, off the
committed requests rather than ``base()`` calls built to agree with one of
them: the slow ramp for the bare default grid, and each dead-init run --
the 2 V pair and the 5 V case -- for its exact ``options.initial_conditions``
payload, which a generator edit and a regeneration could otherwise drop
with every test green.

Issue #858 replaced the import-identity test the drive resolver class opened
with by an output one, on the operator's ruling, as #824 and #842 retired
the identity checks of the builder and sweep-axis classes.
``DriveGeneratorsShareTheHarnessResolver`` (#733) held ``report``'s and
``klt_drive``'s ``effective_limits`` to ``harness.testbench``'s own object,
so a consumer that reached the same resolver through the ``testbench``
module -- and graded the same numbers -- failed on an attribute error,
while the call sites were never run. The class now wraps the resolver of
the sandbox ``testbench.py`` to move a resolved nominal 0.5 A floor to
0.625 A, runs the schematic CLI and both post-layout drive CLIs in that
sandbox, and reads the floor back off the three nominal requests no
decision record overrides and the failure limit off a nominal point
measured at 0.6 A, judged by ``report.evaluate_checks`` in a fresh process
from the same sandbox. The resolver's contract stays with
``test_harness_checks.py`` and the committed bytes with the comparison
above.

Issue #855 replaced the two structural tests #750's trip class opened with
-- and the startup ``base`` identity check #745's sweep-axis class kept --
with one output check, on the operator's ruling: that the generators'
``base`` / ``trip`` be ``harness/klt_uvlo.py``'s own function objects, and
that neither generator's source define a ``base`` or call
``process_entries``. A generator that imported the harness by name and
delegated through a forwarding function reproduced every request byte yet
failed the identity check, while a separately named trip builder wrote the
trip requests beside an unused ``trip`` import and passed both.
``UvloGeneratorsShareTheTripRequest`` now runs each CLI in its sandbox with
the sandbox ``klt_uvlo.py`` wrapping ``base`` and ``trip``, each stamping a
marker drawn for the run into the options of the request it returns, and
reads the markers off every written request: all twenty carry ``base``'s,
the five trip requests -- the mc0 control included -- carry ``trip``'s as
well, and no other request does. The committed-byte comparison, the
trip-builder comparison and the rail behaviour checks stay.

Issue #871 replaced the #781 class's in-process identity check with an
output one, on the operator's ruling.
``assertIs(generator.transient_analysis, klt_drive.transient_analysis)``
held the generator to exposing the shared parser as a module attribute, so
one that called the same parser as ``klt_drive.transient_analysis(tb)``
failed with ``AttributeError`` while emitting identical requests -- a
source-shape constraint of the kind #796, #812, #824, #829, #831, #835 and
#842 retired, over a check the byte comparison and the manifest edits could
not take over: neither can tell a generator that *reads* the manifest's
command through the shared parser from one carrying a copy of it that
agrees today. ``OxideSafetyRequestsFollowTheManifestMeasCards``'s combined
run now wraps ``transient_analysis`` in the sandbox's ``harness/klt_drive.py``
-- the wrapper calls the real parser and appends a zero start time to its
arguments -- beside the stop time and the five cards, and holds each
request's `wave` ``analysis`` to ``20p 250n 0``: either import style reaches
the wrapper, a private copy of the parser does not, and the one generator
run carries it. The sandbox's parser is restored with its manifest before
the byte comparison. The #789 class and
``GeneratorsRejectMalformedTransientCommands`` share the #781 manifest edit
through the ``OxideTransientEdit`` fixture. The dedicated in-process
generator loader went with the identity check.

Issue #963 ran the unsharded requests' harness-grid edit through the
default-key sandbox. ``UnshardedDriveRequestsFollowTheHarnessGrid`` (#731)
staged its own mirror, appended the edited ``mos`` contents, temperatures
and rails to its ``corners.py``, ran the four unsharded generators and read
the three axes back off their twelve requests;
``DefaultProcessSetHasOneDefinition`` staged the same harness and scripts,
appended the ``full`` default key and ran all seven generators -- those four
included -- to read the process axis back off the same twelve beside every
other default-following request. The pair cost two sandboxes and eleven
generator launches, and the unsharded requests' process axis had two
expectations, one per test. ``_regenerate_under_full`` now appends the
temperature and rail edits beside the key, with the ``mos`` table left as
committed, and the one run reads all three axes off the twelve: they carry
the nine ``full`` processes -- so a consumer indexing the old ``mos`` key,
or carrying a fixed list of its own, still fails -- with the edited
temperatures and their tier's rail points. The fixed-grid callers' check
keeps its own fixture.

Issue #972 gave the five power-on ramps and three stuck-rail holds of the
startup grid one stop each. ``gen_startup_requests.py`` typed each of the
eight requests' stop time twice -- as the transient's own stop and again
as the end of the settled window its measurements are taken over -- and
the byte comparison above holds each request to what its generator writes
today, so an edit and a regeneration moved the transient and left the
settled window on the old stop with every test green, while the plan
grades the settled state after the ramp or during the hold.
``StartupRampsShareOneStop`` reads the parity off the committed five
ramps -- every windowed row ends where the transient stops -- and
regenerates in a sandbox with the slow ramp's one stop at 260 us: its
transient stop and both settled rows move together, nothing else in it
does, and the other fifteen requests keep their bytes. The three holds'
parity is ``StartupStuckRailHoldsShareOneTiming``'s since #1108. The
brownout and the dead-init runs keep their own transients.

Issue #986 gave the brownout's two hold readings one window.
``gen_startup_requests.py`` typed the 1.5 V hold's observation window into
both of ``brownout()``'s hold cards, the graded ``hold_out_max`` and the
report-only ``hold_lockout_min``, and the same byte comparison let an edit
move one and leave the other on the old window with every test green,
while the README presents the two together. The window is a local of
``brownout()`` now.
``StartupBrownoutHoldSharesOneWindow`` reads the parity off the committed
request -- both readings over the same window -- and regenerates in a
sandbox with the window's end at 100 us: both hold cards move in ``TO=``
alone, the re-release and settled rows and everything else in the request
keep their bytes, and so do the other fifteen requests. The window being a
local, there is no name to rebind: the edit is the issue's own, the first
``TO=105u`` in the sandbox script changed by value.

Issue #987 tied the dead-init runs' settled windows to their transient
stops, as #972 did the ramps and holds. ``gen_startup_requests.py`` typed
each dead-init stop twice -- as the transient's own stop (the 2 V pair's
shared one and the 5 V case's) and again inside ``deadinit()``, which
hard-coded 200 us as the end of the core-alive window, the pair's
below-window checks and the 5 V case's report-only lockout row -- so a
transient shortened and regenerated left the windows asking for samples
past the end of the run with every test green. ``deadinit()`` takes the stop
now and ``_deadinit()`` hands each run's one ``to_s`` to both. The parity is
read off the committed three -- every windowed row ends where the transient
stops -- and the edit regenerates in a sandbox twice, with the pair's
shared stop at 190 us and with the 5 V case's own at 195 us: in each the
transient stop and the windowed rows move together, nothing else in the
request does, and every other request keeps its bytes. The #943 class's
step edit overrides the step alone.

Issue #990 tied the brown-out's recovery window to its transient stop, as
#972 did the ramps and holds and #987 the dead-init runs.
``gen_startup_requests.py`` typed the brown-out request's stop twice -- as
the transient's own stop (``tran 5n 180u``) and again inside ``brownout()``
as the end of the post-ramp ``nvref_settled`` window -- so a transient
shortened and regenerated left the recovery check asking for samples past
the end of the run with every test green, while the plan grades the core
alive again after the re-ramp. ``brownout()`` takes the stop now and
``_brownout()`` hands the request's one ``to_s`` to both.
``StartupBrownoutSharesOneStop`` reads the parity off the committed request
-- the recovery row ends where the transient stops -- and regenerates in a
sandbox with the stop at 175 us: the transient stop and the recovery row
move together, the hold probes (#986) and the re-release crossing keep
their bytes, and every other request keeps its bytes.

Issue #991 gave the dead-init settled window one start, as #987 gave it its
end. ``gen_startup_requests.py`` typed the 150 us start three times inside
``deadinit()`` -- as the core-alive average's, the 2 V pair's below-window
checks' and the 5 V case's report-only lockout row's -- so an edit to one
copy and a regeneration left the rows of a request reading different
portions of the settling trace with every test green, the byte comparison
holding each request to what its generator writes today. Every settled row
``deadinit()`` builds reads ``DEADINIT_SETTLED_START`` now. The parity is
read off the committed three -- every windowed row of every one starts at
the same value -- and the edit regenerates in a sandbox with the shared
start at 160 us: all eight windowed rows move, their ends and the
transients stay, nothing else in the three requests changes, and the other
thirteen requests keep their bytes.

Issue #993 made the UVLO response stop one number in
``harness/uvlo_transient.py``. The transient class patches that stop to
2500 ns and checks the standalone deck's low hold endpoint in seconds and
both the deck and request's analysis stops in nanoseconds.

Issue #1002 gave the three stuck-rail holds one timing, as #991 gave the
dead-init runs one start. ``gen_startup_requests.py`` typed the 10 ns step,
the 120 us settled-window start and the 220 us stop into each of the three
call sites -- the 2 V and 3 V holds grading the below-window checks, the
5 V hold the released state -- so an edit to one and a regeneration left
the other two reporting a different slice of the same hold protocol with
every test green, the byte comparison holding each request to what its
generator writes today. The three are ``_hold()`` now, ``_ramp_or_hold()``
over the one ``HOLD_TRAN_STEP``, ``HOLD_SETTLED_START`` and
``HOLD_TRAN_STOP``.
``StartupStuckRailHoldsShareOneTiming`` reads the parity off the committed
three -- the same step and stop, every windowed row starting at the same
value and ending where the transient stops -- and regenerates in a sandbox
once per shared value edited: the start at 130 us (the issue's own edit),
the stop at 200 us and the step at 5 ns. Each edit moves all three holds
and only in what that value sets, each row keeping its measurements and
limits, and the other thirteen requests keep their bytes.

Issue #1006 made the UVLO trip step and stop numbers in the same module,
``TRIP_STEP_S`` and ``TRIP_STOP_S``, rendered by its ``trip_tran_args`` --
which the standalone runner hands its triangle's end, so the stop is put
later only for a ramp that outlasts the window, where the runner had split
the ``tran`` string and decoded the stop through its own table of SPICE
suffixes to decide that. The transient class now edits the step as a number,
reads both decks and all twenty requests back as the formatter renders it,
and moves the stop to read the hysteresis deck and the trip request back;
the stimulus class reads the hysteresis deck's ``tran`` line off the shared
numbers and covers a ramp ending before, at and after the stop.

Issue #1003 stood the #987 and #991 checks on one fixture,
``EditedDeadInitWindow``, as #864 did the isolated generator run and #798
the edited manifest. ``StartupDeadInitRunsShareOneStop`` and
``StartupDeadInitRunsShareOneSettledStart`` each staged the same generator
-- the mirror, the edit installed above the entry-point guard (#976), the
one launch and the written-file check -- and compared the same sixteen
request files, every request the edit does not name byte for byte and each
one it names row by row, so a change to the staging or to the comparison
had two places to move. ``StartupDeadInitWindowEndpointsHaveOneDefinition``
keeps both parities off the committed three, which a deliberate re-pin with
inconsistent window endpoints fails, and runs the three edits -- the shared
start at 160 us, the pair's stop at 190 us and the 5 V case's at 195 us --
each in a sandbox of its own, through the fixture's one staging and one
comparison, naming its scenario and its request in every assertion.

Issue #1007 gave each startup measurement one name. ``gen_startup_requests.py``'s
``_meas()`` took a row's name twice -- as the JSON ``name`` and again, typed
by each of its twelve call sites, at the head of the SPICE string -- so a
name edited at the one argument and a regeneration left the row's ``name``
disagreeing with its ``.meas`` label with every test green, the byte
comparison holding each request to what its generator writes today. The
helper writes the ``.meas tran <name>`` prefix from the row's own name now.
``StartupMeasurementsCarryOneName`` reads the parity off the committed
twelve -- every row is labelled in SPICE by its own name -- and regenerates
in a sandbox with the ``t_alive`` row's name at ``time_alive``: in the 1 ns
ramp and the three dead-init runs the JSON name and the SPICE label move
together, nothing else in the four requests changes, and the other twelve
requests keep their bytes.

Issue #1013 gave the startup grid's graded release crossing one definition.
``gen_startup_requests.py`` typed it twice -- ``ramp_slow()``'s
``release_v`` for the two slow ramps and ``brownout()``'s ``rerelease_v``
for the re-ramp, the same card, unit, ``uvlo`` spec row and release floor,
the re-release alone starting its search after the 1.5 V hold -- so an edit
to one copy and a regeneration left the other grading a different crossing
with every test green, the byte comparison holding each request to what its
generator writes today, while the plan grades the one release level on every
power-on ramp and re-ramp alike. Both rows are ``_release_crossing()`` now,
each caller passing its own row name and the brown-out its time gate.
``StartupReleaseCrossingsShareOneDefinition`` reads the parity off the
committed three -- the same card and grade, differing only in the label and
the re-release's ``TD=110u`` -- and regenerates in a sandbox with the
crossing taken at the second falling edge: the release row of both slow
ramps and the re-release row of the brown-out move in ``FALL=`` alone, the
re-release keeping its gate, the slow ramps' ``assert_v`` row and everything
else in the three requests keep their bytes, and the other thirteen requests
keep their bytes. The edge being typed inside the shared builder, there is
no name to rebind: the edit is the issue's own, the first ``FALL=1`` in the
sandbox script changed by value.

Issue #1014 did the same for the two oxide-safety peaks, the last waveform
operands #1001 left typed out: ``level-shifter-oxide-safety-postlayout/klt/
gen_requests.py`` spelled ``v(x1_na)`` and ``v(x1_nb)`` inside the
``vecmax`` of the `wave` step's ``vna_peak`` / ``vnb_peak`` results, while
the facet's own manifest carried the probes as the ``meas tran`` MAX lines
``na_peak`` / ``nb_peak`` that ``measure`` aliases the two columns to -- the
lines the harness renders into every local deck. Swapping the two probes in
the manifest therefore moved the local sweep and left both requests
byte-identical, and the byte comparison held them to the typed-out copy.
The generator now looks each peak up through its alias with the cards'
``meas_card`` and wraps the one operand of that unwindowed MAX in
``vecmax``; ``OxideSafetyRequestsFollowTheManifestMeasCards``'s combined
run swaps the probes beside the stop time, the five cards and the eleven
waveforms, reads both peaks back off both requests and holds the rest of
each to its committed document, and fails generation on a peak with no,
two, not a transient, not a MAX, windowed or otherwise malformed command
behind its alias. The committed requests keep their bytes.

Issue #1016 gave the UVLO trip and response measurements one name, as #1007
did the startup rows. ``harness/klt_uvlo.py``'s trip builder typed each of
its rows' names twice -- as the JSON ``name`` and again at the head of the
SPICE string -- and typed both trip names a third time as the operands of
the hysteresis row's ``PARAM='...'``, and the sign-off generator's response
row did the same. The byte comparison above holds each request to what its
generator writes today and the classes that read a trip or response row
read it by its JSON name, so a ``.meas`` label or a hysteresis operand
edited apart from that name, regenerated and committed, left a request
whose rows no longer answered to their own names with every test green;
the issue's own edit -- the falling-trip name changed at the one argument
-- let both CLIs exit and kept the label and the operand on the old name.
The startup helper is ``harness/klt_request.measurement`` now, the trip and
response rows are built on it, and the trip builder's two names are module
constants the hysteresis expression reads too.
``UvloTripAndResponseMeasurementsCarryOneName`` reads the parity off the
committed six -- every row is labelled in SPICE by its own name, and each
hysteresis row's operands are its request's two trip rows -- and regenerates
in a sandbox with the falling-trip name edited: both generators move the
JSON name, the SPICE label and the hysteresis operand together in the five
trip requests and nothing else, the other fifteen requests keep their bytes,
and a response-row rename moves that row's name and label alone.

Issue #1020 did the same for the 16 voltage extrema both post-layout drive
benches report. ``harness/klt_drive.measurements`` typed every node out in
Python (``vecmax(v(x2_n1))`` and friends) while each facet's manifest
carried the same waveforms as the ``measure`` definitions the local harness
evaluates (``maximum(v(x2_n1))``), so a manifest that corrected a probe
left the fleet tier measuring the old node under the same measurement name
and bound, and no comparison could see it. The builder now reads each row's
expression through the calling facet's ``measure`` map and translates the
``maximum`` / ``minimum`` of one node's voltage to KLT's ``vecmax`` /
``vecmin``.
``PostlayoutDriveGeneratorsReadTheirManifests`` re-points three of one
facet's ``measure`` operands in its sandbox, regenerates both benches, and
reads the three expressions back off the edited facet's four requests, each
held whole to its committed document under that edit, with the sibling
facet's four at their committed bytes; a respelled expression yields the
committed bytes; and a missing, wrong-reduction or unsupported expression
fails either CLI before it writes.

Issue #1024 made one fixture of the brown-out sandbox run the #986 and #990
classes each kept a copy of. ``StartupBrownoutHoldSharesOneWindow`` and
``StartupBrownoutSharesOneStop`` each ran the startup generator in a
sandbox, listed the requests it wrote against the tracked set and compared
the fifteen others byte for byte before reading the brown-out document, so
a change to how a brown-out edit is staged or how the unaffected requests
are compared had two places to move. Both now stand on
``StartupBrownoutSandbox``: ``_regenerate_brownout`` takes the class's own
edit, launches the generator once through ``_run_in_sandbox`` and returns
the generated and the committed brown-out documents, having held every
other request to its committed bytes. Each edit keeps a sandbox of its own,
and what each class reads back off the document stays its own; the
dead-init windows' sandbox run is #1003's.

Issue #1027 staged the isolation check's inputs once. The check built two
sandboxes of the same harness, manifests, layout modules and DUTs that
differed in the item-5 CLI alone, and enumerated the nine outputs by the
bare tree's names alone, so an extra output written only with the CLI
present escaped the byte comparison. The check now mirrors one tree
without a generator script, runs the attribution CLI there, copies the
item-5 CLI in and runs it again into a sibling directory at the same depth
-- neither run writing bytecode, so the first leaves the staged inputs as
the second finds them -- and holds both filename sets and all nine outputs
equal. The first run's outputs feed the content assertions.

Issue #1034 named each startup request for the deck it runs.
``gen_startup_requests.py``'s ``main()`` typed each case's identifier twice
per startup request -- as the key of its ``reqs`` dict and again as the
deck the request runs -- so the 3 V hold pointed at the 2 V deck and
regenerated left ``request-startup-hold-3v0.json`` on the 2 V stimulus
with every test green, the byte comparison holding each request to what
its generator writes today, while the README's replay command names all
twelve files and the study reports the two decks as separate rows. Each
of the twelve is a direct call naming its deck once now (issue #1048),
and the file is the case name of the request's own ``netlist``.
``StartupRequestsAreNamedForTheirDecks`` reads
the parity off the committed twelve -- each filed as
``request-<case>.json`` for ``body-startup-<case>.spice``, twelve decks --
and regenerates in a sandbox with the 3 V hold's deck made the 2 V hold's
(the issue's own substitution): ``request-startup-hold-3v0.json`` is not
written, which the file-set comparison reports as committed but no longer
written, and the fifteen requests it does write keep their bytes. The four
trip requests keep their explicit names.

Issue #1041 gave the oxide-safety requests' two sampled ratios one
definition, as #1001 did the eleven waveform reductions. The generator
spelled both quotients out as ``wave.hi / wave.drv`` and ``wave.lo /
wave.drv`` while the facet's own tb.json defined them as the ``let``
quotients ``measure`` aliases the graded columns to, so a quotient edited
in the manifest moved the local sweep's graded reading and left both
requests dividing the old samples, and no comparison could see it: the
byte comparison holds each request to what its generator writes today,
and the ``measure`` map ``manifest()`` cross-checks names each ``let``
without saying what it divides. The generator now reads each ratio off
its manifest ``let`` and renders it through the step's FIND aliases,
refusing a definition that is missing, doubled, empty, divides a sample
the step does not take, or is not one sample over another.
``OxideSafetyRequestsFollowTheManifestMeasCards``'s combined run edits
both quotients beside the stop time, the five cards and the eleven
waveforms, a quotient edited alone is read back off its own column with
everything else in both requests held, and each refused shape is shown to
leave both request files untouched.

Issue #1031 built the post-layout drive requests once per voltage tier.
``write_requests`` called ``harness.klt_drive.request`` once per file, so
within a tier the RC and no-RC requests -- identical but for the top-level
``netlist`` path -- were each assembled from the same manifest, corner grid,
transient command and bounds, and agreed only because nothing changed
between the two calls. The writer now builds and writes the two no-RC
requests, nominal then stretch, and derives each RC request from its tier's
request by replacing that path in a shallow copy, which the shared JSON
writer may serialize because it only reads what it is handed.
``PostlayoutDriveClisReadTheirManifestOnceAndBuildEachTierOnce`` --
``PostlayoutDriveClisBuildEachTierOnce`` until #1072 -- loads each CLI with
the builder and the JSON writer recording, and reads two builds per run --
the no-RC body at each tier -- and the four files, in their order and byte
for byte, off it.

Issue #1046 did the same for the oxide-safety requests' two checked maxima,
which ``level-shifter-oxide-safety-postlayout/klt/gen_requests.py`` still
spelled out after #1001 moved their ten operands onto the manifest's
``let``s: the nested ``max`` over the thin-oxide and MiM intermediates
appeared twice, once for ``vgate_thinox_max`` and once for
``vccomp_dev_max``, while the facet's own manifest carried each reduction as
the ``let`` its ``measure`` alias names -- ``thinox_worst`` over the
``mq1``..``mq6`` transient MAX results, ``vccomp_dev`` over ``mvc1``..``mvc4``
-- the line the harness renders into every local deck. Dropping ``mq6`` from
that ``let`` therefore moved the local sweep and left both requests
byte-identical: ``manifest()`` compares the ``measure`` map, whose aliases
stayed put, and the byte comparison held the requests to the typed-out copy.
The generator now reads each reduction off its ``let`` through the named
lookup the waveform maxima already use, and translates each result label to
the ``wave`` intermediate that is the maximum of the same waveform
(``meas tran mq1 max dq1`` makes ``mq1`` the ``dq1`` intermediate); a label
with no such MAX behind it, or an expression that is not two-argument
``max`` calls nested over such labels, fails generation before a write.
``OxideSafetyRequestsFollowTheManifestMeasCards`` edits each aggregate alone
and holds both requests to their committed documents with that one step
result moved, checks the label follows the waveform its own ``meas tran``
MAX names, and fails the unsupported forms before either request is
rewritten; the combined run carries both edits too. The committed requests
keep their bytes.

Issue #1052 made one splice of the guard insertion those startup edits
each kept a copy of. The 2 V pair's step (#943), the slow ramp's stop
(#972), the brown-out's stop (#990) and the dead-init window (#1003) and
stuck-rail (#1002) fixtures each found the sandbox generator's
entry-point guard and rewrote the script with their source above it --
where #976 and #980 put the override, so the launcher's one run is the
edited one -- so a change to how the entry point is located and kept had
five places to move. Each edit is ``_install_above_entry_point``'s now:
the helper takes the mirrored script's path and the Python to insert and
returns the ``_run_in_sandbox`` edit. A scenario's source, what is read
back off its requests and the one launch stay its own, and the committed
requests keep their bytes.

Issue #1057 made the `klt pex` circuit body a generated output. Until then
``pex/body.spice`` was a second hand-kept copy of the item-5 body's stimulus
-- the transient tolerance, the rail sources, the input pulse, the reference
load and the monitors -- with its two includes swapped for the inlined PDK
switches, the DUT wrapper and the ``xdut`` instance, so an edit to the
schematic deck's pulse moved item 5 and left the item-7 comparison on the old
stimulus, and the byte comparison held the requests alone.
``pex/gen_pex_requests.py`` renders the body from ``../body.spice`` and the
``../design.ngspice`` it names, both of ``SCRIPT_INPUTS`` since;
``GENERATED_BODIES`` names the body beside its generator, and the byte
comparison holds it to the committed bytes -- the ones the cited item-7
report's ``netlist_sha256`` records.
``PexBodyFollowsTheSchematicDeck`` regenerates in a sandbox with the issue's
own two scratch edits, the input pulse's period and one PDK switch, reads
each back off the body, holds the whole body to the committed one under
those edits with its single DUT include and its two requests at their
committed bytes, and fails generation on a schematic body that has lost
either source include and on a rendered body that would carry a second
``.include``, from either source.

Issue #1078 made the lookup of those two includes one for both item-7
generators. ``gen_attribution_requests.py`` renders its four control bodies
from the same ``klt/body.spice`` but still counted and replaced the two
literal cards, so a comment repeating the switch include failed it after it
had written its derived poly DUT, a commented-out DUT include let it write
four controls with no active DUT include, and a switch directive spelled
``.inc`` split the two CLIs' verdicts. ``harness/schematic_deck.py`` now
holds the card parsing, the two anchors and the lookup both CLIs find the
cards through, and the attribution generator reads the deck before it
writes anything. ``Item7GeneratorsShareTheSourceIncludeLookup`` stages the
attribution sandbox with both generators and runs the deck's edits through
both: a harmless comment and a respelled directive are accepted by each and
move nothing but the comment line, and the #1057 class's lost, commented-out
and doubled cards stop both before either writes, the attribution
generator's output directory left empty.

Issue #1092 closed the other half of that state. The attribution generator
read the deck before it wrote, but still built its request from the
schematic manifest after it had created its output directory and written its
derived poly DUT, so a manifest fault -- a malformed ``tran`` command, a
lockout probe without exactly one FIND command -- refused with the derived
DUT on disk and no request beside it, and the #784 class's refusal asserted
"no requests" only. The request is now built before anything is written, and
``_written_files`` -- the #1078 class's listing of an output directory,
lifted to the module -- is what both refusal tests read: no file at all,
the derived DUT included.

Issue #1063 did the same for the oxide-safety postlayout CLI, which built
its two requests once per DUT file: the RC and no-RC requests, identical
but for the top-level ``netlist`` path, were each assembled from the same
manifest, grid, transient command and bounds. The CLI now builds the no-RC
request and derives the RC request from it by replacing that path in a
shallow copy, which the shared JSON writer may serialize because it only
reads what it is handed. ``OxideSafetyCliBuildsOnce`` loads the CLI with
the harness builder and the JSON writer recording, and reads one build per
run -- the no-RC body -- and the two files, in their order and byte for
byte, off it.

Issue #1067 made one comparison of the requests those startup timing
edits each kept a copy of. The 2 V pair's step (#943), the slow ramp's
stop (#972), the brown-out fixture (#1024), the dead-init window fixture
(#1003) and the stuck-rail timing (#1002) each launched the startup
generator in a sandbox, held the files it wrote to the tracked set and
compared the same sixteen request files -- every request the edit does
not name byte for byte, and each one it names document by document -- so
a change to the file-set check or to how an unrelated request is compared
had five places to move. Each is ``_regenerate_under_edit``'s now: the
helper takes the sandbox edit and the names of the requests it is
expected to move, launches the generator once through
``_run_in_sandbox``, requires the tracked set, holds every other request
to its committed bytes under a ``subTest`` naming it, and returns each
moved request's committed and generated documents for the caller's field
assertions. Each edit keeps a sandbox of its own, and what each test
reads back off its documents stays its own; the committed-file
comparison, the deck substitution (#1034) and the measurement renames
(#1043) keep theirs.

Issue #1072 made one instrumented run of each post-layout drive CLI for
both contracts. The #793 class staged a facet's script and its committed
``testbench/tb.json`` to count the manifest reads under the loader that
returns a later revision, and the #1031 class staged the same two files to
record the builds and the writes under the builder and the JSON writer;
each ran the same entry point and compared the same four requests with
their committed bytes, so the pair cost four CLI runs for two facets and
kept the staging, the run and the four file names twice.
``PostlayoutDriveClisReadTheirManifestOnceAndBuildEachTierOnce`` now
installs all three on the harness module before loading the CLI and reads
the one run back for every check on its own, each under a ``subTest``
naming the facet and the check: the manifest read once, the CLI's own; two
builds, the no-RC body at each tier; the four writes in their order, each
over the body its name says; and each request's committed bytes, the first
revision throughout. The isolated CLI and shared-builder comparisons are
where they were.

Issue #1086 took ``PexBodyFollowsTheSchematicDeck`` off the edited-manifest
fixture. Its two include-refusal matrices -- six lost or doubled source
includes and four second-include cards -- each took ``_sandbox`` for a fresh
tree and launched the PEX generator alone, so each of the ten cases mirrored
all seven scripts of ``SCRIPTS`` for the one it ran, and a scratch registry
without the UVLO startup script failed all ten at setup, on the missing
sibling's ``FileNotFoundError`` before the include validator ran, while the
class's two passing cases, on ``_run_in_sandbox``, were unaffected. The
one-script staging is ``_stage_generator``'s now, which ``_run_in_sandbox``
also calls; each refusal case stages the PEX generator alone, edits its
source and launches it through ``_refused``, which still holds the
diagnostic and the absence of every output.

Issue #1097 took the standalone UVLO sweep's evidence fixtures off the
working directory. The four checks that pin a record -- the DR-0001 target
paragraph, the transient-tolerance line, the stimulus lines and the
fifteen-corner log replay -- all took the newest record from a glob of
``records/`` for ``*.md``, and the replay took its logs from a glob of the
selected run's ``corners/``, so a fresh local sweep that dropped an
untracked draft record beside the committed one took over all four before
anyone had reviewed it, and one stray log beside the committed run failed
the corner-ID comparison. The enumeration ``_tracked_requests`` ran for the
committed requests is ``_tracked_paths`` now, one ``git ls-files -z`` for
every tracked-fixture selector, and ``_tracked_files`` reads a directory's
tracked ``*.md`` or ``*.log`` off it in the glob's order. The paths still
resolve to the working tree, so an edit to a tracked fixture is read as it
stands; a staged draft record is selected by all four and a staged stray
log fails the replay, while neither, untracked, moves a check.

Issue #1095 did the same for the two oxide-safety-only classes on the
edited-manifest fixture. ``OxideSafetyRequestsFollowTheManifestMeasCards``
and ``OxideSafetyRequestsUseTheSharedBoundResolver`` launch one CLI per
sandbox, and each of their 122 sandboxes mirrored all seven generators for
it. ``EditedManifestSandbox`` now mirrors the class's ``SCRIPTS`` -- the
whole registry by default, the oxide-safety CLI alone on those two classes
-- so their 122 sandboxes stage 122 generator copies where they staged 854,
and an unavailable sibling no longer keeps those 16 methods from their CLI.
The manifest edits, the fresh sandboxes and every assertion are as they
were.

Issue #1089 took the startup parity checks' inputs off the index. The four
classes that read the committed startup requests --
``StartupRequestsShareTheirMeasurementDefinitions``,
``StartupMeasurementsCarryOneName``,
``StartupReleaseCrossingsShareOneDefinition`` and
``StartupRequestsAreNamedForTheirDecks`` -- each globbed the study's
``klt/`` for ``request-startup-*.json``, so an untracked scratch request
dropped beside the committed twelve was counted as a thirteenth input and
failed all four, while the byte comparison already read its expected set
from the index. ``_tracked_startup_requests`` is the one selector now: the
tracked requests filed under the study directory with the
``request-startup-`` prefix, as working-tree paths in the glob's order.
Each check keeps its assertions, the twelve-request count included, so a
scratch request staged rather than merely left untracked still fails them.

Issue #1105 took the sibling inputs out of those sandboxes too.
``SCRIPT_INPUTS`` was one flat list that ``_mirror_generators`` copied whole
beside whichever generators it was asked for, however few: the oxide-safety
CLI reads its own manifest alone, yet each of the 122 sandboxes of those 16
methods also staged the schematic deck, its PDK switch deck and three other
benches' manifests -- 610 copies of files the CLI never opens -- so a tree
without the switch deck failed all 122 at setup, on the mirror's
``FileNotFoundError`` again, before the CLI ran. ``SCRIPT_INPUTS`` now names
each registered generator's inputs under its ``SCRIPTS`` entry, the empty
tuple included, and ``_mirror_generators`` stages those of the generators it
is given, a path two of them share once (``_mirror_inputs``). The attribution
generator, which no registry lists, had its three from that list unawares;
``_mirror_attribution`` now stages the schematic bench's manifest, circuit
body and switch deck itself -- the three it shares with the PEX generator --
whether the caller mirrored a generator that reads them or none.
``GeneratorSandboxesStageTheirOwnInputs`` held ``SCRIPT_INPUTS`` to
``SCRIPTS``' entries until #1171 below and stages the oxide-safety CLI
with the rest of ``sim/`` outside the harness unavailable, and the
sibling-CLI isolation check holds each control body's includes to staged
files. The generator invocations and the evidence comparisons are as they
were.

Issue #1108 made one committed-fixture check of the stuck-rail holds'
window endpoints. ``StartupRampsAndHoldsShareOneStop`` read the parity off
the committed eight since #972 -- every windowed row ends where the
transient stops -- and ``StartupStuckRailHoldsShareOneTiming`` (#1002)
read the same off the committed three beside the step and start they
share, so the 2 V, 3 V and 5 V holds were each loaded twice for one check
and a hold with a wrong endpoint failed both tests naming the same
fixture. The #972 class is ``StartupRampsShareOneStop`` now, over the
``STARTUP_RAMP_REQUESTS`` set, and the holds' parity is #1002's class's
alone. Each class keeps its own sandbox edit, and the committed requests
keep their bytes.

Issue #1107 ran each malformed item-7 deck through the PEX generator once.
The six lost, commented-out and doubled source includes were the #1057
class's refusal matrix's, and #1078's class ran the same six decks through
both generators again for the comparison, so six decks cost twelve PEX CLI
launches and a new rejection case had two matrices to land in. The matrix
is ``Item7GeneratorsShareTheSourceIncludeLookup``'s alone now. The class
names the PEX generator as its ``SCRIPTS``, as #1095's two oxide-safety
classes name their CLI, so no sandbox of its mirrors a sibling script; each
refusal case runs the PEX generator before ``_mirror_attribution`` adds the
attribution inputs, and the attribution CLI then reads the same edited
deck. The #1057 class keeps the second-include cards -- a refusal only its
rendered body can show -- and ``_refused``, which they launch through.

Issue #1109 gave each of the attribution CLI's two manifest faults one
staged tree. ``GeneratorsRejectMalformedTransientCommands`` staged the
schematic manifest's bare ``tran`` command for the item-5 and PEX CLIs and
``DriveRequestsFollowTheManifestUvloProbes`` the mixed-kind lockout probe
for theirs, and the #784 class's attribution loop then staged both faults a
second time, each in a fresh sandbox with the attribution inputs, so each
fault had two setups to keep alike. Once the drive CLIs have refused in a
sandbox, each test now adds the attribution inputs to that same tree
(``_mirror_attribution``) and runs the CLI into a fresh output directory
through ``EditedManifestSandbox._attribution_refuses``, which holds the
nonzero exit, the diagnostic and the empty ``_written_files`` listing --
two edited-manifest sandboxes fewer, the same twelve attribution fixture
copies. The launch is ``_run_attribution``'s, the positive controls
check's too; the #1078 class's deck refusals read the deck rather than a
manifest and keep their own sandboxes.

Issue #1115 stood the release-crossing edit (#1013) on that comparison
too. ``StartupReleaseCrossingsShareOneDefinition`` ran the sandbox, held
the written set to the tracked one and compared the thirteen requests its
edit does not name byte for byte, a second copy of what the five startup
timing regressions had made ``_regenerate_under_edit``'s, so a change to
the file-set check or to how an unrelated request is compared had two
places to move. The helper takes that edit and the three requests it
moves now; what the test reads back off their documents -- the one row
moved in ``FALL=`` alone, the re-release keeping its gate, every other
field as committed -- and its check that the edit found the one typed edge
stay the test's own, and the committed-file comparison, the deck
substitution (#1034) and the measurement renames (#1043) still keep
theirs.

Issue #1123 made ``_run_attribution`` the launch of every attribution run
and named its script once. #1109's helper ran without ``-B``, spelled the
script's path here and in ``_mirror_attribution`` alike, and was the
positive controls check's and the refusals' alone: ``_run_generator``
(#883) had shared the no-argument launcher of the scripts run from a
staged ``sim/`` and left the other attribution invocations separate, so
the isolation check's two runs and the include edits ran the CLI with
``-B`` from the sandbox's repository root into a caller's output
directory and the fixed-grid check typed the same command without it --
a change to the script's path, the working directory, the output argument
or the capture settings had four places to move. ``ATTRIBUTION_SCRIPT`` is
the one name, beside that staging helper, and ``_run_attribution`` the one
launch, with the established ``-B`` command and its process returned
unchecked. Each test keeps its own runs, output directories and
assertions -- the isolation check its two, the fixed-grid check its item-5
command, and the manifest edits their ``out`` and process.

Issue #1126 staged what each facet launches in the two refusal matrices.
``GeneratorsRejectMalformedTransientCommands`` (#938) and
``DriveRequestsFollowTheManifestUvloProbes``'s probe-refusal method (#784)
launch one facet's generators per sandbox -- the item-5 and PEX CLIs, or
one post-layout drive or the oxide-safety CLI -- but took ``_sandbox`` for
each of their 22 trees with the class default, so each mirrored all seven
generators: 154 copies for the 30 launches, and a scratch registry without
the UVLO startup script failed all 22 at setup, on the mirror's
``FileNotFoundError`` before any drive or oxide-safety CLI was asked to
refuse. ``_sandbox`` takes the facet's ``scripts`` now, the same tuple the
case launches, and stages those generators and their ``SCRIPT_INPUTS``
alone; the class's ``SCRIPTS`` stays the default for every other caller.
The two attribution refusals keep the trees their drive CLIs refused in,
``_mirror_attribution`` staging the CLI's inputs after them as before
(#1109). Each fresh sandbox, CLI invocation, diagnostic and output
assertion is as it was.

Issue #1134 stood the two UVLO regressions that edit a shared input of
their generator on that comparison too.
``UvloTypicalFallingTripHasOneDefinition`` (#809) and the step-size edit
of #836's ``UvloTransientArgumentsHaveOneDefinition`` each ran the sandbox
-- an appended ``FALLING_TYP`` in the mirrored ``harness/uvlo_limits.py``,
two appended step sizes in the mirrored ``harness/uvlo_transient.py`` --
held the written set to the tracked one and compared the requests the edit
does not name byte for byte in a loop of their own, two more copies of the
sequence the startup timing regressions share, so a change to how the
written requests are listed or to how an unrelated request is compared had
two more places to move. The helper takes both edits and the requests they
move now: the sign-off response request, and the six that restate the two
decks across the sign-off and reference-study generators, each in a sandbox
of its own. What the tests read back off those documents -- the response
row's trigger clause alone moved, each restating request's ``analysis``
alone moved, every other field as committed -- and the six-request count
stay the tests' own.

Issue #1137 stood the drive-rail regressions (#766) on the sandbox helpers
too. ``UvloRailRequestsTakeTheHarnessRailStimulus`` kept a fixture of its
own -- a temporary tree mirroring the harness and the trip generator, the
``vdrv`` rail of its ``corners.py`` rebuilt by name -- for both of its
runs, and its passing case then repeated the exit check, the tracked-set
comparison and the byte comparison of the two supply-free requests, so a
change to how a generator is staged, launched or compared had one more
place to move. The by-name override (#856) is a ``_run_in_sandbox`` edit
now: the passing case hands it to ``_regenerate_under_edit`` with the two
rail requests as the ones it moves, and the refusal case stages the
generator alone through ``_stage_generator`` and launches it for the
unchecked exit. What the tests read back -- the stimulus and the limits
off the two rail documents, the whole document with its committed axis
restored, the diagnostic and the empty listing -- stays theirs, and the
two runs stay in sandboxes of their own.

Issue #1155 staged what each case launches in the post-layout manifest
class, #1126's approach on ``PostlayoutDriveGeneratorsReadTheirManifests``
(#686). Its ten sandboxed methods launch both post-layout drive CLIs in
three sandboxes -- the taper-bound and transient edit, and the re-pointed
``measure`` operands once per facet -- each holding the sibling facet's
four requests to its committed bytes, and one facet's CLI in the other 27,
the 18 untranslatable-expression refusals included; but each of the 30
took ``_sandbox`` with the class default too, so each mirrored all seven
generators: 210 copies for the 33 launches, and a scratch registry without
the UVLO startup script failed 29 at setup, before any post-layout CLI
ran. Each passes the tuple the case launches now, both facets' where the
sibling is compared and the one facet's elsewhere, with their
``SCRIPT_INPUTS``; the manifest edits, the fresh sandboxes, the CLI launch
order, the diagnostics and the output comparisons are as they were.

Issue #981, on the operator's ruling, took the supply-axis check off the
in-process rendering. ``UvloGeneratorsShareTheTripRequest``'s
``test_the_supply_axis_still_rides_the_shared_envelope`` built the response
and the two rail rows in the test process -- through the sign-off generator,
loaded by path for it -- and compared ``_rendered`` to their committed
bytes: a second two-space formatter beside ``harness/klt_request.py``'s
writer, which the isolated CLI test already holds to every committed request
byte for byte, and a whole-document comparison that passed a supply axis
added to the response request and its generator together, the test's
docstring calling both transient rows supply-free while only the trip got an
absence check. The check now reads the axis order, the nominal and stretch
points and Sec.3's limits off the two committed rail requests and the
absence of a supply axis off the committed trip and response requests, and
the class no longer loads the sign-off generator; the study's trip
comparison kept ``_rendered`` until #955.

Issue #955, on the operator's ruling, took the study's trip comparison off
the in-process rendering too.
``test_every_committed_trip_request_is_the_shared_builder_over_its_body``
built the study's four trip requests through ``harness.klt_uvlo.trip()`` and
the study generator's own ``trip_mc0()``, loaded by path for it, and
compared ``_rendered`` to their committed bytes: the second two-space
formatter #981 named, and an expectation for the control read off the same
wrapper that writes its fixture, so the control's Monte Carlo settings moved
in the wrapper and regenerated passed every test. The test now reads the
committed documents alone: the study's ``request-trip.json`` against the
sign-off one byte for byte, the bandgap and PDK-resistor requests, parsed,
against the sign-off request with their own ``netlist``, and the control
against it with the PDK-resistor deck, its 600 s capacity wait and the Monte
Carlo settings recorded for it, typed in the test. The class loads no builder
or generator, and the isolated CLI test keeps every committed request byte
for byte.

Issue #956 replaced the #761 class's in-process call-list check with an
output one, on the operator's ruling, as #871 did the oxide-safety side's.
``DriveRequestsFollowTheManifestTransientCommand`` patched
``transient_analysis``, called the post-layout and the schematic builder
directly, held the two to calling the parser exactly twice, each with its
own manifest, and the parser to leaving a ``let`` and a ``meas`` line out
of ``analysis``. The writer that serializes the post-layout builder's
result never ran under the patch and no emitted request was read for it,
so a writer that replaced that ``analysis`` with the same object assembled
off the manifest passed every test.
``DriveRequestsFollowTheManifestUvloProbes``'s combined run now wraps
``transient_analysis`` in the sandbox's ``harness/klt_drive.py`` -- the
wrapper calls the real parser and adds a test-only field to what it
returns -- beside its three manifest edits, and holds all 17 requests'
``analysis`` to the moved command under that field; a harmless ``let``
command put first in each edited manifest keeps the check that the local
grading lines stay out of it. The class went, its facet names onto
``DriveTransientEdit``, which the #784 class stands on and
``GeneratorsRejectMalformedTransientCommands`` reads as it already read
``COMMITTED``. The malformed-command refusals, the committed-byte
comparison and the attribution controls check are as they were.

Issue #1043, on the operator's ruling, ran the measurement renames once
per generator and stood them on that comparison too. The falling-trip
rename (#1016) took a sandbox of its own under each generator, and the
``t_alive`` row's rename (#1007) and the response row's (#1016) one more
each: four launches, each staging the harness to write the same sixteen
study requests or the same four sign-off ones, and each holding the
written set to the tracked one and comparing the unmoved requests in a
loop of its own -- hand-kept copies of the sequence the helper shares, as
the committed-file comparison and the deck substitution (#1034) still
are -- though within a generator the two edits name disjoint requests.
The study generator takes the ``t_alive`` rename beside the trip rename
now, and the sign-off generator the response row's beside it: two
launches, each ``_regenerate_under_edit``'s, every request the two edits
do not name held to its committed bytes and each one they name returned
as documents for the test's own assertions. Given up is the proof, per
edit, that it leaves the other edit's requests byte-identical. Both
committed-file parity checks are as they were,
``StartupMeasurementsCarryOneName`` keeping its own while the study sandbox
run that was its is the trip and response class's.

Issue #1157, on the operator's ruling, folded the drive class's probe order
and bounds check into the 200 ns probe test of
``PostlayoutDriveRequestsMatchTheirManifests`` and retired the standalone
``test_the_probes_follow_the_base_rows_at_the_uvlo_manifests_bounds``,
reversing the #824 / #959 choice to keep it. That test rebuilt the
with-UVLO rows through the builder -- two manifest reads -- and compared
them, parsed, with the committed nominal request: a second builder-to-
fixture comparison beside
``test_every_committed_request_is_the_shared_builder_over_its_body``, so a
nominal UVLO row that moved failed both and both had to be maintained. The
probe test reads the committed documents alone now: each of the four
with-UVLO requests carries the plain drive request's measurement names, for
the same tier and DUT variant, followed by the three probe names in request
order, each graded by the with-UVLO manifest's checks and carrying limits,
and the plain drive's four requests carry no probe. The manifest bound
comparison, the parsed builder comparison and the isolated CLI regeneration
are as they were.

Issue #1171 made ``SCRIPT_INPUTS`` the one registry. ``SCRIPTS`` was a
typed-out tuple of the same seven generator paths in the same order, and
``test_every_registered_generator_names_its_inputs`` existed to hold the
two to each other, so adding or renaming a generator meant editing both.
``SCRIPTS`` is ``tuple(SCRIPT_INPUTS)`` now, the mapping's keys in
insertion order, and that registry check is gone: a generator is
registered by its entry in ``SCRIPT_INPUTS``, which names the inputs its
sandbox stages, an empty tuple where those are all in the harness. The
generator order, the per-generator sandbox inputs (#1105), the attribution
generator's own staging and the byte comparison's independent
tracked-request ownership checks are as they were -- a generator dropped
from the mapping still fails that comparison on its tracked requests, which
then sit beside no registered generator -- and the unowned-request
diagnostic names the mapping as the place a generator is registered.

This file lives at ``sim/`` rather than inside one testbench's ``klt/`` directory
because the generators it runs live under multiple testbenches.

Each generator writes into ``Path(__file__).resolve().parent``, so the test
mirrors the parts of ``sim/`` they need into a temp tree -- the ``harness``
package plus the generator scripts at their real relative paths -- and runs them
there as subprocesses. Nothing under ``sim/`` is written by this test.
"""

from __future__ import annotations

import datetime
import errno
import importlib.util
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid
from collections.abc import Callable, Iterable
from decimal import Decimal
from functools import partial
from types import SimpleNamespace
from unittest import mock

SIM = pathlib.Path(__file__).resolve().parent
CORE_KLT = SIM / "gate-driver-core-drive-with-uvlo" / "klt"
UVLO_KLT = SIM / "uvlo-trip-verification" / "klt"
UVLO_RECORDS = SIM / "uvlo-trip-verification" / "records"
STARTUP_KLT = SIM / "uvlo-reference-study" / "klt"

# The schematic bench's files the two item-7 generators reach, relative to
# sim/: its manifest, which builds the PEX requests and the attribution
# controls; the circuit body each renders its own from; and the PDK switch
# deck that body's include names (issue #1057), whose cards the PEX body
# inlines and each control body includes in place. SCRIPT_INPUTS names all
# three for the PEX generator, and _mirror_attribution stages them for the
# attribution generator, which no registry lists (issue #1105), so the two
# cannot disagree about them.
SCHEMATIC_BENCH_INPUTS = (
    "gate-driver-core-drive-with-uvlo/testbench/tb.json",
    "gate-driver-core-drive-with-uvlo/klt/body.spice",
    "gate-driver-core-drive-with-uvlo/klt/design.ngspice",
)

# The registry (issue #1171): every generator, relative to sim/, keyed to
# the files it reads which the harness does not carry -- the drive and
# oxide-safety generators their own bench's manifest, the PEX generator the
# schematic bench's three, and the two UVLO CLIs nothing, an empty tuple
# where a generator's dependencies are all in the harness. SCRIPTS is these
# keys in insertion order, so a generator is registered, renamed or given a
# dependency by its one entry here and no second list can disagree.
# _mirror_generators stages the inputs of the generators it is given alone,
# a path two of them share once (issue #1105); an unstaged read fails in
# the sandbox on its own merits.
SCRIPT_INPUTS = {
    "gate-driver-core-drive-with-uvlo/klt/gen_requests.py": (
        "gate-driver-core-drive-with-uvlo/testbench/tb.json",
    ),
    "gate-driver-core-drive-with-uvlo/klt/pex/gen_pex_requests.py": (
        SCHEMATIC_BENCH_INPUTS
    ),
    "uvlo-trip-verification/klt/gen_requests.py": (),
    "uvlo-reference-study/klt/gen_startup_requests.py": (),
    "gate-driver-core-drive-postlayout/klt/gen_requests.py": (
        "gate-driver-core-drive-postlayout/testbench/tb.json",
    ),
    "gate-driver-core-drive-with-uvlo-postlayout/klt/gen_requests.py": (
        "gate-driver-core-drive-with-uvlo-postlayout/testbench/tb.json",
    ),
    "level-shifter-oxide-safety-postlayout/klt/gen_requests.py": (
        "level-shifter-oxide-safety-postlayout/testbench/tb.json",
    ),
}

# Every registered generator, relative to sim/: SCRIPT_INPUTS' keys in the
# order it lists them (issue #1171). The byte comparison below runs each
# one, and each owns the ``request-*.json`` files tracked in its own
# directory. Each does ``sys.path.insert(0, HERE.parents[1])`` and imports
# the harness package from sim/, which every sandbox carries whole.
SCRIPTS = tuple(SCRIPT_INPUTS)

# The circuit bodies a generator renders from its inputs, relative to sim/,
# by generator: the PEX body is the schematic bench's body with its two
# includes swapped (issue #1057). Pinned like the requests, and read off the
# generator's committed outputs the same way: the cited item-7 report records
# the committed body's sha256 beside its request's.
GENERATED_BODIES = {
    "gate-driver-core-drive-with-uvlo/klt/pex/gen_pex_requests.py": (
        "gate-driver-core-drive-with-uvlo/klt/pex/body.spice",
    ),
}

# What the attribution generator reaches from the repository root, relative to
# it: its layout module and the three ``layout/common`` modules that one
# imports, the schematic it reads and the two committed extracted DUTs its
# bodies include by path. Staged one file at a time, not as the whole of
# ``layout/`` and ``design/netlist`` whose committed signoff reports grow with
# every recorded run (issue #813). A dependency the generator gains is added
# here; an unstaged import or read fails in the sandbox on its own merits.
ATTRIBUTION_INPUTS = (
    "layout/gen_gate_driver_core.py",
    "layout/common/import_closure.py",
    "layout/common/klt_env.py",
    "layout/common/klt_report.py",
    "design/netlist/gate_driver_core.spice",
    "layout/lvs/gate_driver_core.extracted.spice",
    "layout/lvs/gate_driver_core.extracted-rc.spice",
)

# The two post-layout drive facets of issue #560: (slug, tb.json check count
# re-derived from the manifest at assert time).
POSTLAYOUT_DRIVE_FACETS = (
    ("gate-driver-core-drive-postlayout", 20),
    ("gate-driver-core-drive-with-uvlo-postlayout", 23),
)


def _tracked_paths() -> list[str]:
    """Every path git tracks under ``sim/``, relative to ``sim/``.

    The one enumeration behind each tracked-fixture selector: the committed
    requests (``_tracked_requests``, issue #718) file these by directory, and
    the standalone UVLO sweep's records and corner logs (``_tracked_files``,
    issue #1097) are read straight off it.
    """
    listing = subprocess.run(
        ["git", "ls-files", "-z"], cwd=SIM, capture_output=True, check=True
    )
    return [os.fsdecode(raw) for raw in listing.stdout.split(b"\0") if raw]


def _tracked_requests() -> dict[str, list[str]]:
    """The ``request-*.json`` files git tracks under ``sim/``, by directory.

    Keys and values are relative to ``sim/``; the values are sorted. Read from
    the index, as ``scripts/run_tests.py`` reads its module set, so a request
    file is pinned by being committed, not by being listed here as well.
    """
    tracked: dict[str, list[str]] = {}
    for rel in _tracked_paths():
        path = pathlib.Path(rel)
        if path.name.startswith("request-") and path.name.endswith(".json"):
            tracked.setdefault(path.parent.as_posix(), []).append(rel)
    return {directory: sorted(files) for directory, files in tracked.items()}


def _tracked_startup_requests() -> list[pathlib.Path]:
    """The tracked startup requests, as working-tree paths in sorted order.

    Issue #1089: the startup parity checks each globbed ``STARTUP_KLT`` for
    ``request-startup-*.json``, so an untracked scratch request beside the
    committed twelve was counted as a thirteenth input and failed them. The
    byte comparison takes its expected set from the index
    (``_tracked_requests``); this takes the same listing, keeps the study
    directory's entries with the ``request-startup-`` prefix, and returns
    each as the path of the working-tree file the checks read. Only which
    files are read: what a check holds them to, the twelve-count included,
    stays the check's own.
    """
    directory = STARTUP_KLT.relative_to(SIM).as_posix()
    return [
        SIM / rel
        for rel in _tracked_requests()[directory]
        if pathlib.Path(rel).name.startswith("request-startup-")
    ]


def _tracked_files(directory: pathlib.Path, suffix: str) -> list[pathlib.Path]:
    """The ``*<suffix>`` files git tracks directly under ``directory``, sorted.

    Issue #1097: the newest standalone UVLO record and its corner logs were
    globbed off the working directory, so an untracked draft record, or one
    stray log beside the committed run, took over the record-pinning checks
    before anyone had reviewed it. ``directory`` is under ``sim/``; which
    files are fixtures is the index's (``_tracked_paths``), and each comes
    back as its working-tree path, so a caller reads a staged addition or an
    edit as it stands there. The order is the glob's -- a record is named
    ``<UTC stamp>-<sha>.md``, so sorted is chronological -- and which files
    a caller reads, and what it holds them to, stay the caller's.
    """
    prefix = directory.relative_to(SIM).as_posix() + "/"
    return [
        SIM / rel
        for rel in sorted(_tracked_paths())
        if rel.startswith(prefix)
        and "/" not in rel[len(prefix) :]
        and rel.endswith(suffix)
    ]


def _written_requests(root: pathlib.Path, directory: str = "") -> list[str]:
    """The ``request-*.json`` files staged under ``root``, in sorted order.

    Issue #1036: the glob, the relative path and the ordering were typed out
    by every listing, so which files count as generated requests had a
    place to change per test. ``root`` is a staged ``sim/`` tree and
    ``directory``, relative to it, scopes the search -- the key
    ``_tracked_requests`` files a generator's committed requests under, so
    the same string names what is tracked and scopes what was written. Given,
    only that directory is searched; omitted, the whole tree is. Each path
    comes back relative to ``root`` in posix form, so it reads the staged
    copy and the committed file alike. The listing only -- which files a
    caller holds them to, what it says when they differ, and how wide it
    searches stay the caller's: the byte comparison scans the whole tree to
    catch a stray request, an edited-input test its generator's directory,
    and a refusal test the facet whose generator it refuses.
    """
    return sorted(
        path.relative_to(root).as_posix()
        for path in (root / directory).rglob("request-*.json")
    )


def _written_files(directory: pathlib.Path) -> list[str]:
    """Every file under ``directory``, relative to it and sorted; none when
    nothing created it.

    Issue #1092. ``_written_requests`` lists the requests a generator wrote;
    this lists everything, a refused generator's stray outputs included --
    the attribution CLI's derived poly DUT above all, which is no request
    and which a manifest fault left behind until #1092. The listing was
    ``Item7GeneratorsShareTheSourceIncludeLookup``'s own for the deck
    refusals (#1078); the #784 class's manifest refusals read the same one.
    """
    if not directory.exists():
        return []
    return sorted(
        path.relative_to(directory).as_posix()
        for path in directory.rglob("*")
        if path.is_file()
    )


def _mirror_inputs(tmp: pathlib.Path, inputs: Iterable[str]) -> None:
    """Copy each of ``inputs``, paths relative to ``sim/``, into ``tmp`` once.

    Issue #1105. ``_mirror_generators`` stages the inputs of the generators
    it names and ``_mirror_attribution`` the schematic bench's files the
    attribution generator shares with the PEX one. Both reuse input files
    already staged in the same sandbox.
    """
    for rel in inputs:
        dest = tmp / rel
        if dest.is_file():
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(SIM / rel, dest)


def _mirror_generators(tmp: pathlib.Path, scripts: Iterable[str] = SCRIPTS) -> None:
    """Mirror the parts of ``sim/`` the named generators need into ``tmp``.

    The whole harness package, so a generator that starts importing another
    harness module fails on its own merits rather than on a short copy list;
    each named generator script at its real relative path; and the non-script
    inputs ``SCRIPT_INPUTS`` names for each of them -- theirs alone (issue
    #1105), so a file no named generator reads is not copied for one that
    would fail on it. The byte comparison names one generator at a time, so
    a dependency on a sibling script fails in isolation.
    """
    shutil.copytree(
        SIM / "harness",
        tmp / "harness",
        # request-*.json are generator outputs: a copied one would be
        # reported as written by every generator.
        ignore=shutil.ignore_patterns("__pycache__", "request-*.json"),
    )
    for rel in scripts:
        dest = tmp / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(SIM / rel, dest)
        _mirror_inputs(tmp, SCRIPT_INPUTS[rel])


# The attribution CLI, relative to ``CORE_KLT``: the one
# ``_mirror_attribution`` stages into a sandbox's ``klt/`` and
# ``_run_attribution`` runs from there. In no registry (issue #1105), so its
# one definition is beside the two.
ATTRIBUTION_SCRIPT = "gen_attribution_requests.py"


def _mirror_attribution(root: pathlib.Path) -> pathlib.Path:
    """Add the attribution generator's inputs to a sandbox; return its ``sim/``.

    The attribution generator reaches the repo root from its own location:
    its layout module, the schematic and the extracts. Its sandbox is
    ``root/sim`` -- which the caller fills with ``_mirror_generators`` first,
    with generator scripts or without -- beside the ``layout`` and ``design``
    files of ``ATTRIBUTION_INPUTS``, each at its repository-relative path.
    The generator itself is in neither ``SCRIPTS`` nor ``SCRIPT_INPUTS``, so
    it is copied here into the ``klt/`` this creates rather than the one a
    mirrored generator script would have left. The schematic bench's three
    -- the manifest and the circuit body it reads, and the PDK switch deck
    its control bodies include in place -- are staged here as well (issue
    #1105): since the mirror stopped staging every input for every
    generator, the files it shares with the PEX generator (#1057) are its
    own to bring, whether the caller mirrored a generator that reads them
    or none.
    """
    tmp = root / "sim"
    repo = SIM.parent
    for rel in ATTRIBUTION_INPUTS:
        dest = root / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(repo / rel, dest)
    _mirror_inputs(tmp, SCHEMATIC_BENCH_INPUTS)
    klt = tmp / CORE_KLT.relative_to(SIM)
    klt.mkdir(parents=True, exist_ok=True)
    shutil.copy2(CORE_KLT / ATTRIBUTION_SCRIPT, klt)
    return tmp


def _run_attribution(
    root: pathlib.Path, out: pathlib.Path
) -> subprocess.CompletedProcess[str]:
    """Run the attribution CLI from a sandbox's repository root into ``out``.

    Issue #1109. The CLI takes its output directory as its argument and runs
    from the repository root, as the documented regeneration command does,
    because it reaches the layout module, the schematic and the extracts
    from its own location -- what ``_mirror_attribution`` stages under
    ``root``. Neither is ``_run_generator``'s, which runs a script from the
    staged ``sim/`` with no argument.

    Issue #1123. The helper was the controls' positive check's and the
    manifest refusals' alone (``EditedManifestSandbox._attribution_refuses``)
    while the isolation check's two runs, the include edits and the
    fixed-grid check typed this command out -- the first two with ``-B`` --
    and the script's path was spelled here and in ``_mirror_attribution``
    alike, so a change to the path, the working directory, the output
    argument or the capture settings had four places to move.
    ``ATTRIBUTION_SCRIPT`` is the one name and this the one launch, of
    every attribution run, with ``-B``: without bytecode, a run leaves
    nothing beside the inputs the next run in the same tree imports
    (#1027). The process comes back unchecked; each test keeps its own
    runs, output directories and assertions.
    """
    return subprocess.run(
        [
            sys.executable,
            "-B",
            str(root / "sim" / CORE_KLT.relative_to(SIM) / ATTRIBUTION_SCRIPT),
            str(out),
        ],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )


def _run_generator(
    sim: pathlib.Path, script_rel: str
) -> subprocess.CompletedProcess[str]:
    """Run a generator from the staged sim/ tree and capture its output."""
    # Normal script invocation keeps the generator's directory on sys.path.
    return subprocess.run(
        [sys.executable, str(sim / script_rel)],
        cwd=sim,
        capture_output=True,
        text=True,
        check=False,
    )


def _stage_generator(case: unittest.TestCase, script_rel: str) -> pathlib.Path:
    """A fresh temp mirror of ``sim/`` holding ``script_rel`` alone; return it.

    Issue #1086. The one-script staging was ``_run_in_sandbox``'s first step,
    and ``PexBodyFollowsTheSchematicDeck``'s two include-refusal matrices had
    no way to ask for it: each of their ten cases took the edited-manifest
    ``_sandbox`` for its tree, which mirrors every script in ``SCRIPTS``, though
    each launches the PEX generator alone. A scratch registry without the UVLO
    startup script then failed all ten at setup -- ``FileNotFoundError`` from
    the mirror, before the include validator ran -- so the cases proved a
    missing sibling, not a refused include, while the class's two passing
    cases, on ``_run_in_sandbox``, were unaffected. The harness, the one
    script and that script's own ``SCRIPT_INPUTS`` are mirrored here and the
    test case owns cleanup. A refusal test edits what it needs into the tree
    and launches the generator itself, for an exit ``_run_in_sandbox`` would
    not accept.
    """
    # (not TestCase.enterContext -- that is 3.11+, and the harness targets
    # python3 >= 3.9, sim/harness/README.md)
    tmpdir = tempfile.TemporaryDirectory()
    case.addCleanup(tmpdir.cleanup)
    tmp = pathlib.Path(tmpdir.name)
    _mirror_generators(tmp, (script_rel,))
    return tmp


def _run_in_sandbox(
    case: unittest.TestCase,
    script_rel: str,
    edit: Callable[[pathlib.Path], None] | None = None,
) -> pathlib.Path:
    """Run one generator in a temp mirror of ``sim/``; return that tree.

    Issue #864. ``GeneratorsReproduceCommittedRequests``'s byte comparison
    (#441), ``UvloTypicalFallingTripHasOneDefinition`` (#809) and
    ``UvloTransientArgumentsHaveOneDefinition`` (#836) each carried this
    setup -- the temporary tree, the one-generator mirror, the generator
    subprocess and its failure message -- so a change to how an isolated CLI
    is staged, run or reported had three places to move. The mirror holds the
    harness and ``script_rel`` alone, staged by ``_stage_generator`` (#1086).
    The test case owns cleanup and can use ``edit`` to change the mirrored
    inputs before the generator runs.
    """
    tmp = _stage_generator(case, script_rel)
    if edit is not None:
        edit(tmp)

    proc = _run_generator(tmp, script_rel)
    case.assertEqual(
        proc.returncode,
        0,
        f"{script_rel} failed to run:\n{proc.stdout}\n{proc.stderr}",
    )
    return tmp


def _install_above_entry_point(
    script_rel: str, source: str
) -> Callable[[pathlib.Path], None]:
    """An ``_run_in_sandbox`` ``edit``: ``source`` above a script's guard.

    Issue #1052. The startup edits ``_run_in_sandbox`` applies before its
    one launch -- the dead-init pair's step (#943), the slow ramp's stop
    (#972), the brown-out's stop (#990) and the dead-init window (#1003)
    and stuck-rail (#1002) fixtures -- each took that ``edit`` as a closure
    of its own: find the mirrored generator's entry-point guard and rewrite
    the script with the scenario's source spliced in above it. A change to
    how the entry point is located and kept had five places to move. The
    splice is this once: given ``script_rel``, a path into the sandbox's
    mirrored ``sim/``, and the Python ``source`` to insert, it returns the
    edit that rewrites that script with ``source`` where the guard began
    and the guard, with what followed it, moved to two blank lines below.
    The source, what is read back off the requests and the one launch stay
    each test's own.

    Above the guard is where an override has to go (issue #976, and #980
    for the slow ramp): the launcher's one run is then the edited one, and
    every request read back was written by it. Appended below the guard
    with a second ``main()``, the override ran after the normal entry point
    had already written every request, and a request the edited run dropped
    passed the file-set check and the byte comparison on the first run's
    file.
    """
    entry_point = '\nif __name__ == "__main__":\n'

    def install(tmp: pathlib.Path) -> None:
        script = tmp / script_rel
        head, tail = script.read_text().split(entry_point, 1)
        script.write_text(f"{head}\n{source}\n\n" + entry_point + tail)

    return install


def _regenerate_under_edit(
    case: unittest.TestCase,
    script_rel: str,
    directory: str,
    edit: Callable[[pathlib.Path], None],
    moved: tuple[str, ...],
) -> dict[str, tuple[dict, dict]]:
    """A generator run once in a sandbox under ``edit``, and compared.

    Issue #1067. The startup timing regressions -- the dead-init pair's
    step (#943), the slow ramp's stop (#972), the brown-out fixture
    (#1024's ``StartupBrownoutSandbox``), the dead-init window (#1003's
    ``EditedDeadInitWindow``) and the stuck-rail timing (#1002) -- each
    ran ``_run_in_sandbox`` under an edit of its own, held the written set
    to the tracked one and compared the same sixteen request files: every
    request the edit does not name byte for byte, and each one it names
    document by document. A change to the file-set check or to the
    comparison of an unnamed request had five places to move.

    Issue #1115. The release-crossing edit (#1013's
    ``StartupReleaseCrossingsShareOneDefinition``) ran the same sequence
    as a sixth copy -- the sandbox, the tracked set and the byte
    comparison of the requests the edit does not name -- and is this
    helper's now too. What that test reads back off its three documents,
    and its check that the edit found the one typed edge, stay its own.

    Issue #1134. The two UVLO regressions that edit a shared input of
    their generator -- #809's ``UvloTypicalFallingTripHasOneDefinition``
    and the step-size edit of #836's
    ``UvloTransientArgumentsHaveOneDefinition`` -- ran the same sequence
    for the sign-off and the reference-study directories as two more
    copies, and are this helper's now too. What those tests read back off
    their documents -- a ``.meas`` trigger clause, an ``analysis`` -- and
    the step-size test's six-request count stay their own.

    Issue #1137. The drive-rail edit (#766's
    ``UvloRailRequestsTakeTheHarnessRailStimulus``) ran the same sequence
    for the sign-off directory -- the staged tree, the launch, the tracked
    set and the byte comparison of the two supply-free requests -- as one
    more copy, and is this helper's now too, under the by-name ``vdrv``
    override of its mirrored ``corners.py``. What the test reads back off
    the two rail documents -- the stimulus axis and the limits, then the
    whole document with its committed axis restored -- stays its own, and
    the missing-stretch refusal keeps its own launch, for an exit this
    helper would not accept.

    Issue #1043, on the operator's ruling. The measurement renames --
    #1007's ``t_alive`` row and #1016's falling-trip and response rows --
    each took a sandbox of their own and held the written set to the
    tracked one and compared the unmoved requests in a loop of their own,
    hand-kept copies of this sequence beside the committed-file comparison
    and the deck substitution (#1034). The helper takes the two
    edits of each generator's one sandbox and the requests they move now:
    the study's ``t_alive`` rename beside the trip rename, the sign-off's
    response-row rename beside it. What the tests read back off the
    documents -- a row's name and label moved together, the trip label and
    the hysteresis operand, every other field as committed -- stays their
    own.

    Given ``edit``, a ``_run_in_sandbox`` input, and ``moved``, the names
    of the requests the edit is expected to move, this launches the
    generator the once, requires it to write exactly the requests git
    tracks in ``directory``, and holds every other request to its
    committed bytes, each under a ``subTest`` naming it. It returns each
    of ``moved`` as JSON beside its committed document -- ``{name:
    (before, after)}``, in the listing's order -- for the caller's field
    assertions, which stay the caller's own. Every call is a sandbox of
    its own, so no two calls share a run; an ``edit`` that applies two
    changes together, as #1043's paired renames do, gets the one launch.
    """
    tmp = _run_in_sandbox(case, script_rel, edit)
    written = _written_requests(tmp, directory)
    case.assertEqual(written, _tracked_requests()[directory])
    documents: dict[str, tuple[dict, dict]] = {}
    for rel in written:
        name = pathlib.Path(rel).name
        with case.subTest(request=name):
            regenerated = (tmp / rel).read_bytes()
            committed = (SIM / rel).read_bytes()
            if name in moved:
                documents[name] = (json.loads(committed), json.loads(regenerated))
                continue
            case.assertEqual(
                regenerated,
                committed,
                f"{name} is not a request this edit moves, but the sandbox did "
                "not regenerate its committed bytes",
            )
    case.assertEqual(
        [name for name in moved if name not in documents],
        [],
        f"no document came back for these: not among the requests tracked in "
        f"{directory}",
    )
    return documents


class EditedManifestSandbox(unittest.TestCase):
    """The shared setup of the classes that edit a manifest and regenerate.

    Issue #798. ``DriveRequestsFollowTheManifestTransientCommand`` (#761) and
    ``DriveRequestsFollowTheManifestUvloProbes`` (#784) on the drive side,
    ``OxideSafetyRequestsFollowTheManifestTransientCommand`` (#781) and
    ``OxideSafetyRequestsFollowTheManifestMeasCards`` (#789) on the
    oxide-safety side, each carried its own copy of this setup -- the
    temporary tree, the ``tb.json`` rewrite, the generator subprocess and its
    success message -- so a change to how an edited manifest is isolated, run
    or reported had four places to move.
    ``PostlayoutDriveGeneratorsReadTheirManifests`` (#686) carried a fifth
    copy -- one manifest per sandbox -- until #800, and the manifest edit of
    ``GeneratorsReproduceCommittedRequests`` (#721) a sixth -- two
    ``check=True`` launches -- until #897, which stood it here; #932 moved
    that edit into ``DriveRequestsFollowTheManifestUvloProbes``'s combined
    run and the class back off this fixture, its one limit test left
    reading the committed tree. ``_sandbox`` gives each call a fresh mirror
    with the named manifests edited, and ``_generate_ok`` checks that the
    script succeeds. Which manifests a class edits, and what it reads back
    off the requests, stay the class's own.
    Issue #1095. The mirror carries the class's ``SCRIPTS``: the whole
    registry by default, for the classes that launch several generators,
    and the one CLI a class launches alone where the class names it --
    ``OxideSafetyRequestsFollowTheManifestMeasCards`` and
    ``OxideSafetyRequestsUseTheSharedBoundResolver``, the oxide-safety CLI,
    and ``Item7GeneratorsShareTheSourceIncludeLookup``, the PEX generator
    (#1107), whose attribution CLI ``_mirror_attribution`` adds.
    Until then every sandbox carried all seven generators, so an
    unavailable sibling -- a UVLO startup generator missing from a scratch
    registry -- failed all 122 oxide-safety sandboxes at setup, before
    their CLI ran, and since #1105 the inputs beside the scripts are those
    of the class's ``SCRIPTS`` alone: the 122 oxide-safety sandboxes stage
    one manifest where they staged six inputs, and an unavailable input
    their CLI never reads no longer fails them at setup either. A fixture,
    not a test: no ``test_*`` method is defined here.
    Issue #1109. ``_attribution_refuses`` is the attribution CLI's refusal
    check on a tree the drive CLIs have already refused in: it stages the
    attribution inputs beside the edited manifest rather than a second
    sandbox, and keeps the nonzero exit, the diagnostic and the empty
    output directory in one place for the #938 and #784 classes.
    Issue #1126. The class's ``SCRIPTS`` is one tuple for all of a class's
    sandboxes, but the two refusal matrices launch a different tuple per
    facet: ``GeneratorsRejectMalformedTransientCommands`` (#938) the item-5
    and PEX CLIs, one post-layout drive CLI or the oxide-safety CLI, and
    ``DriveRequestsFollowTheManifestUvloProbes`` (#784) the item-5 and PEX
    CLIs or the with-uvlo post-layout drive CLI. Each ``_sandbox`` there
    took the default and staged all seven generators for the one or two the
    case launched -- 154 generator copies for 30 launches across their 22
    sandboxes -- so an unavailable UVLO startup script failed all 22 at
    setup, before a drive or oxide-safety CLI was asked to refuse. Both
    pass the facet's tuple as ``_sandbox``'s ``scripts`` now, the same one
    they launch, and the class default stands for every other caller.
    Issue #1155. ``PostlayoutDriveGeneratorsReadTheirManifests`` (#686)
    launches both post-layout drive CLIs in three of its sandboxes, where
    each facet's four requests are held to their committed bytes beside
    the other's edited manifest, and one facet's CLI in the other 27, but
    each of the 30 took the default as well: 210 generator copies for the
    33 launches, and 29 setup errors under the same scratch registry.
    Each passes the tuple it launches now -- both facets' generators where
    the sibling is compared, the one facet's generator elsewhere -- and
    stages their ``SCRIPT_INPUTS`` alone.
    Issue #1164. Three sandboxes of successful regressions still took the
    default while launching a few of the seven:
    ``DriveGeneratorsShareTheHarnessResolver`` (#733) the three drive CLIs
    its ``REQUESTS`` keys, ``DriveRequestsFollowTheManifestUvloProbes``'s
    (#784) combined run the four of ``GENERATORS`` flattened, and that
    class's attribution run the attribution CLI alone -- 21 generator copies
    for seven drive launches, and three setup errors under the same scratch
    registry. Each passes what it launches now: ``REQUESTS`` itself, the
    flattened tuple the launch loop reuses, and ``()`` beside
    ``attribution``, whose ``_mirror_attribution`` stages the schematic
    bench's three before the edits apply.
    """

    SCRIPTS = SCRIPTS

    def _sandbox(
        self,
        *edits,
        attribution: bool = False,
        scripts: Iterable[str] | None = None,
    ) -> tuple[pathlib.Path, pathlib.Path]:
        """A fresh mirror of the repo whose manifests ``edits`` have rewritten.

        ``edits`` are ``(slug, edit)`` pairs, each ``edit`` rewriting that
        facet's ``testbench/tb.json`` in place. Returns ``(root, sim)``: the
        generators run from the ``sim/`` mirror, and ``attribution`` adds what
        the attribution generator reaches from ``root``
        (``_mirror_attribution``). ``scripts`` names the generators the
        mirror stages, each with its ``SCRIPT_INPUTS``: the class's
        ``SCRIPTS`` when omitted, or the tuple the caller launches when it
        varies per sandbox (issue #1126) -- empty for a sandbox that
        launches the attribution CLI alone, whose inputs
        ``_mirror_attribution`` stages (issue #1164).
        """
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        root = pathlib.Path(tmpdir.name)
        sim = root / "sim"
        _mirror_generators(sim, self.SCRIPTS if scripts is None else scripts)
        if attribution:
            _mirror_attribution(root)
        for slug, edit in edits:
            tb_path = sim / slug / "testbench" / "tb.json"
            tb = json.loads(tb_path.read_text())
            edit(tb)
            tb_path.write_text(json.dumps(tb, indent=2) + "\n")
        return root, sim

    def _restated(self, tb, command: str, lines) -> None:
        """Swap the manifest's one ``command`` for the ``lines``, possibly none."""
        self.assertEqual(tb["analyses"].count(command), 1, command)
        tb["analyses"] = [
            line
            for analysis in tb["analyses"]
            for line in (lines if analysis == command else [analysis])
        ]

    def _generate_ok(self, sim: pathlib.Path, script: str) -> None:
        """Run the generator and report its output if it fails."""
        proc = _run_generator(sim, script)
        self.assertEqual(
            proc.returncode, 0, f"{script} failed to run:\n{proc.stdout}\n{proc.stderr}"
        )

    def _attribution_refuses(
        self, root: pathlib.Path, named: str, fault: str
    ) -> None:
        """The attribution CLI refuses the schematic manifest staged under
        ``root`` and writes nothing.

        Issue #1109. ``root`` is a ``_sandbox`` tree whose manifests are
        edited and whose drive CLIs have already refused there: the
        attribution inputs are added to that tree here rather than the
        fault staged a second time for the CLI alone, and the CLI runs into
        a fresh output directory. The two manifest faults it checks this
        way -- a bare ``tran`` command, a lockout probe without exactly one
        FIND command -- are the ones that until #1092 refused after it had
        created its output directory and written its derived poly DUT, so
        the listing is ``_written_files``: no file at all. ``fault`` names
        the edit in the failure message; ``named`` is what the refusal's
        stderr carries.
        """
        _mirror_attribution(root)
        out = root / "attribution-out"
        proc = _run_attribution(root, out)
        self.assertNotEqual(
            proc.returncode,
            0,
            "gen_attribution_requests.py accepted a schematic manifest with "
            f"{fault}:\n{proc.stdout}{proc.stderr}",
        )
        self.assertIn(named, proc.stderr)
        self.assertEqual(
            _written_files(out),
            [],
            "a refused attribution generator must write nothing, "
            "its derived DUT included",
        )


def _load_by_path(path: pathlib.Path, name: str):
    """Import the script at ``path`` by file location, as ``name``.

    None is importable by name: each sits in a directory that is not a
    package, and ``gen_requests`` is a basename several generators share, so
    each is loaded under a module name of its own. A fresh module object on
    every call, never a cached one -- tests patch ``harness.uvlo_levels``
    and re-load a generator to read what it binds. Each is stdlib-only at
    import time, so this stays a PDK-free test.
    """
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_harness(name: str):
    """Import ``harness.<name>`` the way the entry points do.

    Each inserts ``sim/`` into ``sys.path`` and imports the submodule, so
    this is the ``sys.modules``-cached object the entry points' names were
    bound from -- never a fresh copy -- and the one a test patches before
    re-loading the dependents. Each is constants-only or stdlib-only, so
    this stays a PDK-free test.
    """
    if str(SIM) not in sys.path:
        sys.path.insert(0, str(SIM))
    return importlib.import_module(f"harness.{name}")


def _load_run_uvlo_trip():
    """Locates the PDK lazily, inside ``main()``, so importing it is
    PDK-free."""
    return _load_by_path(
        SIM / "uvlo-trip-verification" / "run_uvlo_trip.py", "run_uvlo_trip_for_test"
    )


def _committed_uvlo_dut() -> str:
    """``design/netlist/uvlo.spice`` as the standalone runner read it on
    every render before #983: ``Path.read_text`` of the live file."""
    netlist = SIM.parent / "design" / "netlist" / "uvlo.spice"
    return netlist.read_text(encoding="utf-8")


def _load_harness_uvlo_limits():
    return _load_harness("uvlo_limits")


def _load_harness_corners():
    return _load_harness("corners")


def _load_uvlo_trip_generator():
    return _load_by_path(UVLO_KLT / "gen_requests.py", "uvlo_trip_gen_for_test")


def _load_harness_uvlo_levels():
    """The module ``UvloMeasurementLevelsHaveOneDefinition`` replaces the
    levels on before re-loading the entry points."""
    return _load_harness("uvlo_levels")


def _load_harness_uvlo_transient():
    """Load the shared timing module used by the deck and request builders."""
    return _load_harness("uvlo_transient")


def _load_harness_klt_uvlo():
    """The generators bind ``trip`` / ``base`` from this object, which
    ``UvloMeasurementLevelsHaveOneDefinition`` re-loads under its patched
    levels before the generators that import it."""
    return _load_harness("klt_uvlo")


def _load_harness_klt_drive():
    """Load the shared drive module used to build expected requests."""
    return _load_harness("klt_drive")


def _load_startup_generator():
    """Fresh on every call, each bound from whatever ``harness.uvlo_levels``
    holds at that moment."""
    return _load_by_path(
        STARTUP_KLT / "gen_startup_requests.py", "startup_gen_for_test"
    )


_WINDOW = re.compile(r"FROM=\S+ TO=\S+")

# The startup stimuli that grade the below-window output state: the two
# stuck rails below the window, the 2.0 V dead-init case and its MKICK-deleted
# negative control (issue #737).
STARTUP_BELOW_WINDOW_REQUESTS = {
    "request-startup-hold-2v0.json",
    "request-startup-hold-3v0.json",
    "request-startup-deadinit-2v0.json",
    "request-startup-deadinit-2v0-nokick.json",
}

# The startup stimuli that report the settled lockout average (issue #999):
# the five power-on ramps, which grade it as the released end state, and the
# 5.0 V dead-init case, which grades only the restart and reports it.
STARTUP_RAMP_REQUESTS = {
    "request-startup-ramp-slow.json",
    "request-startup-ramp-harness.json",
    "request-startup-ramp-fast.json",
    "request-startup-ramp-vfast.json",
    "request-startup-ramp-1ns.json",
}
STARTUP_LOCKOUT_SETTLED_REQUESTS = STARTUP_RAMP_REQUESTS | {
    "request-startup-deadinit-5v0.json",
}


def _without_window(row: dict) -> dict:
    """A measurement row with its observation window blanked, so two rows
    that differ only in when they look compare equal."""
    return {**row, "spice": _WINDOW.sub("FROM=* TO=*", row["spice"])}


def _window_ends(request: dict) -> list[str]:
    """The ``TO=`` end of every windowed row of a request, in row order."""
    return [
        window.split("TO=")[1]
        for row in request["measurements"]
        for window in _WINDOW.findall(row["spice"])
    ]


def _window_starts(request: dict) -> list[str]:
    """The ``FROM=`` start of every windowed row of a request, in row order."""
    return [
        window.split("FROM=")[1].partition(" TO=")[0]
        for row in request["measurements"]
        for window in _WINDOW.findall(row["spice"])
    ]


def _rewindowed(row: dict, start: str | None, stop: str | None) -> dict:
    """A measurement row as a window edit leaves it: every window of it
    starts at ``start`` and ends at ``stop`` where each is given, and keeps
    its own endpoint where it is ``None``."""

    def moved(match: re.Match) -> str:
        origin, end = match.group(0).split(" TO=")
        if start is not None:
            origin = f"FROM={start}"
        return f"{origin} TO={stop or end}"

    return {**row, "spice": _WINDOW.sub(moved, row["spice"])}


class GeneratorSandboxesStageTheirOwnInputs(unittest.TestCase):
    """A sandbox carries the inputs of the generators it stages, and no others.

    Issue #1105. ``SCRIPT_INPUTS`` was one flat list, and ``_mirror_generators``
    copied all of it beside whichever generators it was asked for, however
    few. The oxide-safety CLI reads its own manifest alone, yet each of the
    122 sandboxes of its 16 manifest-edit methods also copied the schematic
    deck, its PDK switch deck and three other benches' manifests -- 610
    copies of files that CLI never opens -- and a tree without the switch
    deck failed all 122 at setup on the mirror's ``FileNotFoundError``,
    before the CLI ran: #1095 took the sibling scripts out of those
    sandboxes and left their inputs in. ``SCRIPT_INPUTS`` now names each
    registered generator under its own entry, with the inputs it reads --
    ``SCRIPTS`` is those entries' keys (#1171) -- and the mirror stages
    those of the generators it names, a path two of them share once. That
    a generator does run on its declared inputs alone is the byte
    comparison's, which launches each one in such a sandbox; the
    attribution generator, which no registry lists, has the three it
    shares with the PEX generator staged by ``_mirror_attribution``.
    """

    #: The oxide-safety CLI, and the one file outside the harness it reads.
    OXIDE = "level-shifter-oxide-safety-postlayout/klt/gen_requests.py"
    OXIDE_MANIFEST = "level-shifter-oxide-safety-postlayout/testbench/tb.json"

    def test_attribution_and_generators_copy_each_shared_input_once(self) -> None:
        item5 = (CORE_KLT / "gen_requests.py").relative_to(SIM).as_posix()
        schematic = {SIM / rel for rel in SCHEMATIC_BENCH_INPUTS}
        all_inputs = schematic.union(
            SIM / rel for inputs in SCRIPT_INPUTS.values() for rel in inputs
        )
        for scripts, expected in (
            (SCRIPTS, all_inputs),
            ((item5,), schematic),
            ((), schematic),
        ):
            with self.subTest(scripts=scripts), tempfile.TemporaryDirectory() as tmp:
                root = pathlib.Path(tmp)
                with mock.patch.object(shutil, "copy2", wraps=shutil.copy2) as copy:
                    _mirror_generators(root / "sim", scripts)
                    _mirror_attribution(root)
                sources = [pathlib.Path(call.args[0]) for call in copy.call_args_list]
                self.assertCountEqual(
                    [src for src in sources if src in all_inputs], expected
                )

    def test_script_iterator_stages_the_selected_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sim = pathlib.Path(tmp)
            _mirror_generators(sim, iter((self.OXIDE,)))
            self.assertTrue((sim / self.OXIDE_MANIFEST).is_file())

    def test_the_oxide_safety_cli_stages_with_the_rest_of_sim_unavailable(
        self,
    ) -> None:
        """The issue's reproduction: the files this CLI does not read are
        unavailable, and its sandbox is staged all the same.

        The CLI is staged alone with every file under ``sim/`` outside the
        harness unavailable except itself and its own manifest -- the
        schematic deck, the switch deck and the other benches' manifests
        among them -- and the sandbox must then hold exactly those two files
        beside the harness.
        """
        kept = {SIM / self.OXIDE, SIM / self.OXIDE_MANIFEST}
        harness = SIM / "harness"
        copy2 = shutil.copy2

        def unavailable(src, dst, *args, **kwargs):
            source = pathlib.Path(src)
            if source.is_relative_to(harness) or source in kept:
                return copy2(src, dst, *args, **kwargs)
            raise FileNotFoundError(
                errno.ENOENT, os.strerror(errno.ENOENT), os.fspath(src)
            )

        with mock.patch.object(shutil, "copy2", unavailable):
            tmp = _stage_generator(self, self.OXIDE)
        staged = [
            rel for rel in _written_files(tmp) if not rel.startswith("harness/")
        ]
        self.assertEqual(staged, sorted((self.OXIDE, self.OXIDE_MANIFEST)))


class GeneratorsReproduceCommittedRequests(unittest.TestCase):
    def test_each_generator_reproduces_its_committed_files_byte_for_byte(self) -> None:
        tracked = _tracked_requests()
        owners: dict[str, str] = {}
        collisions = []
        for script in SCRIPTS:
            directory = pathlib.Path(script).parent.as_posix()
            if directory in owners:
                collisions.append((directory, owners[directory], script))
            owners[directory] = script
        self.assertEqual(
            collisions,
            [],
            "two generators in SCRIPTS share an owner directory, so each would be "
            "held to the whole directory's tracked request files: (directory, "
            "first, second) above. Give each generator its own directory.",
        )
        unowned = sorted(
            rel
            for directory, files in tracked.items()
            if directory not in owners
            for rel in files
        )
        self.assertEqual(
            unowned,
            [],
            "request-*.json files are tracked under sim/ beside no generator in "
            "SCRIPTS, so nothing pins them to one. Every committed request file is an "
            "input of cited sign-off evidence: run their generator here "
            "(register it as a key of SCRIPT_INPUTS, beside the files it "
            "reads outside the harness), or stop committing them.",
        )
        for script_rel in SCRIPTS:
            directory = pathlib.Path(script_rel).parent.as_posix()
            with self.subTest(generator=script_rel):
                tmp = _run_in_sandbox(self, script_rel)
                outputs = tracked.get(directory, [])
                written = set(_written_requests(tmp))
                self.assertEqual(
                    written,
                    set(outputs),
                    f"{script_rel} does not write exactly the request-*.json files "
                    f"tracked in its own directory: {sorted(written - set(outputs))} "
                    f"written but not committed; {sorted(set(outputs) - written)} "
                    "committed but no longer written. An uncommitted request is an "
                    "unpinned input of sign-off evidence; a committed request its "
                    "generator no longer writes is one nobody can regenerate.",
                )
                for rel in outputs:
                    produced = tmp / rel
                    committed = SIM / rel
                    self.assertTrue(
                        produced.is_file(),
                        f"{script_rel} did not write {rel}",
                    )
                    self.assertEqual(
                        produced.read_bytes(),
                        committed.read_bytes(),
                        f"{script_rel} no longer reproduces {rel} byte-for-byte. "
                        "The committed requests are inputs of cited, append-only "
                        "sign-off evidence: either the generator (or the shared "
                        "harness/klt_request.py scaffolding it builds on) regressed, "
                        "or the change is deliberate and the evidence measured "
                        "against the old request must be re-run and re-cited.",
                    )
                for rel in GENERATED_BODIES.get(script_rel, ()):
                    produced = tmp / rel
                    committed = SIM / rel
                    self.assertTrue(
                        produced.is_file(),
                        f"{script_rel} did not write {rel}",
                    )
                    self.assertEqual(
                        produced.read_bytes(),
                        committed.read_bytes(),
                        f"{script_rel} no longer reproduces {rel} byte-for-byte. "
                        "The committed body is an input of cited, append-only "
                        "sign-off evidence, its sha256 recorded in the report that "
                        "measured it: either the generator regressed, or the "
                        "schematic deck it renders from moved, or the change is "
                        "deliberate and the evidence measured against the old body "
                        "must be re-run and re-cited.",
                    )

    def test_pex_requests_carry_the_unsharded_matrix(self) -> None:
        pex = CORE_KLT / "pex"
        nominal = json.loads((pex / "request-nominal.json").read_text())
        stretch = json.loads((pex / "request-stretch.json").read_text())

        self.assertEqual(
            [p["name"] for p in nominal["corners"]["process"]],
            ["tt", "ff", "ss", "fs", "sf"],
        )
        self.assertEqual(nominal["corners"]["temperature_c"], [-40.0, 27.0, 125.0])
        self.assertEqual([p["name"] for p in stretch["corners"]["process"]],
                         ["tt", "ff", "ss", "fs", "sf"])
        self.assertEqual(stretch["corners"]["temperature_c"], [-40.0, 27.0, 125.0])

        # The hierarchical diagnostic probe has no equivalent in the flat
        # extracted netlist and must stay dropped from the PEX requests.
        for req in (nominal, stretch):
            names = [m["name"] for m in req["measurements"]]
            self.assertNotIn("uvlo_lockout_at_in_high", names)

    def test_shard_and_pex_limits_follow_the_schematic_manifest(self) -> None:
        """The nine committed requests carry their manifest's bounds, the
        two ratified exceptions aside.

        Which nine is the index's (``_tracked_requests``, issue #1116) -- the
        selection the byte-for-byte test holds their generator to -- so an
        untracked scratch copy beside a committed one is no request here.
        Each is still read as it stands in the working tree.

        Read off the committed tree alone. The edit that once ran here --
        the source-current floor tightened at both tiers under an added
        ceiling -- runs through
        ``DriveRequestsFollowTheManifestUvloProbes``'s combined sandbox since
        #932, which holds the nine regenerated requests to these committed
        documents under it.
        """
        manifest = CORE_KLT.parent / "testbench" / "tb.json"
        checks = json.loads(manifest.read_text())["checks"]
        drive_rows = {
            "trise_s",
            "tfall_s",
            "tpdlh_s",
            "tpdhl_s",
            "ipeak_source_a",
            "ipeak_sink_a",
        }
        exceptions = {
            "request-nominal-ss-cold-low.json": {"ipeak_source_a": {"min": 0.45}},
            "request-stretch-hot-slow.json": {"ipeak_sink_a": {"min": 0.85}},
        }
        tracked = _tracked_requests()
        drive = CORE_KLT.relative_to(SIM).as_posix()
        for rel in (*tracked[drive], *tracked[f"{drive}/pex"]):
            path = SIM / rel
            with self.subTest(request=path):
                req = json.loads(path.read_text())
                graded = {
                    m["name"]: m["limits"] for m in req["measurements"] if "limits" in m
                }
                self.assertEqual(graded.keys(), drive_rows)
                for name, limits in graded.items():
                    check = checks[name]
                    if path.name.startswith("request-stretch"):
                        check = {**check, **check.get("stretch", {})}
                    expected = {
                        side: check[side]
                        for side in ("min", "max")
                        if check.get(side) is not None
                    }
                    expected.update(exceptions.get(path.name, {}).get(name, {}))
                    self.assertEqual(limits, expected, name)


class UvloRequestsRestateTheHarnessScript(unittest.TestCase):
    """The UVLO requests still score what ``run_uvlo_trip.py`` scores.

    ``uvlo-trip-verification/klt/gen_requests.py``'s bounds are the ones
    ``../run_uvlo_trip.py`` grades against. Since issue #727 both import the
    three scored bounds from ``harness/uvlo_limits.py`` instead of each
    re-typing them (``klt`` wants plain numbers in ``limits`` and in the
    ``.meas`` strings, which is why the generator derives its ``{"min",
    "max"}`` dicts from the shared tuples rather than serializing them).
    Before that they were two sets of literals that agreed only because this
    class compared them. It stays as the byte-side half of the check -- read
    off the committed requests, which are what the sign-off grader actually
    sees -- while ``UvloGradingLimitsHaveOneDefinition`` follows an edit to the
    shared module through the runner's verdicts and both generators' limits.

    ``uvlo-reference-study/klt/gen_startup_requests.py`` (issue #556) grades the
    DR-0024 startup grid against the same ratified falling-trip floor, lockout
    level and OUT-low proxy; since issues #624 and #750 it imports them from
    the harness modules the trip request is built from rather than re-typing
    them, and its ramp and hold requests are read here the same way.
    """

    @classmethod
    def setUpClass(cls) -> None:
        cls.script = _load_run_uvlo_trip()
        cls.trip = json.loads((UVLO_KLT / "request-trip.json").read_text())
        cls.response = json.loads((UVLO_KLT / "request-response.json").read_text())
        cls.startup_ramp = json.loads(
            (STARTUP_KLT / "request-startup-ramp-slow.json").read_text()
        )
        cls.startup_hold = json.loads(
            (STARTUP_KLT / "request-startup-hold-2v0.json").read_text()
        )

    @staticmethod
    def _measurement(request, name):
        for meas in request["measurements"]:
            if meas["name"] == name:
                return meas
        raise AssertionError(f"no measurement named {name!r}")

    def test_trip_limits_match_run_uvlo_trip_ranges(self) -> None:
        falling_lo, falling_hi = self.script.FALLING_RANGE
        rising_lo, rising_hi = self.script.RISING_RANGE
        self.assertEqual(
            self._measurement(self.trip, "falling_trip_v")["limits"],
            {"min": falling_lo, "max": falling_hi},
        )
        self.assertEqual(
            self._measurement(self.trip, "rising_trip_v")["limits"],
            {"min": rising_lo, "max": rising_hi},
        )
        # Decision record 0001 Decision 4 gives hysteresis a typical value only,
        # so the request must keep reporting it ungraded.
        self.assertNotIn("limits", self._measurement(self.trip, "hysteresis_v"))

    def test_response_limit_matches_run_uvlo_trip_max(self) -> None:
        self.assertEqual(
            self._measurement(self.response, "response_s")["limits"],
            {"max": self.script.RESPONSE_MAX_S},
        )

    def test_measurement_thresholds_match_run_uvlo_trip(self) -> None:
        """The levels baked into the ``.meas`` strings, not just the bounds."""
        lockout = f"v(lockout)={self.script.LOCKOUT_LEVEL_V:g}"
        for name in ("falling_trip_v", "rising_trip_v"):
            self.assertIn(lockout, self._measurement(self.trip, name)["spice"])

        response = self._measurement(self.response, "response_s")["spice"]
        # Timed from the ratified typical falling trip to the shared OUT-low
        # proxy -- see the generator's module docstring for the ~1 ns difference
        # from the harness, which times from each corner's own measured trip.
        self.assertIn(f"VAL={self.script.FALLING_TYP:g} FALL=1", response)
        self.assertIn(f"VAL={self.script.OUT_LOW_V:g} FALL=1", response)

    def test_temperature_axis_matches_run_uvlo_trip(self) -> None:
        for request in (self.trip, self.response):
            self.assertEqual(request["corners"]["temperature_c"], self.script.TEMPS)

    def test_startup_ramp_and_hold_restate_run_uvlo_trip(self) -> None:
        """The DR-0024 startup grid grades against the same ratified numbers.

        Read off a slow ramp (release crossing graded against the falling-trip
        window floor, its WHEN thresholds at the lockout level) and a stuck
        2.0 V rail (asserted state graded against the lockout level and the
        OUT-low proxy): gen_startup_requests.py's release floor, lockout
        level, OUT-low proxy and temperature axis are the ones
        run_uvlo_trip.py scores with.
        """
        lockout = f"v(lockout)={self.script.LOCKOUT_LEVEL_V:g}"
        self.assertEqual(
            self._measurement(self.startup_ramp, "release_v")["limits"],
            {"min": self.script.FALLING_RANGE[0]},
        )
        for name in ("release_v", "assert_v"):
            self.assertIn(
                lockout, self._measurement(self.startup_ramp, name)["spice"]
            )
        self.assertEqual(
            self._measurement(self.startup_hold, "lockout_min")["limits"],
            {"min": self.script.LOCKOUT_LEVEL_V},
        )
        self.assertEqual(
            self._measurement(self.startup_hold, "out_max")["limits"],
            {"max": self.script.OUT_LOW_V},
        )
        for request in (self.startup_ramp, self.startup_hold):
            self.assertEqual(
                request["corners"]["temperature_c"], self.script.TEMPS
            )


class UvloGradingLimitsHaveOneDefinition(unittest.TestCase):
    """The runner's verdicts and both generators' limits read one definition.

    Issue #727: ``run_uvlo_trip.py`` and ``klt/gen_requests.py`` each carried
    a literal copy of DR-0001's scored bounds and agreed only because
    ``UvloRequestsRestateTheHarnessScript`` compared the committed request
    bytes with the runner's constants -- a check that fires after the two
    sources have already diverged. Both now import ``harness/uvlo_limits.py``.
    That class stays as the byte-side half; this one holds every use site to
    the shared module from what it grades: the standalone runner's three
    per-corner verdicts, the trip limits both generators' requests carry
    (``harness/klt_uvlo.py``'s, the shared trip builder both bind since issue
    #750), the sign-off response maximum and the reference study's release
    floor.

    Issue #835 retired the two structural checks the class opened with, on
    the operator's ruling: that the runner's names *are* the shared module's
    objects, and that no entry point's source re-types a bound -- a scan over
    how ``klt_uvlo.py``'s ``FALLING_LIMITS`` / ``RISING_LIMITS`` and the
    study's ``RELEASE_FLOOR_V`` are spelled. Annotating the derived mapping
    failed the scan while emitting identical requests, and a bound copied into
    a ``dict()`` call written across several lines passed it. As #796 and #812
    did for the transient arguments and the measurement levels, the one
    behavioural test that replaces them edits the shared limits and reads the
    verdicts and the requests back -- the committed limits read off the same
    use sites first, so the ratified figures stay held -- and is the one check
    that can tell a limit *read* off the harness from a stale copy that agrees
    with it today.

    Issue #1055: the deck ``_response_deck`` stages said ``<500ns`` from a
    literal of its own while the runner graded the corner against
    ``RESPONSE_MAX_S``, so a ratified change moved the record's target
    paragraph and left the deck stating the old limit. The comment reads the
    shared limit now; ``test_the_response_deck_target_follows_the_shared_limit``
    makes the same edit and reads the rendered deck back.
    """

    # The generated JSON must reflect a change to both ends of each trip window
    # as well as the response maximum.
    PATCHED = {
        "FALLING_RANGE": (3.7, 4.0),
        "RISING_RANGE": (4.0, 4.3),
        "RESPONSE_MAX_S": 100e-9,
    }
    # One synthetic corner: inside all three committed windows -- the figures
    # ``UvloRecordStatesThisRunsVerdict`` renders -- so it passes as committed
    # and fails on whichever limit is edited.
    RESULT = {
        "hysteresis": {"falling_v": 3.6, "rising_v": 3.9, "hysteresis_v": 0.3},
        "response": {"response_s": 150e-9, "note": ""},
    }
    @classmethod
    def setUpClass(cls) -> None:
        cls.limits = _load_harness_uvlo_limits()
        cls.uvlo = _load_harness_klt_uvlo()
        cls.script = _load_run_uvlo_trip()

    def _verdicts(self, script) -> dict:
        """``build_record``'s per-metric verdict on the synthetic corner.

        The record needs a result at every corner of the runner's grid, so
        the same one stands at each; one corner's verdicts are read.
        """
        results = {
            (section, temp): self.RESULT
            for section in script.SECTIONS
            for temp in script.TEMPS
        }
        _, verdicts = script.build_record(
            "20260102-030405-abcdef0",
            datetime.datetime(2026, 1, 2, 3, 4, 5, tzinfo=datetime.timezone.utc),
            SimpleNamespace(variant="gf180mcuD", path="/nonexistent/gf180mcuD"),
            "ngspice-47 : fake",
            results,
        )
        return verdicts[(script.SECTIONS[0], script.TEMPS[0])]

    def _assert_written_limits(self, limits) -> None:
        """Read the graded limits from the files each generator's main writes."""
        falling_min, falling_max = limits.FALLING_RANGE
        rising_min, rising_max = limits.RISING_RANGE
        trip = {
            "falling_trip_v": {"min": falling_min, "max": falling_max},
            "rising_trip_v": {"min": rising_min, "max": rising_max},
        }
        signoff = {
            "request-trip.json": trip,
            "request-response.json": {"response_s": {"max": limits.RESPONSE_MAX_S}},
        }
        study = {
            "request-trip.json": trip,
            "request-bandgap-trip.json": trip,
            "request-bandgap-pdk-r-trip.json": trip,
            "request-bandgap-pdk-r-trip-mc0.json": trip,
            "request-startup-ramp-slow.json": {"release_v": {"min": falling_min}},
            "request-startup-brownout.json": {"rerelease_v": {"min": falling_min}},
        }
        for generator, requests in (
            (_load_uvlo_trip_generator(), signoff),
            (_load_startup_generator(), study),
        ):
            with tempfile.TemporaryDirectory() as tmpdir:
                output = pathlib.Path(tmpdir)
                with mock.patch.object(generator, "HERE", output):
                    generator.main()
                for filename, expected in requests.items():
                    with self.subTest(generator=generator.__name__, request=filename):
                        rows = json.loads((output / filename).read_text())["measurements"]
                        actual = {
                            row["name"]: row.get("limits")
                            for row in rows
                            if row["name"] in expected
                        }
                        self.assertEqual(actual, expected)

    def test_shared_limits_move_the_verdicts_and_the_requests(self) -> None:
        passing = {
            "falling": "PASS",
            "rising": "PASS",
            "response": "PASS",
            "overall": "PASS",
        }
        self.assertEqual(self._verdicts(self.script), passing)

        # Move one endpoint at a time past the reading. In each maximum case
        # the committed minimum still admits the reading.
        falling_min, falling_max = self.limits.FALLING_RANGE
        rising_min, rising_max = self.limits.RISING_RANGE
        cases = (
            ("FALLING_RANGE", "falling", "min", (3.7, falling_max)),
            ("FALLING_RANGE", "falling", "max", (falling_min, 3.5)),
            ("RISING_RANGE", "rising", "min", (4.0, rising_max)),
            ("RISING_RANGE", "rising", "max", (rising_min, 3.8)),
            ("RESPONSE_MAX_S", "response", "max", self.PATCHED["RESPONSE_MAX_S"]),
        )
        for name, metric, bound, value in cases:
            with self.subTest(verdict=metric, bound=bound):
                with mock.patch.object(self.limits, name, value):
                    moved = self._verdicts(_load_run_uvlo_trip())
                self.assertEqual(
                    moved,
                    {**passing, metric: "FAIL", "overall": "FAIL"},
                    f"editing {name} to {value!r} should fail only the {metric} verdict",
                )

        with self.subTest(limits="committed"):
            self._assert_written_limits(self.limits)
        patched = SimpleNamespace(**self.PATCHED)
        for name in ("FALLING_RANGE", "RISING_RANGE"):
            for committed_bound, patched_bound in zip(
                getattr(self.limits, name), getattr(patched, name)
            ):
                self.assertNotEqual(committed_bound, patched_bound, name)
        with mock.patch.multiple(self.limits, **self.PATCHED):
            # klt_uvlo binds the trip limits at import, as the generator binds
            # its response maximum and the study its release floor, so the
            # shared builder is re-loaded on top of the patched module before
            # the generators that import it. The cleanup reload puts the
            # committed limits back once the patch is undone.
            self.addCleanup(importlib.reload, self.uvlo)
            importlib.reload(self.uvlo)
            with self.subTest(limits="patched"):
                self._assert_written_limits(patched)

    def test_the_response_deck_target_follows_the_shared_limit(self) -> None:
        """The target ``_response_deck``'s comment states is ``RESPONSE_MAX_S``.

        The comment is rendered from the shared limit the way the record's
        target paragraph renders it, in nanoseconds. Checked by output, as
        the verdicts above are: the limit is changed on the shared module,
        the runner is re-loaded on top of it and the response deck rendered
        again -- the target comment moves, and nothing else in the deck does.
        The default deck's bytes are ``UvloStimulusWaveformsHaveOneDefinition``'s
        to pin.
        """
        committed = self.script._response_deck(_committed_uvlo_dut())
        patched = self.PATCHED["RESPONSE_MAX_S"]

        def target(limit: float) -> str:
            return (
                f"* record 0001 Decision 5's <{limit * 1e9:g}ns response-time "
                "target.\n"
            )

        old, new = target(self.limits.RESPONSE_MAX_S), target(patched)
        self.assertNotEqual(new, old)
        self.assertEqual(committed.count(old), 1, old)
        with mock.patch.object(self.limits, "RESPONSE_MAX_S", patched):
            rendered = _load_run_uvlo_trip()._response_deck(_committed_uvlo_dut())
        self.assertEqual(
            rendered,
            committed.replace(old, new),
            f"editing RESPONSE_MAX_S to {patched!r} did not move the response "
            f"deck's target comment to {new!r}, and nothing else",
        )


class SyntheticUvloRecord(unittest.TestCase):
    """The shared fixture of the classes that render the standalone UVLO record.

    Issue #896. ``UvloRecordStatesThisRunsVerdict`` (#662) and
    ``UvloDecksAndRecordReuseTheHarnessReltol`` (#736) each built the same
    fifteen nominal results and the same record metadata -- ID, stamp, PDK
    and simulator -- and the target classes read the DR-0001 paragraph off
    the runner's private renderer rather than the record, so dropping the
    line that inserts the paragraph into ``build_record``'s results section
    left every test green. ``_render`` is ``build_record`` over ``script``'s
    whole grid of passing synthetic corners (3.6 V falling / 3.9 V rising /
    0.3 V hysteresis / 150 ns), ``rising_v_by_corner`` replacing the rising
    voltage at the corners it names; ``_targets_paragraph`` reads the DR-0001
    Decision 4/5 targets back off the rendered body, the copy a reader sees,
    and requires them exactly once. A fixture, not a test: no ``test_*``
    method is defined here.

    Issue #1026: ``_sites`` moved up here from
    ``UvloStimulusWaveformsHaveOneDefinition`` (#975), the OUT load having
    joined the stimulus waveforms as a setting both decks and the record
    state. It renders the hysteresis deck, the response deck and the record
    over the committed DUT.
    """

    RECORD_ID = "20260102-030405-abcdef0"
    TARGETS_PREFIX = "Decision record 0001 Decision 4:"

    @classmethod
    def setUpClass(cls) -> None:
        cls.script = _load_run_uvlo_trip()

    def _render(
        self, rising_v_by_corner: dict | None = None, script=None
    ) -> tuple[str, dict]:
        """``build_record``'s ``(body, verdicts)``; ``script`` is the runner to render."""
        s = self.script if script is None else script
        results = {}
        for section in s.SECTIONS:
            for temp in s.TEMPS:
                results[(section, temp)] = {
                    "hysteresis": {
                        "falling_v": 3.6,
                        "rising_v": (rising_v_by_corner or {}).get((section, temp), 3.9),
                        "hysteresis_v": 0.3,
                    },
                    "response": {"response_s": 150e-9, "note": ""},
                }
        return s.build_record(
            self.RECORD_ID,
            datetime.datetime(2026, 1, 2, 3, 4, 5, tzinfo=datetime.timezone.utc),
            SimpleNamespace(variant="gf180mcuD", path="/nonexistent/gf180mcuD"),
            "ngspice-47 : fake",
            results,
        )

    def _targets_paragraph(self, body: str) -> str:
        """The DR-0001 Decision 4/5 target paragraph a record body carries once."""
        lines = body.split("\n")
        starts = [
            index for index, line in enumerate(lines) if line.startswith(self.TARGETS_PREFIX)
        ]
        self.assertEqual(
            len(starts),
            1,
            f"expected exactly one DR-0001 target paragraph, found {len(starts)} "
            f"lines starting {self.TARGETS_PREFIX!r}",
        )
        start = starts[0]
        end = start + 1
        while end < len(lines) and lines[end].strip(" \t"):
            end += 1
        return "\n".join(lines[start:end])

    def _sites(self, script=None) -> dict[str, str]:
        """The hysteresis deck, the response deck and the record ``script`` renders."""
        s = self.script if script is None else script
        body, _ = self._render(script=s)
        dut = _committed_uvlo_dut()
        return {
            "hysteresis deck": s._hysteresis_deck(dut),
            "response deck": s._response_deck(dut),
            "record": body,
        }


class UvloTypicalFallingTripHasOneDefinition(SyntheticUvloRecord):
    """The runner prose and KLT response trigger read one ``FALLING_TYP``.

    Issue #809: ``run_uvlo_trip.py`` defined ``FALLING_TYP = 3.6`` for
    ``DR0001_TARGETS_PROSE`` and ``uvlo-trip-verification/klt/gen_requests.py``
    repeated ``RESPONSE_TRIG_V = 3.6`` for ``request-response.json``'s
    ``.meas`` trigger. Moving ``FALLING_TYP`` into ``harness/uvlo_limits.py``
    gives the ratified DR-0001 Decision 4 typical falling trip one definition
    while keeping the documented response-extraction distinction: the
    standalone runner times from each corner's own measured falling trip, and
    KLT times from the fixed typical value.

    Verified by output rather than source shape (following #796): editing
    ``harness/uvlo_limits.py``'s ``FALLING_TYP`` from 3.6 V to 3.7 V moves the
    runner's target paragraph and ``request-response.json``'s trigger clause
    alone, while the runner's ``extract_response`` and the other three UVLO
    requests keep their committed results.

    Issue #896: the runner's paragraph is read off the record
    ``SyntheticUvloRecord`` renders under the edit, and the presence check
    the class opened with is gone -- this mutation already requires the
    committed phrase exactly once, the KLT one the committed trigger exactly
    once.
    Issue #1134: the sandbox run and its comparison are
    ``_regenerate_under_edit``'s (#1067); what the test reads back off the
    response document -- its one ``.meas`` trigger clause alone moved --
    stays its own.
    """

    PATCHED = 3.7
    GENERATOR = "uvlo-trip-verification/klt/gen_requests.py"
    DIRECTORY = "uvlo-trip-verification/klt"
    RESPONSE = "request-response.json"

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.limits = _load_harness_uvlo_limits()
        cls.levels = _load_harness_uvlo_levels()

    def test_editing_shared_falling_typ_moves_runner_prose_not_extraction(self) -> None:
        typ = self.limits.FALLING_TYP
        body, _ = self._render()
        committed_prose = self._targets_paragraph(body)
        old_clause = f"falling typ {typ:g}V"
        new_clause = f"falling typ {self.PATCHED:g}V"
        self.assertEqual(committed_prose.count(old_clause), 1)

        resp_log = UvloMeasurementLevelsHaveOneDefinition._response_log()
        corner_falling_v = 3.1
        committed_resp = self.script.extract_response(resp_log, corner_falling_v)

        with mock.patch.object(self.limits, "FALLING_TYP", self.PATCHED):
            moved = _load_run_uvlo_trip()
            moved_body, _ = self._render(script=moved)
            moved_prose = self._targets_paragraph(moved_body)
            moved_resp = moved.extract_response(resp_log, corner_falling_v)

        self.assertEqual(moved_prose, committed_prose.replace(old_clause, new_clause))
        self.assertEqual(moved_resp, committed_resp)
        self.assertAlmostEqual(
            moved_resp["response_s"] * 1e9,
            UvloMeasurementLevelsHaveOneDefinition._expected_response_ns(
                corner_falling_v, self.levels.OUT_LOW_V
            ),
            places=6,
        )

    def test_editing_shared_falling_typ_moves_klt_response_trigger_only(self) -> None:
        typ = self.limits.FALLING_TYP

        def append_typ(tmp: pathlib.Path) -> None:
            shared = tmp / "harness" / "uvlo_limits.py"
            shared.write_text(shared.read_text() + f"\nFALLING_TYP = {self.PATCHED!r}\n")

        committed, regenerated = _regenerate_under_edit(
            self, self.GENERATOR, self.DIRECTORY, append_typ, (self.RESPONSE,)
        )[self.RESPONSE]

        old_trig = f"TRIG v(VDD_DRV) VAL={typ:g} FALL=1"
        new_trig = f"TRIG v(VDD_DRV) VAL={self.PATCHED:g} FALL=1"
        with self.subTest(request=self.RESPONSE):
            (comm_meas,) = committed["measurements"]
            (regen_meas,) = regenerated["measurements"]
            self.assertEqual(comm_meas["spice"].count(old_trig), 1)
            self.assertEqual(
                regen_meas["spice"], comm_meas["spice"].replace(old_trig, new_trig)
            )
            restored = {
                **regenerated,
                "measurements": [{**regen_meas, "spice": comm_meas["spice"]}],
            }
            self.assertEqual(restored, committed)


class UvloMeasurementLevelsHaveOneDefinition(unittest.TestCase):
    """The runner, the KLT generator and the study measure at the same levels.

    Issue #744: ``run_uvlo_trip.py`` crossed ``lockout`` at its own
    ``LOCKOUT_ABS_THRESHOLD_V = 1.5`` and read OUT against its own
    ``OUT_LOW_PROXY_V = 0.5``; ``klt/gen_requests.py`` wrote its own
    ``LOCKOUT_LEVEL_V = 1.5`` and ``OUT_LOW_V = 0.5`` into every ``.meas``
    threshold and graded limit; and nothing compared the two pairs, so a
    one-sided edit moved the crossing in one path and left the other on the
    old definition -- and, through the generator's names (issue #624), split
    the standalone sweep from both sets of requests. All now import
    ``harness/uvlo_levels.py``, and this class holds them to it from what
    they extract and emit, not from how their source is written.

    The behavioural checks replace the shared module's levels (1.5 V -> 1.2 V,
    0.5 V -> 0.4 V), load the shared builder and the entry points on top of
    that, and check that the standalone extractors, the trip and response
    requests and every startup measurement row that depends on the levels move
    while the generator's own response trigger stays where it was.

    Issue #750 moved the trip builder into ``harness/klt_uvlo.py``, which now
    binds the lockout level for both KLT trip requests, so the KLT test
    re-loads the shared builder on top of the patched module before the
    generators that import it.

    Issue #812 retired the two source-shape checks the class opened with, on
    the operator's ruling: that the four modules expose ``LOCKOUT_LEVEL_V`` /
    ``OUT_LOW_V`` as the shared module's own objects, and that no entry
    point's source assigns those names. Assigning a level from the shared
    module failed the scan while emitting identical requests, and reading the
    levels through the module directly failed the attribute-identity check.
    Extending the KLT behavioural test to the remaining startup rows
    (slow-ramp assert and release, settled lockout, 5 V hold lockout, brownout
    OUT and re-release, and graded dead-init) holds every threshold use site
    to the one definition without constraining import style.
    """

    PATCHED = {"LOCKOUT_LEVEL_V": 1.2, "OUT_LOW_V": 0.4}

    @classmethod
    def setUpClass(cls) -> None:
        cls.levels = _load_harness_uvlo_levels()
        cls.uvlo = _load_harness_klt_uvlo()
        cls.script = _load_run_uvlo_trip()
        cls.gen = _load_uvlo_trip_generator()
        cls.startup = _load_startup_generator()

    @staticmethod
    def _table(header, rows) -> str:
        """One ngspice ``print`` table in the batch-mode ASCII shape
        ``script_helpers.parse_dc_tables`` reads."""
        body = "\n".join(
            f"{i}   " + "   ".join(f"{value:.9e}" for value in row)
            for i, row in enumerate(rows)
        )
        return "Index   " + "   ".join(header) + "\n" + "-" * 72 + "\n" + body + "\n"

    @classmethod
    def _hysteresis_log(cls) -> str:
        """The two print blocks of ``_hysteresis_deck`` over a synthetic corner.

        VDD_DRV is the 0 -> 6 -> 0 V triangle over 40 us; ``lockout`` is a 5 V
        node ramping down through every level in (0, 5) V across 8..12 us (the
        release) and back up across 31..35 us (the trip), so each crossing is
        a linear interpolation with the closed form ``_expected_trips`` states.
        """
        us = 1e-6
        times = [i * us for i in range(41)]
        vdd = [0.3 * (t / us if t <= 20 * us else 40 - t / us) for t in times]
        lockout = []
        for t in times:
            if t <= 8 * us:
                lockout.append(5.0)
            elif t < 12 * us:
                lockout.append(1.25 * (12 - t / us))
            elif t <= 31 * us:
                lockout.append(0.0)
            elif t < 35 * us:
                lockout.append(1.25 * (t / us - 31))
            else:
                lockout.append(5.0)
        return (
            cls._table(
                ("time", "v(vdd_drv)", "v(ndiv)", "v(nref)"),
                [(t, v, v / 2, 1.2) for t, v in zip(times, vdd)],
            )
            + "\n"
            + cls._table(
                ("time", "v(lockout)", "v(uvlo_ok)", "v(out)"),
                [(t, lk, 5.0 - lk, lk) for t, lk in zip(times, lockout)],
            )
        )

    @classmethod
    def _response_log(cls) -> str:
        """The print block of ``_response_deck`` over the same corner.

        VDD_DRV steps 6 -> 1.8 V across the 500..501 ns edge; OUT is a 5 V node
        falling linearly to 0 V across 600..700 ns.
        """
        ns = 1e-9
        times = [i * ns for i in range(2001)]
        rows = [
            (t, 6.0 if t <= 500 * ns else 1.8, 0.0, 5.0 * max(0.0, (700 - t / ns) / 100))
            for t in times
        ]
        return cls._table(("time", "v(vdd_drv)", "v(lockout)", "v(out)"), rows)

    @staticmethod
    def _expected_trips(lockout_level: float) -> tuple[float, float]:
        """``extract_hysteresis`` over ``_hysteresis_log`` at ``lockout_level``:
        VDD_DRV moves 0.3 V per us, ``lockout`` 1.25 V per us, so the release
        crossing sits 0.8 us per volt before 12 us and the trip crossing 0.8 us
        per volt after 31 us."""
        return (0.3 * (12.0 - 0.8 * lockout_level), 0.3 * (9.0 - 0.8 * lockout_level))

    @staticmethod
    def _expected_response_ns(falling_v: float, out_low: float) -> float:
        """``extract_response`` over ``_response_log``, in ns: VDD_DRV falls
        through ``falling_v`` (6 - falling_v) / 4.2 ns into its edge; OUT falls
        through ``out_low`` 20 ns per volt before 700 ns."""
        return (700.0 - 20.0 * out_low) - (500.0 + (6.0 - falling_v) / 4.2)

    def test_shared_levels_move_the_standalone_extraction(self) -> None:
        """``extract_hysteresis`` and ``extract_response`` read the shared levels.

        The synthetic corner is extracted by two copies of the runner: the one
        bound to the committed levels, and one loaded with the shared module
        saying 1.2 V / 0.4 V. Each lands on the closed form of its own levels,
        so it is the levels, not the waveforms, that moved the numbers. The
        response deck is triggered from the corner's own measured falling trip,
        exactly as ``_run_point`` does, so the lockout level reaches it too.
        """
        log, resp_log = self._hysteresis_log(), self._response_log()
        committed = self.script.extract_hysteresis(log)
        committed_resp = self.script.extract_response(resp_log, committed["falling_v"])
        with mock.patch.multiple(self.levels, **self.PATCHED):
            replaced = _load_run_uvlo_trip()
            moved = replaced.extract_hysteresis(log)
            moved_resp = replaced.extract_response(resp_log, moved["falling_v"])

        for extracted, level in (
            (committed, self.levels.LOCKOUT_LEVEL_V),
            (moved, self.PATCHED["LOCKOUT_LEVEL_V"]),
        ):
            rising_v, falling_v = self._expected_trips(level)
            self.assertAlmostEqual(extracted["rising_v"], rising_v, places=9)
            self.assertAlmostEqual(extracted["falling_v"], falling_v, places=9)
        self.assertNotEqual(committed["rising_v"], moved["rising_v"])
        self.assertNotEqual(committed["falling_v"], moved["falling_v"])

        for response, trip_v, out_low in (
            (committed_resp, committed["falling_v"], self.levels.OUT_LOW_V),
            (moved_resp, moved["falling_v"], self.PATCHED["OUT_LOW_V"]),
        ):
            self.assertAlmostEqual(
                response["response_s"] * 1e9,
                self._expected_response_ns(trip_v, out_low),
                places=6,
            )
        self.assertNotEqual(committed_resp["response_s"], moved_resp["response_s"])

    def test_shared_levels_move_the_klt_requests(self) -> None:
        """The trip, response and startup requests all read the shared levels.

        The shared builder, the generator and the reference-study generator are
        loaded with the shared module saying 1.2 V / 0.4 V and asked for their
        measurements. Every ``.meas`` threshold and graded limit that names a
        level moves -- trip, response, below-window holds, slow-ramp assert
        and release, settled lockout, 5 V hold lockout, brownout OUT and
        re-release, and graded dead-init -- while the response trigger (the
        generator's own ``RESPONSE_TRIG_V``, deliberately not a shared level)
        and the non-level limits stay put.
        """
        def by_name(rows):
            return {m["name"]: m for m in rows}

        def snapshot(gen, startup):
            return {
                "trip": by_name(gen.trip()["measurements"]),
                "response": by_name(gen.response()["measurements"]),
                "hold_below": by_name(startup.hold_below("0", "1n")),
                "ramp_slow": by_name(startup.ramp_slow("0", "1n")),
                "hold_5v": by_name(startup.hold_5v("0", "1n")),
                "brownout": by_name(startup.brownout("1n")),
                "deadinit": by_name(startup.deadinit(True, "1n")),
            }

        committed = snapshot(self.gen, self.startup)
        with mock.patch.multiple(self.levels, **self.PATCHED):
            # klt_uvlo binds the lockout level at import like every other
            # entry point, so the shared builder is re-loaded on top of the
            # patched module before the generators that import it. The cleanup
            # reload puts the committed levels back once the patch is undone.
            self.addCleanup(importlib.reload, self.uvlo)
            importlib.reload(self.uvlo)
            moved = snapshot(_load_uvlo_trip_generator(), _load_startup_generator())

        lockout, out_low = self.PATCHED["LOCKOUT_LEVEL_V"], self.PATCHED["OUT_LOW_V"]
        old_lockout_clause = f"v(lockout)={self.levels.LOCKOUT_LEVEL_V:g}"
        new_lockout_clause = f"v(lockout)={lockout:g}"

        for group, names in (
            ("trip", ("falling_trip_v", "rising_trip_v")),
            ("ramp_slow", ("release_v", "assert_v")),
            ("brownout", ("rerelease_v",)),
        ):
            for name in names:
                with self.subTest(group=group, row=name):
                    self.assertIn(new_lockout_clause, moved[group][name]["spice"])
                    self.assertEqual(
                        moved[group][name]["spice"],
                        committed[group][name]["spice"].replace(
                            old_lockout_clause, new_lockout_clause
                        ),
                    )
                    self.assertNotEqual(
                        moved[group][name]["spice"],
                        committed[group][name]["spice"],
                    )

        response = moved["response"]["response_s"]["spice"]
        committed_response = committed["response"]["response_s"]["spice"]
        self.assertIn(f"TARG v(OUT) VAL={out_low:g} FALL=1", response)
        self.assertNotEqual(response, committed_response)
        self.assertEqual(
            response.partition(" TARG")[0],
            committed_response.partition(" TARG")[0],
            "the response trigger moved with the levels; it is the generator's "
            "own (the fixed typical trip), not a shared level",
        )

        for group, row, expected in (
            ("hold_below", "lockout_min", {"min": lockout}),
            ("hold_below", "out_max", {"max": out_low}),
            ("ramp_slow", "lockout_settled", {"max": lockout}),
            ("hold_5v", "lockout_max", {"max": lockout}),
            ("brownout", "hold_out_max", {"max": out_low}),
            ("deadinit", "lockout_min", {"min": lockout}),
            ("deadinit", "out_max", {"max": out_low}),
        ):
            with self.subTest(group=group, row=row):
                self.assertEqual(moved[group][row]["limits"], expected)
                self.assertNotEqual(
                    moved[group][row]["limits"],
                    committed[group][row]["limits"],
                )

        for group, row in (
            ("ramp_slow", "release_v"),
            ("brownout", "rerelease_v"),
            ("hold_below", "nvref_settled"),
            ("ramp_slow", "nvref_settled"),
            ("hold_5v", "nvref_settled"),
            ("brownout", "nvref_settled"),
            ("deadinit", "nvref_settled"),
        ):
            with self.subTest(unchanged_limits=(group, row)):
                self.assertEqual(
                    moved[group][row]["limits"],
                    committed[group][row]["limits"],
                )

class UvloSweepAxesHaveOneDefinition(unittest.TestCase):
    """The runner and the KLT generators sweep the harness's own two axes.

    Issue #745: ``run_uvlo_trip.py`` re-typed the five MOS ``.lib`` section
    names and the three temperatures, and ``klt/gen_requests.py`` re-typed the
    temperatures again -- with ``uvlo-reference-study/klt/gen_startup_requests.py``'s
    default grid following the generator's ``TEMPS``. All of them agreed with
    ``harness/corners.py`` only because nobody had yet edited one copy, and an
    edit to either would have silently changed which corners the standalone
    or the sign-off path exercised. Both entry points now read the axes off
    the harness: the process axis as the MOS section of each corner in the
    ordered ``mos`` set, the temperature axis as ``DEFAULT_TEMPERATURES_C``.
    This class pins the structure -- both entry points' axes equal the
    harness's, the runner hands exactly those to its campaign, and a harness
    axis edit reaches that campaign and every request both generators write
    -- while the committed-byte comparison still pins the rendered requests.
    Since issue #750 the KLT side's one ``TEMPS`` is ``harness/klt_uvlo.py``'s,
    the UVLO envelope both generators build on; the generators leave the axis
    to it. Until #831 the last of those pins was a scan of the entry points'
    source for an axis assignment that does not read the harness, which a
    type annotation on the runner's ``TEMPS`` failed without moving a deck
    or a request; it is now the behavioural check that edits the harness,
    since #840 by appending both axis edits to the sandbox ``corners.py``
    rather than matching the literal text of the definitions there, which a
    change of quote style failed without moving a request.

    Issue #842 retired the identity check the class opened with, on the
    operator's ruling: that the runner's ``CORNERS`` / ``CORNER_SETS`` /
    ``DEFAULT_TEMPERATURES_C`` and ``harness/klt_uvlo.py``'s
    ``DEFAULT_TEMPERATURES_C`` be the shared module's own objects. Reaching
    the same tables through the ``corners`` module reads the same axes and
    emits identical requests yet failed the attribute-identity check. The
    behavioural test now replaces the first MOS section of the sandbox's
    ``tt`` bundle as well, and reads it back off the runner's campaign
    arguments and the ``tt`` entry of every written request, which holds
    every consumer to the one definition without constraining import style.

    Issue #855 moved the startup ``base`` identity check the class kept to
    ``UvloGeneratorsShareTheTripRequest``'s output check, on the operator's
    ruling: the startup generator's ``base`` is held there by the marker
    every request it writes carries, not by the object it binds.
    """

    # What every committed record and request was measured over: the order is
    # the one the records' corner ids (`typical_-40c_nosupply`, ...) carry.
    SECTIONS = ["typical", "ff", "ss", "fs", "sf"]
    TEMPS = [-40.0, 27.0, 125.0]

    # The edited sandbox fixture's axes, typed out on purpose: the expected
    # axes must not be read off the very sandbox under test. The ordered
    # `mos` set reversed -- as the requests name their corners, and as the
    # runner's first section of each bundle -- and default temperatures that
    # leave 27 C out, so that the study control's single 27 C point is
    # demonstrably its own. `tt`'s first MOS section is replaced by a name no
    # bundle carries: `tt` is last in the reversed order, so a runner that
    # takes the order off the harness but its sections out of a private table
    # hands over the committed `typical` there and fails.
    EDITED_MOS = ["sf", "fs", "ss", "ff", "tt"]
    EDITED_TT_SECTION = "typical-edited"
    EDITED_SECTIONS = ["sf", "fs", "ss", "ff", EDITED_TT_SECTION]
    EDITED_TEMPS = [-40.0, 0.0, 150.0]
    # The two UVLO generators, relative to sim/, whose every written request
    # is read back under the edited fixture.
    GENERATORS = (
        "uvlo-trip-verification/klt/gen_requests.py",
        "uvlo-reference-study/klt/gen_startup_requests.py",
    )
    # The study's negative control: the one request that names its point
    # (`process=["tt"], temps=[27.0]`) and must keep it.
    CONTROL = "uvlo-reference-study/klt/request-startup-deadinit-2v0-nokick.json"

    @classmethod
    def setUpClass(cls) -> None:
        cls.corners = _load_harness_corners()
        cls.uvlo = _load_harness_klt_uvlo()
        cls.script = _load_run_uvlo_trip()
        cls.gen = _load_uvlo_trip_generator()

    def _campaign_axes(self, sim: pathlib.Path) -> dict:
        """The two grid axes the runner at ``sim`` hands its campaign.

        Loaded in a subprocess beside ``sim``'s own harness, never in this
        process: ``harness.*`` here is the ``sys.modules``-cached object of
        the real ``sim/`` (``_load_harness``), so a runner loaded from a
        sandbox in-process would still bind the real ``harness.corners`` and
        read the committed axes -- the sandbox edit would never reach it.
        The driver puts the sandbox first on ``sys.path``, replaces
        ``campaign.run_device_main`` and calls the runner's ``main()``. It
        also points the runner's ``DUT`` at a scratch netlist inside the
        sandbox: ``main()`` reads the DUT once before it hands the axes over
        (#983), and the sandbox is ``sim/`` itself, so the path the runner
        resolves from its own place lies outside it.
        """
        driver = """
import importlib.util
import json
import pathlib
import sys
from unittest import mock

sim = pathlib.Path(sys.argv[1]).resolve()
sys.path.insert(0, str(sim))
from harness import campaign

spec = importlib.util.spec_from_file_location(
    "run_uvlo_trip_in_sandbox", sim / "uvlo-trip-verification" / "run_uvlo_trip.py"
)
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)

dut = sim / "scratch-uvlo.spice"
dut.write_text("* scratch DUT for the axis check")
runner.DUT = dut

captured = {}


def fake(**kwargs):
    captured.update(kwargs)
    return 0


with mock.patch.object(campaign, "run_device_main", fake):
    code = runner.main()
print(json.dumps(
    {
        "code": code,
        "process_corners": captured["process_corners"],
        "temperatures_c": captured["temperatures_c"],
    }
))
"""
        proc = subprocess.run(
            [sys.executable, "-c", driver, str(sim)],
            capture_output=True,
            text=True,
            # same isolation stance as _run_in_sandbox
            cwd=sim,
        )
        self.assertEqual(
            proc.returncode,
            0,
            "run_uvlo_trip.py failed to load in its sandbox:\n"
            f"{proc.stdout}\n{proc.stderr}",
        )
        return json.loads(proc.stdout)

    def test_process_axis_is_the_mos_section_of_each_mos_corner(self) -> None:
        """``sections[0]`` -- the MOS-first order the harness documents -- of
        every corner in the ordered ``mos`` set: the standalone deck varies
        the devices, not the passives the full bundles also carry."""
        mos = self.corners.CORNER_SETS["mos"]
        self.assertEqual(
            self.script.SECTIONS,
            [self.corners.CORNERS[name].sections[0] for name in mos],
        )
        self.assertEqual(self.script.SECTIONS, self.SECTIONS)
        # ... and the sign-off requests name the same five corners, so the
        # standalone record and the graded request cover one grid.
        process = self.gen.trip()["corners"]["process"]
        self.assertEqual([entry["name"] for entry in process], list(mos))
        self.assertEqual(
            [entry["sections"][0] for entry in process], self.script.SECTIONS
        )

    def test_temperature_axis_is_the_harness_default_in_both_entry_points(self) -> None:
        self.assertEqual(self.corners.DEFAULT_TEMPERATURES_C, tuple(self.TEMPS))
        for temps in (self.script.TEMPS, self.uvlo.TEMPS):
            self.assertEqual(temps, self.TEMPS)
            self.assertEqual(tuple(temps), self.corners.DEFAULT_TEMPERATURES_C)
        # ... and every sign-off request carries the KLT side's one axis,
        # supply-swept or not.
        for request in (
            self.gen.trip(),
            self.gen.response(),
            self.gen.rail([6.0], {"min": 6.0, "max": 6.0}),
        ):
            self.assertEqual(request["corners"]["temperature_c"], self.uvlo.TEMPS)

    def test_runner_hands_the_harness_axes_to_its_campaign(self) -> None:
        """What reaches ``campaign.run_device_main`` is the ordered pair of
        axes, unchanged by the read."""
        captured: dict = {}

        def fake(**kwargs) -> int:
            captured.update(kwargs)
            return 0

        with mock.patch.object(self.script.harness_campaign, "run_device_main", fake):
            self.assertEqual(self.script.main(), 0)
        self.assertEqual(captured["process_corners"], self.SECTIONS)
        self.assertEqual(captured["temperatures_c"], self.TEMPS)

    def test_a_harness_axis_edit_reaches_the_runner_and_every_request(self) -> None:
        """The one check that tells an axis read off the harness from a
        re-typed copy: change the harness, and every consumer moves.

        At run time ``["typical", "ff", "ss", "fs", "sf"]`` and
        ``[-40.0, 27.0, 125.0]`` compare equal to the derived lists, so the
        checks above cannot tell a derived axis from a re-typed one that
        happens to agree today -- the second source of truth issue #745
        exists to remove. The sandbox harness gets both axes edited, its
        default temperatures replaced and its ordered ``mos`` set reversed,
        and its ``tt`` bundle's first MOS section replaced; the three
        consumers run out of that tree: the standalone runner with its
        campaign replaced, and both UVLO generators, whose every written
        request is read back. The runner's process axis is the first section
        of each reversed bundle, so a runner handing over the whole bundle,
        another of its sections or the corner's *name* (``tt``, not
        ``typical``) fails here -- and, since #842, so does one that takes
        the order off the harness but the sections out of a private table of
        the committed values: ``tt`` comes last in the reversed order, and
        its section is the edited one only if read off the bundle. The study's
        negative control names its ``tt`` / 27 C point explicitly, 27 C being
        outside the edited axis, and keeps it; its ``tt`` entry carries the
        edited section like every other request's.
        """
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        tmp = pathlib.Path(tmpdir.name)
        _mirror_generators(tmp, self.GENERATORS)
        # The runner is no generator, so the mirror does not carry it.
        runner = "uvlo-trip-verification/run_uvlo_trip.py"
        shutil.copy2(SIM / runner, tmp / runner)

        corners = tmp / "harness" / "corners.py"
        corners.write_text(
            corners.read_text()
            + f"\nDEFAULT_TEMPERATURES_C = {tuple(self.EDITED_TEMPS)!r}\n"
            f"\nCORNER_SETS['mos'] = {tuple(self.EDITED_MOS)!r}\n"
            "\nimport dataclasses\n"
            "CORNERS['tt'] = dataclasses.replace(\n"
            "    CORNERS['tt'],\n"
            f"    sections=({self.EDITED_TT_SECTION!r},) + CORNERS['tt'].sections[1:],\n"
            ")\n"
        )

        with self.subTest(consumer="run_uvlo_trip.py"):
            axes = self._campaign_axes(tmp)
            self.assertEqual(axes["code"], 0)
            self.assertEqual(axes["process_corners"], self.EDITED_SECTIONS)
            self.assertEqual(axes["temperatures_c"], self.EDITED_TEMPS)

        tracked = _tracked_requests()
        for script in self.GENERATORS:
            directory = pathlib.Path(script).parent.as_posix()
            with self.subTest(generator=script):
                proc = _run_generator(tmp, script)
                self.assertEqual(
                    proc.returncode,
                    0,
                    f"{script} failed to run:\n{proc.stdout}\n{proc.stderr}",
                )
                written = _written_requests(tmp, directory)
                self.assertEqual(written, tracked[directory])
                for rel in written:
                    with self.subTest(request=rel):
                        if rel == self.CONTROL:
                            names, temps = ["tt"], [27.0]
                        else:
                            names, temps = self.EDITED_MOS, self.EDITED_TEMPS
                        grid = json.loads((tmp / rel).read_text())["corners"]
                        self.assertEqual(
                            [entry["name"] for entry in grid["process"]], names
                        )
                        self.assertEqual(grid["temperature_c"], temps)
                        self.assertEqual(
                            [
                                entry["sections"][0]
                                for entry in grid["process"]
                                if entry["name"] == "tt"
                            ],
                            [self.EDITED_TT_SECTION],
                        )


class UvloGeneratorsShareTheTripRequest(unittest.TestCase):
    """The two UVLO generators build on one trip builder and one grid.

    Issue #750: ``uvlo-reference-study/klt/gen_startup_requests.py`` reached
    the sign-off trip request by loading
    ``uvlo-trip-verification/klt/gen_requests.py`` from its sibling
    testbench's ``klt/`` by file path (issue #624), and re-implemented the
    generator's default grid to add its own overrides to it -- so moving the
    sign-off script, or changing what it imports at import time, broke study
    regeneration, and this test's sandbox mirrored every script into every
    tree to let it. Both builders now live in ``harness/klt_uvlo.py`` and
    each generator imports it directly.

    The committed-byte comparison runs each generator from a sandbox holding
    the harness and its own script alone, which is what refuses a by-path
    load. This class pins what those bytes cannot show -- that every request
    a generator writes comes from the shared builders, and that the study's
    trip requests are the sign-off trip request over each earlier
    candidate's body -- and reads the optional supply axis off the committed
    sign-off requests. The study's own optional axes -- its process /
    temperature overrides and its initial conditions -- are read off the
    committed startup requests by
    ``StartupDeadInitPairSharesOneRequestDefinition`` (issue #958), not off
    a ``base()`` call built here to agree with one of them.

    Issue #855 retired the two structural tests the class opened with, on
    the operator's ruling: that the builders the generators bind *are* the
    shared module's own objects, and that neither generator's source define
    a ``base`` or call ``process_entries``. A generator that imported the
    harness by name and delegated through a forwarding function reproduced
    every request byte yet failed the identity check, while a separately
    named trip builder wrote the trip requests beside an unused ``trip``
    import and passed both. The behavioural test now wraps ``base`` and
    ``trip`` in each sandbox's copy of ``harness/klt_uvlo.py`` and reads the
    markers off every request the two CLIs write, which holds each request
    to the shared builders without constraining import style.

    Issue #981, on the operator's ruling, took the supply-axis check off an
    in-process comparison. It built the response and the two rail rows here
    through the sign-off generator, loaded by path for it, and compared
    ``_rendered`` to their committed bytes -- a second two-space formatter
    beside ``harness/klt_request.py``'s writer, which the isolated CLI test
    already holds to every committed request byte for byte -- and compared
    the response request whole, so a supply axis added to it and to its
    generator together passed. The check now reads the axis order, the
    nominal and stretch points and Sec.3's limits off the two committed rail
    requests and the absence of a supply axis off the committed trip and
    response requests, and the class no longer loads the sign-off generator.

    Issue #955, on the operator's ruling, took the study's trip comparison
    off the in-process rendering too. It built the study's four trip requests
    here -- three through ``harness.klt_uvlo.trip()``, the mc0 control through
    the study generator's own ``trip_mc0()`` -- and compared ``_rendered`` to
    their committed bytes: a second two-space formatter beside
    ``harness/klt_request.py``'s writer, which the isolated CLI test already
    holds to every committed request byte for byte, and for the control an
    expectation read off the same wrapper that writes its fixture, so the
    control's Monte Carlo settings moved in the wrapper and regenerated
    passed. The comparison now reads the committed documents: the two
    ``request-trip.json`` files byte for byte, and the bandgap, PDK-resistor
    and control requests, parsed, against the sign-off request with the
    differences each is allowed. The class loads no builder or generator.
    """

    # The two UVLO generators, relative to sim/, each run in a sandbox whose
    # ``harness/klt_uvlo.py`` carries the markers; the five requests that
    # must carry ``trip``'s marker beside ``base``'s -- the sign-off trip
    # request and the study's four, the mc0 determinism control included;
    # and where the sandbox wrappers stamp their markers in a request.
    GENERATORS = (
        "uvlo-trip-verification/klt/gen_requests.py",
        "uvlo-reference-study/klt/gen_startup_requests.py",
    )
    TRIP_REQUESTS = frozenset(
        {
            "uvlo-trip-verification/klt/request-trip.json",
            "uvlo-reference-study/klt/request-trip.json",
            "uvlo-reference-study/klt/request-bandgap-trip.json",
            "uvlo-reference-study/klt/request-bandgap-pdk-r-trip.json",
            "uvlo-reference-study/klt/request-bandgap-pdk-r-trip-mc0.json",
        }
    )
    BASE_MARKER = "_test_shared_base"
    TRIP_MARKER = "_test_shared_trip"

    @classmethod
    def _mark_builders(
        cls, base_marker: str, trip_marker: str, tmp: pathlib.Path
    ) -> None:
        """Wrap ``base`` and ``trip`` in the sandbox's ``harness/klt_uvlo.py``.

        The ``edit`` ``_run_in_sandbox`` applies before the generator runs.
        Each wrapper returns the shared builder's request with its marker
        stamped into ``options``. The original ``trip()`` looks ``base`` up
        in its module when it runs, so it reaches the wrapped one and a trip
        request carries both markers.
        """
        module = tmp / "harness" / "klt_uvlo.py"
        module.write_text(
            module.read_text()
            + "\n_unmarked_base, _unmarked_trip = base, trip\n"
            "\n"
            "\n"
            "def base(*args, **kwargs):\n"
            "    request = _unmarked_base(*args, **kwargs)\n"
            f"    request['options'][{cls.BASE_MARKER!r}] = {base_marker!r}\n"
            "    return request\n"
            "\n"
            "\n"
            "def trip(*args, **kwargs):\n"
            "    request = _unmarked_trip(*args, **kwargs)\n"
            f"    request['options'][{cls.TRIP_MARKER!r}] = {trip_marker!r}\n"
            "    return request\n"
        )

    def test_every_written_request_comes_from_the_shared_builders(self) -> None:
        """The one check that tells a request the shared builders built from
        one that only reproduces their bytes: mark the builders, and read
        the marks off what each CLI writes.

        The byte comparison holds the twenty committed requests still, and
        the parity comparison below holds the study's trip requests to the
        committed sign-off one -- neither can see whether a CLI reached its
        request through the shared builders or through a builder of its own
        that agrees with them today. Each generator runs in its sandbox with
        the sandbox copy of ``harness/klt_uvlo.py`` wrapping ``base`` and
        ``trip``, each wrapper stamping a marker drawn for this run into the
        ``options`` of the request it returns: a generator that keeps the
        import but builds a request elsewhere leaves the marker off, and one
        that reaches the builder through a forwarding function carries it.
        Every written request must carry ``base``'s marker -- ``trip()`` is
        built on ``base()``, so the five trip requests carry both -- and no
        other request may carry ``trip``'s.
        """
        base_marker, trip_marker = uuid.uuid4().hex, uuid.uuid4().hex
        tracked = _tracked_requests()
        owned = {
            rel
            for script in self.GENERATORS
            for rel in tracked[pathlib.Path(script).parent.as_posix()]
        }
        self.assertLessEqual(
            self.TRIP_REQUESTS, owned, "a trip request named above is no generator's"
        )
        for script in self.GENERATORS:
            directory = pathlib.Path(script).parent.as_posix()
            with self.subTest(generator=script):
                tmp = _run_in_sandbox(
                    self, script, partial(self._mark_builders, base_marker, trip_marker)
                )
                written = _written_requests(tmp, directory)
                self.assertEqual(written, tracked[directory])
                for rel in written:
                    options = json.loads((tmp / rel).read_text())["options"]
                    with self.subTest(request=rel):
                        self.assertEqual(
                            options.get(self.BASE_MARKER),
                            base_marker,
                            f"{rel} was not built by harness/klt_uvlo.py's base()",
                        )
                        self.assertEqual(
                            options.get(self.TRIP_MARKER),
                            trip_marker if rel in self.TRIP_REQUESTS else None,
                            f"{rel} must be built by harness/klt_uvlo.py's "
                            + ("trip()" if rel in self.TRIP_REQUESTS else "base() alone"),
                        )

    def test_every_committed_trip_request_is_the_signoff_request_over_its_body(
        self,
    ) -> None:
        """The four ``request-*trip*.json`` beside the startup grid are the
        sign-off trip request (issue #624), read off the committed documents:
        the study's ``request-trip.json`` is the sign-off ``request-trip.json``
        byte for byte; the bandgap and PDK-resistor requests, parsed, are that
        request with their own ``netlist``; and the mc0 determinism control is
        the PDK-resistor one under its 600 s capacity wait, the README's
        reproduce command's ``--wait-for-capacity 600``, with the Monte Carlo
        settings recorded for it -- the README's "Controls" and the committed
        envelope's ``environment.monte_carlo`` (issue #555) -- typed here
        rather than read off the generator's wrapper, so an edit to the
        control and a regeneration cannot agree with each other. The parsed
        comparisons distinguish JSON booleans from numbers at every depth
        and accept equivalent numeric spellings such as 0 and 0.0.

        Until #955 the study's four trip requests were built in this process
        -- three through ``harness.klt_uvlo.trip()``, the control through the
        study generator's ``trip_mc0()`` -- and compared through
        ``_rendered`` to their committed bytes: a second two-space formatter
        beside ``harness/klt_request.py``'s writer, which the isolated CLI
        test already holds to every committed request byte for byte, and for
        the control an expectation from the same wrapper that writes its
        fixture.
        """
        signoff_bytes = (UVLO_KLT / "request-trip.json").read_bytes()
        self.assertEqual(
            (STARTUP_KLT / "request-trip.json").read_bytes(), signoff_bytes
        )

        def json_number(value: str | int) -> tuple[Decimal]:
            # JSON arrays decode to lists, so only numbers have this tuple tag.
            return (Decimal(value),)

        parse_request = partial(
            json.loads, parse_int=json_number, parse_float=json_number
        )
        signoff = parse_request(signoff_bytes)
        for name, netlist in (
            ("request-bandgap-trip.json", "body-bandgap-trip.spice"),
            ("request-bandgap-pdk-r-trip.json", "body-bandgap-pdk-r-trip.spice"),
        ):
            with self.subTest(request=name):
                self.assertEqual(
                    parse_request((STARTUP_KLT / name).read_text()),
                    {**signoff, "netlist": netlist},
                )
        control = STARTUP_KLT / "request-bandgap-pdk-r-trip-mc0.json"
        with self.subTest(request=control.name):
            self.assertEqual(
                parse_request(control.read_text()),
                {
                    **signoff,
                    "netlist": "body-bandgap-pdk-r-trip.spice",
                    "batch": {**signoff["batch"], "capacity_wait_s": json_number(600)},
                    "monte_carlo": {
                        "n": json_number(4),
                        "seed": json_number(20261122),
                        "vary": "mismatch",
                        "seed_scope": "point",
                        "mismatch_scale": json_number(0),
                    },
                },
            )

    def test_the_supply_axis_still_rides_the_shared_envelope(self) -> None:
        """The drive-rail rows' tied ``supply_v`` axis lands after the two
        default axes in the committed requests, over the nominal points and
        the stretch point and each graded against Sec.3's own limits; the
        trip and response rows carry no supply axis.

        Read off the four committed sign-off requests, each as it stands in
        the working tree. Until #981 the response and the two rail rows were
        built in this process through the sign-off generator and compared
        through ``_rendered`` to their committed bytes: a second two-space
        formatter beside ``harness/klt_request.py``'s writer, which the
        isolated CLI test already holds to every committed request byte for
        byte, and a whole-document comparison that passed a supply axis added
        to the response request and its generator together.
        """
        for name, points, limits in (
            ("request-rail-nominal.json", [4.5, 5.0, 5.5], {"min": 4.5, "max": 5.5}),
            ("request-rail-stretch.json", [6.0], {"min": 6.0, "max": 6.0}),
        ):
            with self.subTest(request=name):
                request = json.loads((UVLO_KLT / name).read_text())
                self.assertEqual(
                    list(request["corners"]), ["process", "temperature_c", "supply_v"]
                )
                self.assertEqual(request["corners"]["supply_v"], {"vsup_drv": points})
                self.assertEqual(request["measurements"][0]["limits"], limits)
        for name in ("request-trip.json", "request-response.json"):
            with self.subTest(request=name):
                request = json.loads((UVLO_KLT / name).read_text())
                self.assertNotIn("supply_v", request["corners"])


class UvloRailRequestsTakeTheHarnessRailStimulus(unittest.TestCase):
    """The drive-rail requests sweep the harness's own ``vdrv`` rail (issue #766).

    ``test_the_supply_axis_still_rides_the_shared_envelope`` reads the supply
    axis off the two committed rail requests, and the byte comparison re-runs
    the generator -- neither can tell a generator that *reads* the rail
    stimulus off ``harness/corners.py`` from one that restates it. Before
    #766 the generator typed ``[4.5, 5.0, 5.5]`` and ``[6.0]`` out beside the
    Sec.3 limits they are graded against, so a change to the harness's ``vdrv``
    rail moved every #731 request that sweeps the drive rail and left the
    item-5 assertion exercising its old voltages. The generator now takes the
    named rail's nominal points through ``corners.supply_points`` and its
    stretch values from ``extra_v``, so this edits the sandbox rail, regenerates,
    and reads the stimulus back off the two rail requests -- with the limits
    and the supply-free trip and response requests held where the committed
    bytes have them -- and removes the stretch point to see generation refuse.

    Issue #1137: the passing case's tree, launch, tracked-set check and byte
    comparison of the supply-free requests are ``_regenerate_under_edit``'s
    (#1067), with the by-name ``vdrv`` override (#856) as its edit; the
    refusal case stages the generator alone through ``_stage_generator``
    (#1086) and launches it for the unchecked exit. What each test reads
    back -- the stimulus and the limits off the two rail documents, the
    diagnostic, the empty listing -- stays the test's own, and the two runs
    stay in sandboxes of their own.
    """

    GENERATOR = "uvlo-trip-verification/klt/gen_requests.py"
    DIRECTORY = "uvlo-trip-verification/klt"
    # request file -- the stimulus the edited rail yields -- the Sec.3 limit
    # it must keep (the nominal band; the exact stretch point).
    RAIL_REQUESTS = (
        ("request-rail-nominal.json", {"vsup_drv": [4.4, 5.0, 5.6]}, {"min": 4.5, "max": 5.5}),
        ("request-rail-stretch.json", {"vsup_drv": [6.1]}, {"min": 6.0, "max": 6.0}),
    )

    def _override_vdrv(self, **vdrv_fields) -> Callable[[pathlib.Path], None]:
        """An ``_run_in_sandbox`` ``edit``: the ``vdrv`` rail of the sandbox's
        ``harness/corners.py`` carrying ``vdrv_fields``.

        The override is appended to the mirrored module, as
        ``UvloTransientArgumentsHaveOneDefinition`` appends its step sizes
        (#836): it rebuilds ``DEFAULT_RAILS`` with ``dataclasses.replace`` for
        the rail named ``vdrv`` and every other rail as it stands, so the
        sandbox copy is edited without regard to how the module spells,
        formats or annotates the rail, and keeps the fields not named here.
        """
        fields = ", ".join(f"{name}={value!r}" for name, value in vdrv_fields.items())

        def override(tmp: pathlib.Path) -> None:
            corners = tmp / "harness" / "corners.py"
            corners.write_text(
                corners.read_text()
                + "\nimport dataclasses\n"
                "\nDEFAULT_RAILS = tuple(\n"
                f"    dataclasses.replace(rail, {fields}) if rail.name == 'vdrv' else rail\n"
                "    for rail in DEFAULT_RAILS\n"
                ")\n"
            )

        return override

    def test_a_harness_rail_edit_moves_the_stimulus_and_only_the_stimulus(self) -> None:
        # A +/-12 % vdrv and a 6.1 V stretch point: both leave Sec.3's band at
        # the top end, so the grading limits must not follow them.
        documents = _regenerate_under_edit(
            self,
            self.GENERATOR,
            self.DIRECTORY,
            self._override_vdrv(tolerance=0.12, extra_v=(6.1,)),
            tuple(name for name, _, _ in self.RAIL_REQUESTS),
        )
        for name, supply, limits in self.RAIL_REQUESTS:
            committed, regenerated = documents[name]
            with self.subTest(request=name):
                self.assertEqual(regenerated["corners"]["supply_v"], supply)
                self.assertEqual(regenerated["measurements"][0]["limits"], limits)
                # Nothing else moved: but for the stimulus axis, the request
                # is its committed bytes.
                self.assertEqual(
                    {
                        **regenerated,
                        "corners": {
                            **regenerated["corners"],
                            "supply_v": committed["corners"]["supply_v"],
                        },
                    },
                    committed,
                )

    def test_a_rail_without_a_stretch_point_fails_generation_before_a_write(self) -> None:
        """No ``extra_v``: no stretch voltage to assert, so the generator says
        so rather than emitting a stretch request with an empty axis."""
        tmp = _stage_generator(self, self.GENERATOR)
        self._override_vdrv(extra_v=())(tmp)
        proc = _run_generator(tmp, self.GENERATOR)
        self.assertNotEqual(
            proc.returncode,
            0,
            "a vdrv rail without a stretch point must fail generation, but it "
            f"exited 0:\n{proc.stdout}\n{proc.stderr}",
        )
        self.assertIn("vdrv", proc.stderr)
        self.assertIn("stretch", proc.stderr)
        written = _written_requests(tmp)
        self.assertEqual(written, [], "a refused generator must write nothing")


class UvloTransientArgumentsHaveOneDefinition(unittest.TestCase):
    """The standalone decks and the KLT requests run one ``tran`` command each.

    Issue #768: ``run_uvlo_trip.py`` typed ``tran 10n 40u`` and ``tran 0.05n
    2000n`` into the two control blocks it composes itself;
    ``harness/klt_uvlo.py``'s trip builder typed the first again as the
    ``analysis.args`` of the sign-off trip request and of the reference
    study's four; and ``klt/gen_requests.py`` typed the second for its
    response row. Nothing compared them -- the byte comparison below holds
    the requests against their committed bytes and never sees a standalone
    deck -- so a one-sided edit gave local verification and sign-off different
    time resolutions or end times, and in the trip case split the standalone
    sweep from five requests at once.

    All four places now read ``harness/uvlo_transient.py``, and this class
    holds them to it from what they render, not from how their source is
    written. The committed-output check is what stands today: each deck's one
    ``tran`` line and the six requests that restate the two decks carry the
    shared strings, and no other committed UVLO request does. The behavioural
    half is what the bytes cannot show -- that each path reads its name at the
    point of use -- so it moves the shared step sizes (10 ns -> 12 ns,
    0.05 ns -> 0.08 ns) and reads the command back off both standalone decks
    and all twenty committed UVLO requests: the two decks and the six requests
    that restate them move in that one line or field and nowhere else, and the
    twelve startup and two rail requests keep their bytes.

    Issue #796 retired the source-shape checks the class opened with, on the
    operator's ruling: that the entry points' names are the shared module's
    own objects, and that no entry point's source types a ``tran`` argument.
    A comment quoting the default command failed the second while changing no
    deck or request, and a render site hardcoded to today's value already
    fails one of the two behavioural tests, which do not care how a module
    imports or documents the command.

    Issue #836 held the generator half's own edit of the shared module to
    that ruling. It located each constant's literal assignment in the sandbox
    copy and required it exactly once, so changing the trip constant's quotes
    failed the generator regression before either generator ran, while no
    deck or request moved. It now appends the two overrides to that copy and
    reads the same twenty requests back.

    Issue #993: the standalone low hold and both response analyses end at
    ``RESPONSE_STOP_S``. Patching that number to 2500 ns after loading both
    entry points checks that each reads the shared stop when rendering.

    Issue #1006: the trip step and stop are numbers. ``TRIP_TRAN_ARGS`` was
    one string, ``"10n 40u"``, which the runner split and decoded through its
    own table of SPICE suffixes to tell whether its triangle outlasted the
    shared stop. They are the module's ``TRIP_STEP_S`` and ``TRIP_STOP_S``
    now, in seconds, and ``trip_tran_args`` is their one rendering -- the
    step in nanoseconds, the stop the later of the shared window and the
    ramp end a caller hands it -- read at the point of use, so both entry
    points follow an edit of either number without the module's source being
    re-run. The step edit moves the number and reads the command back off
    both decks and all twenty requests as the formatter renders it; the stop
    edit moves the hysteresis deck and the trip request together; the ramp
    ending before, at and after the stop is
    ``UvloStimulusWaveformsHaveOneDefinition``'s.
    Issue #1134: the sandbox run and its comparison are
    ``_regenerate_under_edit``'s (#1067). ``_regenerate`` hands it the two
    appended steps and the requests of that directory which restate a deck;
    what is read back off their documents -- ``analysis`` alone moved,
    every other field as committed -- and the six-request count across the
    two generators, each in a sandbox of its own, stay this class's.
    """

    # Move both step sizes in seconds and keep the default analysis stops.
    PATCHED = {"TRIP_STEP_S": 12e-9, "RESPONSE_STEP_S": 0.08e-9}
    # What each shared command says under the step edit.
    EDITED = {"trip": "12n 40u", "response": "0.08n 2000n"}
    # The response stop edit (#993): 2000 ns -> 2500 ns, with the step sizes
    # as committed.
    MOVED_STOP_S = 2500e-9
    MOVED_STOP = "2500n"
    # The trip stop edit (#1006): 40 us -> 50 us, with the step as committed.
    MOVED_TRIP_STOP_S = 50e-6
    MOVED_TRIP_STOP = "50u"
    # The standalone decks, by the runner's own tag -- the shared command each
    # control block's one `tran` line carries.
    DECKS = {"hysteresis": "trip", "response": "response"}
    # The two UVLO generators, relative to sim/, and the request files that
    # restate a standalone deck -- the shared command each carries. Every
    # other committed request of theirs is its own experiment: the study's
    # startup analyses and the op drive-rail rows.
    SHARED = {
        "uvlo-trip-verification/klt": (
            "gen_requests.py",
            {
                "request-trip.json": "trip",
                "request-response.json": "response",
            },
        ),
        "uvlo-reference-study/klt": (
            "gen_startup_requests.py",
            {
                "request-trip.json": "trip",
                "request-bandgap-trip.json": "trip",
                "request-bandgap-pdk-r-trip.json": "trip",
                "request-bandgap-pdk-r-trip-mc0.json": "trip",
            },
        ),
    }

    @classmethod
    def setUpClass(cls) -> None:
        cls.transient = _load_harness_uvlo_transient()
        cls.uvlo = _load_harness_klt_uvlo()
        cls.script = _load_run_uvlo_trip()
        cls.gen = _load_uvlo_trip_generator()

    def _decks(self) -> dict:
        """Render both standalone decks from the committed DUT."""
        dut = _committed_uvlo_dut()
        return {
            tag: getattr(self.script, f"_{tag}_deck")(dut) for tag in self.DECKS
        }

    def _tran_args(self) -> dict[str, str]:
        return {
            "trip": self.transient.trip_tran_args(),
            "response": self.transient.response_tran_args(),
        }

    def test_committed_bytes_carry_the_shared_arguments(self) -> None:
        """What stands today: each deck's one ``tran`` line and the six
        requests that restate the two decks carry the shared commands -- the
        trip one ``10n 40u``, the formatter's rendering of the committed step
        and stop -- no other committed UVLO request does, and (#993) the
        response source card holds its low level to the stop that deck's
        ``tran`` line names -- the shared stop in nanoseconds there, in
        seconds on the card."""
        shared = self._tran_args()
        self.assertEqual(shared, {"trip": "10n 40u", "response": "0.05n 2000n"})
        decks = self._decks()
        for tag, key in self.DECKS.items():
            self.assertEqual(decks[tag].count(f"tran {shared[key]}\n"), 1, tag)
        _, stop = shared["response"].split()
        stop_s = self.transient.RESPONSE_STOP_S
        self.assertEqual(stop, f"{stop_s * 1e9:g}n")
        self.assertEqual(
            decks["response"].count(f" {stop_s:g} {self.script.STEP_LOW_V:g})\n"), 1
        )
        self.assertEqual(self.uvlo.trip()["analysis"], {"kind": "tran", "args": shared["trip"]})
        self.assertEqual(
            self.gen.response()["analysis"],
            {"kind": "tran", "args": shared["response"]},
        )
        restating = 0
        for directory, (_, files) in self.SHARED.items():
            committed = [pathlib.Path(rel).name for rel in _tracked_requests()[directory]]
            self.assertEqual(
                set(files) - set(committed),
                set(),
                f"{directory}: a restating request is no longer committed",
            )
            for name in committed:
                request = json.loads((SIM / directory / name).read_text())
                with self.subTest(request=f"{directory}/{name}"):
                    if name not in files:
                        self.assertNotIn(request["analysis"].get("args"), set(shared.values()))
                        continue
                    restating += 1
                    self.assertEqual(
                        request["analysis"], {"kind": "tran", "args": shared[files[name]]}
                    )
        self.assertEqual(restating, 6)

    def test_a_shared_step_size_edit_moves_both_standalone_decks(self) -> None:
        """Each deck changes only its ``tran`` step when rendered again."""
        committed = self._decks()
        original = self._tran_args()
        with mock.patch.multiple(self.transient, **self.PATCHED):
            edited = self._tran_args()
            moved = self._decks()
        self.assertEqual(edited, self.EDITED)
        for tag, key in self.DECKS.items():
            with self.subTest(deck=tag):
                line = f"tran {original[key]}\n"
                self.assertEqual(committed[tag].count(line), 1)
                self.assertEqual(moved[tag], committed[tag].replace(line, f"tran {edited[key]}\n"))

    def test_a_shared_stop_edit_moves_the_response_deck_and_request_together(self) -> None:
        """Issue #993: ``RESPONSE_STOP_S`` ends the source card and the ``tran``.

        At 2500 ns, only the low hold endpoint and the two analysis stops
        change. Compare both decks and the entire response request.
        """
        committed = self._decks()
        committed_request = self.gen.response()
        with mock.patch.object(self.transient, "RESPONSE_STOP_S", self.MOVED_STOP_S):
            decks = self._decks()
            request = self.gen.response()

        step, stop = committed_request["analysis"]["args"].split()
        low = self.script.STEP_LOW_V
        old_tran = f"tran {step} {stop}\n"
        new_tran = f"tran {step} {self.MOVED_STOP}\n"
        old_hold = f" {self.transient.RESPONSE_STOP_S:g} {low:g})\n"
        new_hold = f" {self.MOVED_STOP_S:g} {low:g})\n"
        self.assertEqual(new_hold, " 2.5e-06 1.8)\n")
        self.assertEqual(committed["response"].count(old_tran), 1)
        self.assertEqual(committed["response"].count(old_hold), 1)
        self.assertEqual(
            decks["response"],
            committed["response"].replace(old_tran, new_tran).replace(old_hold, new_hold),
        )
        self.assertEqual(decks["hysteresis"], committed["hysteresis"])
        self.assertEqual(
            request["analysis"], {"kind": "tran", "args": f"{step} {self.MOVED_STOP}"}
        )
        self.assertEqual({**request, "analysis": committed_request["analysis"]}, committed_request)

    def test_a_shared_trip_stop_edit_moves_the_hysteresis_deck_and_trip_request(self) -> None:
        """Issue #1006: ``TRIP_STOP_S`` ends the window of the hysteresis deck
        and of every trip request.

        With the shared stop at 50 us, the standalone hysteresis deck is its
        committed rendering with the ``tran`` stop (``40u`` -> ``50u``) moved
        and nothing else, the response deck keeps its bytes, and the trip
        request is its committed analysis with the stop moved.
        """
        committed = self._decks()
        committed_request = self.uvlo.trip()
        with mock.patch.object(self.transient, "TRIP_STOP_S", self.MOVED_TRIP_STOP_S):
            moved = self._decks()
            request = self.uvlo.trip()
            self.assertEqual(
                self.transient.trip_tran_args(), f"10n {self.MOVED_TRIP_STOP}"
            )
        old_tran = f"tran {self.transient.trip_tran_args()}\n"
        new_tran = f"tran 10n {self.MOVED_TRIP_STOP}\n"
        self.assertEqual(old_tran, "tran 10n 40u\n")
        self.assertEqual(committed["hysteresis"].count(old_tran), 1)
        self.assertEqual(moved["hysteresis"], committed["hysteresis"].replace(old_tran, new_tran))
        self.assertEqual(moved["response"], committed["response"])
        self.assertEqual(
            request["analysis"], {"kind": "tran", "args": f"10n {self.MOVED_TRIP_STOP}"}
        )
        self.assertEqual({**request, "analysis": committed_request["analysis"]}, committed_request)

    def _regenerate(self, directory: str, script: str) -> int:
        """Run ``script`` in a sandbox whose ``harness/uvlo_transient.py``
        carries ``PATCHED``; return how many of its committed requests
        restate a deck.

        The two overrides are appended to the mirrored module, as
        ``UvloTypicalFallingTripHasOneDefinition`` appends its ``FALLING_TYP``
        (#809), so the sandbox copy is edited without regard to how the
        module spells, annotates or quotes either assignment. The run and
        its comparison are ``_regenerate_under_edit``'s (#1067) since
        #1134: the launcher's one run is the edited one, it must write
        exactly the requests tracked beside it, and every request that
        restates no deck keeps its committed bytes -- an edit that reaches
        one fails there, naming it. Each restating request is its committed
        document but for ``analysis``, which says ``EDITED``; that check,
        and the count this returns, stay here.
        """
        generator = f"{directory}/{script}"

        def append_steps(tmp: pathlib.Path) -> None:
            shared = tmp / "harness" / "uvlo_transient.py"
            shared.write_text(
                shared.read_text()
                + "".join(f"\n{name} = {value!r}\n" for name, value in self.PATCHED.items())
            )

        files = self.SHARED[directory][1]
        documents = _regenerate_under_edit(
            self, generator, directory, append_steps, tuple(files)
        )
        for name, (committed, regenerated) in documents.items():
            with self.subTest(request=f"{directory}/{name}"):
                self.assertEqual(
                    regenerated["analysis"],
                    {"kind": "tran", "args": self.EDITED[files[name]]},
                )
                self.assertEqual({**regenerated, "analysis": committed["analysis"]}, committed)
        return len(documents)

    def test_a_shared_step_size_edit_moves_the_six_restatement_requests_only(self) -> None:
        """Both UVLO generators, regenerated at 12 ns / 0.08 ns: the five trip
        and one response requests move in ``analysis.args`` alone, and the
        other fourteen -- the study's twelve startup analyses and the two
        drive-rail rows -- keep their committed bytes."""
        restating = 0
        for directory, (script, _) in self.SHARED.items():
            restating += self._regenerate(directory, script)
        self.assertEqual(restating, 6)


class UvloBuildersReturnFreshContainers(unittest.TestCase):
    """``harness/klt_uvlo.py``'s builders hand out containers of their own.

    Issue #754: the module's docstring promises that every builder returns
    freshly-built containers, "as ``envelope`` does", but ``base()`` put the
    module-level ``TEMPS`` straight into ``corners`` -- a caller's ``temps``
    and ``supply_v`` likewise -- while ``klt_request._request`` only
    shallow-copies the mapping (``dict(corners)``). So every request built in
    one process shared the one temperature-axis list, and an in-place edit to
    one request's axis would have silently moved every other request's, and
    ``klt_uvlo.TEMPS`` with it: both generators build their whole emitted set
    in one ``main()``. ``trip()`` was careful by contrast
    (``dict(FALLING_LIMITS)``), which is what made the sentence read as
    intended behaviour rather than a known exception.

    Nothing mutated a request's ``corners``, and both generators reproduced
    their committed bytes -- so the byte comparison could not see the alias,
    and still cannot: the copy is behaviour-preserving for every current
    caller (JSON renders a copied list identically). This class pins what
    those bytes cannot show: no request's axis *is* the module's or the
    caller's object, an in-place edit to one request reaches neither the
    module, the caller nor another request, and ``trip()``'s graded
    ``limits`` dicts stay per-request.

    The same shallow semantics ``envelope`` keeps: a copied ``supply_v``
    mapping still holds the caller's own per-supply lists, as ``envelope``'s
    ``list(measurements)`` holds the caller's row dicts.
    """

    ANALYSIS = {"kind": "op", "args": ""}

    @classmethod
    def setUpClass(cls) -> None:
        cls.uvlo = _load_harness_klt_uvlo()

    def setUp(self) -> None:
        temps = self.uvlo.TEMPS
        self.addCleanup(temps.__setitem__, slice(None), list(temps))

    def test_no_request_temperature_axis_is_the_modules(self) -> None:
        """``base()`` over the default grid and ``trip()`` copy ``TEMPS``."""
        for label, request in (
            ("base()", self.uvlo.base("body.spice", self.ANALYSIS, [])),
            ("trip()", self.uvlo.trip()),
        ):
            self.assertEqual(request["corners"]["temperature_c"], self.uvlo.TEMPS)
            self.assertIsNot(
                request["corners"]["temperature_c"],
                self.uvlo.TEMPS,
                f"{label}'s temperature axis is harness/klt_uvlo.py's own "
                "TEMPS list; copy it",
            )

    def test_editing_one_requests_axis_reaches_no_other_request(self) -> None:
        """The blast radius the issue describes: requests built in one process
        must not share an axis, whatever one of them does to it afterwards."""
        analysis = self.ANALYSIS
        first = self.uvlo.base("body.spice", analysis, [])
        second = self.uvlo.base("body.spice", analysis, [])
        trip = self.uvlo.trip()
        before = list(self.uvlo.TEMPS)
        first["corners"]["temperature_c"].append(999.0)
        self.assertEqual(self.uvlo.TEMPS, before)
        self.assertEqual(second["corners"]["temperature_c"], before)
        self.assertEqual(trip["corners"]["temperature_c"], before)

    def test_the_callers_axis_containers_are_not_the_requests(self) -> None:
        """A caller's ``temps`` list and ``supply_v`` mapping are copied in, so
        an edit to the request's does not reach the caller's."""
        temps = [27.0]
        supply_v = {"vsup_drv": [6.0]}
        overridden = self.uvlo.base("body.spice", self.ANALYSIS, [], temps=temps)
        swept = self.uvlo.base("body.spice", self.ANALYSIS, [], supply_v=supply_v)
        self.assertEqual(overridden["corners"]["temperature_c"], temps)
        self.assertIsNot(overridden["corners"]["temperature_c"], temps)
        self.assertEqual(swept["corners"]["supply_v"], supply_v)
        self.assertIsNot(swept["corners"]["supply_v"], supply_v)
        overridden["corners"]["temperature_c"].append(999.0)
        swept["corners"]["supply_v"]["vsup_logic"] = [3.3]
        self.assertEqual(temps, [27.0])
        self.assertEqual(supply_v, {"vsup_drv": [6.0]})

    def test_the_trip_limits_are_per_request_dicts(self) -> None:
        """``trip()``'s graded ``limits`` are copies of the module's: the care
        ``base()`` was missing, pinned here so both builders keep it."""
        def limits() -> dict:
            return {
                m["name"]: m["limits"]
                for m in self.uvlo.trip()["measurements"]
                if "limits" in m
            }

        first, second = limits(), limits()
        for row, module_dict in (
            ("falling_trip_v", self.uvlo.FALLING_LIMITS),
            ("rising_trip_v", self.uvlo.RISING_LIMITS),
        ):
            self.assertEqual(first[row], module_dict)
            self.assertIsNot(first[row], module_dict)
            self.assertIsNot(first[row], second[row])
            first[row]["min"] = 0.0
            self.assertEqual(module_dict, second[row], row)


class StartupRequestsShareTheirMeasurementDefinitions(unittest.TestCase):
    """The DR-0024 startup grid's repeated measurements stay one definition.

    ``uvlo-reference-study/klt/gen_startup_requests.py`` builds the settled
    core-alive row (``nvref_settled``) and the below-window output checks
    (``lockout_min``, ``out_max``) from one helper each (issue #737), and the
    settled lockout average (``lockout_settled``) from one card that takes
    the caller's grade (issue #999), so an edit to a shared expression or
    its metadata reaches every stimulus that carries the row -- the graded
    dead-init case and its MKICK-deleted negative control included, not just
    the stuck-rail holds. The byte-for-byte pin above holds that only while
    the committed bytes stand still; this reads the parity off the committed
    requests, so it survives a deliberate re-pin.
    """

    @classmethod
    def setUpClass(cls) -> None:
        cls.levels = _load_harness_uvlo_levels()
        cls.startup = {
            path.name: json.loads(path.read_text())
            for path in _tracked_startup_requests()
        }

    def _rows_named(self, name: str) -> dict[str, list[dict]]:
        """The window-blanked rows called ``name``, per startup request."""
        return {
            request: [
                _without_window(row)
                for row in req["measurements"]
                if row["name"] == name
            ]
            for request, req in self.startup.items()
        }

    def test_the_core_alive_row_is_one_definition(self) -> None:
        """Every stimulus carries exactly one, differing only in its window."""
        rows = self._rows_named("nvref_settled")
        self.assertEqual(len(rows), 12)
        for request, found in rows.items():
            self.assertEqual(len(found), 1, request)
        reference = rows["request-startup-ramp-slow.json"][0]
        for request, found in rows.items():
            self.assertEqual(found[0], reference, request)

    def test_the_below_window_checks_are_one_definition(self) -> None:
        """The stuck-rail holds, the graded dead-init case and its negative
        control carry the same rows, and no other stimulus carries them."""
        for name in ("lockout_min", "out_max"):
            rows = self._rows_named(name)
            carrying = {request for request, found in rows.items() if found}
            self.assertEqual(carrying, STARTUP_BELOW_WINDOW_REQUESTS, name)
            reference = rows["request-startup-hold-2v0.json"][0]
            for request in sorted(carrying):
                self.assertEqual(len(rows[request]), 1, (name, request))
                self.assertEqual(rows[request][0], reference, (name, request))

    def test_the_settled_lockout_average_is_one_definition(self) -> None:
        """The five ramps and the 5 V dead-init case carry exactly one row
        each, the same card but for the window, and no other stimulus
        carries it. The grade is asserted apart from the card (issue #999):
        the ramps' reading is the released-state check -- one maximum limit
        at the lockout level, on the ``uvlo`` row -- and the 5 V dead-init
        reading carries neither, reported alone."""
        rows = self._rows_named("lockout_settled")
        carrying = {request for request, found in rows.items() if found}
        self.assertEqual(carrying, STARTUP_LOCKOUT_SETTLED_REQUESTS)
        for request in sorted(carrying):
            self.assertEqual(len(rows[request]), 1, request)
        ramp = rows["request-startup-ramp-slow.json"][0]
        for request in sorted(carrying):
            self.assertEqual(rows[request][0]["spice"], ramp["spice"], request)

        for request in sorted(STARTUP_RAMP_REQUESTS):
            self.assertEqual(rows[request][0], ramp, request)
        self.assertEqual(ramp["spec_row"], "uvlo")
        self.assertEqual(ramp["limits"], {"max": self.levels.LOCKOUT_LEVEL_V})
        self.assertEqual(
            rows["request-startup-deadinit-5v0.json"][0],
            {
                key: value
                for key, value in ramp.items()
                if key not in ("limits", "spec_row")
            },
        )


class StartupDeadInitPairSharesOneRequestDefinition(unittest.TestCase):
    """The 2 V dead-init case and its no-kick control are one request.

    Issue #943: ``uvlo-reference-study/klt/gen_startup_requests.py`` built
    ``request-startup-deadinit-2v0.json`` and its MKICK-deleted negative
    control as two ``base()`` calls that each typed the same transient
    (``tran 10n 200u``), the same graded measurements and the same initial
    condition. The byte comparison above pins each request to its own
    committed file, so an edit and a regeneration moved the case and left
    the control on the old stimulus with every test green -- while the
    README holds the control to the case's stimulus and checks. The pair is
    ``deadinit_2v0()`` now: the three are stated once there, and each body
    (and the control's single point) is passed in.

    Two checks, on the pattern of #737's and #768's classes: the parity off
    the committed pair, which survives a deliberate re-pin, and an edit of
    the pair's shared step in a sandbox, which the bytes cannot show.

    Issue #958 put the study's startup grid and initial-condition checks
    here too, off the committed requests. #750's trip class had held them
    against two synthetic ``base()`` calls, one of them compared with the
    no-kick fixture -- parity and a single point this class already reads --
    and the 5 V dead-init case was in neither: a generator that dropped its
    ``initial_conditions`` and was regenerated moved the committed request
    with every test green, because the byte comparison holds each request to
    what its generator writes today. The slow ramp is read for the bare
    default grid and each dead-init run for its exact payload.
    """

    GENERATOR = "uvlo-reference-study/klt/gen_startup_requests.py"
    DIRECTORY = "uvlo-reference-study/klt"
    CASE = "request-startup-deadinit-2v0.json"
    CONTROL = "request-startup-deadinit-2v0-nokick.json"
    PAIR = (CASE, CONTROL)
    # The study's other dead-init run, with its own grading, and a request
    # on the bare default grid.
    FIVE_VOLT = "request-startup-deadinit-5v0.json"
    RAMP_SLOW = "request-startup-ramp-slow.json"
    # The pair's transient is a step and a stop (issue #987). The edit is
    # issue #976's: the shared step, 10 ns -> 5 ns, the stop left at 200 us.
    STEP = "DEADINIT_2V0_TRAN_STEP"
    STOP = "200u"
    PATCHED = "5n"

    def test_the_pair_differs_only_in_its_dut_and_grid(self) -> None:
        """Off the committed files: the same transient, measurements, limits
        and initial condition; the netlist differs, and the control alone
        names its single point -- the typical ``tt`` model at 27 C."""
        case, control = (
            json.loads((STARTUP_KLT / name).read_text()) for name in self.PAIR
        )
        differing = {
            key for key in case.keys() | control.keys()
            if case.get(key) != control.get(key)
        }
        self.assertEqual(differing, {"netlist", "corners"})
        self.assertEqual([entry["name"] for entry in control["corners"]["process"]], ["tt"])
        (only,) = control["corners"]["process"]
        self.assertEqual(only["sections"][0], "typical")
        self.assertEqual(control["corners"]["temperature_c"], [27.0])

    def test_the_startup_grid_and_initial_conditions_reach_the_requests(self) -> None:
        """The study's optional axes, off the committed requests that carry
        them and with no ``base()`` call built to agree: the slow ramp is the
        bare default grid -- the five MOS corners over the default
        temperature axis, no supply axis and no initial conditions -- and
        every dead-init run starts ``nfb`` at its rail and every other node
        at 0 V, the 2 V pair at 2.0 V and the 5 V case at 5.0 V (README
        "Gate 3", klt issue #3881's ``options.initial_conditions``)."""
        ramp = json.loads((STARTUP_KLT / self.RAMP_SLOW).read_text())
        self.assertEqual(
            [entry["name"] for entry in ramp["corners"]["process"]],
            ["tt", "ff", "ss", "fs", "sf"],
        )
        self.assertEqual(ramp["corners"]["temperature_c"], [-40.0, 27.0, 125.0])
        self.assertNotIn("supply_v", ramp["corners"])
        self.assertNotIn("initial_conditions", ramp["options"])

        for name, rail in ((self.CASE, 2.0), (self.CONTROL, 2.0), (self.FIVE_VOLT, 5.0)):
            with self.subTest(request=name):
                options = json.loads((STARTUP_KLT / name).read_text())["options"]
                self.assertEqual(
                    options.get("initial_conditions"),
                    [{"match": {}, "values": {"nfb": rail}}],
                    f"{name} does not start dead-initialised at {rail} V: nfb at the "
                    "rail through options.initial_conditions, every other node at 0 V",
                )

    def test_a_shared_step_edit_moves_the_pair_alone(self) -> None:
        """The generator, run once under the pair's step at 5 ns: the case
        and the control move in ``analysis`` alone, and the other fourteen
        requests keep their committed bytes.

        Issue #987: the step is overridden alone. The pair's stop, which
        ends its settled window as well as its transient, is the separate
        ``DEADINIT_2V0_TRAN_STOP`` and stays at 200 us, so the windows stay
        put while the step moves.

        Issue #976: the override is installed above the script's entry-point
        guard, so the sandbox launcher's one run is the edited one and every
        request read back was written by it. Appended below the guard with a
        second ``main()``, it ran after the normal entry point had already
        written all sixteen requests, and a request the edited run dropped
        passed the file-set check and the byte comparison on the first run's
        file."""
        install_step = _install_above_entry_point(
            self.GENERATOR, f"{self.STEP} = {self.PATCHED!r}"
        )
        documents = _regenerate_under_edit(
            self, self.GENERATOR, self.DIRECTORY, install_step, self.PAIR
        )
        for name, (before, after) in documents.items():
            with self.subTest(request=name):
                self.assertEqual(
                    after["analysis"],
                    {"kind": "tran", "args": f"{self.PATCHED} {self.STOP}"},
                )
                self.assertEqual({**after, "analysis": before["analysis"]}, before)


class StartupRampsShareOneStop(unittest.TestCase):
    """The five power-on ramps state one stop.

    Issue #972: ``uvlo-reference-study/klt/gen_startup_requests.py`` typed
    each of the eight requests' stop time twice -- the five ramps' and the
    three stuck-rail holds' -- as the transient's own stop (``tran 100n
    240u``) and again as the end of the settled window its measurements
    are taken over (``ramp_slow("220u", "240u")``) -- and the byte
    comparison above holds each request to what its generator writes
    today, so an edit and a regeneration moved the transient and left the
    settled window on the old stop with every test green, while the plan
    grades the settled state after the ramp or during the hold. The eight
    are ``_ramp_or_hold()`` now: one ``to_s`` reaches both the transient
    and the measurement builder.

    Two checks, on the pattern of #737's and #943's classes: the parity off
    the committed requests, which survives a deliberate re-pin, and an edit
    of the one stop in a sandbox, which the bytes cannot show. The committed
    parity is read off the five ramps here, over ``STARTUP_RAMP_REQUESTS``;
    the three holds' is ``StartupStuckRailHoldsShareOneTiming``'s (issue
    #1002), which reads each hold's windowed rows ending where its
    transient stops beside the step and start the three share (issue
    #1108). The brownout (several observation windows) and the dead-init
    runs (the 2 V pair's matched case and control, issue #943) keep their
    own transients; their stops are tied to their windows by
    ``StartupBrownoutSharesOneStop`` (issue #990) and
    ``StartupDeadInitWindowEndpointsHaveOneDefinition`` (issue #987).
    """

    GENERATOR = "uvlo-reference-study/klt/gen_startup_requests.py"
    DIRECTORY = "uvlo-reference-study/klt"
    SLOW = "request-startup-ramp-slow.json"
    SLOW_BODY = "body-startup-ramp-slow.spice"
    HELPER = "_ramp_or_hold"
    # The edit is the issue's own: the slow ramp's stop, 240 us -> 260 us.
    PATCHED = "260u"

    def test_each_settled_window_ends_at_the_transient_stop(self) -> None:
        """Off the committed files: each of the five ramps carries windowed
        rows, and every one of them ends where its transient stops."""
        for name in sorted(STARTUP_RAMP_REQUESTS):
            with self.subTest(request=name):
                request = json.loads((STARTUP_KLT / name).read_text())
                stop = request["analysis"]["args"].split()[1]
                ends = _window_ends(request)
                self.assertTrue(ends, f"{name} carries no settled window")
                self.assertEqual(set(ends), {stop})

    def test_a_single_stop_edit_moves_the_transient_and_its_settled_rows(
        self,
    ) -> None:
        """The generator, run once with the slow ramp's one stop at
        260 us: its transient stop and both settled rows move together and
        nothing else in it does; the other fifteen requests keep their
        committed bytes.

        Issue #980: the override is installed above the script's entry-point
        guard, so the sandbox launcher's one run is the edited one and every
        request read back was written by it. Appended below the guard with a
        second ``main()``, it ran after the normal entry point had already
        written all sixteen requests, and a request the edited run dropped
        passed the file-set check and the byte comparison on the first run's
        file."""
        stretch_stop = _install_above_entry_point(
            self.GENERATOR,
            f"_unstretched = {self.HELPER}"
            + "\n\n\ndef "
            + self.HELPER
            + "(netlist, step, from_s, to_s, meas, extra=()):\n"
            f"    if netlist == {self.SLOW_BODY!r}:\n"
            f"        to_s = {self.PATCHED!r}\n"
            "    return _unstretched(netlist, step, from_s, to_s, meas, extra)",
        )
        documents = _regenerate_under_edit(
            self, self.GENERATOR, self.DIRECTORY, stretch_stop, (self.SLOW,)
        )
        before, after = documents[self.SLOW]
        with self.subTest(request=self.SLOW):
            self.assertEqual(
                after["analysis"],
                {"kind": "tran", "args": f"100n {self.PATCHED}"},
            )
            self.assertEqual(_window_ends(after), [self.PATCHED] * 2)
            self.assertEqual(
                after["measurements"],
                [
                    _rewindowed(row, None, self.PATCHED)
                    for row in before["measurements"]
                ],
            )
            self.assertEqual(
                {
                    **after,
                    "analysis": before["analysis"],
                    "measurements": before["measurements"],
                },
                before,
            )


class StartupBrownoutSandbox(unittest.TestCase):
    """The brown-out regressions' sandbox run (#986, #990), one definition
    for the two classes that edit it.

    ``GENERATOR`` and ``DIRECTORY`` name the startup generator and the
    directory whose tracked requests it must write; ``BROWNOUT`` is the one
    request of them the edits move. ``_regenerate_brownout`` takes a class's
    edit and hands it to ``_regenerate_under_edit`` (#1067), which launches
    the generator once under it and compares; it returns the generated and
    the committed brown-out documents. Which edit a class applies, and what
    it reads back off the brown-out document, stay the class's own -- each
    edit in a sandbox of its own, so neither class's can stand in for the
    other's. A fixture, not a test: no ``test_*`` method is defined here.
    """

    GENERATOR = "uvlo-reference-study/klt/gen_startup_requests.py"
    DIRECTORY = "uvlo-reference-study/klt"
    BROWNOUT = "request-startup-brownout.json"

    def _regenerate_brownout(
        self, edit: Callable[[pathlib.Path], None]
    ) -> tuple[dict, dict]:
        """The generator run once in a sandbox under ``edit``: the brown-out
        document it wrote and the committed one, as JSON.

        The comparison is ``_regenerate_under_edit``'s (#1067): the launcher's
        one run is the edited one, it must write exactly the requests tracked
        beside it, and every request but the brown-out keeps its committed
        bytes -- an edit that reaches another request fails there, naming it,
        whichever class's edit it was.
        """
        before, after = _regenerate_under_edit(
            self, self.GENERATOR, self.DIRECTORY, edit, (self.BROWNOUT,)
        )[self.BROWNOUT]
        return after, before


class StartupBrownoutHoldSharesOneWindow(StartupBrownoutSandbox):
    """The brown-out's two hold readings look through one window.

    Issue #986: ``uvlo-reference-study/klt/gen_startup_requests.py`` typed
    the 1.5 V hold's observation window (``FROM=70u TO=105u``) into each of
    ``brownout()``'s two hold cards -- the graded ``hold_out_max`` and the
    report-only ``hold_lockout_min`` -- and the byte comparison above holds
    the request to what its generator writes today, so an edit and a
    regeneration moved one reading and left the other on the old window
    with every test green, while the README presents the two together: the
    lockout minimum sitting at the rail is why OUT is the graded
    discriminator there. The window is one local of ``brownout()`` now, and
    both cards read it.

    Two checks, on the pattern of #943's and #972's classes: the parity off
    the committed request, which survives a deliberate re-pin, and the
    issue's own edit in a sandbox, which the bytes cannot show. The
    re-release crossing (``TD=110u``) and the post-ramp settled window are
    the request's other two checks, with times of their own: #972 leaves
    the brownout its own transient, and this class leaves them theirs.
    The sandbox run is ``StartupBrownoutSandbox``'s since #1024; the edit
    and what is read back off the document stay its own.
    """

    GRADED = "hold_out_max"
    REPORTED = "hold_lockout_min"
    # The edit is the issue's own: the hold window's end, 105 us -> 100 us.
    COMMITTED_END = "TO=105u"
    PATCHED_END = "TO=100u"

    @staticmethod
    def _rows_called(request: dict, name: str) -> list[dict]:
        return [row for row in request["measurements"] if row["name"] == name]

    def test_both_hold_readings_look_through_one_window(self) -> None:
        """Off the committed request: each hold reading is there once, over
        exactly one window, and the two windows are the same bytes."""
        request = json.loads((STARTUP_KLT / self.BROWNOUT).read_text())
        windows = []
        for name in (self.GRADED, self.REPORTED):
            (row,) = self._rows_called(request, name)
            (window,) = _WINDOW.findall(row["spice"])
            windows.append(window)
        self.assertEqual(windows[0], windows[1])

    def test_a_single_window_edit_moves_both_hold_readings(self) -> None:
        """The generator, run once with the hold window's end at 100 us:
        both hold cards move in ``TO=`` alone, the re-release and settled
        rows keep their committed bytes, nothing else in the request does;
        the other fifteen requests keep their committed bytes.

        The window is a local of ``brownout()``, as the issue keeps it, so
        there is no module name to rebind the way #943's and #972's edits
        do: the edit is the issue's own, applied by value -- the first
        ``TO=105u`` in the sandbox script, the shared definition's and the
        only one, wherever the script states it and however it is quoted.
        On the two typed cards that first one is the OUT card's, and the
        lockout card stays at 105 us."""
        def shorten_hold(tmp: pathlib.Path) -> None:
            script = tmp / self.GENERATOR
            script.write_text(
                script.read_text().replace(self.COMMITTED_END, self.PATCHED_END, 1)
            )

        request, before = self._regenerate_brownout(shorten_hold)
        for name in (self.GRADED, self.REPORTED):
            (row,) = self._rows_called(request, name)
            self.assertEqual(
                _WINDOW.findall(row["spice"]),
                ["FROM=70u " + self.PATCHED_END],
                f"{name} did not follow the hold window's edit "
                f"({self.COMMITTED_END} -> {self.PATCHED_END})",
            )
        stop = self.PATCHED_END.removeprefix("TO=")
        self.assertEqual(
            request["measurements"],
            [
                _rewindowed(row, None, stop)
                if row["name"] in (self.GRADED, self.REPORTED)
                else row
                for row in before["measurements"]
            ],
        )
        self.assertEqual({**request, "measurements": before["measurements"]}, before)


class EditedDeadInitWindow(unittest.TestCase):
    """The shared setup of the class that edits a dead-init window endpoint
    and regenerates.

    Issue #1003. ``StartupDeadInitRunsShareOneStop`` (#987) and
    ``StartupDeadInitRunsShareOneSettledStart`` (#991) each staged the same
    generator -- the mirror, the edit installed above the entry-point guard
    (#976), the one launch and the written-file check against the tracked
    set -- and compared the same sixteen request files: every request the
    edit does not name byte for byte, and each one it names row by row. A
    change to the staging or to the comparison had two places to move.
    ``_assert_window_edit`` stages and launches through
    ``_regenerate_under_edit`` (#1067) and compares, naming the scenario and
    the request in every assertion. Which runs an edit moves, and which
    endpoint it moves them to, stay the class's own. A fixture, not a test:
    no ``test_*`` method is defined here.
    """

    GENERATOR = "uvlo-reference-study/klt/gen_startup_requests.py"
    DIRECTORY = "uvlo-reference-study/klt"

    def _assert_window_edit(
        self,
        scenario: str,
        above_guard: str,
        moved: tuple[str, ...],
        start: str | None,
        stop: str | None,
    ) -> None:
        """The generator run once in a sandbox with ``above_guard`` written
        into the mirrored script above its entry-point guard (issue #976: the
        sandbox launcher's one run is the edited one, and every request read
        back was written by it). In each request of ``moved`` every windowed
        row now starts at ``start`` and ends at ``stop`` where each is given
        -- and, where ``stop`` is, the transient stops there too -- while
        each endpoint the edit leaves alone and everything else in the
        request keep their committed content. The run writes exactly the
        requests git tracks beside the generator, and every other request
        keeps its committed bytes, both by ``_regenerate_under_edit``
        (#1067). ``scenario`` and the request are named in every assertion.
        """
        install = _install_above_entry_point(self.GENERATOR, above_guard)
        documents = _regenerate_under_edit(
            self, self.GENERATOR, self.DIRECTORY, install, moved
        )
        for name, (before, after) in documents.items():
            with self.subTest(scenario=scenario, request=name):
                step, committed_stop = before["analysis"]["args"].split()
                starts = _window_starts(before)
                ends = _window_ends(before)
                self.assertTrue(
                    starts and ends,
                    f"{scenario}: {name} carries no settled window",
                )
                self.assertEqual(
                    after["analysis"],
                    {
                        "kind": "tran",
                        "args": f"{step} {stop or committed_stop}",
                    },
                    f"{scenario}: {name} -- the transient follows the stop "
                    "edits alone",
                )
                self.assertEqual(
                    _window_ends(after),
                    [stop or end for end in ends],
                    f"{scenario}: {name} -- every settled row ends where its "
                    "transient stops",
                )
                self.assertEqual(
                    _window_starts(after),
                    [start or origin for origin in starts],
                    f"{scenario}: {name} -- every settled row starts at the "
                    "shared start",
                )
                self.assertEqual(
                    after["measurements"],
                    [
                        _rewindowed(row, start, stop)
                        for row in before["measurements"]
                    ],
                    f"{scenario}: {name} -- only the windows moved",
                )
                self.assertEqual(
                    {
                        **after,
                        "analysis": before["analysis"],
                        "measurements": before["measurements"],
                    },
                    before,
                    f"{scenario}: {name} -- nothing outside the transient and "
                    "the measurements moved",
                )


class StartupBrownoutSharesOneStop(StartupBrownoutSandbox):
    """The brown-out transient's stop is the end of its recovery window.

    Issue #990: ``uvlo-reference-study/klt/gen_startup_requests.py`` typed
    the brown-out request's stop time twice -- as the transient's own stop
    (``tran 5n 180u``) and again inside ``brownout()``, which hard-coded
    ``180u`` as the end of the post-ramp ``nvref_settled`` window -- and the
    byte comparison above holds the request to what its generator writes
    today, so a transient shortened and regenerated left the recovery check
    asking for samples past the end of the run with every test green, while
    the plan grades the core alive again after the re-ramp. ``brownout()``
    takes the stop now and ``_brownout()`` hands the request's one ``to_s``
    to both, as ``_ramp_or_hold()`` does the ramps and holds (#972) and
    ``_deadinit()`` the dead-init runs (#987).

    The request's other windows are not the stop and must not follow it: the
    two hold probes over the 1.5 V park (#986) and the re-release crossing
    keep their fixed times, so this class reads the parity off the recovery
    row alone rather than off every windowed row as #972's and #987's
    classes do.

    On the pattern of those classes: the parity off the committed request,
    which survives a deliberate re-pin, and an edit of the one stop in a
    sandbox, which the bytes cannot show. The sandbox run is
    ``StartupBrownoutSandbox``'s since #1024; the edit and what is read
    back off the document stay its own.
    """

    HELPER = "_brownout"
    RECOVERY = "nvref_settled"
    STEP = "5n"
    # The edit is the issue's own: the stop, 180 us -> 175 us.
    PATCHED = "175u"

    def _recovery(self, request: dict) -> dict:
        """The request's one post-ramp ``nvref_settled`` row."""
        rows = [
            row for row in request["measurements"] if row["name"] == self.RECOVERY
        ]
        self.assertEqual(len(rows), 1)
        return rows[0]

    def test_the_recovery_window_ends_at_the_transient_stop(self) -> None:
        """Off the committed file: the post-ramp ``nvref_settled`` row ends
        where the transient stops."""
        request = json.loads((STARTUP_KLT / self.BROWNOUT).read_text())
        stop = request["analysis"]["args"].split()[1]
        self.assertEqual(
            _window_ends({"measurements": [self._recovery(request)]}), [stop]
        )

    def test_a_single_stop_edit_moves_the_transient_and_its_recovery_row(
        self,
    ) -> None:
        """The generator, run once with the brown-out's one stop at 175 us:
        its transient stop and the recovery row move together, the hold
        probes and the re-release crossing keep their rows, and the other
        fifteen requests keep their bytes.

        Issue #976: the override is installed above the script's entry-point
        guard, so the sandbox launcher's one run is the edited one and every
        request read back was written by it. Appended below the guard with a
        second ``main()``, it ran after the normal entry point had already
        written all sixteen requests, and a request the edited run dropped
        passed the file-set check and the byte comparison on the first run's
        file."""
        shorten_stop = _install_above_entry_point(
            self.GENERATOR,
            f"_unshortened = {self.HELPER}"
            + "\n\n\ndef "
            + self.HELPER
            + "(netlist, step, to_s):\n"
            f"    to_s = {self.PATCHED!r}\n"
            "    return _unshortened(netlist, step, to_s)",
        )
        request, before = self._regenerate_brownout(shorten_stop)
        self.assertEqual(
            request["analysis"],
            {"kind": "tran", "args": f"{self.STEP} {self.PATCHED}"},
        )
        recovery = self._recovery(request)
        self.assertEqual(_window_ends({"measurements": [recovery]}), [self.PATCHED])
        self.assertEqual(
            recovery,
            _rewindowed(self._recovery(before), None, self.PATCHED),
        )
        # The hold probes and the re-release crossing carry no stop:
        # their rows keep their bytes.
        def others(req: dict) -> list:
            return [row for row in req["measurements"] if row["name"] != self.RECOVERY]

        self.assertEqual(others(request), others(before))
        self.assertEqual(
            {
                **request,
                "analysis": before["analysis"],
                "measurements": before["measurements"],
            },
            before,
        )


class StartupDeadInitWindowEndpointsHaveOneDefinition(EditedDeadInitWindow):
    """Every settled row of every dead-init run is the one start to its own
    transient's stop.

    Issue #987: ``uvlo-reference-study/klt/gen_startup_requests.py`` typed
    each dead-init run's stop time twice -- as the transient's own stop (the
    2 V pair's ``DEADINIT_2V0_TRAN_STOP``, issue #943, and the 5 V case's
    ``tran 10n 200u``) and again inside ``deadinit()``, which hard-coded
    ``200u`` as the end of the core-alive window, the pair's below-window
    checks and the 5 V case's report-only lockout row -- and the byte
    comparison above holds each request to what its generator writes today,
    so a transient shortened and regenerated left the settled windows asking
    for samples past the end of the run with every test green. ``deadinit()``
    takes the stop now and ``_deadinit()`` hands each run's one ``to_s`` to
    both, as ``_ramp_or_hold()`` does the ramps and holds (#972): the pair
    shares its stop, the 5 V case keeps its own.

    Issue #991: the same generator typed the 150 us start of the dead-init
    settled window three times inside ``deadinit()`` -- as the core-alive
    average's ``FROM=``, as the 2 V pair's below-window checks' and as the 5
    V case's report-only lockout row's -- and the same byte comparison let
    an edit to one copy and a regeneration leave the rows of a request
    reading different portions of the settling trace with every test green.
    The start is the one ``DEADINIT_SETTLED_START`` now, read by every
    windowed row ``deadinit()`` builds.

    On the pattern of #972's class, and on the ``EditedDeadInitWindow``
    fixture since #1003: the parity off the committed requests, which
    survives a deliberate re-pin, and an edit of each of the three
    endpoints -- the shared start, the pair's shared stop and the 5 V
    case's own -- each in a sandbox of its own, which the bytes cannot
    show. The brownout's windows (#986, #990) are another stimulus's and
    are not read here.
    """

    CASE = "request-startup-deadinit-2v0.json"
    CONTROL = "request-startup-deadinit-2v0-nokick.json"
    PAIR = (CASE, CONTROL)
    FIVE_VOLT = "request-startup-deadinit-5v0.json"
    RUNS = PAIR + (FIVE_VOLT,)
    START = "DEADINIT_SETTLED_START"
    HELPER = "_deadinit"
    FIVE_VOLT_BODY = "body-startup-deadinit-5v0.spice"
    PAIR_STOP = "DEADINIT_2V0_TRAN_STOP"
    # The edits are the issues' own: the shared start, 150 us -> 160 us
    # (#991); the pair's shared stop, 200 us -> 190 us, and the 5 V case's
    # own, 200 us -> 195 us (#987).
    PATCHED_START = "160u"
    PATCHED_PAIR = "190u"
    PATCHED_FIVE_VOLT = "195u"
    # The three scenarios, each named: the edit installed above the
    # entry-point guard, the runs it moves, and the start or the stop it
    # moves them to -- the other endpoint left where it is. The 5 V case's
    # stop is a literal of ``main()``, not a name to rebind, so that edit
    # wraps ``_deadinit()`` as #972's slow-ramp edit wraps
    # ``_ramp_or_hold()``.
    SCENARIOS = (
        (
            f"the shared start moved to {PATCHED_START}",
            f"{START} = {PATCHED_START!r}",
            RUNS,
            PATCHED_START,
            None,
        ),
        (
            f"the pair's shared stop moved to {PATCHED_PAIR}",
            f"{PAIR_STOP} = {PATCHED_PAIR!r}",
            PAIR,
            None,
            PATCHED_PAIR,
        ),
        (
            f"the 5 V case's own stop moved to {PATCHED_FIVE_VOLT}",
            f"_unshortened = {HELPER}"
            + "\n\n\ndef "
            + HELPER
            + "(netlist, step, to_s, graded_output, rail, **overrides):\n"
            + f"    if netlist == {FIVE_VOLT_BODY!r}:\n"
            + f"        to_s = {PATCHED_FIVE_VOLT!r}\n"
            + "    return _unshortened("
            + "netlist, step, to_s, graded_output, rail, **overrides)",
            (FIVE_VOLT,),
            None,
            PATCHED_FIVE_VOLT,
        ),
    )

    def test_each_settled_window_ends_at_the_transient_stop(self) -> None:
        """Off the committed files: each of the three carries windowed rows,
        and every one of them ends where its transient stops."""
        for name in self.RUNS:
            with self.subTest(request=name):
                request = json.loads((STARTUP_KLT / name).read_text())
                stop = request["analysis"]["args"].split()[1]
                ends = _window_ends(request)
                self.assertTrue(ends, f"{name} carries no settled window")
                self.assertEqual(
                    set(ends),
                    {stop},
                    f"{name}: settled windows end at {sorted(set(ends))}, "
                    f"its transient stops at {stop}",
                )

    def test_every_settled_row_starts_at_one_value(self) -> None:
        """Off the committed files: each of the three carries windowed rows
        -- the pair's three each and the 5 V case's two, eight in all -- and
        every one of them, across the three requests alike, starts at the
        same value."""
        starts = []
        for name in self.RUNS:
            with self.subTest(request=name):
                request = json.loads((STARTUP_KLT / name).read_text())
                found = _window_starts(request)
                self.assertTrue(found, f"{name} carries no settled window")
                starts += [(name, origin) for origin in found]
        self.assertEqual(len({origin for _, origin in starts}), 1, starts)

    def test_an_endpoint_edit_moves_every_windowed_row_that_names_it(
        self,
    ) -> None:
        """The generator, run once per scenario, each in a sandbox of its
        own. The shared start at 160 us: every windowed row of the three --
        the pair's three each and the 5 V case's two -- now starts at 160
        us, its end, the transient and the unwindowed ``t_alive`` crossing
        where they were. The pair's shared stop at 190 us: in the case and
        the control alike the transient stop and all three windowed rows
        move together. The 5 V case's own stop at 195 us: its transient stop
        and both windowed rows move together, the pair keeping its bytes,
        its stop being its own. In each run that moves nothing else changes,
        and every other request keeps its committed bytes.

        Issue #976: each edit is installed above the script's entry-point
        guard, so the sandbox launcher's one run is the edited one and every
        request read back was written by it. The scenario and the request
        are named in every assertion, so a regression that pins one
        endpoint of one request to its original value fails naming the
        scenario that sought it and the request that kept it."""
        for scenario, above_guard, moved, start, stop in self.SCENARIOS:
            with self.subTest(scenario=scenario):
                self._assert_window_edit(scenario, above_guard, moved, start, stop)


class StartupStuckRailHoldsShareOneTiming(unittest.TestCase):
    """The three stuck-rail holds state one timing.

    Issue #1002: ``uvlo-reference-study/klt/gen_startup_requests.py`` typed
    the 10 ns step, the 120 us settled-window start and the 220 us stop into
    each of the three stuck-rail call sites -- the 2 V and 3 V holds, which
    grade the below-window checks, and the 5 V hold, which grades the
    released state -- and the byte comparison above holds each request to
    what its generator writes today, so a timing edit to one and a
    regeneration left the other two reporting a different slice of the same
    hold protocol with every test green. All three DUT bodies park at 20 us
    and carry the rail to 220 us: one timing. The three are ``_hold()`` now,
    ``_ramp_or_hold()`` (#972) over the one ``HOLD_TRAN_STEP``,
    ``HOLD_SETTLED_START`` and ``HOLD_TRAN_STOP``.

    On the pattern of #987's and #991's classes: the parity off the committed
    requests, which survives a deliberate re-pin, and an edit of each shared
    value in a sandbox, which the bytes cannot show. The five ramps reach
    ``_ramp_or_hold()`` with timings of their own (#972), as the brownout
    (#986) and the dead-init runs (#987, #991) keep theirs. Since #1108 this
    is the one class reading the holds' committed window endpoints;
    ``StartupRampsShareOneStop`` reads the five ramps'.
    """

    GENERATOR = "uvlo-reference-study/klt/gen_startup_requests.py"
    DIRECTORY = "uvlo-reference-study/klt"
    TWO_VOLT = "request-startup-hold-2v0.json"
    THREE_VOLT = "request-startup-hold-3v0.json"
    FIVE_VOLT = "request-startup-hold-5v0.json"
    HOLDS = (TWO_VOLT, THREE_VOLT, FIVE_VOLT)
    STEP = "HOLD_TRAN_STEP"
    START = "HOLD_SETTLED_START"
    STOP = "HOLD_TRAN_STOP"
    # The edits: the window start is the issue's own, 120 us -> 130 us; the
    # stop, 220 us -> 200 us, inside the bodies' own 220 us parking; the
    # step, 10 ns -> 5 ns, #976's.
    EDITS = ((STEP, "5n"), (START, "130u"), (STOP, "200u"))

    def test_the_three_holds_share_one_timing(self) -> None:
        """Off the committed files: each of the three carries windowed rows
        ending where its transient stops, and across the three the step, the
        stop and the start of every row are the same."""
        timings = {}
        for name in self.HOLDS:
            with self.subTest(request=name):
                request = json.loads((STARTUP_KLT / name).read_text())
                step, stop = request["analysis"]["args"].split()
                starts = _window_starts(request)
                self.assertTrue(starts, f"{name} carries no settled window")
                self.assertEqual(_window_ends(request), [stop] * len(starts))
                start_values = set(starts)
                timings[name] = (step, stop, start_values)
                self.assertEqual(len(start_values), 1, starts)
        for name, timing in timings.items():
            self.assertEqual(timing, timings[self.TWO_VOLT], name)

    def _replayed(self, before: dict, edited: str, patched: str) -> dict:
        """The committed request as the generator writes it once the shared
        ``edited`` value reads ``patched``: the step moves the transient
        alone, the stop moves the transient and every windowed row's ``TO=``
        with it (#972), the start moves every windowed row's ``FROM=``
        alone. Each row keeps its name, unit and limits."""
        step, stop = before["analysis"]["args"].split()
        start = end = None
        if edited == self.STEP:
            step = patched
        elif edited == self.STOP:
            end = patched
            stop = patched
        else:
            start = patched

        return {
            **before,
            "analysis": {"kind": "tran", "args": f"{step} {stop}"},
            "measurements": [
                _rewindowed(row, start, end) for row in before["measurements"]
            ],
        }

    def test_a_shared_timing_edit_moves_all_three_holds(self) -> None:
        """The generator, run once per shared value edited: in all three
        holds alike the value moves wherever it is set -- ``analysis`` alone
        for the step, the transient stop with every windowed row's ``TO=``
        for the stop, every windowed row's ``FROM=`` alone for the start --
        and nothing else in them changes, each row keeping its measurements
        and limits; the other thirteen requests keep their committed
        bytes."""
        for edited, patched in self.EDITS:
            with self.subTest(edited=edited):
                install = _install_above_entry_point(
                    self.GENERATOR, f"{edited} = {patched!r}"
                )
                documents = _regenerate_under_edit(
                    self, self.GENERATOR, self.DIRECTORY, install, self.HOLDS
                )
                for name, (before, after) in documents.items():
                    with self.subTest(request=name):
                        self.assertEqual(
                            after, self._replayed(before, edited, patched)
                        )


class StartupMeasurementsCarryOneName(unittest.TestCase):
    """Each startup measurement's row name is its own SPICE label.

    Issue #1007: ``uvlo-reference-study/klt/gen_startup_requests.py``'s
    ``_meas()`` took a row's name twice -- as the JSON ``name`` and again,
    typed by each of its twelve call sites, at the head of the SPICE string
    (``.meas tran t_alive WHEN ...``) -- and the byte comparison above holds
    each request to what its generator writes today, so a name edited at
    the one argument and a regeneration left the row's ``name`` disagreeing
    with its ``.meas`` label with every test green. The helper writes the
    ``.meas tran <name>`` prefix from the row's own name now, and each call
    site passes the rest of the line. Since #1016 it is
    ``harness/klt_request.measurement``, which the trip and response rows
    build on too (``UvloTripAndResponseMeasurementsCarryOneName``).

    On the pattern of #943's and #972's classes: the parity off the
    committed requests, which survives a deliberate re-pin, and the issue's
    own edit in a sandbox, which the bytes cannot show.

    Issue #1043. The sandbox run was this class's own -- the generator once
    with the ``t_alive`` row's name edited, the four requests carrying it
    read back and the other twelve compared in a loop -- and is
    ``UvloTripAndResponseMeasurementsCarryOneName``'s now, which applies
    that edit beside the falling-trip rename in the study generator's one
    sandbox: the two name disjoint requests. The committed-file check stays
    here.
    """

    def test_every_row_is_labelled_by_its_own_name(self) -> None:
        """Off the committed files: the twelve startup requests each carry
        rows, and every one of them opens ``.meas tran`` with its own
        ``name``. The four trip requests are ``harness/klt_uvlo.py``'s
        ``trip()`` and are read by
        ``UvloTripAndResponseMeasurementsCarryOneName``, not here."""
        requests = _tracked_startup_requests()
        self.assertEqual(len(requests), 12)
        for path in requests:
            with self.subTest(request=path.name):
                rows = json.loads(path.read_text())["measurements"]
                self.assertTrue(rows, f"{path.name} carries no measurement")
                for row in rows:
                    self.assertTrue(
                        row["spice"].startswith(f".meas tran {row['name']} "),
                        f"{path.name}: {row['name']} is not its row's SPICE "
                        f"label: {row['spice']}",
                    )


class StartupReleaseCrossingsShareOneDefinition(unittest.TestCase):
    """The slow ramps' release and the brown-out's re-release are one card.

    Issue #1013: ``uvlo-reference-study/klt/gen_startup_requests.py`` typed
    the graded release crossing twice -- ``ramp_slow()``'s ``release_v`` for
    the two slow ramps and ``brownout()``'s ``rerelease_v`` for the re-ramp,
    the same ``FIND v(VDD_DRV) WHEN v(lockout)=<level>`` card with the same
    unit, ``uvlo`` spec row and release floor, the re-release alone gated to
    start after the 1.5 V hold -- and the byte comparison above holds each
    request to what its generator writes today, so an edit to one copy and a
    regeneration left the other grading a different crossing with every test
    green, while the plan (README "Gate 3", item 1) grades the one release
    level on every power-on ramp and re-ramp alike. Both rows are
    ``_release_crossing()`` now: the card and its grade are stated once, each
    caller passing its own row name and the brown-out its time gate.

    On the pattern of #986's and #1007's classes: the parity off the
    committed requests, which survives a deliberate re-pin, and the issue's
    own edit in a sandbox, which the bytes cannot show. The slow ramps'
    report-only ``assert_v`` crossing bounds the pre-assert interval and
    stays ``ramp_slow()``'s own row; the fast ramps grade the settled end
    state instead and carry no release row. The sandbox run and its
    comparison are ``_regenerate_under_edit``'s (#1067) since #1115; what
    the test reads back off the three documents the edit moves stays its
    own.
    """

    GENERATOR = "uvlo-reference-study/klt/gen_startup_requests.py"
    DIRECTORY = "uvlo-reference-study/klt"
    SLOW = "request-startup-ramp-slow.json"
    HARNESS = "request-startup-ramp-harness.json"
    RAMPS = (SLOW, HARNESS)
    BROWNOUT = "request-startup-brownout.json"
    CARRYING = RAMPS + (BROWNOUT,)
    RELEASE = "release_v"
    RERELEASE = "rerelease_v"
    # The brown-out's time gate: the search starts at the re-ramp, past the
    # 1.5 V hold, so the crossing found is not the power-on's own release.
    GATE = "TD=110u"
    # The edit is the issue's own: the crossing's edge, the first falling
    # crossing -> the second.
    COMMITTED_EDGE = "FALL=1"
    PATCHED_EDGE = "FALL=2"

    @classmethod
    def setUpClass(cls) -> None:
        cls.levels = _load_harness_uvlo_levels()
        cls.limits = _load_harness_uvlo_limits()

    def _release_rows(self) -> dict[tuple[str, str], dict]:
        """The committed release rows, by (request, row name), off the
        twelve startup requests -- having checked which of them carry one:
        exactly one row in each of the two slow ramps and the brown-out, and
        none anywhere else."""
        requests = {
            path.name: json.loads(path.read_text())
            for path in _tracked_startup_requests()
        }
        self.assertEqual(len(requests), 12)
        rows = {
            (request, row["name"]): row
            for request, req in requests.items()
            for row in req["measurements"]
            if row["name"] in (self.RELEASE, self.RERELEASE)
        }
        self.assertEqual(
            sorted(rows),
            [
                (self.BROWNOUT, self.RERELEASE),
                (self.HARNESS, self.RELEASE),
                (self.SLOW, self.RELEASE),
            ],
        )
        return rows

    def _one_definition(self, row: dict) -> dict:
        """A release row without what is its own -- the row's name, which is
        its label, and the time gate -- leaving the card and the grade the
        three rows must share."""
        shared = {key: value for key, value in row.items() if key != "name"}
        shared["spice"] = re.sub(
            r" TD=\S+",
            "",
            row["spice"].replace(f".meas tran {row['name']} ", "", 1),
        )
        return shared

    def test_the_release_crossings_are_one_definition(self) -> None:
        """Off the committed files: the two slow ramps carry exactly one
        ``release_v`` row each, the brown-out exactly one ``rerelease_v``
        row, and no other startup stimulus carries either. The three rows
        are the same card and the same grade -- the graded release crossing
        of the plan's item 1: ``VDD_DRV`` where ``lockout`` falls through
        the harness's fixed level, in volts, on the ``uvlo`` row, minimum
        limit at the falling-trip floor -- differing only in the label and
        in the time gate, which the re-release alone carries."""
        rows = self._release_rows()
        gates = {
            key: re.findall(r" TD=\S+", row["spice"])
            for key, row in rows.items()
        }
        self.assertEqual(
            gates,
            {
                (self.SLOW, self.RELEASE): [],
                (self.HARNESS, self.RELEASE): [],
                (self.BROWNOUT, self.RERELEASE): [f" {self.GATE}"],
            },
        )
        reference = self._one_definition(rows[(self.SLOW, self.RELEASE)])
        for key, row in rows.items():
            with self.subTest(request=key[0]):
                self.assertEqual(self._one_definition(row), reference)
        self.assertEqual(
            reference,
            {
                "unit": "V",
                "spec_row": "uvlo",
                "spice": (
                    "FIND v(VDD_DRV) WHEN v(lockout)="
                    f"{self.levels.LOCKOUT_LEVEL_V:g} {self.COMMITTED_EDGE}"
                ),
                "limits": {"min": self.limits.FALLING_RANGE[0]},
            },
        )

    def test_a_single_crossing_edit_moves_all_three_release_rows(self) -> None:
        """The generator, run once with the release crossing taken at the
        second falling edge: the release row of both slow ramps and the
        re-release row of the brown-out move in ``FALL=`` alone -- the
        re-release keeping its time gate -- and nothing else in the three
        requests does; the slow ramps' ``assert_v`` crossing keeps its row;
        the other thirteen requests keep their committed bytes.

        The edge is typed inside the shared builder, so there is no module
        name to rebind the way #943's and #972's edits do: the edit is the
        issue's own, applied by value -- the first ``FALL=1`` in the sandbox
        script, the shared definition's and the only one. On the two typed
        cards that first one is the slow ramp's, and the brown-out's
        re-release stays on the first crossing."""

        occurrences = []

        def take_second_edge(tmp: pathlib.Path) -> None:
            script = tmp / self.GENERATOR
            source = script.read_text()
            occurrences.append(source.count(self.COMMITTED_EDGE))
            script.write_text(
                source.replace(self.COMMITTED_EDGE, self.PATCHED_EDGE, 1)
            )

        documents = _regenerate_under_edit(
            self, self.GENERATOR, self.DIRECTORY, take_second_edge, self.CARRYING
        )
        for name, (before, after) in documents.items():
            with self.subTest(request=name):
                if name == self.BROWNOUT:
                    crossing = self.RERELEASE
                else:
                    crossing = self.RELEASE
                expected_measurements = [
                    {
                        **row,
                        "spice": row["spice"].replace(
                            self.COMMITTED_EDGE, self.PATCHED_EDGE
                        ),
                    }
                    if row["name"] == crossing
                    else row
                    for row in before["measurements"]
                ]
                self.assertEqual(after["measurements"], expected_measurements)
                self.assertEqual(
                    {**after, "measurements": before["measurements"]}, before
                )
        # The edit landed in the shared definition: its edge is the one the
        # script states, so no second typed copy could sit in front of it
        # and take the edit.
        self.assertEqual(occurrences, [1])


class UvloTripAndResponseMeasurementsCarryOneName(unittest.TestCase):
    """Each UVLO trip and response measurement's row name is its own SPICE label.

    Issue #1016: ``harness/klt_uvlo.py``'s trip builder typed each of its
    rows' names twice -- as the JSON ``name`` and again at the head of the
    SPICE string -- and typed both trip names a third time as the operands
    of the hysteresis row, ``PARAM='rising_trip_v-falling_trip_v'``; the
    sign-off generator's response row did the same. The byte comparison
    above holds each request to what its generator writes today, and the
    classes that read a trip or response row read it by its JSON name, so
    a ``.meas`` label or a hysteresis operand edited apart from that name,
    regenerated and committed, left a request whose rows no longer answered
    to their own names with every test green; the issue's own edit -- the
    falling-trip name changed at the one argument -- let both CLIs exit and
    kept the label and the operand on the old name, and #1007's class read
    the twelve startup requests alone. The startup helper is
    ``harness/klt_request.measurement`` now, the trip and response rows are
    built on it, and the trip builder's two names are module constants the
    hysteresis expression reads too.

    On the pattern of #1007's class: the parity off the committed requests,
    which survives a deliberate re-pin, and the issue's own edit in a
    sandbox, which the bytes cannot show.

    Issue #1043, on the operator's ruling: the measurement renames run once
    per generator. The trip rename took a sandbox of its own under each
    generator, and the ``t_alive`` row's rename -- #1007's class's own --
    and the response row's one more each: four launches, each staging the
    harness and traversing its generated files apart from the others, though
    within a generator the two edits name disjoint requests. The study
    generator takes the ``t_alive`` rename beside the trip rename now, and
    the sign-off generator the response row's beside it: two launches, each
    ``_regenerate_under_edit``'s (#1067) -- the one traversal, every request
    the two edits do not name held to its committed bytes and each one they
    name returned as documents for the assertions here. Given up is the
    proof, per edit, that it leaves the other edit's requests
    byte-identical. The committed-file check is as it was, and so is
    ``StartupMeasurementsCarryOneName``'s, whose sandbox run is this
    class's now.
    """

    SIGNOFF = "uvlo-trip-verification/klt"
    STUDY = "uvlo-reference-study/klt"
    TRIP_GENERATOR = "uvlo-trip-verification/klt/gen_requests.py"
    STARTUP_GENERATOR = "uvlo-reference-study/klt/gen_startup_requests.py"
    # The five requests ``harness/klt_uvlo.py``'s ``trip()`` builds, the mc0
    # control included: the sign-off generator's one, and the study's four
    # that the study generator writes beside its twelve startup requests.
    SIGNOFF_TRIP = "uvlo-trip-verification/klt/request-trip.json"
    STUDY_TRIPS = (
        "uvlo-reference-study/klt/request-trip.json",
        "uvlo-reference-study/klt/request-bandgap-trip.json",
        "uvlo-reference-study/klt/request-bandgap-pdk-r-trip.json",
        "uvlo-reference-study/klt/request-bandgap-pdk-r-trip-mc0.json",
    )
    TRIP_REQUESTS = frozenset((SIGNOFF_TRIP, *STUDY_TRIPS))
    RESPONSE_REQUEST = "uvlo-trip-verification/klt/request-response.json"
    # The four study stimuli that carry the report-only ``t_alive``
    # crossing: the 1 ns ramp, as its extra row, and the three dead-init
    # runs.
    STARTUP_CARRYING = (
        "request-startup-ramp-1ns.json",
        "request-startup-deadinit-2v0.json",
        "request-startup-deadinit-2v0-nokick.json",
        "request-startup-deadinit-5v0.json",
    )
    # The edits are the issues' own: the falling-trip row's name,
    # falling_trip_v -> falling_v; the startup ``t_alive`` row's,
    # t_alive -> time_alive; the response row's, response_s -> out_low_s.
    ROW = "falling_trip_v"
    PATCHED = "falling_v"
    STARTUP_ROW = "t_alive"
    STARTUP_PATCHED = "time_alive"
    RESPONSE_ROW = "response_s"
    RESPONSE_PATCHED = "out_low_s"

    def test_every_row_is_labelled_by_its_own_name(self) -> None:
        """Off the committed files: the five trip requests and the response
        request each carry rows, and every one of them opens ``.meas tran``
        with its own ``name``; each trip request's hysteresis row reads the
        two other rows of its own request by name."""
        for rel in sorted(self.TRIP_REQUESTS | {self.RESPONSE_REQUEST}):
            with self.subTest(request=rel):
                rows = json.loads((SIM / rel).read_text())["measurements"]
                self.assertTrue(rows, f"{rel} carries no measurement")
                for row in rows:
                    self.assertTrue(
                        row["spice"].startswith(f".meas tran {row['name']} "),
                        f"{rel}: {row['name']} is not its row's SPICE "
                        f"label: {row['spice']}",
                    )
                if rel in self.TRIP_REQUESTS:
                    (hysteresis,) = [row for row in rows if "PARAM='" in row["spice"]]
                    operands = (
                        hysteresis["spice"].split("PARAM='")[1].rstrip("'").split("-")
                    )
                    self.assertCountEqual(
                        operands,
                        [row["name"] for row in rows if row is not hysteresis],
                    )

    def test_one_study_run_moves_the_startup_rows_and_the_trip_rows(self) -> None:
        """The study generator, run once with the ``t_alive`` row's name at
        ``time_alive`` and the falling-trip row's name at ``falling_v`` on
        the sandbox's shared trip builder: in each of the four requests that
        carry the ``t_alive`` row -- the 1 ns ramp and the three dead-init
        runs -- the JSON name and the ``.meas`` label move together, the
        row's unit and ``on_unreached`` and everything else in the request
        stay as committed; in each of the study's four trip requests the
        JSON name, the ``.meas`` label and the hysteresis operand move
        together, the old name is gone from the request and nothing else in
        it changes; the other eight requests keep their committed bytes.

        The ``t_alive`` name is an argument of ``_t_alive()``, so there is
        no module name to rebind the way #943's and #972's edits do: that
        edit is #1007's own, applied by value -- the name's one quoted
        literal in the sandbox script. On the two typed copies it moves the
        JSON name alone, and the SPICE label stays ``t_alive``. The two
        edits name disjoint requests, so every request shows one rename
        alone."""

        def rename_both(tmp: pathlib.Path) -> None:
            self._rename_startup_row(tmp)
            self._rename_falling_trip(tmp)

        trips = tuple(pathlib.Path(rel).name for rel in self.STUDY_TRIPS)
        documents = _regenerate_under_edit(
            self,
            self.STARTUP_GENERATOR,
            self.STUDY,
            rename_both,
            self.STARTUP_CARRYING + trips,
        )
        for name, (before, after) in documents.items():
            with self.subTest(request=name):
                if name in self.STARTUP_CARRYING:
                    self._assert_renamed_row(
                        before, after, name, self.STARTUP_ROW, self.STARTUP_PATCHED
                    )
                else:
                    self._assert_renamed_trip(before, after, name)

    def test_one_signoff_run_moves_the_response_row_and_the_trip_row(self) -> None:
        """The sign-off generator, run once with the response row's name at
        ``out_low_s`` and the falling-trip row's name at ``falling_v`` on
        the sandbox's shared trip builder: in ``request-response.json`` the
        JSON name and the ``.meas`` label move together and the unit, the
        grading and everything else in the request stay as committed; in
        ``request-trip.json`` the JSON name, the ``.meas`` label and the
        hysteresis operand move together, the old name is gone from the
        request and nothing else in it changes; the two rail requests keep
        their committed bytes."""

        def rename_both(tmp: pathlib.Path) -> None:
            self._rename_response(tmp)
            self._rename_falling_trip(tmp)

        response = pathlib.Path(self.RESPONSE_REQUEST).name
        documents = _regenerate_under_edit(
            self,
            self.TRIP_GENERATOR,
            self.SIGNOFF,
            rename_both,
            (pathlib.Path(self.SIGNOFF_TRIP).name, response),
        )
        for name, (before, after) in documents.items():
            with self.subTest(request=name):
                if name == response:
                    self._assert_renamed_row(
                        before, after, name, self.RESPONSE_ROW, self.RESPONSE_PATCHED
                    )
                else:
                    self._assert_renamed_trip(before, after, name)

    def _assert_renamed_trip(self, before: dict, after: dict, rel: str) -> None:
        """The one trip request under the edit: the old name's three
        occurrences -- the JSON name, the ``.meas`` label and the hysteresis
        operand -- are the new name's, and nothing else in the request
        moves. The documents are as ``_regenerate_under_edit`` returns them,
        parsed, so the occurrences are counted over each serialized anew: a
        row's name is nothing JSON escapes, and the count is the file's."""
        committed, regenerated = json.dumps(before), json.dumps(after)
        self.assertEqual(committed.count(self.ROW), 3, rel)
        self.assertNotIn(self.PATCHED, committed)
        self.assertEqual(regenerated.count(self.ROW), 0, rel)
        self.assertEqual(regenerated.count(self.PATCHED), 3, rel)
        self.assertEqual(
            after["measurements"],
            [
                {
                    **row,
                    "spice": row["spice"].replace(self.ROW, self.PATCHED),
                    **({"name": self.PATCHED} if row["name"] == self.ROW else {}),
                }
                for row in before["measurements"]
            ],
        )
        self.assertEqual({**after, "measurements": before["measurements"]}, before)

    def _assert_renamed_row(
        self, before: dict, after: dict, rel: str, row: str, patched: str
    ) -> None:
        """The one request under a row's rename -- the ``t_alive`` row's in
        each of the four startup requests, the response row's in
        ``request-response.json``: the committed request carries the one row
        by that name, the renamed row opens ``.meas tran`` with its new
        name, every row is as committed but for that row's name and label,
        and nothing else in the request moves."""
        carrying = [entry["name"] for entry in before["measurements"]].count(row)
        self.assertEqual(carrying, 1, rel)
        (moved,) = [
            entry for entry in after["measurements"] if entry["name"] == patched
        ]
        self.assertTrue(
            moved["spice"].startswith(f".meas tran {patched} "),
            f"{rel}: the row's name moved to {patched} but its SPICE label "
            f"did not: {moved['spice']}",
        )
        self.assertEqual(
            after["measurements"],
            [
                {
                    **entry,
                    "name": patched,
                    "spice": entry["spice"].replace(
                        f".meas tran {row} ", f".meas tran {patched} ", 1
                    ),
                }
                if entry["name"] == row
                else entry
                for entry in before["measurements"]
            ],
        )
        self.assertEqual({**after, "measurements": before["measurements"]}, before)

    def _rename_falling_trip(self, tmp: pathlib.Path) -> None:
        """The edit, appended to the sandbox's ``harness/klt_uvlo.py`` as
        #836's and #840's edits are to their copies: the builder reads the
        name off its module when it runs."""
        module = tmp / "harness" / "klt_uvlo.py"
        module.write_text(module.read_text() + f"\nFALLING_TRIP_NAME = {self.PATCHED!r}\n")

    def _rename_response(self, tmp: pathlib.Path) -> None:
        """The name is an argument of ``response()``, so there is no module
        name to rebind: the edit is applied by value, the name's one quoted
        literal in the sandbox script."""
        script = tmp / self.TRIP_GENERATOR
        script.write_text(
            script.read_text().replace(
                f'"{self.RESPONSE_ROW}"', f'"{self.RESPONSE_PATCHED}"', 1
            )
        )

    def _rename_startup_row(self, tmp: pathlib.Path) -> None:
        """#1007's edit, as ``StartupMeasurementsCarryOneName`` applied it:
        the name is an argument of ``_t_alive()``, so there is no module
        name to rebind -- by value, the name's one quoted literal in the
        sandbox's study script."""
        script = tmp / self.STARTUP_GENERATOR
        script.write_text(
            script.read_text().replace(
                f'"{self.STARTUP_ROW}"', f'"{self.STARTUP_PATCHED}"', 1
            )
        )


class StartupRequestsAreNamedForTheirDecks(unittest.TestCase):
    """Each startup request is filed under the name its own deck gives it.

    Issue #1034: ``uvlo-reference-study/klt/gen_startup_requests.py``'s
    ``main()`` typed each case's identifier twice per startup request -- as
    the key of its ``reqs`` dict (``"request-startup-hold-3v0.json"``) and
    again as the deck the request runs (``"body-startup-hold-3v0.spice"``)
    -- and the byte comparison above holds each request to what its
    generator writes today, so the 3 V hold pointed at the 2 V deck and
    regenerated left ``request-startup-hold-3v0.json`` on the 2 V stimulus
    with every test green, while the README's replay command names all
    twelve files and the study reports the two decks as separate rows: the
    batch would have run the 2 V stimulus twice and omitted the 3 V one.
    Each of the twelve names its deck once now, and the file is the case
    name of the request's own ``netlist``, so a request cannot keep a name
    its deck does not give it. The four trip requests keep their explicit
    names: the mc0 control shares the #555 candidate's deck by design.

    On the pattern of #1002's and #1007's classes: the parity off the
    committed requests, which survives a deliberate re-pin, and the issue's
    own substitution in a sandbox, which the bytes cannot show.
    """

    GENERATOR = "uvlo-reference-study/klt/gen_startup_requests.py"
    DIRECTORY = "uvlo-reference-study/klt"
    THREE_VOLT = "request-startup-hold-3v0.json"
    # The issue's own substitution: the 3 V hold's deck made the 2 V hold's.
    THREE_VOLT_DECK = "body-startup-hold-3v0.spice"
    TWO_VOLT_DECK = "body-startup-hold-2v0.spice"

    def test_each_request_is_named_for_the_deck_it_runs(self) -> None:
        """Off the committed files: twelve startup requests, no two of them
        sharing a deck, and each filed under its own deck's case name --
        ``request-<case>.json`` for ``body-startup-<case>.spice``."""
        decks = set()
        requests = _tracked_startup_requests()
        self.assertEqual(len(requests), 12)
        for path in requests:
            with self.subTest(request=path.name):
                deck = json.loads(path.read_text())["netlist"]
                decks.add(deck)
                case = deck.removeprefix("body-").removesuffix(".spice")
                self.assertEqual(
                    path.name,
                    f"request-{case}.json",
                    f"{path.name} is not named for the deck it runs, {deck}",
                )
        self.assertEqual(len(decks), 12, "two startup requests share a deck")

    def test_a_deck_substitution_is_reported_as_a_missing_request(
        self,
    ) -> None:
        """The generator, run once with the 3 V hold's deck made the 2 V
        hold's -- the issue's own substitution, on the one place the script
        states that deck: ``request-startup-hold-3v0.json`` is not written,
        which the file-set comparison of
        ``GeneratorsReproduceCommittedRequests`` reports as committed but no
        longer written, and the fifteen requests it does write are the
        other committed ones, byte for byte. On the two typed copies the
        same edit left the 3 V request keeping its name on the 2 V deck."""
        occurrences = []

        def substitute(tmp: pathlib.Path) -> None:
            script = tmp / self.GENERATOR
            source = script.read_text()
            occurrences.append(source.count(f'"{self.THREE_VOLT_DECK}"'))
            script.write_text(
                source.replace(
                    f'"{self.THREE_VOLT_DECK}"', f'"{self.TWO_VOLT_DECK}"', 1
                )
            )

        tmp = _run_in_sandbox(self, self.GENERATOR, substitute)
        written = _written_requests(tmp, self.DIRECTORY)
        three_volt = f"{self.DIRECTORY}/{self.THREE_VOLT}"
        self.assertNotIn(
            three_volt,
            written,
            f"{self.THREE_VOLT} is still written: the 3 V hold is on the "
            "2 V deck",
        )
        committed = _tracked_requests()[self.DIRECTORY]
        kept = [rel for rel in committed if rel != three_volt]
        self.assertEqual(
            written,
            kept,
            f"{self.GENERATOR} does not write exactly the committed requests "
            f"other than {self.THREE_VOLT}: "
            f"{sorted(set(written) - set(kept))} written but not committed; "
            f"{sorted(set(kept) - set(written))} committed but no longer "
            "written",
        )
        for rel in written:
            with self.subTest(request=rel):
                self.assertEqual(
                    (tmp / rel).read_bytes(), (SIM / rel).read_bytes()
                )
        # The deck is stated once, so the substitution replaced the request's
        # own deck and no second typed copy of it stayed behind.
        self.assertEqual(occurrences, [1])


class UvloRecordProseRendersTheRatifiedTargets(SyntheticUvloRecord):
    """The DR-0001 figures in a UVLO record come from the script's own block.

    Issue #454: ``run_uvlo_trip.py``'s ``# decision record 0001 Decision 4/5
    targets.`` block is the named home for DR-0001's ratified numbers, but the
    paragraph that opens each record's results section carried its own
    hand-typed copy of ``3.6V`` / ``3.9V`` / ``300mV`` / ``500ns``. The verdict
    logic reads the constants and the evidence record quoted the literals, so an
    amendment to DR-0001 could move the grading without moving the prose that
    *states* what was graded -- and the prose is the copy that becomes
    append-only evidence.

    The paragraph is now rendered from those constants
    (``_dr0001_targets_prose()``, the function ``build_record`` calls), and the
    byte comparison is the check that the rendering equals, byte for byte, what
    the committed record already says. That equality is the whole test the
    issue asks for: wiring the constants up must not reword cited evidence by
    so much as a character.

    Issue #829: the class's other check used to read the paragraph's *source*
    for a re-typed figure, locating the assignment by its literal text -- so an
    ordinary type annotation failed CI while the rendered paragraph, pinned
    below, was unchanged. It now edits each target on the runner and renders
    again, the way #796 and #812 replaced their source scans.

    Issue #896: both checks read the paragraph off the record
    ``SyntheticUvloRecord`` renders -- through ``_targets_paragraph``, which
    requires it exactly once -- rather than off the private renderer, so a
    ``build_record`` that stops inserting the paragraph into its results
    section fails here; every test had stayed green with that line deleted.

    Pinned against the **newest** committed record rather than all of them: if
    DR-0001 is ever amended, the constants change, a fresh run supersedes, and
    the newest record is again what the script renders -- while the superseded
    records correctly keep stating the figures they were measured against.
    """

    @staticmethod
    def _newest_record() -> pathlib.Path:
        """The newest record git tracks under ``records/``, as a working-tree path.

        Issue #1097: taken off the index (``_tracked_files``) rather than
        globbed off the working directory, so a draft record a fresh local
        sweep drops untracked beside the committed one is not a fixture; one
        staged is, and is what this returns. Record filenames are
        ``<UTC stamp>-<sha>.md``, so lexicographic order is chronological
        order (sim/README.md's record-ID convention).
        """
        records = _tracked_files(UVLO_RECORDS, ".md")
        if not records:
            raise AssertionError(f"no committed record under {UVLO_RECORDS}")
        return records[-1]

    def test_prose_matches_the_newest_committed_record_byte_for_byte(self) -> None:
        record = self._newest_record()
        committed = self._targets_paragraph(record.read_text())
        body, _ = self._render()
        self.assertEqual(
            self._targets_paragraph(body),
            committed,
            "run_uvlo_trip.py no longer renders the DR-0001 Decision 4/5 paragraph "
            f"into its record as {record.name} states it. Either the rendering "
            "regressed (fix the f-string -- the committed record is cited, "
            "append-only evidence and does not move), or DR-0001 itself was "
            "amended, in which case the new figures belong in the constants, the "
            "claim must be re-run, and the superseding record is what this pins "
            "against.",
        )

    def test_editing_a_target_moves_only_its_own_phrases(self) -> None:
        """Each ratified figure in the paragraph is read off its constant.

        Guards the direction the byte comparison cannot: an edit that re-typed
        ``3.9V`` back into the paragraph would still equal the committed record
        today, and would still be the second source of truth issue #454 exists
        to remove. So each target is changed on the runner and the paragraph
        rendered again: the change must move every phrase stating that figure
        -- the response limit is stated twice -- and nothing else. Checked by
        output, as #796 and #812 did for the transient arguments and the
        measurement levels: the paragraph's source is never read, so the
        renderer may carry an annotation or any other spelling that renders the
        same text.

        Each phrase is derived from the runner's value, so the test follows a
        later ratified amendment without an edit. The typical falling trip is
        ``UvloTypicalFallingTripHasOneDefinition``'s: the runner binds it from
        ``harness/uvlo_limits.py`` at import.
        """
        s = self.script
        body, _ = self._render()
        committed = self._targets_paragraph(body)
        falling_lo, falling_hi = s.FALLING_RANGE
        rising_lo, rising_hi = s.RISING_RANGE

        def volts(value: float) -> str:
            return f"{value:g}V"

        def millivolts(value: float) -> str:
            return f"{value * 1e3:g}mV"

        def nanoseconds(value: float) -> str:
            return f"{value * 1e9:g}ns"

        def corner_range(bounds: tuple[float, float]) -> str:
            low, high = bounds
            return f"{low:g}-{high:g}V"

        range_label = "worst-case corner range "
        edits = (
            ("RISING_TYP", s.RISING_TYP + 0.1, volts, "rising typ "),
            ("HYST_TYP", s.HYST_TYP + 0.1, millivolts, "hysteresis typ "),
            ("FALLING_RANGE", (falling_lo + 0.1, falling_hi), corner_range, range_label),
            ("FALLING_RANGE", (falling_lo, falling_hi + 0.1), corner_range, range_label),
            ("RISING_RANGE", (rising_lo + 0.1, rising_hi), corner_range, range_label),
            ("RISING_RANGE", (rising_lo, rising_hi + 0.1), corner_range, range_label),
            (
                "RESPONSE_MAX_S",
                s.RESPONSE_MAX_S + 100e-9,
                nanoseconds,
                "response time < ",
                "response time is under ",
            ),
        )
        for name, patched, figure, *labels in edits:
            original = getattr(s, name)
            old, new = figure(original), figure(patched)
            with self.subTest(target=name, original=original, patched=patched):
                expected = committed
                for label in labels:
                    self.assertEqual(committed.count(label + old), 1, label + old)
                    expected = expected.replace(label + old, label + new)
                with mock.patch.object(s, name, patched):
                    moved_body, _ = self._render()
                    self.assertEqual(
                        self._targets_paragraph(moved_body),
                        expected,
                        f"editing {name} from {original!r} to {patched!r} did not move "
                        f"{[label + old for label in labels]} to {new} and nothing else: "
                        "a figure left behind is re-typed in the paragraph instead of "
                        "read off the constant",
                    )


class UvloRecordStatesThisRunsVerdict(SyntheticUvloRecord):
    """The UVLO trip record's closing verdict is computed from this run's rows.

    Issue #662: ``run_uvlo_trip.py``'s ``build_record`` ended every record with
    the original campaign's interpretation -- a "Finding" paragraph naming a
    slow/cold false-trip risk, and an ``Overall`` line deferring to decision
    record 0018 for "the honest disposition of the failing corners" -- whether
    the run had measured 4/15 or 15/15 passing corners. A record whose fifteen
    corners all passed still announced a finding its own table did not contain.

    That interpretation is decision record 0018's, about record
    ``20260826-013053-6299c36``; the generator now only cites it as history and
    states the status and count it computed. The two renders are the ones the
    issue names: every corner at 3.6 V falling / 3.9 V rising / 0.3 V
    hysteresis / 150 ns, then the same with only the slow/cold (``ss_-40c``)
    rising voltage raised to the original campaign's 5.115 V.

    Issue #896: both renders come off ``SyntheticUvloRecord``, whose
    ``rising_v_by_corner`` is that slow/cold override; the passing grid and
    record metadata are the ones the tolerance and target classes render too.
    """

    ANALYSIS = "spec/decision-records/0018-uvlo-comparator-pvt-measurement.md"
    ANALYSIS_LINK = "../../../" + ANALYSIS
    ORIGINAL_RECORD = (
        "sim/uvlo-trip-verification/records/20260826-013053-6299c36.md"
    )
    SLOW_COLD = ("ss", -40.0)
    ORIGINAL_FINDING = (
        ANALYSIS,
        ORIGINAL_RECORD,
        "slow/cold",
        "5.115",
        "false-trip",
        "low-line",
    )

    @staticmethod
    def _corner_row(body: str, corner_id: str) -> list[str]:
        (row,) = [
            line for line in body.splitlines() if line.startswith(f"| `{corner_id}` |")
        ]
        return [cell.strip() for cell in row.strip("|").split("|")]

    def test_uniform_passing_corners_render_15_of_15(self) -> None:
        body, verdicts = self._render()
        self.assertEqual(len(verdicts), 15)
        self.assertEqual({v["overall"] for v in verdicts.values()}, {"PASS"})
        self.assertIn("**15/15 corners PASS**", body)
        self.assertIn(
            "- **Overall: PASS** (15/15 corners pass all three checks)", body
        )

    def test_slow_cold_rising_threshold_fails_that_rows_rising_verdict(self) -> None:
        body, verdicts = self._render({self.SLOW_COLD: 5.115})
        self.assertEqual(
            verdicts[self.SLOW_COLD],
            {"falling": "PASS", "rising": "FAIL", "response": "PASS", "overall": "FAIL"},
        )
        self.assertEqual(sum(v["overall"] == "PASS" for v in verdicts.values()), 14)
        row = self._corner_row(body, "ss_-40c_nosupply")
        self.assertEqual(row[2], "5.1150")
        self.assertEqual(row[5:], ["PASS", "FAIL", "PASS", "FAIL"])
        self.assertIn("**14/15 corners PASS**", body)
        self.assertIn(
            "- **Overall: FAIL** (14/15 corners pass all three checks)", body
        )

    def test_the_original_finding_is_only_cited_as_history(self) -> None:
        for case, rising_v_by_corner in (
            ("all corners pass", None),
            ("slow/cold rising at 5.115 V", {self.SLOW_COLD: 5.115}),
        ):
            with self.subTest(case=case):
                body, _ = self._render(rising_v_by_corner)
                self.assertNotIn("Finding (recorded honestly", body)
                # A real Markdown link whose destination resolves from the
                # records/ directory the report is written into.
                self.assertIn(f"]({self.ANALYSIS_LINK})", body)
                records_dir = pathlib.PurePosixPath(
                    "sim/uvlo-trip-verification/records"
                )
                self.assertEqual(
                    pathlib.PurePosixPath(
                        os.path.normpath(records_dir / self.ANALYSIS_LINK)
                    ),
                    pathlib.PurePosixPath(self.ANALYSIS),
                )
                self.assertIn(self.ORIGINAL_RECORD, body)
                prose = (line for line in body.splitlines() if not line.startswith("|"))
                cited = [
                    line
                    for line in prose
                    if any(token in line for token in self.ORIGINAL_FINDING)
                ]
                for line in cited:
                    self.assertIn("historical", line.lower(), line)


class UvloDecksAndRecordReuseTheHarnessReltol(SyntheticUvloRecord):
    """The UVLO trip decks and their record run and disclose one ``reltol``.

    Issue #736: ``run_uvlo_trip.py`` stages two transient decks per corner
    (hysteresis, response) through ``_run_corner``, which applied the
    harness-wide transient tolerance convention (issue #156) as a re-typed
    ``.options reltol=1e-4``, while ``build_record`` disclosed the same value
    and the ``harness default`` wording as their own literals. The script
    bypasses ``runner.compose_deck`` -- and has no ``tb.json`` deck for
    ``effective_reltol`` to consult -- so a change to
    ``runner.DEFAULT_TRAN_RELTOL`` would have left these measurements on the
    old setting, and updating only the deck would have left the record
    describing a setting that did not run.

    Both places now read ``runner.DEFAULT_TRAN_RELTOL`` and
    ``runner.RELTOL_SOURCE_DEFAULT`` at call time. The equality check is
    against the **newest committed record**, as
    ``UvloRecordProseRendersTheRatifiedTargets`` does: wiring the constants
    up must not reword cited, append-only evidence by so much as a character.

    Issue #896: the record is ``SyntheticUvloRecord``'s, rendered over the
    passing grid the verdict and target classes use; the class had kept its
    own copy of the results and record metadata.

    Issue #907: the decks' option cards are collected as whole lines and
    compared against the one literal the script writes (issue #936) -- no
    card parsing. The first matcher had accepted every line mentioning
    ``reltol``, so a comment documenting the default failed both decks over
    prose; a comment line can never equal the card.
    """

    LINE_PREFIX = "  - Transient tolerance: reltol="
    MOVED_VALUE = "2e-4"
    MOVED_SOURCE = "moved default (test)"

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        # The load above put sim/ on sys.path; stdlib-only like the script.
        from harness import runner as harness_runner

        cls.runner = harness_runner

    @staticmethod
    def _card_count(deck: str, card: str) -> int:
        """How many physical lines of ``deck``, stripped, equal ``card``.

        Nothing is parsed: a card is the line as written, so prose that
        mentions the setting or a different option card is not counted.
        """
        return sum(1 for line in deck.splitlines() if line.strip() == card)

    def _staged_decks(self) -> dict[str, str]:
        """Both decks ``_run_corner`` stages, read before the simulator call."""
        decks: dict[str, str] = {}

        def fake_run_ngspice(work, deck_name, label):
            decks[pathlib.Path(deck_name).stem] = (work / deck_name).read_text(
                encoding="utf-8"
            )
            return ""

        pdk = SimpleNamespace(
            design_include="/pdk/design.ngspice",
            model_lib="/pdk/sm141064.ngspice",
        )
        with mock.patch.object(self.script, "_run_ngspice", fake_run_ngspice):
            dut = _committed_uvlo_dut()
            for tag, deck in (
                ("hysteresis", self.script._hysteresis_deck(dut)),
                ("response", self.script._response_deck(dut)),
            ):
                self.script._run_corner(deck, pdk, "typical", 27.0, tag)
        return decks

    def _tolerance_line(self, body: str) -> str:
        lines = [
            line for line in body.splitlines() if line.startswith(self.LINE_PREFIX)
        ]
        self.assertEqual(len(lines), 1, body)
        return lines[0]

    def _assert_convention(
        self, decks: dict[str, str], body: str, value: str, source: str
    ) -> None:
        """Each deck carries the tolerance card exactly once; the record agrees."""
        card = f".options reltol={value}"
        self.assertEqual(
            {tag: self._card_count(deck, card) for tag, deck in decks.items()},
            {"hysteresis": 1, "response": 1},
        )
        self.assertEqual(
            self._tolerance_line(body),
            f"{self.LINE_PREFIX}{value} ({source}, applied by hand -- see module "
            "docstring)",
        )

    def test_both_decks_and_the_record_carry_the_harness_default(self) -> None:
        body, _ = self._render()
        self._assert_convention(
            self._staged_decks(),
            body,
            self.runner.DEFAULT_TRAN_RELTOL,
            self.runner.RELTOL_SOURCE_DEFAULT,
        )

    def test_the_record_line_matches_the_newest_committed_record(self) -> None:
        record = UvloRecordProseRendersTheRatifiedTargets._newest_record()
        committed = [
            line
            for line in record.read_text().splitlines()
            if line.startswith(self.LINE_PREFIX)
        ]
        body, _ = self._render()
        self.assertEqual(
            committed,
            [self._tolerance_line(body)],
            f"run_uvlo_trip.py no longer renders the transient-tolerance line as "
            f"{record.name} states it. Either the rendering regressed (fix the "
            "f-string -- the committed record is cited, append-only evidence and "
            "does not move), or the harness default itself moved, in which case "
            "the claim must be re-run and the superseding record is what this "
            "pins against.",
        )

    def test_moving_the_canonical_default_moves_decks_and_record(self) -> None:
        with mock.patch.object(
            self.runner, "DEFAULT_TRAN_RELTOL", self.MOVED_VALUE
        ), mock.patch.object(self.runner, "RELTOL_SOURCE_DEFAULT", self.MOVED_SOURCE):
            body, _ = self._render()
            self._assert_convention(
                self._staged_decks(), body, self.MOVED_VALUE, self.MOVED_SOURCE
            )

    def test_the_card_is_counted_as_a_whole_stripped_line(self) -> None:
        """Issue #907/#936: only a line equal to the card counts.

        Prose mentioning ``reltol`` and unrelated option cards neither count
        nor hide a missing or duplicated tolerance card.
        """
        card = ".options reltol=1e-4"
        for case, lines, expected in (
            ("the card alone", [card], 1),
            ("indented card", [f"  {card}  "], 1),
            (
                "a comment documenting the default",
                [card, "* reltol=1e-4 is the default"],
                1,
            ),
            ("the card only in a comment", [f"* {card}"], 0),
            ("an unrelated option card", [card, ".options method=gear"], 1),
            ("a wrong literal", [".options reltol=1e-3"], 0),
            ("an exact duplicate", [card, card], 2),
            ("a second conflicting card", [card, ".options reltol=1e-3"], 1),
            ("a setting sharing its card", [".options abstol=1e-9 reltol=1e-4"], 0),
        ):
            with self.subTest(case=case):
                self.assertEqual(self._card_count("\n".join(lines), card), expected)


class UvloStimulusWaveformsHaveOneDefinition(SyntheticUvloRecord):
    """The standalone UVLO decks and their record state one set of waveforms.

    Issue #975: ``_hysteresis_deck`` typed ``6`` / ``20u`` / ``40u`` into its
    PWL card and ``0V -> 6V over 20us`` into the comment above it, and
    ``build_record`` re-typed the same ramp twice more -- the triangle in its
    extraction-method line and ``0V -> 6V`` in its corner-matrix supply line
    -- so changing the stimulus took a separate prose edit per copy to keep
    the record true. The response edge was already derived from
    ``STEP_EDGE_END_S`` minus ``STEP_EDGE_START_S`` in the deck comment, but
    the record said ``a fast (1ns)`` outright: moving the step endpoint from
    501 ns to 502 ns gave a 2 ns edge in the deck and a record that still said
    1 ns.

    The triangle's peak and per-edge duration are now ``RAMP_PEAK_V`` and
    ``RAMP_EDGE_S``, read by every line that states them, and the record's
    response edge is derived from the same two timestamps as the deck comment.
    What stands today: the default decks are pinned as literals (no committed
    artifact holds a standalone deck), and the record's extraction-method and
    supply lines render byte for byte as the newest committed record -- today
    ``20260826-013053-6299c36.md``, its lines 5 and 10 -- states them. The
    behavioural half is what those bytes cannot show: each of the four
    stimulus settings is changed on the runner and both decks and the record
    are rendered again. Every phrase stating that setting's figure moves, and
    nothing else in the three renderings does.

    Issue #993: the response hold's end is not a setting of the runner's.
    ``_response_deck`` typed ``2000e-9`` a second time beside the shared
    ``tran`` stop, so the two ``2000 ns`` agreed only because nobody had yet
    edited one. The endpoint is ``harness/uvlo_transient.py``'s
    ``RESPONSE_STOP_S`` now -- the number that module also formats into
    ``tran`` arguments -- and ``_phrases`` reads it from there. The edit
    of that stop, with the ``tran`` line and the response request that move
    with it, is ``UvloTransientArgumentsHaveOneDefinition``'s; the four
    settings here stay the runner's own.

    Issue #1006: the hysteresis deck's ``tran`` line is the shared
    formatter's -- ``uvlo_transient.trip_tran_args`` given the triangle's
    end -- so its stop is the shared stop (``TRIP_STOP_S``) or the ramp's
    end, whichever is later, and ``_phrases`` reads the shared step and stop
    for that line. A ramp ending before, at and after the stop is read off
    the deck at the committed step and stop and at an edited pair.
    """

    EXTRACTION_PREFIX = "- **Extraction method**: "
    SUPPLY_PREFIX = "  - Supply: "
    COMMITTED_STIMULI = {
        "hysteresis": (
            "* Triangle-wave VDD_DRV ramp: 0V -> 6V over 20us, then back to 0V\n"
            "* over another 20us -- quasi-static relative to the comparator's own\n"
            "* bandwidth (see module docstring for why a transient ramp, not a\n"
            "* .dc sweep).\n"
            "vsup VDD_DRV 0 pwl(0 0 20u 6 40u 0)\n"
        ),
        "response": (
            "* Fast VDD_DRV step: 6.0V (released at every measured\n"
            "* corner) held until 500ns, then a 1ns edge down to\n"
            "* 1.8V (locked out at every measured corner) -- decision\n"
            "* record 0001 Decision 5's <500ns response-time target.\n"
            "vsup VDD_DRV 0 pwl(0 6 5e-07 6 5.01e-07 1.8 2e-06 1.8)\n"
        ),
    }
    SETTINGS = ("RAMP_PEAK_V", "RAMP_EDGE_S", "STEP_EDGE_START_S", "STEP_EDGE_END_S")

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.transient = _load_harness_uvlo_transient()

    @staticmethod
    def _line(text: str, prefix: str) -> str:
        """The one line of ``text`` that starts with ``prefix``."""
        (line,) = [line for line in text.splitlines() if line.startswith(prefix)]
        return line

    def test_default_decks_keep_their_stimulus_bytes(self) -> None:
        """The comment and ``vsup`` card each deck stages at the default settings."""
        sites = self._sites()
        for tag, stimulus in self.COMMITTED_STIMULI.items():
            with self.subTest(deck=tag):
                deck = sites[f"{tag} deck"]
                self.assertEqual(
                    deck[: len(stimulus)],
                    stimulus,
                    f"the default {tag} deck no longer opens with the stimulus it has "
                    "always staged; rendering the waveform from settings must leave "
                    "the deck as it was at those settings",
                )

    def test_the_record_lines_match_the_newest_committed_record(self) -> None:
        record = UvloRecordProseRendersTheRatifiedTargets._newest_record()
        committed = record.read_text()
        body, _ = self._render()
        for prefix in (self.EXTRACTION_PREFIX, self.SUPPLY_PREFIX):
            with self.subTest(line=prefix.strip()):
                self.assertEqual(
                    self._line(body, prefix),
                    self._line(committed, prefix),
                    f"run_uvlo_trip.py no longer renders this line as {record.name} "
                    "states it. Either the rendering regressed (fix the f-string -- "
                    "the committed record is cited, append-only evidence and does not "
                    "move), or the stimulus itself moved, in which case the claim must "
                    "be re-run and the superseding record is what this pins against.",
                )

    def _phrases(self, **settings) -> dict[str, tuple[str, ...]]:
        """Every phrase in the three renderings that states a waveform figure,
        rendered at ``settings`` -- the runner's four stimulus constants, with
        the shared trip step and stop and the response stop as committed."""
        peak, edge_s, start_s, end_s = (settings[name] for name in self.SETTINGS)
        edge_us = edge_s * 1e6
        edge_ns = (end_s - start_s) * 1e9
        high = self.script.STEP_HIGH_V
        low = self.script.STEP_LOW_V
        stop = self.transient.RESPONSE_STOP_S
        step_ns = self.transient.TRIP_STEP_S * 1e9
        window_us = self.transient.TRIP_STOP_S * 1e6
        return {
            "hysteresis deck": (
                f"* Triangle-wave VDD_DRV ramp: 0V -> {peak:g}V over {edge_us:g}us, "
                f"then back to 0V\n* over another {edge_us:g}us -- quasi-static",
                f"vsup VDD_DRV 0 pwl(0 0 {edge_us:g}u {peak:g} {2 * edge_us:g}u 0)\n",
                f"tran {step_ns:g}n {max(window_us, 2 * edge_us):g}u\n",
            ),
            "response deck": (
                f"* corner) held until {start_s * 1e9:g}ns, then a {edge_ns:g}ns edge "
                "down to\n",
                f"vsup VDD_DRV 0 pwl(0 {high:g} {start_s:g} {high:g} {end_s:g} "
                f"{low:g} {stop:g} {low:g})\n",
            ),
            "record": (
                f"ramp of VDD_DRV (0V -> {peak:g}V over {edge_us:g}us, then back to "
                f"0V over another {edge_us:g}us;",
                f"** (0V -> {peak:g}V internal transient ramp per corner point)",
                f"V -> {low:g}V at {start_s * 1e9:g}ns)",
                f"a fast ({edge_ns:g}ns) VDD_DRV step",
            ),
        }

    def test_editing_a_stimulus_setting_moves_every_line_that_states_it(self) -> None:
        s = self.script
        defaults = {name: getattr(s, name) for name in self.SETTINGS}
        moved = {
            "RAMP_PEAK_V": defaults["RAMP_PEAK_V"] + 1.0,
            "RAMP_EDGE_S": defaults["RAMP_EDGE_S"] * 1.5,
            "STEP_EDGE_START_S": defaults["STEP_EDGE_START_S"] - 1e-9,
            "STEP_EDGE_END_S": defaults["STEP_EDGE_END_S"] + 1e-9,
        }
        committed = self._sites()
        committed_phrases = self._phrases(**defaults)
        for name, value in moved.items():
            with self.subTest(setting=name, patched=value):
                moved_phrases = self._phrases(**{**defaults, name: value})
                self.assertNotEqual(moved_phrases, committed_phrases)
                with mock.patch.object(s, name, value):
                    rendered = self._sites()
                for site, committed_site in committed.items():
                    expected = committed_site
                    for old, new in zip(committed_phrases[site], moved_phrases[site]):
                        self.assertEqual(
                            committed_site.count(old), 1, f"{site}: {old!r}"
                        )
                        expected = expected.replace(old, new)
                    self.assertEqual(
                        rendered[site],
                        expected,
                        f"editing {name} did not move every phrase stating it in the "
                        f"{site}, and nothing else",
                    )

    def test_ramp_extends_only_the_shared_stop_it_outlasts(self) -> None:
        """Issue #1006: the runner hands the shared formatter its triangle's
        end, and the formatter keeps the shared stop for a ramp ending before
        it or at it and moves the stop alone for one that outlasts it -- at
        the committed 10 ns / 40 us, and with the shared step and stop edited
        to 12 ns / 50 us."""
        for step_s, stop_s, cases in (
            (10e-9, 40e-6, ((10e-6, "10n 40u"), (20e-6, "10n 40u"), (30e-6, "10n 60u"))),
            (
                12e-9,
                50e-6,
                ((15e-6, "12n 50u"), (20e-6, "12n 50u"), (25e-6, "12n 50u"), (30e-6, "12n 60u")),
            ),
        ):
            with mock.patch.multiple(self.transient, TRIP_STEP_S=step_s, TRIP_STOP_S=stop_s):
                for edge_s, expected in cases:
                    with self.subTest(step_s=step_s, stop_s=stop_s, edge_s=edge_s):
                        with mock.patch.object(self.script, "RAMP_EDGE_S", edge_s):
                            deck = self.script._hysteresis_deck(_committed_uvlo_dut())
                            self.assertEqual(self._line(deck, "tran "), f"tran {expected}")


class UvloOutLoadHasOneDefinition(SyntheticUvloRecord):
    """The standalone UVLO decks and their record state one OUT load.

    Issue #1026: ``_deck`` typed ``100k`` / ``6f`` into its ``rpu`` and
    ``cload`` cards while ``build_record`` typed both again into the
    extraction-method line -- ``a weak (100k) pull-up plus a small (6fF)
    load capacitance`` -- so editing the deck moved the load the run used and
    left the append-only record describing the old one: the reporting
    problem #975 fixed for the supply waveform, at the OUT boundary
    condition.

    Both values are now ``OUT_PULLUP`` / ``OUT_LOAD_CAP``, spelled as their
    cards state them and read by the deck and the record alike. What stands:
    the boundary-condition block each deck stages -- its comment and the two
    cards in order -- is pinned as a literal, once and directly before the
    DUT, in both decks (no committed artifact holds a standalone deck), and
    the record's extraction-method line renders byte for byte as the newest
    committed record states it -- the comparison
    ``UvloStimulusWaveformsHaveOneDefinition`` already makes for that line.
    The behavioural half is what those bytes cannot show: each value is
    changed on the runner and both decks and the record are rendered again.
    The card stating it moves in each deck and the phrase stating it in the
    record -- the other value's card and phrase stay -- and nothing else in
    the three renderings does.

    Issue #1080: each default deck's layout -- the load block, the DUT once
    and the ``.control`` block, contiguous in that order -- is read off one
    rendering of that deck, against the whole load-block literal. The
    placement half used to be ``UvloDecksAreRenderedFromOneDutRead``'s own
    test, which re-typed the ``cload`` card, so a changed capacitance was
    two expectation edits.
    """

    LOAD_BLOCK = (
        "* Minimal OUT boundary condition (see testbench/uvlo_trip_tb.spice's\n"
        "* header for why): a weak attempt to hold OUT high, plus a small\n"
        "* gate-load-scale capacitance.\n"
        "rpu VDD_DRV OUT 100k\n"
        "cload OUT GND_DRV 6f\n"
    )
    # Per setting: the phrase stating it in each deck and in the record, as
    # the template its value fills.
    PHRASES = {
        "OUT_PULLUP": {"deck": "rpu VDD_DRV OUT {}\n", "record": "with a weak ({}) pull-up"},
        "OUT_LOAD_CAP": {"deck": "cload OUT GND_DRV {}\n", "record": "a small ({}F) load "},
    }
    MOVED = {"OUT_PULLUP": "120k", "OUT_LOAD_CAP": "8f"}

    def test_default_decks_stage_the_load_block_then_the_dut_then_the_control_block(self) -> None:
        """The comment and the two cards, in order, once each and directly
        before the DUT; the DUT once, directly before the ``.control`` block."""
        dut = _committed_uvlo_dut()
        for tag, deck in (
            ("hysteresis", self.script._hysteresis_deck(dut)),
            ("response", self.script._response_deck(dut)),
        ):
            with self.subTest(deck=tag):
                self.assertEqual(deck.count(self.LOAD_BLOCK), 1, deck)
                self.assertEqual(deck.count(dut), 1, deck)
                self.assertEqual(
                    deck.count(self.LOAD_BLOCK + dut + "\n.control\n"),
                    1,
                    "the OUT boundary condition, the DUT and the .control block "
                    "no longer sit contiguous, in that order",
                )

    def _phrases(self, setting: str, value: str) -> dict[str, str]:
        """The phrase in each rendering that states ``setting`` at ``value``."""
        templates = self.PHRASES[setting]
        return {
            "hysteresis deck": templates["deck"].format(value),
            "response deck": templates["deck"].format(value),
            "record": templates["record"].format(value),
        }

    def test_editing_a_load_value_moves_its_cards_and_its_record_phrase(self) -> None:
        s = self.script
        committed = self._sites()
        for setting, value in self.MOVED.items():
            with self.subTest(setting=setting, patched=value):
                old = self._phrases(setting, getattr(s, setting))
                new = self._phrases(setting, value)
                self.assertNotEqual(old, new)
                with mock.patch.object(s, setting, value):
                    rendered = self._sites()
                for site, committed_site in committed.items():
                    self.assertEqual(committed_site.count(old[site]), 1, f"{site}: {old[site]!r}")
                    self.assertEqual(
                        rendered[site],
                        committed_site.replace(old[site], new[site]),
                        f"editing {setting} did not move exactly the phrase stating it in "
                        f"the {site}, and nothing else",
                    )


class UvloDecksAreRenderedFromOneDutRead(unittest.TestCase):
    """The standalone UVLO decks are rendered from a DUT text handed to them.

    Issue #983: ``_deck`` read ``design/netlist/uvlo.spice`` itself, so every
    render was a fresh read of the live file -- once per leg, 30 times a
    sweep -- and the campaign copied the same live file into the record's
    snapshot after the grid. ``_deck`` now splices the ``dut`` text it is
    given, and ``main`` captures that text once, before the first corner.

    What stands: ``_dut_text`` of the committed netlist's bytes is exactly
    what ``Path.read_text`` made of them, so the body each deck renders for
    the committed DUT is byte for byte the one the per-leg reads staged --
    for CRLF and CR line endings too -- and a deck's whole dependence on the
    DUT is that splice, so rendering from another DUT moves exactly it and
    nothing else. The DUT's place in the deck -- once, between the OUT
    boundary condition and the ``.control`` block -- is
    ``UvloOutLoadHasOneDefinition``'s layout check (issue #1080). The
    sweep-level consequence -- an edit after the first leg reaching neither
    a deck nor the snapshot -- is ``UvloRunnerFreezesOneDutTests`` in
    ``test_harness_campaign.py``.
    """

    @classmethod
    def setUpClass(cls) -> None:
        cls.script = _load_run_uvlo_trip()
        cls.dut = _committed_uvlo_dut()

    def test_dut_text_is_what_read_text_made_of_the_same_bytes(self) -> None:
        self.assertEqual(self.script._dut_text(self.script.DUT.read_bytes()), self.dut)
        for raw in (
            b"* crlf\n.subckt a\r\nr1 1 0 1k\r\n.ends a\r\n",
            b"* lone cr\n.subckt a\r\nr1 1 0 1k\rends a\n",
            b"* nothing to normalize\n.subckt a\n.ends a\n",
        ):
            with self.subTest(raw=raw), tempfile.TemporaryDirectory() as tmp:
                path = pathlib.Path(tmp) / "uvlo.spice"
                path.write_bytes(raw)
                self.assertNotIn("\r", self.script._dut_text(raw))
                self.assertEqual(
                    self.script._dut_text(raw), path.read_text(encoding="utf-8")
                )

    def test_the_dut_splice_is_a_deck_s_only_dependence_on_the_dut(self) -> None:
        """Rendering from another DUT moves exactly the splice: the committed
        file on disk is not consulted for either rendering."""
        other = ".subckt scratch_uvlo_for_test\n.ends scratch_uvlo_for_test\n"
        self.assertNotIn(other, self.dut)
        for tag, render in (
            ("hysteresis", self.script._hysteresis_deck),
            ("response", self.script._response_deck),
        ):
            with self.subTest(deck=tag):
                committed = render(self.dut)
                self.assertEqual(committed.count(self.dut), 1)
                self.assertEqual(render(other), committed.replace(self.dut, other))


class UvloPrintOrderIsSharedWithTheLogParser(unittest.TestCase):
    """The standalone UVLO decks' ``print`` blocks and their parser share one
    definition of each block's vectors.

    Issue #1015: ``_hysteresis_deck`` and ``_response_deck`` typed their three
    ``print`` commands by hand while ``extract_hysteresis`` and
    ``extract_response`` repeated the same three orders as whole
    ``_merged_series`` lookup keys and then took the voltages they needed out
    of each row by position (``r[1]``, ``r[3]``). Reordering a block for
    diagnostics therefore took a matching lookup-key and index edit, and a
    missed one reached the standalone campaign as a ``KeyError`` when it
    extracted the live corner output.

    Each block's vectors are now one tuple -- ``HYSTERESIS_RAMP_VECTORS``,
    ``HYSTERESIS_STATE_VECTORS``, ``RESPONSE_VECTORS`` -- and the deck renders
    its command from it while the parser derives the lookup header from the
    same tuple (ngspice's leading ``time`` column, then the vectors lowercased)
    and reads the columns it needs by name through ``script_helpers.column``.

    What stands: the default decks still stage the print bytes they always
    did, and the committed evidence still parses -- across the fifteen
    committed corner logs the ``Index`` headers are exactly the three the
    tuples derive, and re-extracting each paginated log reproduces its row of
    the newest committed record's table (today ``20260826-013053-6299c36.md``).
    The behavioural half is what those bytes cannot show: with each tuple
    reversed, each deck's print commands move and nothing else in the deck
    does, and a log printed in the new order -- refused with a ``KeyError``
    at the committed order -- measures exactly what the committed log does.
    """

    PRINTS = {
        "hysteresis": (
            "print v(VDD_DRV) v(ndiv) v(nref)\n"
            "print v(lockout) v(uvlo_ok) v(OUT)\n"
        ),
        "response": "print v(VDD_DRV) v(lockout) v(OUT)\n",
    }
    REVERSED_PRINTS = {
        "hysteresis": (
            "print v(nref) v(ndiv) v(VDD_DRV)\n"
            "print v(OUT) v(uvlo_ok) v(lockout)\n"
        ),
        "response": "print v(OUT) v(lockout) v(VDD_DRV)\n",
    }
    BLOCKS = ("HYSTERESIS_RAMP_VECTORS", "HYSTERESIS_STATE_VECTORS", "RESPONSE_VECTORS")

    @classmethod
    def setUpClass(cls) -> None:
        cls.script = _load_run_uvlo_trip()
        cls.dut = _committed_uvlo_dut()

    def _decks(self) -> dict[str, str]:
        return {
            "hysteresis": self.script._hysteresis_deck(self.dut),
            "response": self.script._response_deck(self.dut),
        }

    @staticmethod
    def _legs(text: str) -> tuple[str, str]:
        """A corner log split into the two legs ``_run_point`` concatenated."""
        hysteresis, _, response = text.partition("\n\n==== response-time (step) deck ====\n")
        return hysteresis.removeprefix("==== hysteresis (triangle-wave) deck ====\n"), response

    @staticmethod
    def _committed_table(record: pathlib.Path) -> dict[str, list[str]]:
        """The record's per-corner table rows: corner id -> its cells."""
        table = {}
        for line in record.read_text().splitlines():
            cells = [cell.strip() for cell in line.split("|")[1:-1]]
            if cells and cells[0].startswith("`") and cells[0].endswith("`"):
                table[cells[0].strip("`")] = cells[1:]
        return table

    def _reprinted(self, log: str, *blocks: tuple[str, ...]) -> str:
        """``log`` as ngspice prints it once each of its tables' ``print``
        commands lists its block's vectors in that order: ``time`` stays the
        leading column, the rest follow the block. A block must name the
        table's own vectors, or the log is not that block's output."""
        out: list[str] = []
        pending = iter(blocks)
        order: list[int] | None = None
        for line in log.splitlines():
            parts = line.split()
            if parts[:1] == ["Index"]:
                header = parts[1:]
                want = ("time", *(f"v({name.lower()})" for name in next(pending)))
                self.assertEqual(sorted(want), sorted(header))
                order = [header.index(name) for name in want]
                out.append("Index   " + "   ".join(want))
            elif order is not None and parts and parts[0].isdigit():
                values = parts[1:]
                out.append(parts[0] + "\t" + "\t".join(values[i] for i in order))
            else:
                out.append(line)
        return "\n".join(out) + "\n"

    def test_default_decks_keep_their_print_bytes(self) -> None:
        """Each deck still closes its control block with the commands it has
        always staged -- diagnostic vectors (``ndiv``, ``nref``, ``uvlo_ok``)
        and the committed spellings included."""
        for tag, deck in self._decks().items():
            with self.subTest(deck=tag):
                tail = self.PRINTS[tag] + "quit\n.endc\n"
                self.assertTrue(deck.endswith(tail), deck[-len(tail) :])

    def test_the_committed_corner_logs_parse_to_the_committed_record(self) -> None:
        """The tuples derive the committed logs' headers, and each committed
        log -- its tables paginated into repeated-header chunks -- still
        extracts the row its record states."""
        record = UvloRecordProseRendersTheRatifiedTargets._newest_record()
        table = self._committed_table(record)
        logs = _tracked_files(UVLO_RECORDS.parent / "corners" / record.stem, ".log")
        self.assertEqual([log.stem for log in logs], sorted(table))
        headers = set()
        for log in logs:
            with self.subTest(corner=log.stem):
                text = log.read_text()
                headers.update(
                    tuple(line.split()[1:])
                    for line in text.splitlines()
                    if line.startswith("Index")
                )
                hysteresis, response = self._legs(text)
                trips = self.script.extract_hysteresis(hysteresis)
                delay = self.script.extract_response(response, trips["falling_v"])["response_s"]
                self.assertEqual(
                    [
                        self.script.fixed(trips["falling_v"]),
                        self.script.fixed(trips["rising_v"]),
                        self.script.fixed(trips["hysteresis_v"]),
                        self.script.fixed(None if delay is None else delay * 1e9, 1),
                    ],
                    table[log.stem][:4],
                )
        self.assertEqual(
            headers,
            {self.script._table_header(getattr(self.script, name)) for name in self.BLOCKS},
        )

    def test_hysteresis_extraction_still_requires_matching_time_axes(self) -> None:
        """The check between the two hysteresis blocks reads each block's own
        ``time`` column: a state table one sample short is still refused."""
        lines = UvloMeasurementLevelsHaveOneDefinition._hysteresis_log().splitlines()
        del lines[-1]
        with self.assertRaisesRegex(RuntimeError, "mismatched time axes"):
            self.script.extract_hysteresis("\n".join(lines) + "\n")

    def test_reversing_a_block_moves_its_print_commands_and_its_parser_together(self) -> None:
        """One edit per block: the deck's print commands and the parser's
        lookup follow the tuple, nothing else in the deck moves, and a log
        printed in the new order measures what the committed order does."""
        levels = UvloMeasurementLevelsHaveOneDefinition
        out_low = _load_harness_uvlo_levels().OUT_LOW_V
        log, resp_log = levels._hysteresis_log(), levels._response_log()
        committed = self.script.extract_hysteresis(log)
        committed_resp = self.script.extract_response(resp_log, committed["falling_v"])
        reversed_blocks = {
            name: tuple(reversed(getattr(self.script, name))) for name in self.BLOCKS
        }
        moved_log = self._reprinted(
            log,
            reversed_blocks["HYSTERESIS_RAMP_VECTORS"],
            reversed_blocks["HYSTERESIS_STATE_VECTORS"],
        )
        moved_resp_log = self._reprinted(resp_log, reversed_blocks["RESPONSE_VECTORS"])
        # The reordered output is a different table at the committed order.
        with self.assertRaises(KeyError):
            self.script.extract_hysteresis(moved_log)
        with self.assertRaises(KeyError):
            self.script.extract_response(moved_resp_log, committed["falling_v"])

        committed_decks = self._decks()
        with mock.patch.multiple(self.script, **reversed_blocks):
            for tag, deck in self._decks().items():
                with self.subTest(deck=tag):
                    self.assertEqual(committed_decks[tag].count(self.PRINTS[tag]), 1)
                    self.assertEqual(
                        deck,
                        committed_decks[tag].replace(
                            self.PRINTS[tag], self.REVERSED_PRINTS[tag]
                        ),
                    )
            moved = self.script.extract_hysteresis(moved_log)
            moved_resp = self.script.extract_response(moved_resp_log, moved["falling_v"])

        self.assertEqual(moved, committed)
        self.assertEqual(moved_resp, committed_resp)
        self.assertAlmostEqual(
            moved_resp["response_s"] * 1e9,
            levels._expected_response_ns(moved["falling_v"], out_low),
            places=6,
        )


class PostlayoutDriveRequestsMatchTheirManifests(unittest.TestCase):
    """The post-layout drive requests carry their tb.json checks (issue #560).

    Every applicable min and max of each facet's ``testbench/tb.json`` must
    appear as a request limit at the tier-appropriate bound, the 45 nominal
    and 15 stretch PVT points must be covered exactly once with the 6 V
    stretch rows in their own request, and each request must name the body of
    the DUT variant it grades. The bound policy is un-sharded on purpose: the
    post-layout manifests carry no DR-0016 / DR-0020 exception, so the
    stretch sink bound is 1 A even at ss/sf 125 C -- pinned here the same way
    the PEX test above pins the schematic policy.

    The with-UVLO facet's three 200 ns probes are checked here too, off the
    committed requests alone (#1157): each of its four requests carries the
    plain drive request's rows, for the same tier and DUT variant, then the
    probes in request order, each graded by the with-UVLO manifest and
    carrying its limits.
    """

    def _request(self, facet, tier, suffix=""):
        return json.loads(
            (SIM / facet / "klt" / f"request-{tier}{suffix}.json").read_text()
        )

    def test_check_keys_and_effective_limits_match_tbjson(self) -> None:
        for facet, n_checks in POSTLAYOUT_DRIVE_FACETS:
            with self.subTest(facet=facet):
                tb = json.loads(
                    (SIM / facet / "testbench" / "tb.json").read_text()
                )
                self.assertEqual(
                    len(tb["checks"]),
                    n_checks,
                    f"{facet}: tb.json check count moved; re-derive the "
                    "request measurement set from the manifest",
                )
                for tier in ("nominal", "stretch"):
                    for suffix in ("", "-rc"):
                        req = self._request(facet, tier, suffix)
                        limits = {
                            m["name"]: m.get("limits")
                            for m in req["measurements"]
                        }
                        self.assertEqual(
                            set(limits),
                            set(tb["checks"]) | {"vin_max_v", "vin_min_v"},
                            f"{facet} request-{tier}{suffix}: measurement "
                            "set must be the manifest checks plus the two "
                            "ungraded vin columns",
                        )
                        for key, check in tb["checks"].items():
                            override = (
                                (check.get("stretch") or {})
                                if tier == "stretch"
                                else {}
                            )
                            expected = {
                                k: v
                                for k, v in {**check, **override}.items()
                                if k in ("min", "max") and v is not None
                            }
                            self.assertEqual(
                                limits[key],
                                expected or None,
                                f"{facet} request-{tier}{suffix} {key}: "
                                "effective bound must equal the tb.json "
                                f"{tier} tier",
                            )

    def test_corner_axes_partition_the_60_point_grid_exactly_once(self) -> None:
        for facet, _ in POSTLAYOUT_DRIVE_FACETS:
            with self.subTest(facet=facet):
                for suffix in ("", "-rc"):
                    nominal = self._request(facet, "nominal", suffix)
                    stretch = self._request(facet, "stretch", suffix)
                    for req, vlogic, vdrv in (
                        (nominal, [2.97, 3.3, 3.63], [4.5, 5.0, 5.5]),
                        (stretch, [3.3], [6.0]),
                    ):
                        self.assertEqual(
                            [p["name"] for p in req["corners"]["process"]],
                            ["tt", "ff", "ss", "fs", "sf"],
                        )
                        self.assertEqual(
                            req["corners"]["temperature_c"],
                            [-40.0, 27.0, 125.0],
                        )
                        # the harness's tied two-rail grid: same index count
                        # on both rails (swept together, never cross-producted)
                        self.assertEqual(
                            req["corners"]["supply_v"],
                            {"vsup_logic": vlogic, "vsup_drv": vdrv},
                        )
                        self.assertEqual(len(vlogic), len(vdrv))
                    n_points = (
                        len(nominal["corners"]["process"])
                        * len(nominal["corners"]["temperature_c"])
                        * len(nominal["corners"]["supply_v"]["vsup_logic"])
                    )
                    s_points = (
                        len(stretch["corners"]["process"])
                        * len(stretch["corners"]["temperature_c"])
                        * len(stretch["corners"]["supply_v"]["vsup_logic"])
                    )
                    self.assertEqual(n_points, 45)
                    self.assertEqual(s_points, 15)
                    # un-sharded policy: no DR-0016 exception -- 1 A sink
                    # minimum at every stretch corner, ss/sf 125 C included.
                    sink = {
                        m["name"]: m.get("limits")
                        for m in stretch["measurements"]
                    }["ipeak_sink_a"]
                    self.assertEqual(sink, {"min": 1.0})
                    source = {
                        m["name"]: m.get("limits")
                        for m in nominal["measurements"]
                    }["ipeak_source_a"]
                    self.assertEqual(source, {"min": 0.5})

    def test_each_request_names_its_duts_body(self) -> None:
        for facet, _ in POSTLAYOUT_DRIVE_FACETS:
            for tier in ("nominal", "stretch"):
                self.assertEqual(
                    self._request(facet, tier)["netlist"], "body.spice"
                )
                self.assertEqual(
                    self._request(facet, tier, "-rc")["netlist"],
                    "body-rc.spice",
                )

    def test_uvlo_facet_keeps_the_three_200ns_probes_flat_named(self) -> None:
        """Each with-UVLO request is the plain drive request's rows, in its
        order, then the three probes in request order (#1157).

        Each probe is the with-UVLO manifest's own 200 ns FIND command,
        graded by that manifest and carrying its limits; the plain drive's
        manifest carries no probe, so its four requests carry none."""
        facet = "gate-driver-core-drive-with-uvlo-postlayout"
        drive = "gate-driver-core-drive-postlayout"
        probes = (
            ("uvlo_lockout_at_in_high", "x3_lockout"),
            ("uvlo_vout_at_in_high_v", "OUT"),
            ("uvlo_vdrv_at_in_high_v", "VDD_DRV"),
        )
        checks = json.loads(
            (SIM / facet / "testbench" / "tb.json").read_text()
        )["checks"]
        for tier in ("nominal", "stretch"):
            for suffix in ("", "-rc"):
                req = self._request(facet, tier, suffix)
                where = f"{facet} request-{tier}{suffix}"
                rows = {m["name"]: m for m in req["measurements"]}
                forms = {
                    name: m.get("spice", "") + m.get("expr", "")
                    for name, m in rows.items()
                }
                for name, node in probes:
                    self.assertIn(
                        f"FIND v({node}) AT=200n",
                        forms[name],
                        f"{where}: {name} must stay a 200 ns FIND probe "
                        "(crossing-free, so it returns a value at a "
                        "UVLO-locked corner)",
                    )
                    self.assertIn(
                        name,
                        checks,
                        f"{where}: {name} must be graded by the "
                        "with-UVLO manifest",
                    )
                    self.assertIn(
                        "limits",
                        rows[name],
                        f"{where}: {name} must carry the manifest's bounds",
                    )
                # the flat extracted taper-node names, not the schematic's
                # dotted hierarchy
                self.assertIn("v(x2_n1)", forms["n1_max_v"])
                base = [
                    m["name"]
                    for m in self._request(drive, tier, suffix)["measurements"]
                ]
                self.assertFalse(
                    [name for name in base if name.startswith("uvlo_")],
                    f"{drive} request-{tier}{suffix}: the drive facet's "
                    "manifest carries no uvlo probes",
                )
                self.assertEqual(
                    [m["name"] for m in req["measurements"]],
                    base + [name for name, _ in probes],
                    f"{where}: the probes must follow the plain drive's rows "
                    "in request order (lockout, OUT, VDD_DRV)",
                )


class DriveTransientEdit:
    """The drive manifests' transient edit (#761), one definition for the
    classes that apply it.

    ``COMMITTED`` is the one ``tran`` line the three drive manifests carry
    and ``MOVED`` the ``analysis`` their requests hold once ``_lengthen``
    has swapped it, through ``_restated`` -- ``EditedManifestSandbox``'s,
    which every class standing here stands on too -- a restatement that
    insists on finding that line exactly once: the sweep's stop time,
    700 ns -> 800 ns. ``SCHEMATIC``, ``DRIVE``, ``UVLO`` and ``GENERATORS``
    name the three drive facets and, for each, the generators that read its
    manifest into a request, so the classes that launch or restate them
    cannot disagree about which CLI reads which manifest.
    ``GeneratorsRejectMalformedTransientCommands`` (#938) reads ``COMMITTED``
    and ``GENERATORS`` off here for the drive manifests it restates. Since
    #942 ``PostlayoutDriveGeneratorsReadTheirManifests`` applies the same
    lengthening in its single-facet run, beside the #686 taper-bound edit;
    that class preceded the #761 class in this file, so it could not borrow
    the edit by aliasing the later class's attributes, which
    ``DriveRequestsFollowTheManifestUvloProbes`` did until #946 stood it
    here as well. The facet names were that #761 class's,
    ``DriveRequestsFollowTheManifestTransientCommand``, until #956 retired
    the class: its one test called the two builders in process under a
    patched ``transient_analysis`` and read their call list, where the #784
    class's combined run now wraps the parser in its sandbox and reads its
    mark off all 17 emitted requests. A fixture, not a test: no ``test_*``
    method is defined here.
    """

    COMMITTED = "tran 0.1n 700n"
    MOVED = {"kind": "tran", "args": "0.1n 800n"}
    SCHEMATIC = "gate-driver-core-drive-with-uvlo"
    DRIVE = "gate-driver-core-drive-postlayout"
    UVLO = "gate-driver-core-drive-with-uvlo-postlayout"
    #: Each facet's generators, relative to sim/: the builders that read the
    #: facet's manifest into a request.
    GENERATORS = {
        SCHEMATIC: (
            "gate-driver-core-drive-with-uvlo/klt/gen_requests.py",
            "gate-driver-core-drive-with-uvlo/klt/pex/gen_pex_requests.py",
        ),
        DRIVE: ("gate-driver-core-drive-postlayout/klt/gen_requests.py",),
        UVLO: ("gate-driver-core-drive-with-uvlo-postlayout/klt/gen_requests.py",),
    }

    def _lengthen(self, tb) -> None:
        """The edit: the sweep's stop time, 700 ns -> 800 ns."""
        self._restated(tb, self.COMMITTED, ["tran 0.1n 800n"])


class PostlayoutDriveGeneratorsReadTheirManifests(
    DriveTransientEdit, EditedManifestSandbox
):
    """A manifest edit alone moves the post-layout drive requests (issue #686).

    ``PostlayoutDriveRequestsMatchTheirManifests`` compares the committed
    requests with the committed manifests -- an equality check on two
    finished artefacts. Before #686 both generators re-typed every bound in
    Python (the shared builder's delay and peak-current arguments, the
    taper-node and probe ``limits`` literals), so tightening a bound in
    ``tb.json`` and regenerating reproduced all eight files byte-for-byte
    with the old bound, and that comparison was the only thing that could
    see the discrepancy -- regenerating alone could not reconcile it. The
    bounds are now read from each bench's own ``testbench/tb.json`` at
    generate time, so these tests edit a sandbox manifest, regenerate, and
    read the bound back off the regenerated request.

    Since #942 the single-facet test also applies the #761 class's
    lengthening to the same sandbox manifest -- the class stands on
    ``DriveTransientEdit`` -- and reads each with-uvlo request's
    ``analysis`` back beside its bounds, so one sandbox and two generator
    runs carry both edits' isolation checks: the #925 run edits all three
    manifests alike and cannot tell a facet's own command from a writer's.

    Since #1020 the class reads the requests' voltage extrema back to the
    same manifests' ``measure`` map. The builder had typed all 16 nodes out
    in Python while each facet's manifest carried the same waveforms as the
    ``measure`` definitions the local harness evaluates, so a manifest that
    corrected a probe left the fleet tier measuring the old node under the
    same measurement name and bound. Three of one facet's operands are
    re-pointed in the sandbox, the three expressions read back off that
    facet's four requests with everything else held to the committed
    document and the sibling facet's four held to their committed bytes; a
    respelled expression is read back in the requests' spelling; and a
    missing, wrong-reduction or unsupported expression must stop either
    CLI before it writes.

    Issue #1155. Each sandbox stages the generators its case launches,
    through ``_sandbox``'s ``scripts``: both facets' in the taper-bound and
    transient edit and in the two re-pointed-measure runs, which regenerate
    each facet once and hold the sibling's four requests to their committed
    bytes, and the edited facet's alone in the single-facet bound and
    expression cases, the 18 untranslatable-expression refusals included.
    Until then each of the 30 mirrored all seven generators -- 210 copies
    for the 33 launches -- and an unavailable UVLO startup script failed 29
    of them at setup, before any post-layout CLI ran.
    """

    DRIVE = "gate-driver-core-drive-postlayout"
    UVLO = "gate-driver-core-drive-with-uvlo-postlayout"
    GENERATORS = {
        DRIVE: f"{DRIVE}/klt/gen_requests.py",
        UVLO: f"{UVLO}/klt/gen_requests.py",
    }
    TIERS = ("nominal", "stretch")
    SUFFIXES = ("", "-rc")
    #: Issue #1020's edit, per row: the ``measure`` expression the sandbox
    #: manifest is re-pointed to, then the expression its request must carry
    #: -- the first taper node's maximum and minimum at the second taper
    #: node, and the report-only IN maximum at OUT, reductions kept. Typed
    #: out on purpose, so the expectation is read neither off the manifest
    #: under test nor off the generator.
    REPOINTED = {
        "n1_max_v": ("maximum(v(x2_n2))", "vecmax(v(x2_n2))"),
        "n1_min_v": ("minimum(v(x2_n2))", "vecmin(v(x2_n2))"),
        "vin_max_v": ("maximum(v(OUT))", "vecmax(v(OUT))"),
    }

    def _request(self, sim: pathlib.Path, slug: str, tier: str, suffix: str = ""):
        return json.loads(
            (sim / slug / "klt" / f"request-{tier}{suffix}.json").read_text()
        )

    def _rows(self, sim: pathlib.Path, slug: str, tier: str, suffix: str):
        req = self._request(sim, slug, tier, suffix)
        return {m["name"]: m for m in req["measurements"]}

    def _limits(self, sim: pathlib.Path, slug: str, tier: str, suffix: str = ""):
        rows = self._rows(sim, slug, tier, suffix)
        return {name: row.get("limits") for name, row in rows.items()}

    def _repoint(self, tb) -> None:
        """The #1020 edit: three ``measure`` operands moved, each behind the
        reduction its row's name requires."""
        for name, (expr, _) in self.REPOINTED.items():
            self.assertIn(name, tb["measure"], name)
            tb["measure"][name] = expr

    @classmethod
    def _repointed(cls, committed: dict) -> dict:
        """A committed request under the #1020 edit: the three rows carrying
        their re-pointed expressions, so a regenerated request that moved
        anything else -- a bound, the report-only IN maximum gaining a
        limit, a row order -- compares unequal."""
        return {
            **committed,
            "measurements": [
                {**m, "expr": cls.REPOINTED[m["name"]][1]}
                if m["name"] in cls.REPOINTED
                else m
                for m in committed["measurements"]
            ],
        }

    def test_a_tightened_taper_bound_and_a_longer_command_move_their_own_facets_four_requests(
        self,
    ) -> None:
        """The issue's reproduction: one with-uvlo manifest, two edits, both
        benches.

        Tighten ``n3_max_v`` and lengthen the ``tran`` command in the
        with-uvlo manifest only -- a bound and a command, on disjoint parts
        of the one ``tb.json`` -- and regenerate both benches, each
        generator once. Both post-layout CLIs write through the harness's
        one builder (since #760), so each must take the bound and the
        command from the manifest of the facet being written, never from a
        writer's own: the four with-uvlo requests must carry the 800 ns
        stop time in ``analysis`` and 6.5 V on that one check, each read
        back on its own -- the adjacent taper nodes, the other side of the
        same check and the three UVLO probes keeping their own manifest
        bounds -- while the drive facet's four requests, whose manifest
        did not move, reproduce their committed bytes.
        """
        def tighten(tb):
            tb["checks"]["n3_max_v"]["max"] = 6.5

        _, sim = self._sandbox(
            (self.UVLO, tighten),
            (self.UVLO, self._lengthen),
            scripts=tuple(self.GENERATORS.values()),
        )
        self._generate_ok(sim, self.GENERATORS[self.DRIVE])
        self._generate_ok(sim, self.GENERATORS[self.UVLO])
        drive_klt = pathlib.Path(self.DRIVE) / "klt"
        for tier in self.TIERS:
            for suffix in self.SUFFIXES:
                with self.subTest(request=f"{tier}{suffix}"):
                    uvlo = self._request(sim, self.UVLO, tier, suffix)
                    self.assertEqual(uvlo["analysis"], self.MOVED)
                    limits = self._limits(sim, self.UVLO, tier, suffix)
                    self.assertEqual(limits["n3_max_v"], {"max": 6.5})
                    for adjacent in ("n2_max_v", "n4_max_v"):
                        self.assertEqual(limits[adjacent], {"max": 6.6})
                    self.assertEqual(limits["n3_min_v"], {"min": -0.05})
                    self.assertEqual(
                        limits["uvlo_lockout_at_in_high"], {"min": -0.5, "max": 6.6}
                    )
                    name = f"request-{tier}{suffix}.json"
                    self.assertEqual(
                        (sim / drive_klt / name).read_bytes(),
                        (SIM / drive_klt / name).read_bytes(),
                    )

    def test_stretch_override_replaces_only_the_sides_it_names(self) -> None:
        """A named side is replaced at the stretch tier; an omitted one inherited.

        The committed manifests override only single-sided checks (the
        propagation-delay ceilings, the peak-current floors), so the byte
        comparison cannot tell an override that replaces the whole check
        from one that merges side by side. Give ``ipeak_source_a`` a ceiling
        the committed manifest lacks and leave its stretch override naming
        only the floor: the nominal request must grade both sides, and the
        stretch request the override's floor under the inherited nominal
        ceiling.
        """
        def add_ceiling(tb):
            tb["checks"]["ipeak_source_a"]["max"] = 2.0

        _, sim = self._sandbox(
            (self.DRIVE, add_ceiling), scripts=(self.GENERATORS[self.DRIVE],)
        )
        self._generate_ok(sim, self.GENERATORS[self.DRIVE])
        nominal = self._limits(sim, self.DRIVE, "nominal")
        stretch = self._limits(sim, self.DRIVE, "stretch")
        self.assertEqual(nominal["ipeak_source_a"], {"min": 0.5, "max": 2.0})
        self.assertEqual(stretch["ipeak_source_a"], {"min": 1.0, "max": 2.0})
        # the sibling floor is the manifest's own, untouched by the edit
        self.assertEqual(stretch["ipeak_sink_a"], {"min": 1.0})
        # and a check without an override reads the same at both tiers
        self.assertEqual(nominal["vout_max_v"], stretch["vout_max_v"])

    def test_removed_checks_leave_shared_measurements_ungraded(self) -> None:
        removed = ("trise_s", "tfall_s", "tpdhl_s")

        def remove_checks(tb):
            for name in removed:
                del tb["checks"][name]

        _, sim = self._sandbox(
            (self.DRIVE, remove_checks), scripts=(self.GENERATORS[self.DRIVE],)
        )
        self._generate_ok(sim, self.GENERATORS[self.DRIVE])
        for tier in self.TIERS:
            for suffix in self.SUFFIXES:
                with self.subTest(tier=tier, suffix=suffix):
                    rows = self._rows(sim, self.DRIVE, tier, suffix)
                    for name in removed:
                        self.assertNotIn("limits", rows[name])
                    expected_max = 25e-9 if tier == "stretch" else 50e-9
                    self.assertEqual(rows["tpdlh_s"]["limits"], {"max": expected_max})

    def test_shared_rows_accept_either_side_as_the_nominal_bound(self) -> None:
        def change_sides(tb):
            checks = tb["checks"]
            checks["tpdlh_s"] = {"min": 1e-9, "stretch": {"max": 25e-9}}
            checks["ipeak_source_a"] = {"max": 2.0, "stretch": {"min": 1.0}}
            checks["ipeak_sink_a"] = {"max": 3.0}

        _, sim = self._sandbox(
            (self.UVLO, change_sides), scripts=(self.GENERATORS[self.UVLO],)
        )
        self._generate_ok(sim, self.GENERATORS[self.UVLO])
        for suffix in self.SUFFIXES:
            with self.subTest(suffix=suffix):
                nominal = self._limits(sim, self.UVLO, "nominal", suffix)
                stretch = self._limits(sim, self.UVLO, "stretch", suffix)
                self.assertEqual(nominal["tpdlh_s"], {"min": 1e-9})
                self.assertEqual(stretch["tpdlh_s"], {"min": 1e-9, "max": 25e-9})
                self.assertEqual(nominal["ipeak_source_a"], {"max": 2.0})
                self.assertEqual(stretch["ipeak_source_a"], {"max": 2.0, "min": 1.0})
                self.assertEqual(nominal["ipeak_sink_a"], {"max": 3.0})
                self.assertEqual(stretch["ipeak_sink_a"], {"max": 3.0})

    def test_stretch_only_check_leaves_nominal_measurement_ungraded(self) -> None:
        def stretch_only(tb):
            tb["checks"]["n3_max_v"] = {"stretch": {"max": 6.5}}

        _, sim = self._sandbox(
            (self.DRIVE, stretch_only), scripts=(self.GENERATORS[self.DRIVE],)
        )
        self._generate_ok(sim, self.GENERATORS[self.DRIVE])
        for suffix in self.SUFFIXES:
            with self.subTest(suffix=suffix):
                nominal = self._rows(sim, self.DRIVE, "nominal", suffix)
                stretch = self._rows(sim, self.DRIVE, "stretch", suffix)
                self.assertNotIn("limits", nominal["n3_max_v"])
                self.assertEqual(stretch["n3_max_v"]["limits"], {"max": 6.5})

    def test_generator_refuses_a_check_no_measurement_carries(self) -> None:
        """A check the request cannot grade fails generation (#686).

        Reading bounds by measurement name only guarantees that every check
        is carried if a check *without* a row cannot slip through: a
        ``checks`` entry the generator has no measurement for must stop the
        run, not leave the request silently one bound short of its manifest.
        """
        def orphan_check(tb):
            tb["checks"]["n6_max_v"] = {"max": 6.6, "description": "no such row"}

        _, sim = self._sandbox(
            (self.DRIVE, orphan_check), scripts=(self.GENERATORS[self.DRIVE],)
        )
        proc = _run_generator(sim, self.GENERATORS[self.DRIVE])
        self.assertNotEqual(
            proc.returncode,
            0,
            "a tb.json check with no request measurement must fail generation, "
            f"but gen_requests.py exited 0:\n{proc.stdout}\n{proc.stderr}",
        )
        self.assertIn("n6_max_v", proc.stderr)

    def test_extra_measurements_carry_no_limits_of_their_own(self) -> None:
        """The shared builder refuses a caller-supplied bound (#686).

        The with-uvlo facet's three probes are graded by its manifest through
        the shared builder. A probe handed in with ``limits`` already set puts
        that bound's second home back -- refused for a checked name (where
        the manifest would silently win and the literal go dead) and an
        unchecked one (where the literal would silently win) alike. Called on
        ``harness.klt_drive`` itself since #760: the assembly the plain CLI
        used to own is the harness module's, and the CLI no longer binds it.
        """
        klt_drive = _load_harness_klt_drive()
        tb = klt_drive.manifest(SIM / self.DRIVE / "klt")
        for name in ("vout_max_v", "n6_max_v"):
            with self.subTest(name=name):
                probe = {
                    "name": name,
                    "unit": "V",
                    "expr": "vecmax(v(X))",
                    "limits": {"max": 6.6},
                }
                with self.assertRaises(SystemExit):
                    klt_drive.measurements(tb, False, [probe])

    def test_repointed_measure_operands_move_their_own_facets_four_requests(
        self,
    ) -> None:
        """The issue's reproduction (#1020), each facet's edit in turn.

        Re-point three of one facet's ``measure`` expressions -- the first
        taper node's maximum and minimum at the second taper node, the
        report-only IN maximum at OUT -- and regenerate both benches, each
        generator once. Each of the edited facet's four requests must carry
        the three re-pointed operands and nothing else: the request is held
        whole to its committed document under exactly those three
        expressions, so the 16 row names, units and order, every bound at
        its tier and the IN maximum's report-only status all stay put. The
        sibling facet's manifest did not move, so its four requests
        reproduce their committed bytes -- the builder reads the ``measure``
        map of the facet being written, never a writer's own. Until #1020
        all four requests of the edited facet came back byte-identical.
        """
        for edited, sibling in ((self.UVLO, self.DRIVE), (self.DRIVE, self.UVLO)):
            _, sim = self._sandbox(
                (edited, self._repoint), scripts=tuple(self.GENERATORS.values())
            )
            self._generate_ok(sim, self.GENERATORS[edited])
            self._generate_ok(sim, self.GENERATORS[sibling])
            for tier in self.TIERS:
                for suffix in self.SUFFIXES:
                    name = f"request-{tier}{suffix}.json"
                    with self.subTest(request=f"{edited}/klt/{name}"):
                        rows = self._rows(sim, edited, tier, suffix)
                        for row, (_, expr) in self.REPOINTED.items():
                            self.assertEqual(
                                rows[row]["expr"],
                                expr,
                                f"{row} must follow the manifest's measure map",
                            )
                        regenerated = self._request(sim, edited, tier, suffix)
                        committed = json.loads(
                            (SIM / edited / "klt" / name).read_text()
                        )
                        self.assertEqual(regenerated, self._repointed(committed))
                        self.assertEqual(
                            (sim / sibling / "klt" / name).read_bytes(),
                            (SIM / sibling / "klt" / name).read_bytes(),
                            f"{sibling}/klt/{name}: its manifest carries no "
                            "part of the edit and must keep its committed bytes",
                        )

    def test_a_respelled_extremum_yields_the_requests_spelling(self) -> None:
        """Case and horizontal spacing leave the waveform unchanged, so each
        facet regenerates the committed bytes.
        """

        def respell(tb):
            tb["measure"]["vout_max_v"] = "\tMaximum\t( v( OUT ) ) "

        for slug, script in self.GENERATORS.items():
            with self.subTest(facet=slug):
                _, sim = self._sandbox((slug, respell), scripts=(script,))
                self._generate_ok(sim, script)
                for tier in self.TIERS:
                    for suffix in self.SUFFIXES:
                        name = f"request-{tier}{suffix}.json"
                        with self.subTest(request=name):
                            self.assertEqual(
                                (sim / slug / "klt" / name).read_bytes(),
                                (SIM / slug / "klt" / name).read_bytes(),
                            )

    def test_dotted_node_yields_one_voltage_operand(self) -> None:
        def use_dotted_node(tb):
            tb["measure"]["n1_max_v"] = "maximum(v(net.1))"
            tb["measure"]["n1_min_v"] = "minimum(v(net.1))"

        for slug, script in self.GENERATORS.items():
            with self.subTest(facet=slug):
                _, sim = self._sandbox((slug, use_dotted_node), scripts=(script,))
                self._generate_ok(sim, script)
                for tier in self.TIERS:
                    for suffix in self.SUFFIXES:
                        with self.subTest(tier=tier, suffix=suffix):
                            rows = self._rows(sim, slug, tier, suffix)
                            self.assertEqual(rows["n1_max_v"]["expr"], "vecmax(v(net.1))")
                            self.assertEqual(rows["n1_min_v"]["expr"], "vecmin(v(net.1))")

    def test_generation_refuses_an_untranslatable_extremum_expression(
        self,
    ) -> None:
        """No expression, the wrong reduction, or not one node's voltage
        under a reduction stops either CLI before it writes (#1020).

        Each of the 16 rows is found by its measurement name in the
        manifest's ``measure`` map, so the name alone no longer guarantees
        the request measures what the local sweep measures: an expression
        the builder cannot translate must fail the run, naming the row,
        rather than fall back to a typed-out operand or pass through
        unchanged -- either would leave the fleet tier checking a waveform
        the manifest no longer defines, under the same name and bound.
        """
        def missing(tb):
            del tb["measure"]["n1_max_v"]

        def maximum_as_minimum(tb):
            tb["measure"]["n1_max_v"] = "minimum(v(x2_n1))"

        def minimum_as_maximum(tb):
            tb["measure"]["vout_min_v"] = "maximum(v(OUT))"

        def two_nodes(tb):
            tb["measure"]["vout_max_v"] = "maximum(v(OUT) - v(IN_DRV))"

        def a_current(tb):
            tb["measure"]["vin_max_v"] = "maximum(i(vimeas))"

        def a_meas_label(tb):
            tb["measure"]["indrv_max_v"] = "vout_hi"

        def embedded_newline(tb):
            tb["measure"]["vout_max_v"] = "maximum(v(\nOUT))"

        def trailing_newline(tb):
            tb["measure"]["vout_max_v"] = "maximum(v(OUT))\n"

        def leading_dot(tb):
            tb["measure"]["vout_max_v"] = "maximum(v(.net))"

        for case, edit, row in (
            ("missing", missing, "n1_max_v"),
            ("maximum_as_minimum", maximum_as_minimum, "n1_max_v"),
            ("minimum_as_maximum", minimum_as_maximum, "vout_min_v"),
            ("two_nodes", two_nodes, "vout_max_v"),
            ("a_current", a_current, "vin_max_v"),
            ("a_meas_label", a_meas_label, "indrv_max_v"),
            ("embedded_newline", embedded_newline, "vout_max_v"),
            ("trailing_newline", trailing_newline, "vout_max_v"),
            ("leading_dot", leading_dot, "vout_max_v"),
        ):
            for slug in (self.DRIVE, self.UVLO):
                with self.subTest(case=case, facet=slug):
                    _, sim = self._sandbox(
                        (slug, edit), scripts=(self.GENERATORS[slug],)
                    )
                    proc = _run_generator(sim, self.GENERATORS[slug])
                    self.assertNotEqual(
                        proc.returncode,
                        0,
                        f"a {case} extremum expression must fail "
                        f"{self.GENERATORS[slug]}, but it exited 0:\n"
                        f"{proc.stdout}{proc.stderr}",
                    )
                    self.assertIn(row, proc.stderr)
                    written = _written_requests(sim, f"{slug}/klt")
                    self.assertEqual(
                        written, [], "a refused generator must write nothing"
                    )


def _parse_request(document: str) -> dict:
    """Parse a request for comparison, keeping JSON numbers distinct from booleans."""

    def json_number(token: str) -> tuple[Decimal]:
        # JSON arrays parse as lists, so only a number can produce a tuple.
        return (Decimal(token),)

    return json.loads(document, parse_int=json_number, parse_float=json_number)


class PostlayoutDriveGeneratorsShareTheHarnessBuilder(unittest.TestCase):
    """The two post-layout drive CLIs write through one harness builder (#760).

    ``gate-driver-core-drive-with-uvlo-postlayout/klt/gen_requests.py`` reached
    the four-file writer by loading the plain drive generator
    ``gate-driver-core-drive-postlayout/klt/gen_requests.py`` from its
    sibling testbench's ``klt/`` by file path (issue #584), so moving the
    plain script, or changing what it imports at import time, broke with-UVLO
    regeneration, and this test's sandbox copied the plain script beside it
    as a special case. The measurement assembly, request builder and writer
    now live in ``harness/klt_drive.py``; each CLI imports the writer and
    passes its own directory, the with-UVLO CLI adding ``uvlo_probes``.

    The committed-byte comparison runs each CLI from a sandbox holding the
    harness, its manifest and its own script alone, which is what refuses a
    by-path load, and the manifest-edit classes read every bound, probe and
    transient command of a request back to a manifest. This class holds every
    committed request to the shared builder over its body -- the plain
    facet's four over the base rows alone, the with-UVLO facet's four with the
    three 200 ns probes appended after them, at the bounds of its own
    manifest.

    Issue #824 retired the two structural checks the class opened with, on
    the operator's ruling: that the ``write_requests`` both CLIs bind *is*
    the shared module's own object, as is the with-UVLO CLI's
    ``uvlo_probes``, and that neither CLI's source defines a
    ``measurements`` / ``request`` / ``write_requests`` function or mentions
    ``importlib``. A CLI that imported the harness by name and delegated
    through a forwarding function reproduced every request byte yet failed
    both. The isolated regeneration and the builder comparison stay, and
    hold the two CLIs to the one builder from what they write; the probe
    order and bounds check that stayed with them until #1157 now reads the
    committed requests alone, in
    ``PostlayoutDriveRequestsMatchTheirManifests``'s 200 ns probe test.

    Issue #959, on the operator's ruling, took the builder comparison off
    the committed bytes. Until then it serialized the builder's dictionary
    with a second two-space formatter -- the production writer's formatting,
    specified independently -- so a formatting edit of
    ``klt_request.write_request`` failed all eight builder subtests even
    once the isolated CLI regeneration reproduced the regenerated bytes. The
    comparison is now the builder's output, through a JSON round trip,
    against the parsed committed request: every field, nested rows and list
    order, so a request edited after the builder returns still fails here.
    What it gives up, the file's indentation and key order, the isolated CLI
    regeneration keeps pinning in bytes.
    """

    DRIVE = "gate-driver-core-drive-postlayout"
    UVLO = "gate-driver-core-drive-with-uvlo-postlayout"
    TIERS = ("nominal", "stretch")
    SUFFIXES = ("", "-rc")

    @classmethod
    def setUpClass(cls) -> None:
        cls.klt_drive = _load_harness_klt_drive()

    def test_every_committed_request_is_the_shared_builder_over_its_body(
        self,
    ) -> None:
        """The eight ``request-*.json`` files are ``harness.klt_drive.request()``
        over each facet's DUT bodies at its own manifest's bounds, compared
        parsed: the plain facet's over the base rows, the with-UVLO facet's
        with the three probes over the flat extracted lockout node appended.

        A JSON round trip turns the builder's temperature tuple into an array.
        Both documents are parsed with the same number hook so JSON booleans
        stay distinct from numbers at every depth."""

        for slug in (self.DRIVE, self.UVLO):
            tb = self.klt_drive.manifest(SIM / slug / "klt")
            extras = self.klt_drive.uvlo_probes(tb) if slug == self.UVLO else ()
            for body, suffix in (("body.spice", ""), ("body-rc.spice", "-rc")):
                for tier in self.TIERS:
                    name = f"request-{tier}{suffix}.json"
                    with self.subTest(request=f"{slug}/klt/{name}"):
                        built = self.klt_drive.request(
                            body, tb, tier == "stretch", extras
                        )
                        committed = (SIM / slug / "klt" / name).read_text()
                        self.assertEqual(
                            _parse_request(json.dumps(built)), _parse_request(committed)
                        )


class PostlayoutDriveClisReadTheirManifestOnceAndBuildEachTierOnce(
    unittest.TestCase
):
    """Each post-layout drive CLI reads its manifest once and builds one
    request per voltage tier (#793, #1031).

    ``PostlayoutDriveGeneratorsShareTheHarnessBuilder`` holds both CLIs'
    committed requests to the harness's one builder, and the manifest-edit
    classes read every bound, probe command and transient command of a
    request back to a manifest -- but none of them says what one run of a
    CLI does between that manifest and those files: how many times it reads
    the one, how many requests it builds from it, and which files it writes
    in what order.

    Until #793 the with-UVLO CLI read its ``testbench/tb.json`` once
    itself, for its three probe rows (#784), and ``write_requests`` reopened
    the same file for the transient command (#761) and the bounds (#686). A
    manifest saved between the two reads produced four valid-looking
    requests that each mixed two revisions of the testbench: the probes of
    the first read, the sweep duration of the second. The writer now takes
    the manifest its caller parsed; each CLI loads its own once and passes
    that one object on. Until #1031 ``write_requests`` called the builder
    once per file, so within a tier the RC and no-RC requests, identical
    but for the top-level ``netlist`` path, were each assembled from the
    same manifest, corner grid, transient command and bounds: aligned only
    because nothing changed between the two calls. The writer now builds
    the two no-RC requests, nominal then stretch, and derives each RC
    request from its tier's request by replacing that path in a shallow
    copy, which the shared JSON writer may serialize because it only reads
    what it is handed.

    Each CLI is loaded in a fresh sandbox with three instruments on the
    harness module, all installed before the load: a manifest loader that
    returns a later revision of the manifest on a second call, and the
    request builder and the JSON writer replaced by recorders that call the
    real ones. One run per facet is read back for every contract, each
    check on its own: the manifest read exactly once, the CLI's own; two
    builds, the no-RC body at each tier; the four files written in their
    order, each over the body its name says; and each request the committed
    bytes, the first revision throughout. Since #1072 the read count and
    the byte comparison of ``PostlayoutDriveClisReadTheirManifestOnce``
    (#793) and the build and write records of
    ``PostlayoutDriveClisBuildEachTierOnce`` (#1031) come off that one
    run; until then each class had its own sandbox, its own run and its
    own comparison of the same four files.
    """

    DRIVE = "gate-driver-core-drive-postlayout"
    UVLO = "gate-driver-core-drive-with-uvlo-postlayout"
    #: The writer's order, each file with the body its request names: the
    #: two no-RC requests, then the RC pair derived from them.
    WRITTEN = (
        ("request-nominal.json", "body.spice"),
        ("request-stretch.json", "body.spice"),
        ("request-nominal-rc.json", "body-rc.spice"),
        ("request-stretch-rc.json", "body-rc.spice"),
    )
    #: The later revision moves one value from each field a request takes
    #: from its manifest: the sweep's stop time (#761), the probes' sample
    #: time (#784) and one taper bound (#686).
    COMMITTED_TRAN = "tran 0.1n 700n"
    LATER_TRAN = "tran 0.1n 800n"
    LATER_AT = "250n"
    LATER_N3_MAX_V = 6.5

    def _edit(self, tb) -> None:
        """Rewrite ``tb`` as the revision an edit saves between two reads."""
        self.assertEqual(tb["analyses"].count(self.COMMITTED_TRAN), 1)
        tb["analyses"] = [
            command.replace(self.COMMITTED_TRAN, self.LATER_TRAN).replace(
                " AT=200n", f" AT={self.LATER_AT}"
            )
            for command in tb["analyses"]
        ]
        tb["checks"]["n3_max_v"]["max"] = self.LATER_N3_MAX_V

    def _generate(self, slug: str) -> tuple[pathlib.Path, list, list, list]:
        """Run ``slug``'s CLI in-process with the manifest loader, the
        builder and the JSON writer recording; return the ``klt/`` written
        to, the manifest reads, the builds and the writes.

        The sandbox holds the CLI's script and the committed
        ``testbench/tb.json`` at their real relative paths, so the CLI,
        loaded from there, writes into the sandbox's ``klt/``. Three names
        of ``harness.klt_drive`` are replaced before that load, for it and
        for the run:

        * ``manifest`` -- the one loader every read of that file goes
          through -- reads the sandbox file as committed on its first call
          and returns it as the later revision (``_edit``) on every later
          one, noting the ``klt/`` each call asked for;
        * ``request`` -- the one builder every request goes through -- and
          ``write_request`` are wrapped by recorders that note each call
          and pass it on: each build as its ``(netlist, stretch)``, each
          write as its ``(file name, netlist)``.
        """
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        klt = pathlib.Path(tmpdir.name) / slug / "klt"
        tb_path = klt.parent / "testbench" / "tb.json"
        tb_path.parent.mkdir(parents=True)
        shutil.copy2(SIM / slug / "testbench" / "tb.json", tb_path)
        klt.mkdir()
        shutil.copy2(
            SIM / slug / "klt" / "gen_requests.py", klt / "gen_requests.py"
        )

        klt_drive = _load_harness_klt_drive()
        load, build, write = (
            klt_drive.manifest,
            klt_drive.request,
            klt_drive.write_request,
        )
        reads, built, written = [], [], []

        def edited_between_reads(klt_dir):
            tb = load(klt_dir)
            reads.append(klt_dir)
            if len(reads) > 1:
                self._edit(tb)
            return tb

        def recording_request(netlist, tb, stretch, extra_measurements=()):
            built.append((netlist, stretch))
            return build(netlist, tb, stretch, extra_measurements)

        def recording_write(path, request):
            written.append((path.name, request["netlist"]))
            write(path, request)

        with mock.patch.object(
            klt_drive, "manifest", edited_between_reads
        ), mock.patch.object(
            klt_drive, "request", recording_request
        ), mock.patch.object(klt_drive, "write_request", recording_write):
            cli = _load_by_path(
                klt / "gen_requests.py", "postlayout_drive_gen_for_test"
            )
            cli.main()
        return cli.HERE, reads, built, written

    def test_each_cli_reads_once_builds_each_tier_once_and_writes_in_order(
        self,
    ) -> None:
        """One run per CLI: its manifest read once, from its own ``tb.json``
        beside the ``klt/`` it hands the writer; one build per tier over the
        no-RC body, nominal then stretch; then the four committed requests
        in the writer's order.

        The later revision lengthens the sweep, moves the probes and
        tightens a bound, as an edit saved between two reads would. A CLI
        that read its manifest a second time would hand the writer that
        revision, so its requests must be the first revision throughout:
        byte for byte the committed request, this being the committed
        manifest. Each contract is checked on its own, so a failure names
        the facet and the check that moved and leaves the others read.
        """
        for slug in (self.DRIVE, self.UVLO):
            with self.subTest(facet=slug):
                klt, reads, built, written = self._generate(slug)
                with self.subTest(facet=slug, check="manifest read once"):
                    self.assertEqual(
                        reads,
                        [klt],
                        f"{slug} must load its manifest once per run -- its "
                        "own, the tb.json beside the klt/ it hands the "
                        "writer; a second load can return a revision the "
                        "probes never saw",
                    )
                with self.subTest(facet=slug, check="one build per tier"):
                    self.assertEqual(
                        built,
                        [("body.spice", False), ("body.spice", True)],
                        f"{slug} must build one request per tier, over the "
                        "no-RC body: nominal, then stretch. An RC request is "
                        "its tier's request with the netlist path replaced, "
                        "not a second assembly of the same manifest, grid, "
                        "transient command and bounds",
                    )
                with self.subTest(facet=slug, check="four writes in order"):
                    self.assertEqual(
                        written,
                        list(self.WRITTEN),
                        f"{slug} must write the two no-RC requests, then the "
                        "RC pair derived from them, each over the body its "
                        "name says",
                    )
                for name, _ in self.WRITTEN:
                    with self.subTest(
                        facet=slug, check="committed bytes", request=name
                    ):
                        self.assertEqual(
                            (klt / name).read_bytes(),
                            (SIM / slug / "klt" / name).read_bytes(),
                            f"{slug}/klt/{name}: must be the first revision "
                            "throughout -- probes, sweep duration and bounds "
                            "alike -- byte for byte the committed request",
                        )


class SchematicDriveGeneratorsShareTheHarnessBuilder(unittest.TestCase):
    """Compare schematic drive requests and check attribution in isolation.

    At their specified corners, the item-5 shards, PEX requests and attribution
    controls must match the shared builder's parsed JSON. With or without the
    item-5 CLI in its tree, the attribution CLI must produce the same bytes
    for all nine files. These are the four controls (the committed stretch PEX
    request with each leg's DUT), their four bodies and the derived poly DUT.
    """

    #: The item-5 and attribution CLIs, relative to ``CORE_KLT``: the one
    #: copied into the attribution sandbox between its two runs, and the one
    #: run there.
    ITEM5 = "gen_requests.py"
    ATTRIBUTION = ATTRIBUTION_SCRIPT

    # The item-5 shards, typed out on purpose: the expected corners must not
    # be read off the CLI under test. Rail points are (logic V, drive V).
    LOW, NOMINAL, HIGH = (2.97, 4.5), (3.3, 5.0), (3.63, 5.5)
    STRETCH = (3.3, 6.0)
    TEMPS = [-40.0, 27.0, 125.0]
    RAILS = [LOW, NOMINAL, HIGH]
    SHARDS = {
        "request-nominal-main.json": dict(
            tier="nominal",
            processes=["tt", "ff", "fs", "sf"],
            temps=TEMPS,
            points=RAILS,
        ),
        "request-nominal-ss-warm-hot.json": dict(
            tier="nominal", processes=["ss"], temps=[27.0, 125.0], points=RAILS
        ),
        "request-nominal-ss-cold-mid-high.json": dict(
            tier="nominal", processes=["ss"], temps=[-40.0], points=[NOMINAL, HIGH]
        ),
        "request-nominal-ss-cold-low.json": dict(
            tier="nominal",
            processes=["ss"],
            temps=[-40.0],
            points=[LOW],
            overrides={"ipeak_source_a": {"min": 0.45}},  # DR-0020
        ),
        "request-stretch-main.json": dict(
            tier="stretch",
            processes=["tt", "ff", "fs"],
            temps=TEMPS,
            points=[STRETCH],
        ),
        "request-stretch-slow-cold-mid.json": dict(
            tier="stretch",
            processes=["ss", "sf"],
            temps=[-40.0, 27.0],
            points=[STRETCH],
        ),
        "request-stretch-hot-slow.json": dict(
            tier="stretch",
            processes=["ss", "sf"],
            temps=[125.0],
            points=[STRETCH],
            overrides={"ipeak_sink_a": {"min": 0.85}},  # DR-0016
        ),
    }
    #: The PEX pair's host counts: (tier, ``remote.hosts``).
    PEX_HOSTS = (("nominal", 15), ("stretch", 5))

    @classmethod
    def setUpClass(cls) -> None:
        cls.klt_drive = _load_harness_klt_drive()
        cls.tb = cls.klt_drive.manifest(CORE_KLT)

    def _schematic(self, processes, temps, points, tier, overrides=None):
        """The shared builder over rail points given as (logic V, drive V)."""
        return self.klt_drive.schematic_request(
            self.tb,
            processes,
            temps,
            [logic for logic, _ in points],
            [drive for _, drive in points],
            tier,
            overrides=overrides,
        )

    def test_every_committed_shard_is_the_shared_builder_over_its_corners(
        self,
    ) -> None:
        """The seven ``request-*.json`` files are
        ``klt_drive.schematic_request()`` over the item-5 shard selections at
        the schematic manifest's bounds, with the DR-0020 and DR-0016
        overrides on their own shards."""
        for name, spec in self.SHARDS.items():
            with self.subTest(request=name):
                built = self._schematic(
                    spec["processes"],
                    spec["temps"],
                    spec["points"],
                    spec["tier"],
                    spec.get("overrides"),
                )
                self.assertEqual(
                    _parse_request(json.dumps(built)),
                    _parse_request((CORE_KLT / name).read_text()),
                )

    def test_both_pex_requests_are_the_shared_builder_over_the_unsharded_grid(
        self,
    ) -> None:
        """The two ``pex/request-*.json`` files are the same builder over the
        harness grid -- so the schematic manifest's transient command, bounds
        and probe rows -- with the three PEX variations: the PEX body, the
        hierarchical probe dropped by the shared filter, and ``remote.hosts``
        (``klt pex`` has no ``--hosts`` flag)."""
        for tier, hosts in self.PEX_HOSTS:
            with self.subTest(request=f"pex/request-{tier}.json"):
                if tier == "stretch":
                    supply = self.klt_drive.stretch_supply_v()
                else:
                    supply = self.klt_drive.nominal_supply_v()
                built = self.klt_drive.schematic_request(
                    self.tb,
                    self.klt_drive.PROCESSES,
                    self.klt_drive.TEMPS_C,
                    supply["vsup_logic"],
                    supply["vsup_drv"],
                    tier,
                )
                built["netlist"] = "body.spice"
                built["measurements"] = self.klt_drive.pex_measurements(
                    built["measurements"]
                )
                built.setdefault("remote", {})["hosts"] = hosts
                committed = (CORE_KLT / "pex" / f"request-{tier}.json").read_text()
                self.assertEqual(
                    _parse_request(json.dumps(built)), _parse_request(committed)
                )

    def test_the_attribution_entry_point_regenerates_without_the_item5_cli(
        self,
    ) -> None:
        """The issue's reproduction: no ``gen_requests.py`` anywhere in the tree.

        The attribution CLI runs with its normal inputs -- the harness, the
        schematic bench's manifest, circuit body and switch deck (staged by
        ``_mirror_attribution`` itself since #1105, no mirrored generator
        bringing them), the layout modules, the schematic and the extracts --
        in a sandbox where no generator in ``SCRIPTS`` was mirrored. The
        item-5 CLI is then copied in and the same command runs again from a
        fresh interpreter, so the two runs share one staged tree and differ
        in that one file alone: until #1027 the inputs were staged twice,
        once per run. Neither run writes bytecode into the tree, which would
        leave the first run's imports beside the second run's inputs, and
        their output directories are siblings, so each body's relative
        includes resolve the same way from both. Both runs must write the
        same nine names -- four requests, four bodies and the derived poly
        schematic -- and the same bytes under each; until #1027 only the
        bare run's names were enumerated, so an extra output written only
        with the CLI present escaped the byte comparison. The PEX entry
        point's own run from such a tree is the byte comparison's, from a
        sandbox holding the harness, the PEX script and the schematic
        bench's three files alone.

        The first run's nine outputs then feed every check on what the CLI
        wrote. Until #875 those checks read a third run of the CLI, from the
        ordinary checkout, so a generator failure failed both tests. The four
        controls are the committed stretch PEX request at its one ss / 27 C / 3.3 V
        logic / 6 V drive corner with only the DUT changed: a control's
        stimulus and limits are the PEX request's, its body resolves to the
        PDK switch include and the leg's own DUT -- both staged in that tree
        -- declares the logic ground and keeps the stimulus, and the derived
        DUT models the four UVLO resistors as poly arrays. A control is also
        compared as a full JSON document with the shared builder through the
        PEX probe filter at that point, covering the remaining fields.
        """
        klt = CORE_KLT.relative_to(SIM)
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        root = pathlib.Path(tmpdir.name)
        _mirror_generators(root / "sim", ())
        _mirror_attribution(root)

        def staged() -> set[pathlib.Path]:
            """Return sandbox-relative paths matching registered generator names."""
            names = {pathlib.Path(script).name for script in SCRIPTS}
            return {
                path.relative_to(root)
                for path in root.rglob("*")
                if path.name in names and path.is_file()
            }

        def run_attribution(out: pathlib.Path, label: str) -> None:
            """Run the attribution CLI into ``out`` in a fresh interpreter."""
            proc = _run_attribution(root, out)
            self.assertEqual(
                proc.returncode,
                0,
                f"gen_attribution_requests.py failed {label}:\n"
                f"{proc.stdout}{proc.stderr}",
            )

        self.assertEqual(
            staged(), set(), "the staged tree must hold no generator script"
        )
        bare = root / "attribution-bare"
        with_cli = root / "attribution-with-cli"
        run_attribution(bare, "without the item-5 CLI")
        shutil.copy2(CORE_KLT / self.ITEM5, root / "sim" / klt / self.ITEM5)
        self.assertEqual(
            staged(),
            {pathlib.Path("sim") / klt / self.ITEM5},
            "the tree must now hold the item-5 CLI and no other generator",
        )
        run_attribution(with_cli, "with the item-5 CLI")

        names = sorted(path.name for path in bare.iterdir())
        self.assertEqual(
            sorted(path.name for path in with_cli.iterdir()),
            names,
            "the item-5 CLI must not change which files are written",
        )
        self.assertEqual(len(names), 9)
        for name in names:
            with self.subTest(output=name):
                self.assertEqual(
                    (bare / name).read_bytes(), (with_cli / name).read_bytes()
                )

        built = self._schematic(["ss"], [27.0], [self.STRETCH], "stretch")
        built["measurements"] = self.klt_drive.pex_measurements(
            built["measurements"]
        )
        switch = root / "sim" / klt / "design.ngspice"
        derived = bare / "gate_driver_core-poly.spice"
        duts = (
            root / "design/netlist/gate_driver_core.spice",
            root / "layout/lvs/gate_driver_core.extracted.spice",
            root / "layout/lvs/gate_driver_core.extracted-rc.spice",
            derived,
        )
        stretch = json.loads((CORE_KLT / "pex/request-stretch.json").read_text())
        ignore = ("*", ".include", ".global")
        original = (CORE_KLT / "body.spice").read_text().splitlines()
        stimulus = [line for line in original if not line.startswith(ignore)]
        for leg, dut in zip("abcd", duts):
            with self.subTest(leg=leg):
                document = (bare / f"request-{leg}.json").read_text()
                req = json.loads(document)
                self.assertEqual(
                    req["corners"],
                    {
                        "process": [
                            next(
                                p
                                for p in stretch["corners"]["process"]
                                if p["name"] == "ss"
                            )
                        ],
                        "temperature_c": [27.0],
                        "supply_v": stretch["corners"]["supply_v"],
                    },
                )
                for key in ("engine", "models", "analysis", "options", "measurements"):
                    self.assertEqual(req[key], stretch[key])
                built["netlist"] = f"body-{leg}.spice"
                self.assertEqual(
                    _parse_request(json.dumps(built)),
                    _parse_request(document),
                    f"request-{leg}.json is not the shared builder at the "
                    "stretch point",
                )
                body = (bare / req["netlist"]).read_text().splitlines()
                includes = [
                    (bare / line.split('"')[1]).resolve()
                    for line in body
                    if line.startswith(".include ")
                ]
                self.assertEqual(includes, [switch.resolve(), dut.resolve()])
                for target in includes:
                    # .resolve() accepts a path to nothing, and the CLI
                    # references the switch deck without reading it: only
                    # this says the sandbox staged it (#1105).
                    self.assertTrue(
                        target.is_file(),
                        f"body-{leg}.spice includes an unstaged file: {target}",
                    )
                self.assertIn(".global GND_LOGIC", body)
                self.assertEqual(
                    [line for line in body if not line.startswith(ignore)], stimulus
                )

        schematic = SIM.parent / "design/netlist/gate_driver_core.spice"
        original = schematic.read_text().splitlines()
        modeled = iter(derived.read_text().splitlines())
        arrays = {"Rref": (12, 80), "R1": (16, 66), "R2": (3, 80), "Rfb": (240, 80)}
        for line in original:
            fields = line.split()
            if not fields or fields[0] not in arrays:
                self.assertEqual(next(modeled), line)
                continue
            count, length = arrays[fields[0]]
            name, first, last = fields[:3]
            nodes = [first] + [f"{name}_n{i}" for i in range(1, count)] + [last]
            for index, (a, b) in enumerate(zip(nodes, nodes[1:])):
                self.assertEqual(
                    next(modeled).split(),
                    [
                        f"X{name}_{index}",
                        a,
                        b,
                        "GND_LOGIC",
                        "ppolyf_u",
                        f"r_length={length}u",
                        "r_width=0.42u",
                    ],
                )
        self.assertIsNone(next(modeled, None))


class PexBodyFollowsTheSchematicDeck(unittest.TestCase):
    """The `klt pex` circuit body is the schematic deck's, rendered (#1057).

    Until #1057 ``pex/body.spice`` was a second hand-kept copy of the item-5
    body's stimulus -- the transient tolerance, the rail sources, the input
    pulse, the reference load and the monitors -- with its two includes
    swapped for the inlined PDK switches, the DUT wrapper and the ``xdut``
    instance. An edit to the schematic deck's pulse moved item 5 and left the
    item-7 comparison on the old stimulus, and the byte comparison held the
    requests alone, so nothing could see it. ``pex/gen_pex_requests.py``
    renders the body from ``../body.spice`` and the ``../design.ngspice`` it
    names now, both staged beside the PEX generator under its
    ``SCRIPT_INPUTS`` entry, and the byte comparison holds the committed body
    to what it writes. What stays here is what the committed bytes cannot
    show: that a scratch edit of either
    source reaches the body with the single DUT include intact and the two
    requests at their committed bytes, and that the generator refuses, before
    it writes, a source that would leave the PEX body with more than the one
    ``.include`` ``klt pex`` re-points. A source include lost, commented out
    or doubled is refused by the lookup both item-7 generators share, and is
    ``Item7GeneratorsShareTheSourceIncludeLookup``'s to check, each deck
    once through this generator and once through the attribution CLI
    (#1107). Every case here stages the PEX generator alone (#1086): each
    refusal case takes a fresh ``_stage_generator`` tree, so a sibling
    script missing from the registry cannot fail it before the include
    validator runs.
    """

    #: The PEX generator and its directory, relative to ``sim/``.
    GENERATOR = "gate-driver-core-drive-with-uvlo/klt/pex/gen_pex_requests.py"
    PEX = "gate-driver-core-drive-with-uvlo/klt/pex"
    BODY = f"{PEX}/body.spice"
    #: The schematic deck's two files, relative to ``sim/``: the circuit body
    #: the PEX body is rendered from, and the PDK switch include it names.
    SOURCES = (
        "gate-driver-core-drive-with-uvlo/klt/body.spice",
        "gate-driver-core-drive-with-uvlo/klt/design.ngspice",
    )
    #: The schematic body's two includes, each of which the generator must
    #: find exactly once.
    SOURCE_INCLUDES = (
        '.include "design.ngspice"',
        '.include "../../../design/netlist/gate_driver_core.spice"',
    )
    #: The one include the PEX body carries in their place: the DUT wrapper.
    DUT_INCLUDE = '.include "dut.spice"'
    #: The issue's own scratch edits, (source relative to ``sim/``, committed
    #: card, edited card): the input pulse's period, 700 ns -> 710 ns, and
    #: one PDK switch.
    EDITS = (
        (
            SOURCES[0],
            "vpls pls 0 pulse(0 1 20n 1n 1n 300n 700n)",
            "vpls pls 0 pulse(0 1 20n 1n 1n 300n 710n)",
        ),
        (SOURCES[1], ".param fnoicor=0", ".param fnoicor=1"),
    )

    @staticmethod
    def _includes(text: str) -> list[str]:
        """Return active include cards in deck order."""
        return [
            line
            for line in text.splitlines()
            if re.match(r"^\s*\.inc(?:lude)?(?:\s|$)", line, re.IGNORECASE)
        ]

    def test_a_scratch_pulse_and_switch_edit_reach_the_pex_body(self) -> None:
        """Both source edits and the include placement through the one run.

        Each card is edited in its staged source and read back off the
        written body on its own, then the whole body is held to the committed
        one under exactly those two edits and one block more: a marker and
        the two includes commented out, set just above the deck's DUT include
        and, in the expectation, just above the body's DUT wrapper -- so the
        pulse, the switch and nothing else moves, the switch cards inlined at
        the switch include's own line stay ahead of the marker, both comments
        are passed over for the active DUT include, and the marker, both
        comments, the DUT wrapper ``klt pex`` swaps and the ``xdut`` instance
        keep that order. The body keeps its one ``.include``, and the two
        requests, which name the body and do not read it, keep their
        committed bytes.
        """
        switch, dut = self.SOURCE_INCLUDES
        marker = ".param between_includes=1"
        block = f"{marker}\n* {switch}\n* {dut}\n"

        def edit(sim: pathlib.Path) -> None:
            for rel, committed, edited in self.EDITS:
                staged = sim / rel
                text = staged.read_text()
                self.assertEqual(
                    text.count(committed), 1, f"{rel}: {committed!r} exactly once"
                )
                staged.write_text(text.replace(committed, edited))
            deck = sim / self.SOURCES[0]
            text = deck.read_text()
            self.assertEqual(text.count(dut), 1, f"{dut!r} exactly once")
            deck.write_text(text.replace(dut, f"{block}{dut}"))

        tmp = _run_in_sandbox(self, self.GENERATOR, edit)
        body = tmp / self.BODY
        lines = body.read_text().splitlines()
        for rel, committed, edited in self.EDITS:
            with self.subTest(edit=rel):
                self.assertIn(edited, lines)
                self.assertNotIn(committed, lines)
        expected = (SIM / self.BODY).read_text()
        for _, committed, edited in self.EDITS:
            self.assertEqual(expected.count(committed), 1, f"{committed!r}")
            expected = expected.replace(committed, edited)
        self.assertEqual(expected.count(self.DUT_INCLUDE), 1, f"{self.DUT_INCLUDE!r}")
        expected = expected.replace(self.DUT_INCLUDE, f"{block}{self.DUT_INCLUDE}")
        self.assertEqual(body.read_bytes(), expected.encode())
        self.assertEqual(self._includes(body.read_text()), [self.DUT_INCLUDE])
        for tier in ("nominal", "stretch"):
            rel = f"{self.PEX}/request-{tier}.json"
            with self.subTest(output=rel):
                self.assertEqual((tmp / rel).read_bytes(), (SIM / rel).read_bytes())

    def test_generation_refuses_more_than_the_one_dut_include(self) -> None:
        """A source that would leave the body a second ``.include`` stops
        generation before a write, naming the cards it would carry.

        Either source can bring one: a card added to the schematic body is
        carried through, and an ``.include`` among the switch deck's active
        cards is inlined -- both past their anchors, so only the rendered
        body shows it.
        """
        for rel in self.SOURCES:
            for directive in (".include", ".InC"):
                with self.subTest(source=rel, directive=directive):
                    scratch = f'{directive} "scratch.spice"'
                    sim = _stage_generator(self, self.GENERATOR)
                    source = sim / rel
                    source.write_text(source.read_text() + scratch + "\n")
                    self._refused(sim, scratch)

    def _refused(self, sim: pathlib.Path, named: str) -> None:
        """The PEX generator fails, its stderr naming ``named``, and writes
        neither a request nor the body."""
        proc = _run_generator(sim, self.GENERATOR)
        self.assertNotEqual(
            proc.returncode,
            0,
            f"{self.GENERATOR} accepted a body it must refuse:\n"
            f"{proc.stdout}{proc.stderr}",
        )
        self.assertIn(named, proc.stderr)
        self.assertEqual(
            _written_requests(sim, self.PEX),
            [],
            "a refused generator must write nothing",
        )
        self.assertFalse(
            (sim / self.BODY).exists(),
            "a refused generator must write no body",
        )


class Item7GeneratorsShareTheSourceIncludeLookup(EditedManifestSandbox):
    """The PEX and attribution generators find the deck's two includes alike.

    Until #1078 ``pex/gen_pex_requests.py`` read ``klt/body.spice`` for its
    active cards -- the #1057 class's cases -- while
    ``gen_attribution_requests.py``, which renders its four control bodies
    from the same deck, counted and replaced the two literal cards. One edit
    to the deck then split the two outcomes: a comment repeating the switch
    include failed attribution, after it had written its derived poly DUT,
    while the PEX body rendered; the DUT include commented out let
    attribution write four controls with no active DUT include while the PEX
    generator refused; and a switch directive spelled ``.inc`` rendered the
    PEX body and failed attribution. Both CLIs now find the two cards
    through the one lookup in ``harness/schematic_deck.py`` and put their
    own cards at the lines it returns, and the attribution generator reads
    the deck before it writes.

    The deck, its two includes and the PEX generator's paths are the #1057
    class's, so the two classes cannot disagree about which cards are looked
    for; each edit is made to the one staged deck and read back off both
    generators' outputs. The lost, commented-out and doubled cards are this
    class's alone (#1107): until then the #1057 class ran the same six decks
    through the PEX generator a second time, so each new rejection case had
    two matrices to move. What stays each generator's own is not here: the
    PEX body's final one-include check
    (``PexBodyFollowsTheSchematicDeck``), and the attribution generator's
    logic-ground declaration, per-leg DUT paths and derived DUT, which
    ``SchematicDriveGeneratorsShareTheHarnessBuilder`` reads off the outputs
    of the committed deck.

    Every sandbox stages the PEX generator alone from the registry, #1086's
    isolation: a sibling script missing from the registry cannot fail a case
    before the include lookup runs. Each refusal case runs the PEX generator
    before ``_mirror_attribution`` adds the attribution CLI and its inputs
    to the tree, and the attribution CLI then reads the same edited deck.
    """

    #: The PEX generator's paths, the deck and its two includes: the #1057
    #: class's.
    PEX_GENERATOR = PexBodyFollowsTheSchematicDeck.GENERATOR
    PEX = PexBodyFollowsTheSchematicDeck.PEX
    PEX_BODY = PexBodyFollowsTheSchematicDeck.BODY
    DECK = PexBodyFollowsTheSchematicDeck.SOURCES[0]
    SOURCE_INCLUDES = PexBodyFollowsTheSchematicDeck.SOURCE_INCLUDES
    #: The one registry script either test launches, staged alone (#1107).
    SCRIPTS = (PEX_GENERATOR,)
    #: The attribution CLI, relative to the staged ``klt/``.
    ATTRIBUTION = SchematicDriveGeneratorsShareTheHarnessBuilder.ATTRIBUTION
    #: The edits a card lookup does not see, (label, what stands in for the
    #: switch include's line, the comment the rendered bodies then carry
    #: that the committed deck's do not -- none for a respelling).
    ACCEPTED = (
        (
            "comment",
            f"{SOURCE_INCLUDES[0]}\n* {SOURCE_INCLUDES[0]}",
            f"* {SOURCE_INCLUDES[0]}\n",
        ),
        ("respelled", '.InC "design.ngspice"', None),
    )

    def test_a_comment_and_a_respelled_directive_move_only_the_comment(
        self,
    ) -> None:
        """Both edits through both generators, from the one staged tree.

        The attribution CLI runs once on the deck as committed and once per
        edit into a sibling directory at the same depth, so every body's
        relative includes resolve alike from all three; the PEX generator
        runs once per edit beside them. A comment is no card: the four
        control bodies and the PEX body each carry it once, and taking that
        line back out returns what the unedited deck rendered of each, byte
        for byte, while the four requests and the derived DUT, which never
        read the deck's text, keep the unedited run's bytes. A respelled
        directive is one card, replaced like the committed spelling: its
        runs leave all nine outputs at the unedited run's bytes, and the PEX
        body and both its requests at their committed ones.
        """
        root, sim = self._sandbox(attribution=True)
        deck = sim / self.DECK
        committed = deck.read_text()
        bare = root / "attribution-committed"
        proc = _run_attribution(root, bare)
        self.assertEqual(
            proc.returncode,
            0,
            "the attribution CLI failed on the committed deck:\n"
            f"{proc.stdout}{proc.stderr}",
        )
        names = _written_files(bare)
        self.assertEqual(len(names), 9, "four requests, four bodies, the derived DUT")
        switch = self.SOURCE_INCLUDES[0]
        self.assertEqual(committed.count(switch + "\n"), 1, switch)
        for label, replacement, carried in self.ACCEPTED:
            with self.subTest(edit=label):
                deck.write_text(committed.replace(switch + "\n", replacement + "\n"))
                out = root / f"attribution-{label}"
                proc = _run_attribution(root, out)
                self.assertEqual(
                    proc.returncode,
                    0,
                    f"the attribution CLI refused the {label} edit:\n"
                    f"{proc.stdout}{proc.stderr}",
                )
                self.assertEqual(
                    _written_files(out),
                    names,
                    "the edit must not change which files are written",
                )
                for name in names:
                    with self.subTest(output=name):
                        produced = (out / name).read_text()
                        if carried and name.startswith("body-"):
                            self.assertEqual(
                                produced.count(carried), 1, f"{name}: carried once"
                            )
                            produced = produced.replace(carried, "", 1)
                        self.assertEqual(
                            produced,
                            (bare / name).read_text(),
                            f"{name} under the {label} edit",
                        )

                proc = _run_generator(sim, self.PEX_GENERATOR)
                self.assertEqual(
                    proc.returncode,
                    0,
                    f"the PEX generator refused the {label} edit:\n"
                    f"{proc.stdout}{proc.stderr}",
                )
                body = (sim / self.PEX_BODY).read_text()
                if carried:
                    self.assertEqual(
                        body.count(carried), 1, "the PEX body: carried once"
                    )
                    body = body.replace(carried, "", 1)
                self.assertEqual(
                    body,
                    (SIM / self.PEX_BODY).read_text(),
                    f"the PEX body under the {label} edit",
                )
                for tier in ("nominal", "stretch"):
                    rel = f"{self.PEX}/request-{tier}.json"
                    self.assertEqual(
                        (sim / rel).read_bytes(), (SIM / rel).read_bytes(), rel
                    )

    def test_a_lost_or_doubled_card_stops_both_generators_before_they_write(
        self,
    ) -> None:
        """Each of the two includes removed, commented out or doubled: the
        one deck through the PEX generator, then through the attribution
        CLI.

        Both generators must refuse, each naming the card it could not find
        exactly once. The PEX generator runs first, from a tree that stages
        it alone from the registry and holds no attribution input, and
        writes neither a request nor its body. The attribution inputs are
        then added beside that same edited deck, and the attribution CLI,
        run against it, writes nothing at all -- until #1078 it read the
        deck after it had written its derived poly DUT, which a refusal then
        left behind, and on a commented-out card it wrote all nine files
        with the replacement made inside the comment, leaving the controls
        without that active card.
        """
        for include in self.SOURCE_INCLUDES:
            for replacement in ("", f"* {include}\n", f"{include}\n{include}\n"):
                with self.subTest(include=include, replacement=replacement):
                    root, sim = self._sandbox()
                    deck = sim / self.DECK
                    text = deck.read_text()
                    self.assertEqual(text.count(include + "\n"), 1, include)
                    deck.write_text(text.replace(include + "\n", replacement))
                    pex = _run_generator(sim, self.PEX_GENERATOR)
                    _mirror_attribution(root)
                    out = root / "attribution-out"
                    attribution = _run_attribution(root, out)
                    for generator, proc in (
                        (self.PEX_GENERATOR, pex),
                        (self.ATTRIBUTION, attribution),
                    ):
                        self.assertNotEqual(
                            proc.returncode,
                            0,
                            f"{generator} accepted a deck it must refuse:\n"
                            f"{proc.stdout}{proc.stderr}",
                        )
                        self.assertIn(include, proc.stderr)
                    self.assertEqual(
                        _written_requests(sim, self.PEX),
                        [],
                        "a refused PEX generator must write nothing",
                    )
                    self.assertFalse(
                        (sim / self.PEX_BODY).exists(),
                        "a refused PEX generator must write no body",
                    )
                    self.assertEqual(
                        _written_files(out),
                        [],
                        "a refused attribution generator must write nothing, "
                        "its derived DUT included",
                    )


class UnshardedDriveRequestsFollowTheHarnessGrid(unittest.TestCase):
    """The fixed-grid callers do not compute the unsharded grid (issue #731).

    ``test_pex_requests_carry_the_unsharded_matrix`` and
    ``test_corner_axes_partition_the_60_point_grid_exactly_once`` compare the
    committed requests with typed-out axes, and the byte comparison compares
    them with their generators -- neither can tell a generator that *reads*
    the harness grid from one that restates it. Before #731 the PEX and
    post-layout generators each carried their own copy of the process list,
    the temperatures and the tied rail points, so a grid change in
    ``harness/corners.py`` moved neither request path. They now read the grid
    through ``harness/klt_drive.py``, and until #963 this class checked that
    by editing the sandbox harness grid on every axis, running the four
    unsharded generators in a mirror of their own and reading the axes back
    off their requests. ``DefaultProcessSetHasOneDefinition`` now makes that
    edit beside its default-key one, in the one sandbox that runs all seven
    generators, and reads the unsharded requests' three axes back off that
    run. What stays here is the other side of that import: the item-5 shards
    and the attribution controls take the schematic request builder from the
    same module, and must not compute a grid they do not use.
    """

    def test_the_fixed_grid_callers_do_not_compute_the_unsharded_grid(self) -> None:
        """The item-5 shards and attribution controls stand on their own grid.

        Importing ``harness.klt_drive`` for the schematic request builder must
        not evaluate the opt-in stretch points: with no ``extra_v`` the list is
        empty, and a grid computed at import would fail both fixed-grid
        generators before they wrote anything. Only the item-5 generator is
        staged from ``SCRIPTS`` (#1094): the two CLIs need no sibling
        script, and an absent one failed this setup before either ran.
        """
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        root = pathlib.Path(tmpdir.name)
        item5 = (CORE_KLT / "gen_requests.py").relative_to(SIM).as_posix()
        # The attribution generator reaches the repo root (its layout module,
        # the schematic and the extracts) from its own location: mirror that.
        _mirror_generators(root / "sim", (item5,))
        tmp = _mirror_attribution(root)
        klt = tmp / CORE_KLT.relative_to(SIM)

        corners = tmp / "harness" / "corners.py"
        corners.write_text(
            corners.read_text()
            + "\nimport dataclasses\n"
            "\nDEFAULT_RAILS = tuple("
            "dataclasses.replace(rail, extra_v=()) for rail in DEFAULT_RAILS)\n"
        )

        out = root / "attribution-out"
        item5 = klt / "gen_requests.py"
        with self.subTest(generator=item5.name):
            proc = subprocess.run(
                [sys.executable, str(item5)], capture_output=True, text=True, cwd=root
            )
            self.assertEqual(
                proc.returncode,
                0,
                f"{item5} failed:\n{proc.stdout}\n{proc.stderr}",
            )
        with self.subTest(generator=ATTRIBUTION_SCRIPT):
            proc = _run_attribution(root, out)
            self.assertEqual(
                proc.returncode,
                0,
                f"{ATTRIBUTION_SCRIPT} failed:\n{proc.stdout}\n{proc.stderr}",
            )
        self.assertEqual(len(list(klt.glob("request-*.json"))), 7)
        self.assertEqual(len(list(out.glob("request-*.json"))), 4)


class DefaultProcessSetHasOneDefinition(unittest.TestCase):
    """The `klt sim` requests' default process set is the harness's own (#757).

    Until #757 ``harness/klt_request.py`` carried a ``"mos"`` literal
    (``DEFAULT_PROCESS_SET``) beside the harness's ``DEFAULT_CORNER_SET``, so
    flipping the harness default to ``full`` moved ``resolve_corners`` and
    left every default-following `klt sim` request on the five MOS corners.
    Editing the sandbox *contents* of ``CORNER_SETS["mos"]`` cannot tell a
    generator that reads ``corners.DEFAULT_CORNER_SET`` from one indexing a
    ``"mos"`` literal of its own: both land on the same entry. This edits the
    *key* instead -- the one change that tells the two apart, with ``mos``
    itself left exactly as committed -- and, since #963, appends the
    temperature and rail edits ``UnshardedDriveRequestsFollowTheHarnessGrid``
    had made in a mirror of its own, so that one regeneration classifies
    every tracked request: one that takes the default follows it, one that
    names its corners does not move, and the unsharded drive requests -- the
    PEX pair, both post-layout facets and the oxide-safety facet, which read
    the whole grid through ``harness/klt_drive.py`` (#731, #755) -- carry the
    edited temperature and supply axes as well.
    """

    # ``corners.CORNER_SETS["full"]``, typed out on purpose: the expected axis
    # must not be read off the very sandbox under test.
    FULL = ["tt", "ff", "ss", "fs", "sf", "res_ff", "res_ss", "bjt_ff", "bjt_ss"]
    # One more temperature than the committed default, between two of its own.
    TEMPERATURES = [-40.0, 27.0, 85.0, 125.0]

    # The one generator directory, relative to sim/, whose requests name their
    # corners and must not move: the item-5 schematic shards, whose builder
    # (``harness.klt_drive.schematic_request``) the attribution point builds
    # on with its own selection. Their committed bytes are the expectation.
    # Everything else takes the default -- the PEX generator nested under the
    # same klt/ since #731, and the oxide-safety generator since #755 moved it
    # onto ``klt_drive``.
    NAMES_ITS_CORNERS = frozenset({"gate-driver-core-drive-with-uvlo/klt"})
    # The startup negative control pins its single deterministic point by name
    # (tt/27 C) while the rest of the study takes the default.
    STARTUP_CONTROL = (
        "uvlo-reference-study/klt/request-startup-deadinit-2v0-nokick.json"
    )
    # The generator directories, relative to sim/, whose every request takes
    # the harness grid through ``harness/klt_drive.py``: the PEX pair, both
    # post-layout facets' nominal and stretch tiers, and the oxide-safety
    # facet. Their requests carry the nine processes above beside the edited
    # temperatures and, per tier, the rail points below.
    GRID_DIRECTORIES = frozenset({
        "gate-driver-core-drive-with-uvlo/klt/pex",
        "gate-driver-core-drive-postlayout/klt",
        "gate-driver-core-drive-with-uvlo-postlayout/klt",
        "level-shifter-oxide-safety-postlayout/klt",
    })
    # The one of those whose checks are tier-independent, so each of its
    # requests carries the whole grid -- the nominal and the stretch rail
    # points together -- rather than one tier per file.
    WHOLE_GRID = frozenset({"level-shifter-oxide-safety-postlayout/klt"})
    # The rail arrays of each tier under the edited rails: +/-5 % around each
    # nominal; the two opt-in ``vdrv`` stretch points with ``vlogic`` held at
    # its nominal; and, for the oxide-safety requests, the two concatenated
    # per rail, nominal first.
    SUPPLY_V = {
        "nominal": {
            "vsup_logic": [3.135, 3.3, 3.465],
            "vsup_drv": [4.75, 5.0, 5.25],
        },
        "stretch": {"vsup_logic": [3.3, 3.3], "vsup_drv": [6.0, 6.6]},
        "whole": {
            "vsup_logic": [3.135, 3.3, 3.465, 3.3, 3.3],
            "vsup_drv": [4.75, 5.0, 5.25, 6.0, 6.6],
        },
    }

    def _regenerate_under_full(self) -> pathlib.Path:
        """Regenerate under the edited harness grid; return the sandbox.

        The sandbox mirrors ``sim/`` with the default corner set ``full``,
        the default temperatures ``TEMPERATURES``, and the rails rebuilt on a
        +/-5 % tolerance with a second opt-in ``vdrv`` stretch point. The
        rails are rebuilt rather than the tolerance alone overridden: the
        module's own ``DEFAULT_RAILS`` bound the committed tolerance where it
        was defined, so the override would not reach them otherwise.
        """
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        tmp = pathlib.Path(tmpdir.name)
        _mirror_generators(tmp)

        corners = tmp / "harness" / "corners.py"
        corners.write_text(
            corners.read_text()
            + '\nDEFAULT_CORNER_SET = "full"\n'
            f"\nDEFAULT_TEMPERATURES_C = {tuple(self.TEMPERATURES)!r}\n"
            "\nDEFAULT_SUPPLY_TOLERANCE = 0.05\n"
            "\nDEFAULT_RAILS = (\n"
            '    Rail("vlogic", 3.3, DEFAULT_SUPPLY_TOLERANCE),\n'
            '    Rail("vdrv", 5.0, DEFAULT_SUPPLY_TOLERANCE, extra_v=(6.0, 6.6)),\n'
            ")\n"
        )

        tracked = _tracked_requests()
        for script in SCRIPTS:
            proc = _run_generator(tmp, script)
            self.assertEqual(
                proc.returncode,
                0,
                f"{script} failed to run under the edited harness grid:\n"
                f"{proc.stdout}\n{proc.stderr}",
            )
        written = _written_requests(tmp)
        self.assertEqual(written, sorted(rel for files in tracked.values() for rel in files))
        return tmp

    @staticmethod
    def _process_names(path: pathlib.Path) -> list[str]:
        request = json.loads(path.read_text())
        return [entry["name"] for entry in request["corners"]["process"]]

    def _assert_grid_axes(self, tmp: pathlib.Path, rel: str) -> None:
        """Hold one unsharded request's temperature and supply axes to the edit.

        The tier is per file for the PEX and post-layout requests --
        ``stretch`` where the file name says so, ``nominal`` otherwise -- and
        the two concatenated, nominal first, for the oxide-safety requests,
        whose checks are tier-independent.
        """
        if pathlib.Path(rel).parent.as_posix() in self.WHOLE_GRID:
            tier = "whole"
        else:
            name = pathlib.Path(rel).name
            tier = "stretch" if "request-stretch" in name else "nominal"
        axes = json.loads((tmp / rel).read_text())["corners"]
        self.assertEqual(
            axes["temperature_c"],
            self.TEMPERATURES,
            f"{rel} takes the harness default temperatures and must follow "
            "corners.DEFAULT_TEMPERATURES_C, but did not",
        )
        self.assertEqual(
            axes["supply_v"],
            self.SUPPLY_V[tier],
            f"{rel} takes the harness rails and must follow corners.DEFAULT_RAILS "
            f"at the {tier} tier, but did not",
        )

    def test_a_default_key_edit_moves_exactly_the_requests_that_take_it(self) -> None:
        """One regeneration under the edited harness grid
        classifies every request.

        Each tracked request is read back off the one sandbox in one of three
        groups, each under its own ``subTest``: a request that takes the
        default carries the nine ``full`` processes, and a request of one of
        the four unsharded generators also the edited temperatures and the
        rail points of its tier; a schematic shard that names its corners
        keeps its committed bytes; and the startup control keeps ``tt``.
        Until #814 the last two groups were a second test that staged the same
        sandbox and ran all seven generators again; until #963 the grid axes
        were ``UnshardedDriveRequestsFollowTheHarnessGrid``'s own test, which
        staged a second mirror and ran those four generators again.
        """
        tmp = self._regenerate_under_full()
        moved = [
            rel
            for files in _tracked_requests().values()
            for rel in files
            if pathlib.Path(rel).parent.as_posix() not in self.NAMES_ITS_CORNERS
            and rel != self.STARTUP_CONTROL
        ]
        self.assertTrue(moved)
        grid = set()
        for rel in moved:
            with self.subTest(request=rel):
                self.assertEqual(
                    self._process_names(tmp / rel),
                    self.FULL,
                    f"{rel} takes the harness default process set and must follow "
                    "corners.DEFAULT_CORNER_SET, but did not",
                )
                directory = pathlib.Path(rel).parent.as_posix()
                if directory in self.GRID_DIRECTORIES:
                    grid.add(directory)
                    self._assert_grid_axes(tmp, rel)
        self.assertEqual(
            grid,
            self.GRID_DIRECTORIES,
            "every unsharded generator directory must own a tracked request read "
            "back under the edited grid",
        )
        kept = [
            rel
            for files in _tracked_requests().values()
            for rel in files
            if pathlib.Path(rel).parent.as_posix() in self.NAMES_ITS_CORNERS
        ]
        self.assertTrue(kept)
        for rel in kept:
            with self.subTest(request=rel):
                self.assertEqual(
                    (tmp / rel).read_bytes(),
                    (SIM / rel).read_bytes(),
                    f"{rel} names its own corners and must not follow the harness "
                    "default, but changed under it",
                )
        with self.subTest(request=self.STARTUP_CONTROL):
            self.assertEqual(self._process_names(tmp / self.STARTUP_CONTROL), ["tt"])


class DriveGeneratorsShareTheHarnessResolver(EditedManifestSandbox):
    """Both drive paths resolve bounds with the harness's one function (#733).

    ``PostlayoutDriveRequestsMatchTheirManifests`` restates the inheritance
    rule on purpose, as an oracle for the committed bytes. This pins the
    structure behind it: the schematic and the post-layout drive builders --
    both ``harness/klt_drive.py``'s, since #760 for the post-layout CLIs and
    #778 for the schematic ones -- and ``report.evaluate_checks``, which
    judges the local evidence, each take a check's bound from
    ``harness.testbench.effective_limits``, so one edit to the rule moves a
    request and its record together.

    Verified by output, not by import identity (issue #858, the operator's
    ruling of 2026-12-16). Until then the one test here held
    ``report.effective_limits`` and ``klt_drive.effective_limits`` to the
    resolver's own object, so a consumer that reached the same function
    through the ``testbench`` module -- grading the same numbers -- failed on
    an attribute error, while no call site was ever run. The sandbox copy of
    ``harness/testbench.py`` now gets its resolver wrapped, as #836 and #840
    append their edits to a mirrored module: ``WRAPPER`` resolves the
    manifests' nominal ``COMMITTED_FLOOR_A`` source-current floor to
    ``MOVED_FLOOR_A``. The three drive CLIs run in that sandbox -- the
    schematic one, and each post-layout bench's -- and the ``ipeak_source_a``
    floor is read back off the three nominal requests in ``REQUESTS``, the
    ones no decision record overrides (DR-0020 lowers
    ``request-nominal-ss-cold-low.json``'s). Then ``EVALUATOR`` runs
    ``report.evaluate_checks`` from the same sandbox in a fresh process on
    one nominal result measured at ``MEASURED_A`` -- between the two floors,
    so it clears the committed one and misses the wrapped one -- graded by
    the plain drive bench's manifest, and its failures are read back. A
    path that re-types the rule, or reads it from a module of its own,
    leaves its floor at 0.5 A or its verdict empty and fails here; how a
    path imports the resolver is no longer its concern. The resolver's own
    contract stays with ``test_harness_checks.py``'s ``EffectiveLimitsTests``.

    Issue #1164. The sandbox stages those three generators alone -- the
    keys of ``REQUESTS``, the tuple the test launches -- rather than all
    seven registered: an unavailable UVLO startup script, which no drive
    CLI reads, failed this test at setup before any of the three ran.
    """

    SCHEMATIC = "gate-driver-core-drive-with-uvlo"
    DRIVE = "gate-driver-core-drive-postlayout"
    UVLO = "gate-driver-core-drive-with-uvlo-postlayout"
    REQUESTS = {
        f"{SCHEMATIC}/klt/gen_requests.py": f"{SCHEMATIC}/klt/request-nominal-main.json",
        f"{DRIVE}/klt/gen_requests.py": f"{DRIVE}/klt/request-nominal.json",
        f"{UVLO}/klt/gen_requests.py": f"{UVLO}/klt/request-nominal.json",
    }
    COMMITTED_FLOOR_A = 0.5
    MOVED_FLOOR_A = 0.625
    MEASURED_A = 0.6
    WRAPPER = f"""
_committed = effective_limits


def effective_limits(check, stretch):
    limits = _committed(check, stretch)
    if not stretch and limits.get("min") == {COMMITTED_FLOOR_A!r}:
        limits["min"] = {MOVED_FLOOR_A!r}
    return limits
"""
    EVALUATOR = """
import json
import pathlib
import sys

sim = pathlib.Path(sys.argv[1]).resolve()
sys.path.insert(0, str(sim))
from harness import report
from harness.corners import CORNERS, PvtPoint, Rail
from harness.runner import PointResult

manifest = json.loads((sim / sys.argv[2] / "testbench" / "tb.json").read_text())
point = PvtPoint(
    corner=CORNERS["tt"], temp_c=27.0, supplies={"vlogic": 3.3, "vdrv": 5.0}
)
measured = PointResult(
    point=point,
    status="ok",
    measurements={"ipeak_source_a": float(sys.argv[3])},
)
rails = (Rail("vlogic", 3.3, 0.10), Rail("vdrv", 5.0, 0.10, extra_v=(6.0,)))
print(json.dumps(report.evaluate_checks(
    {"ipeak_source_a": manifest["checks"]["ipeak_source_a"]}, [measured], {}, rails)))
"""

    def _wrap_resolver(self, sim: pathlib.Path) -> None:
        """Give the sandbox's resolver module its temporary input."""
        testbench = sim / "harness" / "testbench.py"
        testbench.write_text(testbench.read_text() + self.WRAPPER)

    def _floor(self, sim: pathlib.Path, request: str):
        """The ``ipeak_source_a`` limits of the sandbox ``request``."""
        rows = {
            row["name"]: row
            for row in json.loads((sim / request).read_text())["measurements"]
        }
        return rows["ipeak_source_a"].get("limits")

    def _verdict(self, sim: pathlib.Path, slug: str) -> list[dict]:
        """The local evaluator's failures on the nominal point."""
        proc = subprocess.run(
            [
                sys.executable,
                "-c",
                self.EVALUATOR,
                str(sim),
                slug,
                str(self.MEASURED_A),
            ],
            capture_output=True,
            text=True,
            check=False,
            cwd=sim,
        )
        self.assertEqual(
            proc.returncode,
            0,
            "report.evaluate_checks failed to run in the sandbox:\n"
            f"{proc.stdout}{proc.stderr}",
        )
        return json.loads(proc.stdout)

    def test_the_resolved_floor_reaches_each_drive_request_and_the_local_verdict(
        self,
    ) -> None:
        _, sim = self._sandbox(scripts=self.REQUESTS)
        self._wrap_resolver(sim)
        for script in self.REQUESTS:
            self._generate_ok(sim, script)
        for request in self.REQUESTS.values():
            with self.subTest(request=request):
                self.assertEqual(
                    self._floor(sim, request), {"min": self.MOVED_FLOOR_A}
                )
        with self.subTest(consumer="report.evaluate_checks"):
            self.assertEqual(
                self._verdict(sim, self.DRIVE),
                [
                    {
                        "measurement": "ipeak_source_a",
                        "kind": "min",
                        "bound": "nominal",
                        "limit": self.MOVED_FLOOR_A,
                        "value": self.MEASURED_A,
                        "at": "tt_27c_vlogic3p30v-vdrv5p00v",
                    }
                ],
            )


class OxideTransientEdit:
    """The oxide-safety manifest's transient edit (#781), one definition for
    the classes that apply it.

    ``_lengthen`` uses ``_restated`` to find the manifest's ``COMMITTED``
    command exactly once and extend its stop time from 200 ns to 250 ns.
    ``_wave`` reads the step the edit moves back off a request; ``SLUG``,
    ``GENERATOR`` and ``KLT`` name the generator whose manifest carries the
    line. ``GeneratorsRejectMalformedTransientCommands`` (#938) restates the
    manifest from here, and ``OxideSafetyRequestsFollowTheManifestMeasCards``
    (#789) applies the edit in its combined run, reading the shared parser's
    reach off the same run since #871: the #781 class's in-process identity
    check, which held the generator to one import style, went with its
    loader and left this. A fixture, not a test: no ``test_*`` method is
    defined here.
    """

    SLUG = "level-shifter-oxide-safety-postlayout"
    GENERATOR = f"{SLUG}/klt/gen_requests.py"
    KLT = f"{SLUG}/klt"
    COMMITTED = "tran 20p 200n"

    @staticmethod
    def _wave(request: dict) -> dict:
        """The request's one `wave` step."""
        return request["analysis_steps"][0]

    def _lengthen(self, tb) -> None:
        """The edit: the sweep's stop time, 200 ns -> 250 ns."""
        self._restated(tb, self.COMMITTED, ["tran 20p 250n"])


class GeneratorsRejectMalformedTransientCommands(EditedManifestSandbox):
    """Each drive and oxide-safety CLI requires one tran command with arguments."""

    def test_generation_refuses_a_missing_bare_or_double_tran_command(self) -> None:
        """Each CLI refuses the three malformed commands, writing nothing.

        The attribution CLI builds its controls on the schematic manifest
        too, so the bare ``tran`` command refused there is offered to it as
        well: in the tree the item-5 and PEX CLIs have just refused in, the
        attribution inputs added and the CLI run into a fresh output
        directory (``_attribution_refuses``, issue #1109). Each sandbox
        stages the facet's generators alone, the tuple the case launches
        (issue #1126).
        """
        drive = DriveTransientEdit
        oxide = OxideTransientEdit
        facets = [
            (slug, drive.COMMITTED, scripts)
            for slug, scripts in drive.GENERATORS.items()
        ]
        facets.append((oxide.SLUG, oxide.COMMITTED, (oxide.GENERATOR,)))

        for slug, command, scripts in facets:
            for case, lines in (
                ("missing", []),
                ("bare", ["tran"]),
                ("duplicate", [command, command]),
            ):
                with self.subTest(facet=slug, case=case):
                    edit = partial(self._restated, command=command, lines=lines)
                    root, sim = self._sandbox((slug, edit), scripts=scripts)
                    for script in scripts:
                        with self.subTest(script=script):
                            proc = _run_generator(sim, script)
                            self.assertNotEqual(
                                proc.returncode, 0, f"{proc.stdout}\n{proc.stderr}"
                            )
                            self.assertIn("tran", proc.stderr)
                            self.assertEqual(
                                _written_requests(sim),
                                [],
                                "a refused generator must write nothing",
                            )
                    if case == "bare" and slug == drive.SCHEMATIC:
                        with self.subTest(generator="gen_attribution_requests.py"):
                            self._attribution_refuses(
                                root, "tran", "a bare tran command"
                            )


class DriveRequestsFollowTheManifestUvloProbes(
    DriveTransientEdit, EditedManifestSandbox
):
    """The drive requests sample UVLO where their manifest samples (#784).

    The classes above read every bound, sweep axis and transient command of
    a drive request back to its manifest, but the UVLO probes -- the rows
    every with-uvlo request reports under the fixed names
    ``uvlo_lockout_at_in_high`` and friends -- had their ``FIND`` commands
    typed out in ``harness/klt_drive.py`` at 200 ns until #784, while both
    with-uvlo manifests carried the same commands as the ``meas tran`` lines
    ``measure`` aliases the probes to: the lines the harness renders into
    every local deck. A manifest's sample time could therefore move and
    leave the requests reporting the same names for a different instant of
    the input pulse, and no comparison could see it. ``uvlo_probes`` now
    reads each probe's command through its manifest alias, so these tests
    edit a sandbox sample time, regenerate, and read the probes back off
    the requests. The four attribution controls take that edit and the #761
    class's transient edit through the one CLI run (#913); since #925 the
    seventeen drive requests take both through the one sandbox and the four
    generator runs as well, each read back for its ``analysis`` and its
    probes on its own, and since #932 the schematic manifest's
    source-current bounds are tightened in that sandbox too, each read back
    for its graded rows as well. Since #946 the class stands on
    ``DriveTransientEdit`` for that edit, as the #686 class does, and since
    #956 for the facets' names too, which were the #761 class's.

    Since #956 the same run reads the shared transient parser's reach off
    each of the 17 requests, as the oxide-safety pair's does (#871, in
    ``OxideSafetyRequestsFollowTheManifestMeasCards``). The #761 class,
    ``DriveRequestsFollowTheManifestTransientCommand``, called the two
    builders in process under a patched ``transient_analysis``, held them
    to an exact call list and read the patch back off what they returned;
    the writer that serializes a builder's result and every emitted
    request stayed outside it, so a writer that assembled the same
    ``analysis`` off the manifest without the parser passed every test. The
    sandbox's ``harness/klt_drive.py`` now wraps the real parser to add
    ``PARSER_MARK`` to the ``analysis`` it returns, and each request's
    ``analysis`` must be ``WRAPPED``: the moved command under that field. A
    harmless ``let`` grading command stands first in each edited manifest,
    where the committed ones carry the ``tran`` command first, so the
    output still shows the local grading lines staying out of the
    ``analysis``, the #761 class's grading-line assertion.
    """

    #: The test-only field the sandbox's parser wrapper adds to the
    #: ``analysis`` it returns, and the ``analysis`` every request carries
    #: in the combined run: the edited manifests supply the kind and the
    #: stop time, the wrapper its mark.
    PARSER_MARK = "_test_shared_parser"
    WRAPPED = {**DriveTransientEdit.MOVED, PARSER_MARK: True}
    #: A grading line the local harness renders into every deck and a
    #: request leaves out of ``analysis``. It is put first in each edited
    #: manifest, ahead of the ``tran`` command the committed manifests
    #: carry first, so a request that took its command from the manifest's
    #: first line shows it.
    GRADING = "let grading_stays_local = 1"
    #: Each bench's probes as its requests carry them -- (fleet measurement
    #: name, probed node) -- typed out on purpose: the expectation must not
    #: be read off the generator or the manifest under test. The schematic
    #: bench reports lockout on the hierarchical node and OUT; the extracted
    #: bench all three, its lockout node the flat one.
    SCHEMATIC_PROBES = (
        ("uvlo_lockout_at_in_high", "x3.lockout"),
        ("uvlo_vout_at_in_high_v", "OUT"),
    )
    EXTRACTED_PROBES = (
        ("uvlo_lockout_at_in_high", "x3_lockout"),
        ("uvlo_vout_at_in_high_v", "OUT"),
        ("uvlo_vdrv_at_in_high_v", "VDD_DRV"),
    )
    #: What the shared filter leaves of the schematic rows for the PEX pair
    #: and the attribution controls: the hierarchical lockout probe is
    #: dropped, OUT stays.
    FLAT_PROBES = SCHEMATIC_PROBES[1:]
    #: The sample times the edits move each manifest's probes to.
    SCHEMATIC_AT = "225n"
    EXTRACTED_AT = "250n"
    #: The ``ipeak_source_a`` limits a schematic request carries under the
    #: edit at its tier, and the one shard whose ratified floor stays
    #: beneath the new ceiling -- typed out on purpose like the probes, so
    #: the expectation is read neither off the manifest under test nor off
    #: the generator. DR-0020 keeps the 0.45 A floor of the ss / -40 C
    #: low-line shard; DR-0016's 0.85 A sink floor on the hot slow stretch
    #: shard is no part of the edit, the sink row being untouched, and stays
    #: the committed one.
    TIGHTENED_SOURCE = {
        "nominal": {"min": 0.6, "max": 2.0},
        "stretch": {"min": 1.1, "max": 2.0},
    }
    DR_0020_SHARD = "request-nominal-ss-cold-low.json"
    DR_0020_SOURCE = {"min": 0.45, "max": 2.0}

    def _resample(self, tb, at: str) -> None:
        """The edit: the three probe commands' sample time -> ``at``.

        Only the ``meas tran`` FIND lines move; the ``tran`` command, the
        timing rows and the ``measure`` aliases stay as committed. A probe
        card is found and rewritten by its tokens, the way ``meas_card``
        reads them (issue #895): the ``FIND`` kind without regard to case,
        the ``AT=`` argument whatever its value, and whatever whitespace
        separates the tokens. Matching the committed spelling instead let a
        respelled manifest -- ``fInD``, a tab before ``At=`` -- leave every
        generated request byte-identical while both probe tests failed
        here, at the card count.
        """

        def is_probe(command):
            tokens = command.split()
            return (
                [token.lower() for token in tokens[:2]] == ["meas", "tran"]
                and len(tokens) > 3
                and tokens[3].lower() == "find"
            )

        def resampled(command):
            tokens = command.split()
            ats = [
                index
                for index, token in enumerate(tokens[5:], start=5)
                if token.lower().startswith("at=")
            ]
            self.assertEqual(len(ats), 1, f"{command!r}: one AT= argument")
            tokens[ats[0]] = f"AT={at}"
            return " ".join(tokens)

        probes = [command for command in tb["analyses"] if is_probe(command)]
        self.assertEqual(len(probes), 3)
        tb["analyses"] = [
            resampled(command) if is_probe(command) else command
            for command in tb["analyses"]
        ]

    def _schematic_sample(self, tb) -> None:
        """The schematic edit: the probes' sample time, 200 ns -> 225 ns."""
        self._resample(tb, self.SCHEMATIC_AT)

    def _extracted_sample(self, tb) -> None:
        """The extracted edit: the probes' sample time, 200 ns -> 250 ns."""
        self._resample(tb, self.EXTRACTED_AT)

    def _tighten(self, tb) -> None:
        """The edit: the source-current floor raised at both tiers and a
        ceiling added -- 0.5 A -> 0.6 A nominal, 1.0 A -> 1.1 A stretch,
        2.0 A at both. Only ``checks`` move: the ``analyses`` lines the
        other two edits rewrite stay as committed. The ceiling applies on
        the DR-0020 shard too, under its own floor."""
        tb["checks"]["ipeak_source_a"].update(min=0.6, max=2.0, stretch={"min": 1.1})

    def _grade(self, tb) -> None:
        """The edit: a harmless ``let`` grading command first in ``analyses``.

        No request may show it (#956): a request carries the simulation
        alone, and the ``let`` / ``meas`` lines that grade the local sweep
        stay with the local harness. Standing ahead of the ``tran``
        command, it is what a request assembling its ``analysis`` off the
        manifest's first line would run.
        """
        tb["analyses"].insert(0, self.GRADING)

    @classmethod
    def _wrap_parser(cls, sim: pathlib.Path) -> None:
        """Wrap ``transient_analysis`` in the sandbox's ``harness/klt_drive.py``.

        The wrapper calls the real parser and adds ``PARSER_MARK`` to the
        ``analysis`` it returns (#956), so a request whose ``analysis``
        carries the field took its command through that module's parser --
        bound by ``from harness.klt_drive import transient_analysis`` or
        read off the module at the call, the wrapper being the name both
        resolve to once the module has run -- and one whose ``analysis``
        was assembled off the manifest, or anywhere but that function, did
        not, its bytes matching or not.
        """
        klt_drive = sim / "harness" / "klt_drive.py"
        klt_drive.write_text(
            klt_drive.read_text()
            + "\n\n_transient_analysis = transient_analysis\n"
            "\n\n"
            "def transient_analysis(tb):\n"
            "    analysis = _transient_analysis(tb)\n"
            f"    return {{**analysis, {cls.PARSER_MARK!r}: True}}\n"
        )

    @classmethod
    def _probe_rows(cls, probes, at: str) -> dict:
        """The probe rows a request carries when its manifest samples at ``at``."""
        return {
            name: f".meas tran {name} FIND v({node}) AT={at}" for name, node in probes
        }

    @staticmethod
    def _probes(request: dict) -> dict:
        """A request's probe rows: ``{measurement name: spice}``."""
        return {
            m["name"]: m.get("spice")
            for m in request["measurements"]
            if m["name"].startswith("uvlo_")
        }

    @staticmethod
    def _limits(request: dict) -> dict:
        """A request's graded rows: ``{measurement name: limits}``."""
        return {
            m["name"]: m["limits"] for m in request["measurements"] if "limits" in m
        }

    @classmethod
    def _source_limits(cls, rel: str) -> dict:
        """The graded rows the request ``rel`` carries differently under
        the edit: the schematic bench's ``ipeak_source_a`` at its tier,
        DR-0020's shard keeping its ratified floor; none for the post-layout
        benches, whose manifests the sandbox leaves as committed."""
        if not rel.startswith(f"{cls.SCHEMATIC}/"):
            return {}
        name = pathlib.Path(rel).name
        if name == cls.DR_0020_SHARD:
            return {"ipeak_source_a": cls.DR_0020_SOURCE}
        tier = "stretch" if name.startswith("request-stretch") else "nominal"
        return {"ipeak_source_a": cls.TIGHTENED_SOURCE[tier]}

    @classmethod
    def _without_probes(cls, request: dict) -> dict:
        """A request with its probe commands blanked, so two requests that
        differ only in where the probes sample compare equal."""
        return {
            **request,
            "measurements": [
                {**m, "spice": ""} if m["name"].startswith("uvlo_") else m
                for m in request["measurements"]
            ],
        }

    @classmethod
    def _edited(cls, committed: dict, probes: dict, limits: dict) -> dict:
        """A committed request under the three edits: the ``analysis``
        moved and marked, the probe rows carrying ``probes`` and the graded
        rows named in ``limits`` carrying those, so a regenerated request
        that moved anything else compares unequal."""

        def edited(row):
            if row["name"] in probes:
                return {**row, "spice": probes[row["name"]]}
            if row["name"] in limits:
                return {**row, "limits": limits[row["name"]]}
            return row

        return {
            **committed,
            "analysis": cls.WRAPPED,
            "measurements": [edited(m) for m in committed["measurements"]],
        }

    def test_a_longer_command_later_samples_and_tighter_limits_move_every_drive_request(
        self,
    ) -> None:
        """Three edits, three manifests, all 17 requests -- each through the
        shared transient parser.

        One sandbox carries ``DriveTransientEdit``'s lengthening on all three
        manifests -- the stop time, 700 ns -> 800 ns -- this class's
        resampling on the two with-uvlo ones -- the schematic bench's probes
        to 225 ns, the extracted bench's to 250 ns -- and, since #932, the
        schematic manifest's source-current bounds tightened: the floor
        0.5 A -> 0.6 A nominal and 1.0 A -> 1.1 A stretch, a 2.0 A ceiling
        at both tiers. The four generators run once. Each of the seven
        shards, the two PEX requests and the eight post-layout requests is
        read back for its ``analysis``, its probes and its graded rows on
        their own, three output fields, and then held whole to its committed
        document under those three edits, so a corner, another bound, an
        option or the PEX pair's host count that moved besides them fails
        here. The nine schematic requests take the tightened
        ``ipeak_source_a`` row at their tier: DR-0020's shard keeps its
        ratified 0.45 A floor under the ceiling, and DR-0016's hot slow
        stretch shard its 0.85 A sink floor, the sink row being no part of
        the edit. The post-layout benches' manifests are not edited, so
        their graded rows stay the committed ones. The PEX pair keeps the
        flat OUT probe alone, and the plain drive facet's manifest carries
        no probe: there the analysis is the only change.

        Since #956 the sandbox's ``harness/klt_drive.py`` wraps
        ``transient_analysis`` -- the real parser, its result given a
        test-only field -- and a harmless ``let`` grading command stands
        first in each edited manifest, ahead of the ``tran`` command. Every
        request's ``analysis`` must be ``WRAPPED``, the moved command under
        that field: one assembled off the manifest without the parser
        leaves the field off, its bytes matching or not, and one that let
        a grading line in shows it here.

        Issue #1164. The sandbox stages those four generators alone --
        ``GENERATORS`` flattened into the one tuple the launch loop runs --
        not all seven registered, so an unavailable UVLO startup script,
        which none of the four reads, no longer fails the run at setup.
        """
        scripts = tuple(
            script for facet in self.GENERATORS.values() for script in facet
        )
        _, sim = self._sandbox(
            (self.SCHEMATIC, self._lengthen),
            (self.SCHEMATIC, self._schematic_sample),
            (self.SCHEMATIC, self._tighten),
            (self.SCHEMATIC, self._grade),
            (self.DRIVE, self._lengthen),
            (self.DRIVE, self._grade),
            (self.UVLO, self._lengthen),
            (self.UVLO, self._extracted_sample),
            (self.UVLO, self._grade),
            scripts=scripts,
        )
        self._wrap_parser(sim)
        for script in scripts:
            self._generate_ok(sim, script)

        shards = f"{self.SCHEMATIC}/klt"
        expected = {
            shards: self._probe_rows(self.SCHEMATIC_PROBES, self.SCHEMATIC_AT),
            f"{shards}/pex": self._probe_rows(self.FLAT_PROBES, self.SCHEMATIC_AT),
            f"{self.UVLO}/klt": self._probe_rows(
                self.EXTRACTED_PROBES, self.EXTRACTED_AT
            ),
            f"{self.DRIVE}/klt": {},
        }
        tracked = _tracked_requests()
        moved = 0
        for directory, probes in expected.items():
            for rel in tracked[directory]:
                moved += 1
                with self.subTest(request=rel):
                    regenerated = json.loads((sim / rel).read_text())
                    committed = json.loads((SIM / rel).read_text())
                    limits = self._source_limits(rel)
                    self.assertEqual(
                        regenerated["analysis"],
                        self.WRAPPED,
                        "the request must take its command through "
                        "harness/klt_drive's transient_analysis, which the "
                        "sandbox wraps to mark the analysis it returns",
                    )
                    self.assertEqual(self._probes(regenerated), probes)
                    self.assertEqual(
                        self._limits(regenerated), {**self._limits(committed), **limits}
                    )
                    # and nothing but the three edits moves
                    self.assertEqual(
                        regenerated, self._edited(committed, probes, limits)
                    )
        # 7 schematic shards + 2 PEX + 4 + 4 post-layout requests
        self.assertEqual(moved, 17)

    def _generate_attribution(
        self, *edits
    ) -> tuple[pathlib.Path, subprocess.CompletedProcess]:
        """The attribution CLI's output directory and its run on the edited
        schematic manifest.

        Issue #1164. No registered generator is staged (``scripts=()``): the
        CLI is the sandbox's one launch, and ``_mirror_attribution`` stages
        the schematic bench's manifest, circuit body and switch deck before
        the edits rewrite the manifest, so an unavailable sibling generator,
        which it never runs, cannot fail the setup.
        """
        root, _ = self._sandbox(
            *((self.SCHEMATIC, edit) for edit in edits),
            attribution=True,
            scripts=(),
        )
        out = root / "attribution-out"
        return out, _run_attribution(root, out)

    def test_the_attribution_controls_follow_the_schematic_manifest(self) -> None:
        """The four controls stand on the schematic bench's request builder.

        Both manifest edits reach them through the one CLI run (#913): the
        sweep lengthened to 800 ns (#761) and the probes resampled to 225 ns,
        on disjoint ``analyses`` lines. Through the shared filter they keep
        one probe -- OUT, never the hierarchical lockout node -- and it must
        follow the schematic manifest the way the PEX pair's does. The stop
        time and the probe command are output fields of their own, so each
        is read back on its own for every leg, beside the comparisons the
        two edits share with the committed PEX control.
        """
        out, proc = self._generate_attribution(self._lengthen, self._schematic_sample)
        self.assertEqual(
            proc.returncode,
            0,
            f"gen_attribution_requests.py failed:\n{proc.stdout}{proc.stderr}",
        )
        self.assertEqual(len(list(out.glob("request-*.json"))), 4)
        # the envelope and every graded row are the committed PEX control's;
        # the corner is the controls' own ss / 27 C stretch point
        stretch = json.loads((CORE_KLT / "pex/request-stretch.json").read_text())
        expected = self._probe_rows(self.FLAT_PROBES, self.SCHEMATIC_AT)
        for leg in "abcd":
            with self.subTest(leg=leg):
                req = json.loads((out / f"request-{leg}.json").read_text())
                self.assertEqual(req["analysis"], self.MOVED)
                self.assertEqual(self._probes(req), expected)
                self.assertEqual(
                    self._without_probes(req)["measurements"],
                    self._without_probes(stretch)["measurements"],
                )
                for key in ("engine", "models", "options"):
                    self.assertEqual(req[key], stretch[key], key)
                self.assertEqual(
                    req["corners"],
                    {
                        "process": [
                            entry
                            for entry in stretch["corners"]["process"]
                            if entry["name"] == "ss"
                        ],
                        "temperature_c": [27.0],
                        "supply_v": stretch["corners"]["supply_v"],
                    },
                )

    def test_generation_refuses_a_probe_without_exactly_one_find_command(
        self,
    ) -> None:
        """No, two, or not a FIND ``meas tran`` command behind an alias stops
        generation before writing requests.

        The PEX and attribution generators validate the lockout probe even
        though they filter it out of their requests. The lockout card is
        found, removed and replaced by its tokens the way ``meas_card``
        reads them (issue #906): the first three whitespace-separated tokens
        without regard to case, label included. Matching the committed
        spelling instead let a respelled manifest -- ``MeAs tRaN`` -- keep
        its card through the missing edit, which the generator then
        accepted, and hid it from the duplicated, crossing and mixed-kind
        edits, which failed at their own card count.

        The attribution CLI runs on the mixed-kind edit too, from the tree
        the schematic CLIs have just refused in (``_attribution_refuses``,
        issue #1109): one of the two manifest faults that until #1092
        refused after it had created its output directory and written its
        derived poly DUT, leaving that one file and no request -- the
        other, the bare ``tran`` command, is
        ``GeneratorsRejectMalformedTransientCommands``'s. It must refuse,
        and its output directory must hold no file at all, the derived DUT
        included -- read off ``_written_files``, the listing the #1078
        class's deck refusals read. Each sandbox stages the facet's
        generators alone, the tuple the case launches (issue #1126).
        """
        lockout = ["meas", "tran", "lockout_at_in_high"]

        def is_lockout(command):
            return [token.lower() for token in command.split()[:3]] == lockout

        def commands(tb):
            return [command for command in tb["analyses"] if is_lockout(command)]

        def missing(tb):
            tb["analyses"] = [
                command for command in tb["analyses"] if not is_lockout(command)
            ]

        def duplicated(tb):
            self.assertEqual(len(commands(tb)), 1)
            tb["analyses"].append(commands(tb)[0])

        def crossing(tb):
            # a TRIG/TARG delay under the probe's label, not a FIND sample
            self.assertEqual(len(commands(tb)), 1)
            delay = (
                "meas tran lockout_at_in_high TRIG v(IN) VAL=1.65 RISE=1 "
                "TARG v(OUT) VAL=2.5 RISE=1"
            )
            tb["analyses"] = [
                delay if is_lockout(command) else command
                for command in tb["analyses"]
            ]

        def mixed_kind(tb):
            # A mixed-case TRIG/TARG delay sharing the FIND sample's label.
            self.assertEqual(len(commands(tb)), 1)
            tb["analyses"].append(
                "MeAs TrAn Lockout_At_In_High TrIg v(IN) VAL=1.65 RISE=1 "
                "TaRg v(OUT) VAL=2.5 RISE=1"
            )

        def unaliased(tb):
            del tb["measure"]["uvlo_lockout_at_in_high"]

        for case, edit in (
            ("missing", missing),
            ("duplicated", duplicated),
            ("crossing", crossing),
            ("mixed_kind", mixed_kind),
            ("unaliased", unaliased),
        ):
            for slug in (self.SCHEMATIC, self.UVLO):
                with self.subTest(case=case, facet=slug):
                    root, sim = self._sandbox(
                        (slug, edit), scripts=self.GENERATORS[slug]
                    )
                    for script in self.GENERATORS[slug]:
                        proc = _run_generator(sim, script)
                        self.assertNotEqual(
                            proc.returncode,
                            0,
                            f"a {case} lockout probe command must fail {script}, "
                            f"but it exited 0:\n{proc.stdout}{proc.stderr}",
                        )
                        self.assertIn("uvlo_lockout_at_in_high", proc.stderr)
                    written = _written_requests(sim, f"{slug}/klt")
                    self.assertEqual(
                        written, [], "a refused generator must write nothing"
                    )
                    if case == "mixed_kind" and slug == self.SCHEMATIC:
                        with self.subTest(generator="gen_attribution_requests.py"):
                            self._attribution_refuses(
                                root,
                                "uvlo_lockout_at_in_high",
                                "a mixed-kind lockout probe command",
                            )


class OxideSafetyRequestsMatchManifestAndGrid(unittest.TestCase):
    """The oxide-safety postlayout requests restate the harness bench (#559).

    Both requests must carry the harness grid's full 60 points (one request
    per DUT -- every tb.json check of this facet is tier-independent, so the
    #560 nominal/stretch split does not apply), the effective limits must
    equal the manifest's four ``checks`` exactly, the nine top-level columns
    must be the manifest's ``measure`` names, and the step/derived structure
    must preserve the harness's sampled-ratio and delay definitions (the
    19 ns / 59 ns instants, the 1.65 V / 2.5 V literal levels, the
    ``wave.hi / wave.drv`` ratio form).
    """

    SLUG = "level-shifter-oxide-safety-postlayout"
    COLUMNS = (
        "vgate_thinox_max", "vna_peak", "vnb_peak", "vccomp_dev_max",
        "vccomp_stack_max", "t_plh_ns", "t_phl_ns",
        "vout_hi_ratio", "vout_lo_ratio",
    )

    def setUp(self):
        self.tb = json.loads(
            (SIM / self.SLUG / "testbench" / "tb.json").read_text()
        )

    def _request(self, suffix):
        return json.loads(
            (SIM / self.SLUG / "klt" / f"request-{suffix}.json").read_text()
        )

    def test_limits_equal_the_tbjson_checks_and_columns_are_its_measure(self):
        for suffix in ("norcx", "rc"):
            with self.subTest(request=suffix):
                req = self._request(suffix)
                limits = {m["name"]: m.get("limits") for m in req["measurements"]}
                self.assertEqual(list(limits), list(self.COLUMNS))
                self.assertEqual(list(self.tb["measure"]), list(self.COLUMNS))
                for key, check in self.tb["checks"].items():
                    expected = {k: v for k, v in check.items()
                                if k in ("min", "max")}
                    self.assertEqual(limits[key], expected)
                # every other column is unbounded, exactly as in the records
                for name in limits:
                    if name not in self.tb["checks"]:
                        self.assertIsNone(
                            limits[name], f"{name} carries a limit the "
                            "manifest does not grade it against")

    def test_one_request_per_dut_covers_the_60_point_grid_exactly_once(self):
        for suffix, body in (("norcx", "body.spice"), ("rc", "body-rc.spice")):
            with self.subTest(request=suffix):
                req = self._request(suffix)
                self.assertEqual(req["netlist"], body)
                self.assertEqual(
                    [p["name"] for p in req["corners"]["process"]],
                    ["tt", "ff", "ss", "fs", "sf"],
                )
                self.assertEqual(
                    req["corners"]["temperature_c"], [-40.0, 27.0, 125.0]
                )
                # the harness grid tied by index: the three ±10 % pairs plus
                # the 3.3/6.0 vdrv stretch extra, never cross-producted
                self.assertEqual(
                    req["corners"]["supply_v"],
                    {
                        "vsup_logic": [2.97, 3.3, 3.63, 3.3],
                        "vsup_drv": [4.5, 5.0, 5.5, 6.0],
                    },
                )
                self.assertNotIn("analysis", req)
                steps = req["analysis_steps"]
                self.assertEqual(len(steps), 1)
                self.assertEqual(steps[0]["name"], "wave")
                self.assertEqual(
                    steps[0]["analysis"], {"kind": "tran", "args": "20p 200n"}
                )

    def test_step_preserves_the_harness_measurement_definitions(self):
        for suffix in ("norcx", "rc"):
            with self.subTest(request=suffix):
                req = self._request(suffix)
                step = req["analysis_steps"][0]
                spice = {
                    m["name"]: m["spice"]
                    for m in step["measurements"]
                    if "spice" in m
                }
                # the sampled ratios: IN_DRV at 59 ns (hi) and 19 ns (lo)
                # over the VDD_DRV denominator at 59 ns (drv) -- one solve,
                # the harness's own instants
                self.assertEqual(
                    spice["hi"], ".meas tran hi FIND v(IN_DRV) AT=59n"
                )
                self.assertEqual(
                    spice["lo"], ".meas tran lo FIND v(IN_DRV) AT=19n"
                )
                self.assertEqual(
                    spice["drv"], ".meas tran drv FIND v(VDD_DRV) AT=59n"
                )
                # the delays: the harness fragment's literal levels, verbatim
                self.assertEqual(
                    spice["t_plh"],
                    ".meas tran t_plh TRIG v(IN) VAL=1.65 RISE=1 "
                    "TARG v(IN_DRV) VAL=2.5 RISE=1",
                )
                self.assertEqual(
                    spice["t_phl"],
                    ".meas tran t_phl TRIG v(IN) VAL=1.65 FALL=1 "
                    "TARG v(IN_DRV) VAL=2.5 FALL=1",
                )
                derived = {m["name"]: m["expr"] for m in req["measurements"]}
                self.assertEqual(derived["vout_hi_ratio"], "wave.hi / wave.drv")
                self.assertEqual(derived["vout_lo_ratio"], "wave.lo / wave.drv")
                self.assertEqual(derived["t_plh_ns"], "wave.t_plh * 1e9")
                self.assertEqual(derived["t_phl_ns"], "wave.t_phl * 1e9")
                # the six thin-oxide differences and four MiM legs are the
                # manifest's own node pairs, as intermediate reductions
                exprs = {
                    m["name"]: m.get("expr")
                    for m in step["measurements"]
                    if "expr" in m
                }
                self.assertEqual(
                    exprs["dq1"], "vecmax(abs(v(IN)-v(x1_inb)))"
                )
                self.assertEqual(
                    exprs["dvc4"], "vecmax(abs(v(ANON295)-v(IN_DRV)))"
                )

class OxideSafetyCliBuildsOnce(unittest.TestCase):
    """The oxide-safety postlayout CLI builds one request for both DUTs (#1063).

    ``GeneratorsReproduceCommittedRequests`` holds both committed requests
    byte for byte and ``OxideSafetyRequestsMatchManifestAndGrid`` each
    DUT's path and grid -- but none of them says how many times one run
    builds a request. Until #1063 ``main`` called the builder once per file,
    so the RC and no-RC requests, identical but for the top-level
    ``netlist`` path, were each assembled from the same manifest, corner
    grid, transient command and bounds: aligned only because nothing changed
    between the two calls. The CLI now builds the no-RC request and derives
    the RC request from it by replacing that path in a shallow copy, which
    the shared JSON writer may serialize because it only reads what it is
    handed.

    The CLI is loaded with the builder and the JSON writer of the harness
    module replaced by recorders that call the real ones, and the builds
    and the writes are read back off that one run: one build, over the
    no-RC body, and the two files written in their order, byte for byte
    the committed requests.
    """

    SLUG = "level-shifter-oxide-safety-postlayout"
    #: The writer's order, each file with the body its request names: the
    #: built no-RC request, then the RC one derived from it.
    WRITTEN = (
        ("request-norcx.json", "body.spice"),
        ("request-rc.json", "body-rc.spice"),
    )

    def _generate(self) -> tuple[pathlib.Path, list, list]:
        """Run the CLI in-process with the harness builder and the JSON
        writer recording; return the ``klt/`` written to, the builds and
        the writes.

        The sandbox holds the CLI's script and the committed
        ``testbench/tb.json`` at their real relative paths, so the CLI,
        loaded from there, writes into the sandbox's ``klt/``.
        ``harness.klt_request.steps_envelope`` -- the one builder the CLI's
        ``request`` goes through -- and ``write_request`` are replaced for
        the CLI's run by recorders that note each call and pass it on: each
        build as its ``netlist``, each write as its ``(file name,
        netlist)``.
        """
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        klt = pathlib.Path(tmpdir.name) / self.SLUG / "klt"
        tb_path = klt.parent / "testbench" / "tb.json"
        tb_path.parent.mkdir(parents=True)
        shutil.copy2(SIM / self.SLUG / "testbench" / "tb.json", tb_path)
        klt.mkdir()
        shutil.copy2(
            SIM / self.SLUG / "klt" / "gen_requests.py", klt / "gen_requests.py"
        )

        klt_request = _load_harness("klt_request")
        build, write = klt_request.steps_envelope, klt_request.write_request
        built, written = [], []

        def recording_steps_envelope(
            netlist, corners, analysis_steps, measurements
        ):
            built.append(netlist)
            return build(netlist, corners, analysis_steps, measurements)

        def recording_write(path, request):
            written.append((path.name, request["netlist"]))
            write(path, request)

        with mock.patch.object(
            klt_request, "steps_envelope", recording_steps_envelope
        ), mock.patch.object(klt_request, "write_request", recording_write):
            cli = _load_by_path(
                klt / "gen_requests.py", "oxide_safety_gen_for_test"
            )
            cli.main()
        return cli.HERE, built, written

    def test_builds_once_and_writes_the_two_files_in_order(self) -> None:
        """One build per run, over the no-RC body, then the two committed
        requests in the writer's order."""
        klt, built, written = self._generate()
        self.assertEqual(
            built,
            ["body.spice"],
            "the oxide-safety CLI must build one request per run, over the "
            "no-RC body. The RC request is that request with the netlist "
            "path replaced, not a second assembly of the same manifest, "
            "grid, transient command and bounds",
        )
        self.assertEqual(
            written,
            list(self.WRITTEN),
            "the oxide-safety CLI must write the built no-RC request, then "
            "the RC request derived from it, each over the body its name "
            "says",
        )
        for name, _ in self.WRITTEN:
            with self.subTest(request=f"{self.SLUG}/klt/{name}"):
                self.assertEqual(
                    (klt / name).read_bytes(),
                    (SIM / self.SLUG / "klt" / name).read_bytes(),
                    "the once-per-run CLI must reproduce the committed "
                    "request byte for byte",
                )


class OxideSafetyRequestsFollowTheManifestMeasCards(
    OxideTransientEdit, EditedManifestSandbox
):
    """The oxide-safety `wave` step times and samples where its manifest does (#789).

    ``OxideTransientEdit`` is #781's half of this check: the step's ``tran``
    command, whose shared parser this class's combined run reads the reach
    of since #871 -- the sandbox's ``harness/klt_drive.py`` wraps
    ``transient_analysis``, and both requests' `wave` ``analysis`` must carry
    the wrapper's mark, where the #781 class's in-process identity check
    held the generator to one import style. The five cards that step
    carries beside it -- the two TRIG/TARG delays and the three ``FIND ...
    AT=`` samples -- stayed typed out in the generator, while the facet's own
    tb.json carried the same commands as the ``meas tran`` lines the harness
    renders into every local deck, behind ``t_plh``, ``t_phl``,
    ``vout_hi_abs``, ``vout_lo_abs`` and ``vdrv_now``. A sample time or a
    trigger level edited in the manifest therefore moved the local sweep and
    left both requests on the old one, and neither the byte comparison nor
    ``OxideSafetyRequestsMatchManifestAndGrid`` -- both over the committed
    requests -- could see it. The generator now reads each card off its
    manifest command and renders it under the step's name, so these tests
    edit sandbox commands, regenerate, and read the cards back off both
    requests' `wave` steps -- since #934 through one sandbox and the one
    generator run beside the #781 stop-time edit -- and fail generation on a
    card with no, two, or not a transient command of its kind behind its
    name. The combined run also edits each of the eleven named waveforms and
    checks its reduction in both requests (#1001), and -- since #1014 --
    swaps the two peak probes and checks each emitted peak in both requests:
    the two unbounded peak columns (``vna_peak``, ``vnb_peak``) typed their
    ``vecmax(v(...))`` operands out in the generator while the facet's own
    tb.json carried them as the ``meas tran`` MAX lines behind ``na_peak``
    and ``nb_peak`` that ``measure`` aliases the columns to, so an
    extracted-node rename moved the local sweep and left both requests on
    the old waveform with every test green. The generator now reads each
    peak through its alias off its manifest command. Each alias must name
    exactly one unwindowed transient MAX with a direct voltage probe.
    Since #1046 the combined run also edits the two checked maxima's
    ``let`` definitions -- ``thinox_worst`` and ``vccomp_dev``, the
    manifest's nested ``max`` over the transient MAX results of those
    waveforms -- and reads each translated reduction back off both requests:
    the generator spelled both nested ``max`` expressions out, so a label
    dropped from a local aggregate left both requests grading the old set.
    An aggregate naming a result no ``wave`` intermediate stands for, or
    written as anything but two-argument ``max`` calls nested over such
    results, fails generation before either write.
    The combined run also edits both sampled ratios' ``let`` quotients
    (#1041) and checks the resulting expressions. A quotient edited alone
    moves its own column alone. A ratio must define exactly one quotient of
    two sampled values. Case-only edits to those sample names preserve both
    requests byte for byte.
    Since #1077 the #606 refusal runs through the same sandbox: the whole
    ``measure`` map is compared against the generator's ``COLUMNS`` before
    a card is read or either request written, so a ``measure`` expression
    edited in the manifest -- the rising delay's ``t_plh*1e9`` made
    ``t_plh*1e6`` -- is held to the guard's own drift diagnostic and an
    empty request listing, where the case used to accept any nonzero exit
    and passed on an unrelated startup failure.
    """

    DUTS = ("norcx", "rc")
    SCRIPTS = (OxideTransientEdit.GENERATOR,)
    WAVEFORMS = (
        "dq1",
        "dq2",
        "dq3",
        "dq4",
        "dq5",
        "dq6",
        "dvc1",
        "dvc2",
        "dvc3",
        "dvc4",
        "dvcstack",
    )
    #: The edited manifest supplies the stop time. The sandbox's parser
    #: wrapper supplies the zero start time.
    WRAPPED = {"kind": "tran", "args": "20p 250n 0"}
    #: The five cards, as (step name, committed manifest command, moved
    #: manifest command, the card the moved command renders), typed out on
    #: purpose: the expectation is read off neither the generator nor the
    #: manifest under test. The high sample (59 ns -> 57 ns) and the rising
    #: delay's target (2.5 V -> 2.6 V) are the issue's own reproduction. The
    #: denominator moves to its own instant, away from the 59 ns it shares
    #: with the high sample, so ``drv`` is seen to follow ``vdrv_now`` alone.
    CARDS = (
        (
            "t_plh",
            "meas tran t_plh trig v(IN) val=1.65 rise=1 targ v(IN_DRV) val=2.5 rise=1",
            "meas tran t_plh trig v(IN) val=1.65 rise=1 targ v(IN_DRV) val=2.6 rise=1",
            ".meas tran t_plh TRIG v(IN) VAL=1.65 RISE=1 TARG v(IN_DRV) VAL=2.6 RISE=1",
        ),
        (
            "t_phl",
            "meas tran t_phl trig v(IN) val=1.65 fall=1 targ v(IN_DRV) val=2.5 fall=1",
            "meas tran t_phl trig v(IN) val=1.5 fall=1 targ v(IN_DRV) val=2.5 fall=1",
            ".meas tran t_phl TRIG v(IN) VAL=1.5 FALL=1 TARG v(IN_DRV) VAL=2.5 FALL=1",
        ),
        (
            "hi",
            "meas tran vout_hi_abs find v(IN_DRV) at=59n",
            "meas tran vout_hi_abs find v(IN_DRV) at=57n",
            ".meas tran hi FIND v(IN_DRV) AT=57n",
        ),
        (
            "lo",
            "meas tran vout_lo_abs find v(IN_DRV) at=19n",
            "meas tran vout_lo_abs find v(IN_DRV) at=21n",
            ".meas tran lo FIND v(IN_DRV) AT=21n",
        ),
        (
            "drv",
            "meas tran vdrv_now find v(VDD_DRV) at=59n",
            "meas tran vdrv_now find v(VDD_DRV) at=61n",
            ".meas tran drv FIND v(VDD_DRV) AT=61n",
        ),
    )
    #: The two checked maxima, in the step's order, as (manifest ``let``,
    #: step result, committed manifest command, moved manifest command, the
    #: expression the moved command renders), typed out on purpose as the
    #: cards are. Each moved command drops excursions the committed one
    #: grades: the thin-oxide edit is the issue's own reproduction, and the
    #: MiM one keeps two of its four legs in a single ``max``.
    AGGREGATES = (
        (
            "thinox_worst",
            "vgate_thinox_max",
            "let thinox_worst = max(max(max(mq1,mq2),max(mq3,mq4)),max(mq5,mq6))",
            "let thinox_worst = max(max(max(mq1,mq2),max(mq3,mq4)),mq5)",
            "max(max(max(dq1,dq2),max(dq3,dq4)),dq5)",
        ),
        (
            "vccomp_dev",
            "vccomp_dev_max",
            "let vccomp_dev = max(max(mvc1,mvc2),max(mvc3,mvc4))",
            "let vccomp_dev = max(mvc1,mvc3)",
            "max(dvc1,dvc3)",
        ),
    )
    #: The two sampled ratios, as (column, committed manifest command, moved
    #: manifest command, the expression the moved command renders), typed
    #: out on purpose like ``CARDS``. The high ratio's numerator is made the
    #: low sample -- the issue's own reproduction -- and the low ratio's
    #: denominator the high sample, so each column is seen to follow its own
    #: quotient and not the other's.
    RATIOS = (
        (
            "vout_hi_ratio",
            "let outhi_ratio = vout_hi_abs/vdrv_now",
            "let outhi_ratio = vout_lo_abs/vdrv_now",
            "wave.lo / wave.drv",
        ),
        (
            "vout_lo_ratio",
            "let outlo_ratio = vout_lo_abs/vdrv_now",
            "let outlo_ratio = vout_lo_abs/vout_hi_abs",
            "wave.lo / wave.hi",
        ),
    )
    #: The two peaks, in the step's order, as (column name, committed
    #: manifest command, moved manifest command, the expression the moved
    #: command renders), typed out on purpose as the cards are. The moved
    #: commands swap the two probes -- the issue's own reproduction -- so
    #: each peak is seen to follow its own command and not the other's.
    PEAKS = (
        (
            "vna_peak",
            "meas tran na_peak max v(x1_na)",
            "meas tran na_peak max v(x1_nb)",
            "vecmax(v(x1_nb))",
        ),
        (
            "vnb_peak",
            "meas tran nb_peak max v(x1_nb)",
            "meas tran nb_peak max v(x1_na)",
            "vecmax(v(x1_na))",
        ),
    )

    def _request(self, root: pathlib.Path, dut: str) -> dict:
        """One of the two requests under ``root``'s sim/ mirror.

        ``root`` is a sandbox, or ``SIM`` for a committed request.
        """
        return json.loads((root / self.KLT / f"request-{dut}.json").read_text())

    @staticmethod
    def _cards(request: dict) -> dict:
        """The request's `wave` step cards: ``{step name: spice}``."""
        step = request["analysis_steps"][0]
        return {m["name"]: m["spice"] for m in step["measurements"] if "spice" in m}

    def _replace_waveform(self, name, lines, tb):
        command = next(
            line for line in tb["analyses"] if line.startswith(f"let {name} =")
        )
        self._restated(tb, command, lines)

    @staticmethod
    def _wrap_parser(sim: pathlib.Path) -> None:
        """Wrap ``transient_analysis`` in the sandbox's ``harness/klt_drive.py``.

        The wrapper calls the real parser and appends a zero start time to
        the arguments it returns (#871), so a request whose `wave`
        ``analysis`` carries it took its command through that module's
        parser -- bound by ``from harness.klt_drive import
        transient_analysis`` or read off the module at the call, the
        wrapper being the name both resolve to once the module has run --
        and one whose command stops at the step and stop times did not: a
        generator carrying a copy of the parser never reaches the sandbox's.
        """
        klt_drive = sim / "harness" / "klt_drive.py"
        klt_drive.write_text(
            klt_drive.read_text()
            + "\n\n_transient_analysis = transient_analysis\n"
            "\n\n"
            "def transient_analysis(tb):\n"
            "    analysis = _transient_analysis(tb)\n"
            '    return {**analysis, "args": analysis["args"] + " 0"}\n'
        )

    def _move(self, tb) -> None:
        """Move the cards, aggregates and ratios, swap the peak probes,
        and give each waveform a distinct probe."""
        for _, command, moved, _ in self.CARDS + self.PEAKS + self.RATIOS:
            self._restated(tb, command, [moved])
        for _, _, command, moved, _ in self.AGGREGATES:
            self._restated(tb, command, [moved])
        for name in self.WAVEFORMS:
            self._replace_waveform(
                name, [f"let {name} = v({name}_probe) - v(GND_LOGIC)"], tb
            )

    def test_manifest_edits_and_the_shared_parser_reach_both_wave_steps(self) -> None:
        """Both DUTs follow the edited stop time, five cards, two peaks,
        two aggregates, eleven waveforms and two ratios."""
        cards = {name: card for name, _, _, card in self.CARDS}
        peaks = {name: expr for name, _, _, expr in self.PEAKS}
        _, sim = self._sandbox((self.SLUG, self._lengthen), (self.SLUG, self._move))
        self._wrap_parser(sim)
        self._generate_ok(sim, self.GENERATOR)
        for dut in self.DUTS:
            with self.subTest(request=dut):
                regenerated = self._request(sim, dut)
                self.assertEqual(
                    self._wave(regenerated)["analysis"],
                    self.WRAPPED,
                    "the `wave` step must take its command through "
                    "harness/klt_drive's transient_analysis, which the sandbox "
                    "wraps to append a zero start time",
                )
                self.assertEqual(self._cards(regenerated), cards)
                exprs = {
                    m["name"]: m["expr"]
                    for m in self._wave(regenerated)["measurements"]
                    if "expr" in m
                }
                for name, expr in peaks.items():
                    self.assertEqual(
                        exprs[name],
                        expr,
                        f"the `wave` step's {name} must take its operand off "
                        "the manifest command its measure alias names",
                    )
                expected_request = self._request(SIM, dut)
                step = self._wave(expected_request)
                step["analysis"] = self.WRAPPED
                rows = {row["name"]: row for row in step["measurements"]}
                for name, card in cards.items():
                    rows[name]["spice"] = card
                for name, expr in peaks.items():
                    rows[name]["expr"] = expr
                for _, step_result, _, _, expr in self.AGGREGATES:
                    rows[step_result]["expr"] = expr
                for name in self.WAVEFORMS:
                    result = "vccomp_stack_max" if name == "dvcstack" else name
                    rows[result]["expr"] = f"vecmax(v({name}_probe) - v(GND_LOGIC))"
                columns = {row["name"]: row for row in expected_request["measurements"]}
                for column, _, _, expression in self.RATIOS:
                    columns[column]["expr"] = expression
                self.assertEqual(regenerated, expected_request)

        shutil.copy2(
            SIM / self.SLUG / "testbench" / "tb.json",
            sim / self.SLUG / "testbench" / "tb.json",
        )
        shutil.copy2(SIM / "harness" / "klt_drive.py", sim / "harness" / "klt_drive.py")
        self._generate_ok(sim, self.GENERATOR)
        for dut in self.DUTS:
            with self.subTest(request=f"{dut}, manifest and parser restored"):
                self.assertEqual(
                    (sim / self.KLT / f"request-{dut}.json").read_bytes(),
                    (SIM / self.KLT / f"request-{dut}.json").read_bytes(),
                )

    def test_invalid_waveform_definitions_preserve_both_requests(self) -> None:
        for name, lines in (
            ("dq5", []),
            ("dvc4", ["let dvc4 = v(A)", "let dvc4 = v(B)"]),
            ("dvcstack", ["let dvcstack =   "]),
        ):
            with self.subTest(name=name, lines=lines):
                edit = partial(self._replace_waveform, name, lines)
                _, sim = self._sandbox((self.SLUG, edit))
                self._assert_refusal_preserves_both_requests(sim, name)

    def test_each_aggregate_edit_alone_moves_only_its_own_result_in_both_requests(
        self,
    ) -> None:
        """One aggregate's ``let`` edited alone moves its own step result in
        both requests and nothing else (#1046)."""
        for _, result, command, moved, expr in self.AGGREGATES:
            with self.subTest(aggregate=result):
                edit = partial(self._restated, command=command, lines=[moved])
                _, sim = self._sandbox((self.SLUG, edit))
                self._generate_ok(sim, self.GENERATOR)
                for dut in self.DUTS:
                    expected = self._request(SIM, dut)
                    rows = {m["name"]: m for m in self._wave(expected)["measurements"]}
                    rows[result]["expr"] = expr
                    self.assertEqual(
                        self._request(sim, dut),
                        expected,
                        f"the `wave` step's {result} must take its reduction off "
                        f"the manifest's `{command.split()[1]}`, and nothing else "
                        "may move",
                    )

    def test_a_result_label_follows_its_own_meas_max(self) -> None:
        """A label translates to the intermediate its own ``meas tran`` MAX
        names (#1046): with the waveforms behind ``mq1`` and ``mq2``
        exchanged, both requests' thin-oxide maximum alone exchanges its
        first two intermediates."""
        _, sim = self._sandbox(
            *(
                (self.SLUG, partial(self._restated, command=was, lines=[now]))
                for was, now in (
                    ("meas tran mq1 max dq1", "meas tran mq1 max dq2"),
                    ("meas tran mq2 max dq2", "meas tran mq2 max dq1"),
                )
            )
        )
        self._generate_ok(sim, self.GENERATOR)
        for dut in self.DUTS:
            with self.subTest(request=dut):
                expected = self._request(SIM, dut)
                rows = {m["name"]: m for m in self._wave(expected)["measurements"]}
                rows["vgate_thinox_max"]["expr"] = (
                    "max(max(max(dq2,dq1),max(dq3,dq4)),max(dq5,dq6))"
                )
                self.assertEqual(self._request(sim, dut), expected)

    def test_unsupported_aggregates_preserve_both_requests(self) -> None:
        """An aggregate naming a result no ``wave`` intermediate stands for,
        or written as anything but two-argument ``max`` calls nested over
        such results, fails generation before either request is written."""
        thinox = self.AGGREGATES[0][2]
        vccomp = self.AGGREGATES[1][2]
        mq1 = "meas tran mq1 max dq1"
        mvc1 = "meas tran mvc1 max dvc1"
        stack = "meas tran vccomp_stack max dvcstack"
        for case, edits, expected in (
            (
                "naming an unknown result label",
                ((thinox, ["let thinox_worst = max(max(mq1,mq2),mq7)"]),),
                ("thinox_worst", "names `mq7`", "found 0"),
            ),
            (
                "naming a result over a waveform that is no intermediate",
                ((vccomp, ["let vccomp_dev = max(max(mvc1,mvc2),vccomp_stack)"]),),
                ("vccomp_dev", "names `vccomp_stack`", "over a `wave` intermediate"),
            ),
            (
                "naming a label with no MAX behind it",
                (("meas tran mq1 max dq1", ["meas tran mq1 min dq1"]),),
                ("thinox_worst", "names `mq1`", "unwindowed `meas tran mq1 max"),
            ),
            (
                "naming a label with a windowed MAX behind it",
                (
                    (
                        "meas tran mvc1 max dvc1",
                        ["meas tran mvc1 max dvc1 from=10n to=50n"],
                    ),
                ),
                ("vccomp_dev", "names `mvc1`", "unwindowed `meas tran mvc1 max"),
            ),
            (
                "naming another function",
                ((vccomp, ["let vccomp_dev = min(mvc1,mvc2)"]),),
                ("vccomp_dev", "`min(mvc1,mvc2)`"),
            ),
            (
                "giving max three operands",
                ((vccomp, ["let vccomp_dev = max(mvc1,mvc2,mvc3)"]),),
                ("vccomp_dev", "`max(mvc1,mvc2,mvc3)`"),
            ),
            (
                "adding two results",
                ((thinox, ["let thinox_worst = mq1 + mq2"]),),
                ("thinox_worst", "`mq1 + mq2`"),
            ),
            (
                "not parsing",
                ((thinox, ["let thinox_worst = max(max(mq1,mq2)"]),),
                ("thinox_worst", "does not parse"),
            ),
            (
                "reassigning a thin-oxide operand before use",
                ((thinox, ["let mq1 = 7", thinox]),),
                ("thinox_worst", "mq1", "let mq1 = 7"),
            ),
            (
                "reassigning a MiM operand before use",
                ((vccomp, ["LET MVC1=7", vccomp]),),
                ("vccomp_dev", "mvc1", "LET MVC1=7"),
            ),
            (
                "reassigning an element of the measured result",
                ((thinox, ["let mq1[0] = 7", thinox]),),
                ("thinox_worst", "mq1", "let mq1[0] = 7"),
            ),
            (
                "reassigning an operand on a second control line",
                ((vccomp, ["echo measured\nlet mvc1 = 7", vccomp]),),
                ("vccomp_dev", "mvc1", "let mvc1 = 7"),
            ),
            (
                "moving a thin-oxide measurement past its aggregate",
                ((mq1, []), (thinox, [thinox, mq1])),
                ("thinox_worst", "mq1", "found 0"),
            ),
            (
                "moving a MiM measurement past its aggregate",
                ((mvc1, []), (vccomp, [vccomp, mvc1])),
                ("vccomp_dev", "mvc1", "found 0"),
            ),
            (
                "leaving a trailing comma in the outer max",
                ((thinox, [thinox[:-1] + ",)"]),),
                ("thinox_worst", "does not parse"),
            ),
            (
                "leaving a trailing comma in a nested max",
                ((vccomp, [vccomp.replace("mvc2)", "mvc2,)")]),),
                ("vccomp_dev", "does not parse"),
            ),
            (
                "appending a Python comment to the thin-oxide expression",
                ((thinox, [thinox + " # stale"]),),
                ("thinox_worst", "does not parse"),
            ),
            (
                "appending a Python comment to the MiM expression",
                ((vccomp, [vccomp + " # stale"]),),
                ("vccomp_dev", "does not parse"),
            ),
            (
                "naming a label MAXed over two waveforms",
                ((stack, [stack, "meas tran mvc1 max dvc2"]),),
                ("vccomp_dev", "names `mvc1`", "found 2"),
            ),
            (
                "naming a MAX label shadowed by a MIN with different case",
                ((mq1, [mq1, "meas tran MQ1 min dq1"]),),
                ("thinox_worst", "names `mq1`", "found 2"),
            ),
            (
                "naming a MAX label shadowed by a windowed MAX",
                ((mvc1, [mvc1, "meas tran mvc1 max dvc1 from=10n to=50n"]),),
                ("vccomp_dev", "names `mvc1`", "found 2"),
            ),
            (
                "naming a MAX label declared twice with the same waveform",
                ((mq1, [mq1, mq1]),),
                ("thinox_worst", "names `mq1`", "found 2"),
            ),
            (
                "naming a MAX label shadowed by an abbreviated analysis",
                ((mq1, [mq1, "meas tr mq1 min dq1"]),),
                ("thinox_worst", "names `mq1`", "found 2"),
            ),
        ):
            with self.subTest(case=case):
                _, sim = self._sandbox(
                    *(
                        (self.SLUG, partial(self._restated, command=c, lines=l))
                        for c, l in edits
                    )
                )
                self._assert_refusal_preserves_both_requests(sim, *expected)

    def _assert_edit_preserves_both_requests(
        self, edit: Callable[[dict], None]
    ) -> None:
        """Stage ``edit``, run the generator, and hold both requests to their
        committed bytes.

        Issue #1081. The aggregate operand-order check and the six aggregate
        spellings (#1046) and the two ratio operand casings (#1041) each
        staged their edit in a sandbox, ran the generator and compared the
        two emitted requests with their committed files, so a change to the
        expected-output path or to the byte comparison had three places to
        reach, and the operand-order check named neither request on failure.
        Given ``edit``, a rewrite of the facet's ``tb.json`` as ``_sandbox``
        takes it, this stages it, requires the generator to succeed, and
        holds each of ``DUTS``' requests to its committed file byte for byte
        under a ``subTest`` naming the request. Every call is a sandbox and
        a generator run of its own, so each edit is still staged and
        generated alone; an edit that moves an expression compares decoded
        documents instead and keeps its own.
        """
        _, sim = self._sandbox((self.SLUG, edit))
        self._generate_ok(sim, self.GENERATOR)
        for dut in self.DUTS:
            with self.subTest(request=dut):
                request = self.KLT + f"/request-{dut}.json"
                self.assertEqual(
                    (sim / request).read_bytes(), (SIM / request).read_bytes()
                )

    def _assert_refusal_preserves_both_requests(
        self, sim: pathlib.Path, *fragments: str
    ) -> None:
        """Seed both requests, run the oxide-safety CLI on ``sim``, and hold
        it to a refusal that leaves the seeds alone.

        Issue #1121. The malformed waveform, aggregate and ratio cases each
        seeded both request paths, ran the CLI, required a nonzero exit and
        their case's diagnostic, and compared both files with their seeded
        bytes, so a change to either output path, to the seed or to the
        overwrite assertion had three places to reach. Given ``sim``, a
        sandbox whose manifest carries one malformed edit, this writes
        ``previous request`` to each of ``DUTS``' request paths, requires the
        CLI to exit nonzero with every one of ``fragments`` in its stderr --
        a nonzero exit alone is also an unrelated startup failure's (#1077)
        -- and holds each path to its seeded bytes: the refusal must come
        before either write. The caller stages the sandbox and names the case
        in its ``subTest``, so each malformed edit keeps a CLI run of its own.
        """
        paths = [sim / self.KLT / f"request-{dut}.json" for dut in self.DUTS]
        for path in paths:
            path.write_bytes(b"previous request")
        proc = _run_generator(sim, self.GENERATOR)
        self.assertNotEqual(
            proc.returncode,
            0,
            f"the edited manifest must fail {self.GENERATOR} with a "
            f"diagnostic naming {fragments}, but it exited 0:\n"
            f"{proc.stdout}{proc.stderr}",
        )
        for fragment in fragments:
            self.assertIn(fragment, proc.stderr)
        for path in paths:
            self.assertEqual(path.read_bytes(), b"previous request", path)

    def test_aggregate_reads_its_operands_at_the_let(self) -> None:
        thinox = self.AGGREGATES[0][2]
        mq1 = "meas tran mq1 max dq1"

        def edit(tb):
            self._restated(tb, mq1, ["let mq1 = 7", mq1])
            self._restated(tb, thinox, [thinox, "let mq1 = 7", "meas tran mq1 min dq1"])

        self._assert_edit_preserves_both_requests(edit)

    def test_aggregate_spelling_preserves_both_requests(self) -> None:
        thinox = self.AGGREGATES[0][2]
        mq1 = "meas tran mq1 max dq1"
        for command, spelling in (
            (mq1, "meas tran MQ1 max dq1"),
            (mq1, "meas tran mq1 max DQ1"),
            (thinox, thinox.replace("mq1", "MQ1")),
            (thinox, thinox.replace("max", "MAX")),
            (thinox, thinox.replace("max(mq1,mq2)", "max ( (mq1), mq2 )")),
            ("meas tran mvc1 max dvc1", "MEAS TRAN MVC1 MAX DVC1"),
        ):
            with self.subTest(command=spelling):
                edit = partial(self._restated, command=command, lines=[spelling])
                self._assert_edit_preserves_both_requests(edit)

    def test_an_edited_quotient_moves_its_own_column_alone(self) -> None:
        """The issue's reproduction: a ratio's ``let`` edited alone moves that
        column's expression alone, in both requests."""
        for column, command, moved, expression in self.RATIOS:
            with self.subTest(ratio=column):
                edit = partial(self._restated, command=command, lines=[moved])
                _, sim = self._sandbox((self.SLUG, edit))
                self._generate_ok(sim, self.GENERATOR)
                for dut in self.DUTS:
                    with self.subTest(request=dut):
                        expected = self._request(SIM, dut)
                        columns = {
                            row["name"]: row for row in expected["measurements"]
                        }
                        columns[column]["expr"] = expression
                        self.assertEqual(self._request(sim, dut), expected)

    def test_ratio_operand_casing_preserves_both_requests(self) -> None:
        for command, changed_case in (
            (
                "let outhi_ratio = vout_hi_abs/vdrv_now",
                "let outhi_ratio = VOUT_HI_ABS/vdrv_now",
            ),
            (
                "let outlo_ratio = vout_lo_abs/vdrv_now",
                "let outlo_ratio = vout_lo_abs/VdRv_NoW",
            ),
        ):
            with self.subTest(command=changed_case):
                edit = partial(self._restated, command=command, lines=[changed_case])
                self._assert_edit_preserves_both_requests(edit)

    def test_invalid_ratio_definitions_preserve_both_requests(self) -> None:
        """A ratio ``let`` that is missing, doubled, empty, divides a sample
        the step does not take, or is not one sample over another stops
        generation before either request is written."""
        for _, command, moved, _ in self.RATIOS:
            name = command.split()[1]
            for case, lines, refused in (
                ("missing", [], name),
                ("doubled", [command, moved], name),
                ("empty", [f"let {name} =   "], name),
                (
                    "unknown numerator",
                    [f"let {name} = vout_unknown/vdrv_now"],
                    "vout_unknown",
                ),
                (
                    "unknown denominator",
                    [f"let {name} = vout_hi_abs/vdd_unknown"],
                    "vdd_unknown",
                ),
                (
                    "a bare sample",
                    [f"let {name} = vout_hi_abs"],
                    "found `vout_hi_abs`",
                ),
                (
                    "a product",
                    [f"let {name} = vout_hi_abs*vdrv_now"],
                    "found `vout_hi_abs*vdrv_now`",
                ),
                (
                    "a sum",
                    [f"let {name} = vout_hi_abs+vdrv_now"],
                    "found `vout_hi_abs+vdrv_now`",
                ),
                (
                    "a scaled quotient",
                    [f"let {name} = vout_hi_abs/vdrv_now*2"],
                    "vdrv_now*2",
                ),
                (
                    "a chained quotient",
                    [f"let {name} = vout_hi_abs/vdrv_now/vdrv_now"],
                    "vdrv_now/vdrv_now",
                ),
                (
                    "a constant numerator",
                    [f"let {name} = 2*vout_hi_abs/vdrv_now"],
                    "2*vout_hi_abs",
                ),
                ("a constant denominator", [f"let {name} = vout_hi_abs/2"], "`2`"),
            ):
                with self.subTest(ratio=name, case=case):
                    edit = partial(self._restated, command=command, lines=lines)
                    _, sim = self._sandbox((self.SLUG, edit))
                    self._assert_refusal_preserves_both_requests(sim, name, refused)

    def _assert_refusal_writes_no_requests(
        self, sim: pathlib.Path, edit: str, *fragments: str
    ) -> None:
        """Run the generator on the edited sandbox and check its refusal and output."""
        proc = _run_generator(sim, self.GENERATOR)
        self.assertNotEqual(
            proc.returncode,
            0,
            f"{edit} must fail {self.GENERATOR}, but it exited 0:\n"
            f"{proc.stdout}\n{proc.stderr}",
        )
        for fragment in fragments:
            self.assertIn(fragment, proc.stderr)
        self.assertEqual(
            _written_requests(sim, self.KLT), [], f"{edit} must leave no requests"
        )

    def test_generation_refuses_a_missing_ambiguous_or_wrong_kind_command(
        self,
    ) -> None:
        """No, two, two of different kinds, or not a transient command of its
        kind behind a card's name stops generation before a write, for each
        of the five cards."""

        for name, command, moved, _ in self.CARDS:
            label = command.split()[2]
            other = command.split()
            other[3] = {"find": "trig", "trig": "find"}[other[3]]
            for case, lines in (
                ("missing", []),
                ("ambiguous", [command, moved]),
                (
                    "ambiguous across operations",
                    [command, f"meas tran {label} max v(IN_DRV)"],
                ),
                ("wrong kind", [" ".join(other)]),
                ("not transient", [command.replace("meas tran", "meas ac", 1)]),
            ):
                with self.subTest(card=name, case=case):
                    edit = partial(self._restated, command=command, lines=lines)
                    _, sim = self._sandbox((self.SLUG, edit))
                    self._assert_refusal_writes_no_requests(
                        sim, f"`meas tran {label}` made {case}", "meas tran", label
                    )

    def test_generation_refuses_an_unsupported_peak_command(self) -> None:
        """Both peak aliases require one unwindowed MAX of a direct voltage probe."""

        for name, command, moved, _ in self.PEAKS:
            label = command.split()[2]
            for case, lines in (
                ("missing", []),
                ("ambiguous", [command, moved]),
                ("wrong kind", [f"meas tran {label} min v(x1_na)"]),
                ("not transient", [command.replace("meas tran", "meas ac", 1)]),
                ("windowed", [f"{command} from=10n to=100n"]),
                ("no operand", [f"meas tran {label} max"]),
                ("two operands", [f"{command} v(IN_DRV)"]),
                (
                    "a parameter in place of the operand",
                    [f"meas tran {label} max val=1"],
                ),
                ("numeric literal", [f"meas tran {label} max 42"]),
                ("malformed probe", [f"meas tran {label} max v(x1_na"]),
                ("differential probe", [f"meas tran {label} max v(x1_na,x1_nb)"]),
                ("waveform expression", [f"{command}+v(IN_DRV)"]),
                (
                    "manifest-local vector",
                    ["let peak_probe = v(x1_na)", f"meas tran {label} max peak_probe"],
                ),
            ):
                with self.subTest(peak=name, case=case):
                    edit = partial(self._restated, command=command, lines=lines)
                    _, sim = self._sandbox((self.SLUG, edit))
                    self._assert_refusal_writes_no_requests(
                        sim, f"`meas tran {label}` made {case}", "meas tran", label
                    )

    def test_generator_refuses_a_drifted_measure_expression(self) -> None:
        """A mutated tb.json ``measure`` expression must fail generation (#606).

        The committed requests restate the harness bench's nine ``measure``
        expressions, but ``manifest()`` used to compare only the column
        *names* (``list(tb["measure"])``), so mutating an expression (issue
        #606's ``t_plh*1e9`` -> ``t_plh*1e6`` scratch check) left the
        generator exiting 0 with byte-identical requests -- silent drift.
        ``manifest()`` now compares the full ``measure`` map, and this pins
        that the check actually fires. The map is the first thing the CLI
        reads, so the refusal is held to the guard's own drift diagnostic
        for the edited column and an empty request listing -- not to a
        nonzero exit alone, which an unrelated startup failure earns as
        well. Until #1077 this case staged its own tree and accepted any
        failure, so it stayed green with the sandboxed generator dying on
        an import before it reached the guard.
        """

        def drift(tb) -> None:
            """The edit: the rising delay's conversion, ``1e9`` -> ``1e6``."""
            tb["measure"]["t_plh_ns"] = "t_plh*1e6"

        _, sim = self._sandbox((self.SLUG, drift))
        self._assert_refusal_writes_no_requests(
            sim,
            "a drifted tb.json `measure` expression",
            "tb.json `measure` map drifted from the generator's COLUMNS",
            "('t_plh_ns', 't_plh*1e6')",
        )


class OxideSafetyRequestsUseTheSharedBoundResolver(EditedManifestSandbox):
    SLUG = "level-shifter-oxide-safety-postlayout"
    GENERATOR = f"{SLUG}/klt/gen_requests.py"
    KLT = f"{SLUG}/klt"
    DUTS = ("norcx", "rc")
    SCRIPTS = (GENERATOR,)

    def test_differing_stretch_bound_refuses_generation_before_writing(self) -> None:
        for case, stretch in (
            ("stricter min", {"min": 0.98}),
            ("unset at stretch", {"min": None}),
        ):
            with self.subTest(case=case):
                _, sim = self._sandbox(
                    (
                        self.SLUG,
                        lambda tb, override=stretch: tb["checks"]["vout_hi_ratio"].update(
                            {"stretch": override}
                        ),
                    )
                )
                proc = _run_generator(sim, self.GENERATOR)
                self.assertNotEqual(
                    proc.returncode,
                    0,
                    f"differing stretch bound ({case}) must fail "
                    f"{self.GENERATOR}, but it exited 0:\n{proc.stdout}\n{proc.stderr}",
                )
                self.assertIn("vout_hi_ratio", proc.stderr)
                self.assertIn("combined", proc.stderr.lower())
                self.assertEqual(
                    _written_requests(sim, self.KLT),
                    [],
                    "a refused generator must write nothing",
                )

    def test_equivalent_stretch_override_reproduces_committed_requests(self) -> None:
        _, sim = self._sandbox(
            (
                self.SLUG,
                lambda tb: tb["checks"]["vout_hi_ratio"].update(
                    {"stretch": {"min": 0.95}}
                ),
            )
        )
        self._generate_ok(sim, self.GENERATOR)
        for dut in self.DUTS:
            with self.subTest(request=dut):
                self.assertEqual(
                    (sim / self.KLT / f"request-{dut}.json").read_bytes(),
                    (SIM / self.KLT / f"request-{dut}.json").read_bytes(),
                )

    def test_unknown_and_unbounded_checks_still_fail_before_writing(self) -> None:
        for case, edit, expected in (
            (
                "unknown check",
                lambda tb: tb["checks"].update({"unexpected_col": {"max": 1.0}}),
                "unexpected_col",
            ),
            (
                "no point bounds",
                lambda tb: tb["checks"]["vout_hi_ratio"].pop("min"),
                "vout_hi_ratio",
            ),
        ):
            with self.subTest(case=case):
                _, sim = self._sandbox((self.SLUG, edit))
                proc = _run_generator(sim, self.GENERATOR)
                self.assertNotEqual(proc.returncode, 0)
                self.assertIn(expected, proc.stderr)
                self.assertEqual(
                    _written_requests(sim, self.KLT),
                    [],
                    "a refused generator must write nothing",
                )


class OxideBatchEnvelopesCoverTheGrid(unittest.TestCase):
    """Every committed oxide-safety envelope covers each DUT's grid exactly once.

    Each committed fleet report must hold the 60 unique corners of the
    harness grid (process x temperature x the four tied rail pairs), report
    all nine record columns at every corner, and pin the DUT it ran in
    ``environment.netlist_closure``. The sha256-vs-live-file match is the
    citing record's to state (bytes drift on a re-extraction; the envelope
    keeps the hash it ran) -- this pins only what cannot drift. More than
    one envelope per stem accumulates by design: #559 qualified the batch
    route on the pre-#510 DUTs, #510 re-ran it over the header-fixed DUTs,
    and every append-only envelope keeps pinning the bytes it ran.
    """

    SLUG = "level-shifter-oxide-safety-postlayout"
    ENVELOPES = {
        "norcx": ("oxide-norcx", "layout/lvs/gate_driver_core.extracted.spice"),
        "rc": ("oxide-rc", "layout/lvs/gate_driver_core.extracted-rc.spice"),
    }
    # The same nine record columns OxideSafetyRequestsMatchManifestAndGrid
    # pins the requests against -- one shared tuple, not a second copy (#606).
    COLUMNS = OxideSafetyRequestsMatchManifestAndGrid.COLUMNS
    GRID = {
        (p, t, vl, vd)
        for p in ("tt", "ff", "ss", "fs", "sf")
        for t in (-40.0, 27.0, 125.0)
        for vl, vd in ((2.97, 4.5), (3.3, 5.0), (3.63, 5.5), (3.3, 6.0))
    }

    def _envelopes(self, stem):
        matches = sorted((SIM / self.SLUG / "klt" / "envelopes").glob(
            f"*-{stem}.json"))
        self.assertGreaterEqual(
            len(matches), 1,
            f"expected at least one committed envelope for {stem}, found "
            f"{[m.name for m in matches]}",
        )
        return [(m.name, json.loads(m.read_text())) for m in matches]

    def test_each_envelope_covers_the_grid_exactly_once(self):
        for suffix, (stem, dut) in self.ENVELOPES.items():
            for name, env in self._envelopes(stem):
                with self.subTest(envelope=name):
                    seen = {
                        (
                            c["process"],
                            float(c["temperature_c"]),
                            float(c["supply_v"]["vsup_logic"]),
                            float(c["supply_v"]["vsup_drv"]),
                        )
                        for c in env["corners"]
                    }
                    self.assertEqual(len(env["corners"]), 60)
                    self.assertEqual(seen, self.GRID)
                    for c in env["corners"]:
                        # per corner, not accumulated: a union/overwrite across
                        # corners would examine only the last one
                        # the top-level record columns only -- the step-scoped
                        # `wave.*` results ride along in each corner entry
                        vals = {
                            m["name"]: m.get("value")
                            for m in c["measurements"]
                            if not m["name"].startswith("wave.")
                        }
                        self.assertEqual(set(vals), set(self.COLUMNS), c["corner_id"])
                        for name, value in vals.items():
                            self.assertIsNotNone(
                                value, f"{name} has no value at {c['corner_id']}"
                            )
                    closure = {
                        e["path"]: e["sha256"]
                        for e in env["environment"]["netlist_closure"]
                    }
                    self.assertIn(dut, closure)




if __name__ == "__main__":
    unittest.main()
