# Work Log

Chronological record of merged PRs and closed issues in this repository.
Maintained automatically by the Guide role's document maintenance phase.

## Archives

- [2026-10](work_log/WORK_LOG_2026-10.md)
- [2026-09](work_log/WORK_LOG_2026-09.md)
- [2026-08](work_log/WORK_LOG_2026-08.md)

## Entries

### 2026-12-30

- **Issue #1934** (closed): Derive the mismatch simulation directory from the repository root
- **PR #1942**: Derive the mismatch simulation directory from the repository root
- **Issue #1933** (closed): Reuse the layout sandbox put_over adapter in SignoffStore tests
- **PR #1940**: Reuse the layout sandbox put_over adapter in SignoffStore tests
- **Issue #1922** (closed): Remove the single-module test:layout and test:harness npm aliases
- **PR #1931**: Remove single-module layout and harness npm test aliases
- **Issue #1920** (closed): Tie the reference-study triangle anchor to its trip edge
- **PR #1925**: Tie the reference-study triangle anchor to its trip edge
- **Issue #1914** (closed): Use the shared klt flag in the ERC negative control
- **PR #1927**: Use the shared klt flag in the ERC negative control
- **Issue #1919** (closed): Pass UVLO drive-rail limits directly to expr_measurement
- **PR #1930**: Pass UVLO drive-rail limits directly to expr_measurement
- **Issue #1917** (closed): Remove the unused SOURCE_DECKS import from the startup generator tests
- **PR #1928**: Remove unused SOURCE_DECKS import from startup generator tests
- **Issue #1921** (closed): Remove unread Idsat and Ioff bias fields from the device runner
- **PR #1929**: Remove unused Idsat and Ioff bias fields from the device runner
- **Issue #1918** (closed): Use Pdk.model_lib to validate PDK discovery candidates
- **PR #1926**: Use Pdk.model_lib to validate PDK discovery candidates
- **Issue #1880** (closed): Define the nominal IN pulse once for UVLO deck rendering
- **PR #1904**: Share nominal IN pulse timing across UVLO deck generators
- **Issue #1913** (closed): Centralize seed-A and optional worst-draw selection in PointOutcome
- **PR #1916**: Centralize seed-A and worst-draw log selection in PointOutcome.log_draws
- **PR #1911**: Derive layout sandbox and DRC stub filenames with manifest_path
- **PR #1910**: Normalize Markdown field text as the evidence linter parses it
- **PR #1915**: Read the item 7 projection manifest directly from its Path
- **PR #1912**: test(signoff): share scratch inventory and envelope paths in item-10 attestation tests
- **PR #1902**: refactor(sim): read oxide-safety peak operands from indexed measurement tokens
- **PR #1905**: Share the summary record path rules across simulation writers
- **PR #1906**: Share the logic-rail report corner key between validation and sorting
- **PR #1903**: Use one basename per cold-lockout input request
- **PR #1907**: Define each fixed item-5 rail pair once in the shard table
- **PR #1908**: Build UVLO hold current comparisons with their operating points
- **PR #1901**: test: share the single-definition edit across five startup generator tests
- **PR #1875**: Use one stop time per UVLO startup power-on ramp
- **PR #1882**: Iterate rails directly in stretch_points
- **PR #1887**: Use the shared evidence layout for simulation snapshot and log links
- **PR #1878**: sim: transpose validated rail voltages in tied_supply_grid
- **PR #1888**: Define the layout provenance fixture inputs once
- **PR #1865**: uvlo study: file mismatch campaigns directly in the startup generator's output map
- **PR #1884**: Require pre-run Git provenance in harness record helpers
- **PR #1890**: Count retained reference cards directly in the LVS negative control
- **PR #1886**: test: drop redundant 200 µs stop override from parked-rail tests
- **PR #1879**: Keep mismatch fixture tolerance pinning in the transient renderer
- **PR #1883**: Inline rail voltage formatting in format_corner_id
- **PR #1885**: sim: share relative SPICE include rendering across the drive generators
- **PR #1874**: Use one schematic source read for UVLO override drive and hold decks
- **PR #1869**: sim: reuse paired_supply_v for UVLO replay and override hold requests
- **PR #1872**: refactor: inline backend selection in the PEX extraction command
- **PR #1867**: Select request-generator fixtures with Git pathspecs
- **PR #1862**: Use the recorded OUT sample time for both December PEX replay probes
- **PR #1856**: Use XMPD_I for the staircase drain-current save card
- **PR #1863**: Use the shared KLT request writer for cold-lockout replays
- **PR #1861**: sim: end the UVLO lockout-hold averaging window at the transient stop
- **PR #1858**: Format logic-rail millisecond values directly in Markdown
- **Issue #1897** (closed): Derive layout sandbox and DRC stub filenames with manifest_path
- **Issue #1900** (closed): Normalize Markdown field text as the evidence linter parses it
- **Issue #1909** (closed): Read the item 7 projection manifest directly from its Path
- **Issue #1896** (closed): Share the scratch inventory and envelope paths in item-10 attestation tests
- **Issue #1894** (closed): Read oxide-safety peak operands from indexed measurement tokens
- **Issue #1891** (closed): Use the shared summary record path rules for allocation and writes
- **Issue #1881** (closed): Share the logic-rail report corner key between validation and sorting
- **Issue #1895** (closed): Use one basename per cold-lockout input request
- **Issue #1899** (closed): Define each fixed item-5 rail pair once in the shard table
- **Issue #1893** (closed): Build each UVLO hold current comparison with its operating-point step
- **Issue #1892** (closed): Share the single-definition edit across five startup generator tests
- **Issue #1843** (closed): Use one stop time per UVLO startup power-on ramp
- **Issue #1868** (closed): Iterate rails directly in stretch_points
- **Issue #1877** (closed): Use the shared evidence layout for simulation snapshot and log links
- **Issue #1864** (closed): Transpose validated rail voltages directly in tied_supply_grid
- **Issue #1842** (closed): Define the five layout provenance fixture inputs once
- **Issue #1860** (closed): Collect UVLO mismatch campaigns directly in the startup generator’s output map
- **Issue #1873** (closed): Require the sampled Git provenance in report's record helpers
- **Issue #1848** (closed): Count retained reference cards directly in the LVS negative control
- **Issue #1876** (closed): Drop the redundant 200 µs override from the parked-rail tests
- **Issue #1870** (closed): Keep mismatch fixture tolerance pinning in the transient renderer
- **Issue #1866** (closed): Inline rail voltage formatting in format_corner_id
- **Issue #1871** (closed): Share relative SPICE include rendering across the four drive generators
- **Issue #1849** (closed): Use a single source revision for both override deck pairs
- **Issue #1857** (closed): Reuse paired_supply_v for UVLO replay and override hold requests
- **Issue #1859** (closed): Inline the PEX batch routing check in build_extract_argv
- **Issue #1853** (closed): Select request-generator fixtures with Git pathspecs
- **Issue #1847** (closed): Use the recorded OUT sample time for both December PEX replay probes
- **Issue #1850** (closed): Render the staircase drain-current save card from XMPD_I
- **Issue #1845** (closed): Use the shared KLT request writer for cold-lockout replays
- **Issue #1846** (closed): End the UVLO lockout-hold averaging window at the transient stop
- **Issue #1854** (closed): Format logic-rail millisecond values directly in the Markdown report
- **PR #1852**: signoff: let pip resolve the pinned grader's dependencies
- **PR #1851**: Build UVLO startup deck and request pairs directly
- **PR #1836**: Reuse the hold bench drive-rail vector definitions in UVLO ramp and response requests
- **PR #1837**: Compute the rail-history hold end once per deck
- **PR #1835**: Select package-inductance rails and oxide limits from one tier flag
- **PR #1839**: Share the DC rail value between each UVLO dead-init deck and request
- **PR #1841**: Derive the layout manifest prefix from the reports directory
- **PR #1840**: Derive the UVLO brown-out deck endpoint from the transient stop
- **PR #1838**: Count DNWELL and gate regions in one component pass
- **PR #1822**: Render both UVLO drive arms from one deck read
- **PR #1816**: refactor: remove report._fmt and call sigfig directly
- **PR #1812**: Require explicit rail tolerance in supply_points
- **PR #1825**: refactor(sim): call peak_interval directly in logic-rail Markdown summary
- **PR #1824**: Use one destination helper for both netlist snapshot writers
- **PR #1821**: refactor(sim): require explicit outcome_cls in _run_point_legs
- **PR #1813**: refactor: build both UVLO mismatch diagnostics from one trip request
- **PR #1815**: Share current and power signal definitions in the UVLO hold bench
- **PR #1814**: Inline the evidence lint CLI default root
- **PR #1810**: Append Challenge 5 pin crossings directly to the check request
- **PR #1811**: Require an explicit staging destination for simulation netlist snapshots
- **PR #1809**: refactor(sim): generate UVLO closure staircase row pairs from shared windows
- **PR #1798**: Remove the unread lockout flag from Challenge 5 point summaries
- **PR #1790**: Build hysteresis expressions from the emitted ramp steps
- **PR #1769**: Drop the duplicate direct PEX command-builder tests
- **PR #1799**: Reuse approach keys across rail-history report tables
- **PR #1793**: Derive UVLO stuck-rail deck timing from the shared hold stop
- **PR #1797**: Share simulation evidence path rules with provenance
- **PR #1796**: Pass the cold-lockout lookup its two supply rails as a pair
- **PR #1794**: Use one name for each package-inductance lockout sample and its SPICE label
- **PR #1795**: Share layout runner arguments for GDS checks and the klt override
- **PR #1792**: Select the proposed item-7 floor before calling the row grader
- **PR #1791**: Require an explicit bench in layout sandbox path helpers
- **PR #1782**: Use standard word wrapping in extracted DUT headers
- **PR #1780**: Reuse sandbox request pairs in the UVLO brownout and slow-trip tests
- **PR #1779**: Check both --klt cases for all four layout runners with unittest subtests
- **PR #1774**: Use active SPICE includes when rendering rail-history decks
- **PR #1772**: Share near-origin chord resistance extraction between device benches
- **PR #1771**: Call campaign.mv directly in mismatch record writers
- **PR #1770**: Unpack the request analysis field directly in the shared klt envelope
- **PR #1768**: Declare the shared SPICE fragment restrictions once
- **PR #1766**: Share logic-rail excursion input lookups between CSV and Markdown
- **PR #1754**: test(drc): keep each stubbed store report with its store arguments
- **PR #1762**: Share MOS connection resolution between flat and folded extracted DUTs
- **PR #1759**: refactor: pair lockout-hold rails in each stimulus case
- **PR #1756**: Anchor the brownout crossing delay to the supply re-ramp
- **PR #1757**: Derive schematic slow-ramp grids from the between-trips points
- **PR #1755**: sim: derive the full corner preset from the process corner registry
- **PR #1751**: Use the validated producer repository in artifact verification
- **Issue #570** (closed): Let pip resolve the pinned signoff grader’s dependencies
- **Issue #1431** (closed): Build UVLO startup case pairs without a callback table
- **Issue #1828** (closed): Reuse the hold bench drive-rail vector definitions in UVLO ramp and response requests
- **Issue #1829** (closed): Compute the rail-history hold end once per deck
- **Issue #1823** (closed): Select package-inductance rails and oxide limits from one tier flag
- **Issue #1832** (closed): Share the DC rail value between each UVLO dead-init deck and request
- **Issue #1827** (closed): Derive the layout manifest prefix once in signoff_store.store
- **Issue #1831** (closed): Derive the UVLO brown-out deck endpoint from the transient stop
- **Issue #1833** (closed): Count DNWELL and gate regions in one component pass
- **Issue #1818** (closed): Read the UVLO override study’s drive deck once for both arms
- **Issue #1808** (closed): Remove report._fmt and call sigfig directly in the simulation CLI and Markdown renderer
- **Issue #1801** (closed): Require explicit rail tolerance in supply_points
- **Issue #1820** (closed): Call peak_interval directly in the logic-rail Markdown summary
- **Issue #1819** (closed): Use one destination helper for both netlist snapshot writers
- **Issue #1817** (closed): Require explicit outcome_cls in the private campaign leg helper
- **Issue #1805** (closed): Build both UVLO mismatch diagnostics from one trip request
- **Issue #1802** (closed): Share the UVLO hold bench’s current and power measurement definitions
- **Issue #1803** (closed): Inline the evidence lint CLI’s single-use default_root helper
- **Issue #1804** (closed): Append Challenge 5 pin crossings directly to the check request
- **Issue #1807** (closed): Require an explicit staging destination for simulation netlist snapshots
- **Issue #1800** (closed): Generate UVLO closure staircase measurement pairs from their shared windows
- **Issue #1785** (closed): Remove the unread lockout flag from Challenge 5 point summaries
- **Issue #1777** (closed): Build hysteresis expressions from the emitted ramp steps
- **Issue #1763** (closed): Drop the duplicate direct PEX command-builder tests
- **Issue #1788** (closed): Reuse approach keys across rail-history report tables
- **Issue #1786** (closed): Derive UVLO stuck-rail deck timing from the shared hold stop
- **Issue #1778** (closed): Share simulation evidence paths between provenance and append-only lint
- **Issue #1789** (closed): Pass the cold-lockout lookup its two supply rails as a pair
- **Issue #1783** (closed): Use one name for each package-inductance lockout sample and its SPICE label
- **Issue #1787** (closed): Share layout runner arguments for GDS checks and the klt override
- **Issue #1784** (closed): Select the proposed item-7 floor before calling the row grader
- **Issue #1781** (closed): Require an explicit bench in layout sandbox path helpers
- **Issue #1776** (closed): Use standard word wrapping in extracted DUT headers
- **Issue #1773** (closed): Reuse sandbox request pairs in the UVLO brownout and slow-trip tests
- **Issue #1775** (closed): Check both --klt cases for all four layout runners with unittest subtests
- **Issue #1760** (closed): Reuse active SPICE include lookup in the UVLO rail-history generator
- **Issue #1765** (closed): Share near-origin chord resistance extraction between the two device benches
- **Issue #1767** (closed): Call campaign.mv directly in the three mismatch record writers
- **Issue #1761** (closed): Unpack the request analysis field directly in the shared klt envelope
- **Issue #1764** (closed): Declare the shared SPICE fragment restrictions once
- **Issue #1750** (closed): Share logic-rail excursion input lookups between CSV and Markdown
- **Issue #1749** (closed): Keep each DRC test report with its store arguments
- **Issue #1752** (closed): Share MOS connection resolution between flat and folded extracted DUTs
- **Issue #1748** (closed): Keep lockout-hold stimulus rails paired in the case table
- **Issue #1742** (closed): Anchor the brownout crossing delay to the supply re-ramp
- **Issue #1747** (closed): Derive schematic slow-ramp axes from the rail-history points between trips
- **Issue #1745** (closed): Build the full PVT preset from the process corner registry
- **Issue #1729** (closed): Use the validated manifest repository and compare the full broker key once
- **PR #1746**: Index transient measurement commands once per request builder
- **PR #1737**: Derive UVLO mirror budget columns from the device groups
- **PR #1741**: Reuse distribution-table sample sigmas in INB and IN_DRV reports
- **PR #1740**: Build the timed logic-rail end heading only for the drift table
- **PR #1743**: Drop the unused env parameter from the artifact manifest verify()
- **PR #1744**: Derive the mirror-length headroom request from the UVLO slow trip
- **PR #1732**: Share the Challenge 5 report limits between timing targets and table verdicts
- **PR #1736**: Use one phantom supply entry for the ERC spec and its request record
- **PR #1735**: Keep each input-level sample with its stimulus plateau
- **PR #1734**: Derive UVLO start and hold samples from their window endpoints
- **PR #1733**: Use one loader for all four mismatch test runners
- **PR #1716**: Share CLI argument definitions for LVS and PEX extraction
- **PR #1666**: Exercise the manifest verify CLI in broker tests
- **PR #1727**: Inline Challenge rail selection in grid_request
- **PR #1714**: Share sorted sample CSV discovery across the four yield campaigns
- **PR #1717**: Keep rail-history state headings paired with their measurements
- **PR #1712**: refactor(sim): build rail-history UVLO probes once per request
- **PR #1715**: Reuse the shared testbench reader in oxide-safety request generation
- **PR #1713**: refactor: share the streaming file digest loop between evidence storage and netlist checks
- **PR #1711**: Reuse the cold-lockout measurement index in request validation
- **PR #1710**: refactor: time rail-history requests from their decks' ramp settings (#1704)
- **PR #1708**: refactor: inline PointOutcome.baseline_value in the RonW report and its test
- **PR #1699**: Share the lockout-hold step sequence with the UVLO override study
- **PR #1697**: Reuse ordered corner results across logic-rail report tables
- **PR #1693**: Unify per-point minimum and maximum failure reporting
- **PR #1695**: Generate input pull-down decks and requests from one case list
- **PR #1694**: Share mos_array generation across folded power-array row modes
- **PR #1696**: Allocate one evidence-lint Experiment per slug
- **PR #1692**: Reuse the device corner ID formatter for assembled PVT supply fields
- **PR #1691**: Collect validated entries directly in the artifact manifest verifier
- **PR #1676**: Use RonW column keys for context tables and worst-draw logs
- **PR #1682**: layout: move the SHA lookup into signoff_store, its sole caller
- **PR #1679**: Reuse per-corner taper sigmas in the mismatch spread summary
- **PR #1680**: Reuse the UVLO trip measurement names in the mirror budget comparison
- **PR #1677**: Use the recorded sample point in mismatch log writers
- **PR #1678**: Share the rail-history writer for extracted point requests
- **PR #1675**: Share the cold lockout drive process check across generation and analysis
- **PR #1665**: Reuse the harness supply-point calculation for the UVLO closure logic rail
- **PR #1667**: Share path resolution for signoff inventory and records bindings
- **PR #1664**: refactor: reuse validated timing bounds in the Challenge 5 rail summary
- **PR #1662**: Keep one positive test for inventory anchoring with generic records
- **PR #1661**: refactor(signoff): count row statuses directly in the item 7 projection
- **PR #1663**: Skip unused missing-reading scans in logic-rail tables
- **PR #1660**: Pair rail-history timing labels with their measurement keys
- **PR #1650**: refactor(signoff): return only the error from the records-reference check
- **Issue #1739** (closed): Index transient measurement commands once for UVLO probes and oxide-safety cards
- **Issue #1730** (closed): Derive UVLO mirror budget columns from the device groups
- **Issue #1718** (closed): Reuse distribution-table sample sigmas in INB and IN_DRV reports
- **Issue #1722** (closed): Build the timed logic-rail end heading only for the drift table
- **Issue #1731** (closed): Drop the unused env parameter from the artifact manifest verify()
- **Issue #1738** (closed): Derive the mirror-length headroom request from the UVLO slow trip
- **Issue #1720** (closed): Share the Challenge 5 report limits between timing targets and table verdicts
- **Issue #1728** (closed): Use one phantom supply entry for the ERC spec and its request record
- **Issue #1719** (closed): Keep each input-level sample with its stimulus plateau
- **Issue #1724** (closed): Derive UVLO start and hold samples from their window endpoints
- **Issue #1726** (closed): Use one loader for all four mismatch test runners
- **Issue #1707** (closed): Share the five extraction arguments between the LVS and PEX parsers
- **Issue #1658** (closed): Exercise the manifest verify CLI directly in broker tests
- **Issue #1705** (closed): Inline challenge_supply_v at its sole grid_request call
- **Issue #1689** (closed): Share sorted sample CSV discovery across the four yield campaigns
- **Issue #1706** (closed): Keep lockout and OUT column headings aligned with their values
- **Issue #1702** (closed): Build the UVLO probe rows once per rail-history request
- **Issue #1709** (closed): Reuse the shared testbench reader in oxide-safety request generation
- **Issue #1698** (closed): Share the streaming file digest loop between evidence storage and netlist checks
- **Issue #1703** (closed): Reuse the cold-lockout measurement index in request validation
- **Issue #1704** (closed): Time rail-history requests from their decks' ramp settings
- **Issue #1700** (closed): Inline PointOutcome.baseline_value in the RonW report and its adjacency test
- **Issue #1688** (closed): Share the lockout-hold analysis step sequence with the UVLO override study
- **Issue #1683** (closed): Reuse ordered logic-rail corner results in the point and drift tables
- **Issue #1685** (closed): Use one failure-record loop for per-point minimum and maximum checks
- **Issue #1687** (closed): Generate input pull-down decks and requests from one case list
- **Issue #1686** (closed): Use one mos_array invocation builder in the folded power-array generator
- **Issue #1681** (closed): Allocate one evidence-lint Experiment per slug
- **Issue #1690** (closed): Reuse the device corner ID formatter for assembled PVT supply fields
- **Issue #1684** (closed): Collect validated entries directly in the artifact manifest verifier
- **Issue #1673** (closed): Use RonW column keys for context tables and worst-draw logs
- **Issue #1674** (closed): Move the layout SHA lookup into its sole caller in signoff_store
- **Issue #1669** (closed): Reuse per-corner taper sigmas in the mismatch spread summary
- **Issue #1668** (closed): Reuse the UVLO trip measurement names in the mirror budget comparison
- **Issue #1672** (closed): Use the recorded sample point in mismatch log writers
- **Issue #1671** (closed): Share the rail-history writer for extracted point requests
- **Issue #1670** (closed): Share the cold lockout drive process check across generation and analysis
- **Issue #1655** (closed): Reuse the harness supply-point calculation for the UVLO closure logic rail
- **Issue #1659** (closed): Share path resolution for signoff inventory and records bindings
- **Issue #1656** (closed): Reuse validated timing bounds in the Challenge 5 rail summary
- **Issue #1649** (closed): Keep one positive test for inventory anchoring with generic records
- **Issue #1654** (closed): Count row statuses directly in the item 7 projection
- **Issue #1651** (closed): Skip unused missing-reading scans in logic-rail tables
- **Issue #1653** (closed): Pair rail-history timing labels with their measurement keys
- **Issue #1642** (closed): Return only the error from the records-reference check in check_tier_report.py
- **PR #1630**: Use the CI header pathspec for tracked test discovery
- **PR #1645**: Reuse corner measurements and ID in the Challenge 5 timing table
- **PR #1647**: Derive UVLO response request filenames from their decks
- **PR #1648**: refactor(manifests): drop redundant normpath check in canonical_name
- **PR #1622**: Iterate adjacent grid temperatures directly in the RonW mismatch report
- **PR #1646**: Use fixture stage paths in ERC and LVS assertions
- **PR #1639**: refactor(sim): reuse the CLI's PVT matrix check in run records
- **PR #1644**: Share raw mq6 decoding between the inb reference and alias checks
- **PR #1643**: Use the shared expression-row builder for spec-tagged measurements
- **PR #1637**: refactor(sim): use the UVLO window edge for both trip holds
- **PR #1636**: sim: delete the never-read NO_MISMATCH_FAMILIES tuple
- **PR #1635**: Resolve each evidence record's Supersedes field once
- **PR #1631**: Use the no-kick DUT to select which grids carry the MKICK control
- **PR #1629**: Reuse PvtPoint for the rail-free RonW mismatch campaign
- **PR #1626**: Share lockout-hold current comparisons with the UVLO override study
- **PR #1627**: Pass tied supply mappings directly to schematic drive requests
- **PR #1602**: signoff: use validated leg statuses in the item 7 projection table
- **PR #1625**: Derive RonW mismatch CSV headers and values from the same column definitions
- **PR #1628**: Read the cold-lockout target temperature directly in _find_corner
- **PR #1624**: Use one input mapping in the cold-lockout replay analyzer
- **PR #1623**: Build the UVLO closure staircase once for all deck and request writes
- **PR #1617**: Share the UVLO override ramp and response circuit template
- **PR #1601**: Drive the rail-history tables from the generator's extracted point selection
- **PR #1600**: Build the Challenge 5 request directly on its tied supply grid
- **PR #1613**: Share passive card emission in the extracted DUT generator
- **PR #1579**: refactor: derive 1 kΩ UVLO trip request filenames from deck names
- **PR #1591**: Derive the input-levels deck from the hysteresis circuit
- **PR #1598**: Share the UVLO mismatch probe axis between generator and replay
- **PR #1599**: Define the UVLO mirror budget's corner grid once
- **PR #1605**: Reuse the verified request and stimulus bytes in the December PEX replay
- **PR #1604**: refactor(sim): locate source includes in the lines each renderer edits
- **PR #1603**: Share voltage-pair maxima in package-inductance requests
- **PR #1588**: refactor(signoff): import mc_to_yield normally in the RonW bound script
- **PR #1589**: sim: write UVLO closure requests directly from their corner rows
- **PR #1585**: sim: pass the DUT path directly to the UVLO lockout-hold renderer
- **PR #1586**: Read cold-lockout worker provenance in one pass
- **PR #1562**: Count MOS fingers directly when folding the extracted DUT
- **PR #1577**: Use one item-10 verdict helper for both attestation manifests
- **PR #1576**: Use named model sections for single-family PVT corners
- **PR #1574**: refactor(sim): bind RonW fixture settings to _point_result directly
- **PR #1575**: Call point_sigma_summary directly in the INB mismatch runner and drop claim_sigma_summary
- **PR #1573**: Collect LVS reference pins while emitting MOS terminals
- **PR #1547**: Keep nominal and shared-ground package requests in sync
- **PR #1565**: Inline the single-use divider crossing measurement in candidate_response
- **PR #1551**: Return the DRC payload from run_drc instead of the DrcRecord wrapper
- **PR #1545**: refactor(sim): unify skipped-reference disclosure and verdict diagnostics
- **Issue #1612** (closed): Use the CI header pathspec for tracked test discovery
- **Issue #1640** (closed): Reuse the corner values and ID in the Challenge 5 timing table
- **Issue #1634** (closed): Derive UVLO study response request filenames from their decks
- **Issue #1641** (closed): Remove redundant POSIX normalization from artifact name validation
- **Issue #1620** (closed): Iterate adjacent grid temperatures directly in the RonW mismatch report
- **Issue #1633** (closed): Use the existing stage paths in ERC and LVS test assertions
- **Issue #1610** (closed): Reuse the CLI’s PVT matrix check when building the simulation record
- **Issue #1632** (closed): Share raw mq6 decoding between the inb reference and alias checks
- **Issue #1638** (closed): Use the shared expression-row builder for spec-tagged measurements
- **Issue #1608** (closed): Use one hold voltage for both UVLO closure trip legs
- **Issue #1609** (closed): Delete the never-read NO_MISMATCH_FAMILIES tuple from the mismatch sampler
- **Issue #1607** (closed): Resolve each evidence record’s Supersedes field once
- **Issue #1614** (closed): Use the no-kick DUT to select which grids carry the MKICK control
- **Issue #1618** (closed): Reuse PvtPoint for the rail-free RonW mismatch campaign
- **Issue #1606** (closed): Reuse the lockout-hold current comparisons in the UVLO override study
- **Issue #1621** (closed): Pass tied supply mappings directly to schematic drive requests
- **Issue #1594** (closed): Use validated leg statuses in the item 7 projection table
- **Issue #1619** (closed): Derive RonW mismatch CSV headers and values from the same column definitions
- **Issue #1611** (closed): Read the cold-lockout target temperature directly in _find_corner
- **Issue #1615** (closed): Use one input mapping in the cold-lockout replay analyzer
- **Issue #1616** (closed): Build the UVLO closure staircase once for all deck and request writes
- **Issue #1584** (closed): Share the UVLO override ramp and response circuit template
- **Issue #1593** (closed): Drive the rail-history tables from the generator’s extracted point selection
- **Issue #1590** (closed): Build the Challenge 5 request directly on its tied supply grid
- **Issue #1597** (closed): Share passive card emission in the extracted DUT generator
- **Issue #1568** (closed): Derive 1 kΩ UVLO trip request filenames from their deck names
- **Issue #1580** (closed): Derive the input-levels deck from the hysteresis circuit body
- **Issue #1592** (closed): Reuse the mismatch probe range when validating trip_budget.py envelopes
- **Issue #1587** (closed): Define the UVLO mirror budget’s ordered corner grid once
- **Issue #1583** (closed): Reuse the verified request and stimulus bytes in the December PEX replay
- **Issue #1595** (closed): Give source_includes the line list its offsets will index
- **Issue #1596** (closed): Share the package-inductance voltage-pair measurement loop
- **Issue #1572** (closed): Use a normal import for the RonW bound script’s shared converter
- **Issue #1582** (closed): Write UVLO closure requests directly from their corner rows
- **Issue #1581** (closed): Pass the DUT path directly to the UVLO lockout-hold renderer
- **Issue #1578** (closed): Read cold-lockout worker provenance in one pass
- **Issue #1559** (closed): Count MOS fingers directly when folding the extracted DUT
- **Issue #1563** (closed): Use one item-10 verdict helper for both attestation manifests
- **Issue #1570** (closed): Use named model sections for single-family PVT corners instead of numeric offsets
- **Issue #1564** (closed): Simplify the RonW mismatch fixture by binding _point_result directly
- **Issue #1566** (closed): Call point_sigma_summary directly in the INB mismatch runner and drop claim_sigma_summary
- **Issue #1567** (closed): Collect LVS reference pins while emitting MOS terminals
- **Issue #1520** (closed): Keep nominal and shared-ground package requests in sync
- **Issue #1555** (closed): Inline the single-use divider crossing measurement in candidate_response
- **Issue #1526** (closed): Return the DRC payload from run_drc instead of the DrcRecord wrapper
- **Issue #1535** (closed): Unify skipped-reference disclosure and verdict diagnostics
- **PR #1550**: sim/device-mv-fet: drop unused I-V table copies from extract()
- **PR #1560**: Read the low-side Ron·W chord directly from the parsed sweep row
- **PR #1556**: Share lazy import setup in the cold-lockout reporter
- **PR #1561**: refactor: remove the unused ordinal from PvtPoint
- **PR #1546**: test: share temporary-directory setUp across klt_report test classes
- **PR #1549**: refactor: keep the result attached when selecting the worst taper draw
- **PR #1552**: test: share progress and outcome checks across both point campaign test classes
- **PR #1548**: sim: drop the stride override from sample_seed
- **PR #1544**: Store only validated manifests in the artifact verifier
- **PR #1541**: Replace the two one-entry column loops in the logic-rail points_table
- **PR #1542**: refactor: call the shared manifest validator directly in put_files
- **PR #1553**: fix: read PDK SOURCES once per version lookup
- **PR #1524**: sim: compute IN_DRV narrative standard deviations once
- **PR #1536**: Derive UVLO closure measurement windows while building the staircase
- **PR #1554**: Remove the unreachable ngspice error-prefix fallback
- **PR #1543**: Call the shared layout import walker directly in its unit tests
- **PR #1540**: Require the envelope directory for rail-history lookups
- **PR #1516**: Call the ground-rail isolation verdict directly from the layout checker
- **PR #1515**: Use the generator’s case order in logic-rail reports
- **PR #1510**: Write mismatch control and sample CSV rows in one loop
- **PR #1519**: docs: Guide document maintenance update
- **PR #1528**: Inline the single-use taper sigma wrapper in build_record_body
- **PR #1514**: Render the gated DUT once per UVLO override generation
- **PR #1509**: signoff: remove unused subprocess import from test_check_tier_report.py
- **PR #1511**: Use the shared entry-point loader in the DRC and negative-control tests
- **PR #1512**: Bind the layout sandbox writer with functools.partial
- **PR #1513**: refactor: drop unused gate_contact and deck keywords from power_array_folded
- **PR #1484**: refactor(sim): share ordered dispatch for device mismatch draws
- **PR #1503**: Use the reported tolerance source when composing ngspice decks
- **PR #1486**: refactor(sim): compute mismatch reference deltas in the shared control table
- **Issue #1522** (closed): Drop unused I–V table copies from device characterization results
- **Issue #1557** (closed): Read the low-side Ron·W chord directly from the parsed sweep row
- **Issue #1533** (closed): Share lazy import setup in the cold-lockout reporter
- **Issue #1558** (closed): Remove the unused ordinal from PvtPoint
- **Issue #1518** (closed): Share the temporary-directory setUp across the four klt_report test classes
- **Issue #1538** (closed): Keep the result attached when selecting the worst taper draw
- **Issue #1529** (closed): Share progress and outcome checks across both point campaign test classes
- **Issue #1521** (closed): Drop the stride override from sample_seed
- **Issue #1525** (closed): Store only validated manifests in the artifact verifier
- **Issue #1531** (closed): Replace the two one-entry column loops in the logic-rail points_table
- **Issue #1539** (closed): Call the shared manifest validator directly in put_files
- **Issue #1537** (closed): Read PDK provenance metadata once per version lookup
- **Issue #1496** (closed): Compute IN_DRV narrative standard deviations once
- **Issue #1477** (closed): Derive UVLO closure measurement windows while building the staircase
- **Issue #1523** (closed): Remove the unreachable ngspice error-prefix fallback
- **Issue #1532** (closed): Call the shared layout import walker directly in its unit tests
- **Issue #1534** (closed): Require the envelope directory in rail-history latest()
- **Issue #1506** (closed): Call the ground-rail isolation verdict directly from the layout checker
- **Issue #1502** (closed): Use the logic-rail generator’s case order in the report renderer
- **Issue #1508** (closed): Write mismatch control and sample CSV rows in one loop
- **Issue #1517** (closed): Inline the single-use taper sigma wrapper in build_record_body
- **Issue #1507** (closed): Render the gated DUT once per UVLO override generation
- **Issue #1497** (closed): Remove the unused subprocess import left in test_check_tier_report.py by the item-10 test split
- **Issue #1498** (closed): Use the shared entry-point loader in the two DRC and negative-control test modules
- **Issue #1495** (closed): Bind the layout sandbox writer with functools.partial in put_over
- **Issue #1504** (closed): Drop the gate_contact and deck keywords that no power_array_folded caller passes
- **Issue #1479** (closed): Reuse the harness executor for R_on·W mismatch draws
- **Issue #1475** (closed): Use the reported tolerance source when composing ngspice decks
- **Issue #1472** (closed): Calculate mismatch reference deltas in the shared control table

### 2026-12-29

- **PR #1505**: refactor: inline the single Git command in layout short_sha
- **PR #1501**: Remove the unused staged evidence exclusion filter
- **PR #1499**: refactor: derive the Challenge #5 crossing check from the generated grid
- **PR #1494**: refactor: share expression and SPICE measurement row construction
- **PR #1493**: test: drop the second output-list comparison in the 3 V hold rename test
- **PR #1492**: Simplify December extracted-value lookup in rail-history tables
- **PR #1491**: refactor(sim): define the output-stage taper nodes once
- **PR #1489**: Limit the item 7 projection to the two hot stretch rows
- **PR #1485**: Remove unused harness overrides for the PDK variant and klt executable
- **PR #1483**: refactor: format UVLO startup transient arguments once in tran
- **PR #1473**: refactor: share one evidence ID formatter across layout and sim
- **PR #1470**: docs: Guide document maintenance update
- **Issue #1490** (closed): Collect staged evidence without the unused exclusion filter
- **Issue #1488** (closed): Drop the second output-list comparison in the 3 V hold rename test
- **Issue #1487** (closed): Define the output-stage taper nodes once for request generation and yield conversion
- **Issue #1482** (closed): Drop the never-passed find_pdk variant and preflight klt parameters
- **Issue #1481** (closed): Derive the Challenge #5 crossing check from the generated grid
- **Issue #1480** (closed): Inline the single Git command in layout short_sha
- **Issue #1478** (closed): Limit the item 7 projection to the two hot stretch rows
- **Issue #1476** (closed): Use the shared request scaffold for expression and SPICE measurement rows
- **Issue #1474** (closed): Keep only the December extracted values used by the rail-history tables
- **Issue #1471** (closed): Format UVLO startup transient arguments once in tran
- **Issue #1469** (closed): Share one evidence ID formatter across layout and simulation
- **PR #1468**: refactor(sim): read the UVLO device budget once per mirror-length sweep
- **PR #1466**: chore(loom): resync installed Loom to v0.20.203
- **PR #1465**: refactor(sim): share the corner-id formatter with Challenge #5 timing tables
- **PR #1463**: ci(signoff): run provenance tests once and give item-10 attest regressions their own command
- **PR #1462**: chore(loom): resync installed Loom to v0.20.200
- **Issue #1467** (closed): Read the UVLO device budget once per mirror-length sweep
- **Issue #1464** (closed): Share the harness corner ID formatter with Challenge #5 timing tables
- **Issue #854** (closed): Run layout provenance regression tests once in CI
- **Issue #927** (closed): Run item-10 attestation regressions through an explicit grader command

### 2026-12-28

- **PR #1461**: chore(loom): resync installed Loom to v0.20.199
- **PR #1459**: Allocate layout signoff record IDs in one timestamp loop
- **PR #1460**: test(sim): share UVLO generator runs for trip-edge and response-trigger checks
- **PR #1455**: Read each UVLO reference-study source deck once per run
- **PR #1456**: Build each UVLO study trip request once for grading, control and campaign
- **Issue #1457** (closed): Allocate layout signoff record IDs in one timestamp loop
- **Issue #1454** (closed): Reuse UVLO generator runs for trip-edge and response-trigger checks
- **Issue #1453** (closed): Use one source-deck read for the UVLO reference-study generator
- **Issue #1451** (closed): Build each UVLO study trip request once for grading, control and campaign
- **PR #1450**: test(sim): check UVLO campaign row renames in the study test run
- **Issue #1449** (closed): Check UVLO campaign row renames in the existing study test run
- **PR #1259**: docs(spec): draft record for the unmet UVLO guaranteed-off window
- **PR #1447**: signoff: adopt per-file records for the item-10 attestation; grader pin 8dd067e1
- **PR #1443**: chore(loom): resync installed Loom to v0.20.196
- **PR #1445**: Use the shared netlist_closure.sha256_file in the layout provenance checker
- **PR #1442**: refactor(sim): remove the uncalled jobs() from rail-history tables.py
- **PR #1440**: refactor(layout): re-export the shared evidence preflight from signoff_store
- **Issue #1257** (closed): Decide what the UVLO guaranteed-off window is, now that 3.3 V has a counterexample
- **Issue #1446** (closed): Adopt mergeable per-file records for the item-10 signoff attestation
- **Issue #1444** (closed): Use the shared netlist_closure.sha256_file in the layout provenance checker
- **Issue #1441** (closed): Remove the uncalled jobs() function from the rail-history tables.py
- **Issue #1439** (closed): Re-export the shared evidence preflight from signoff_store and drop its unused default

### 2026-12-27

- **PR #1437**: chore(loom): resync installed Loom to v0.20.192

### 2026-12-26

- **PR #1435**: test(sim): call _load_harness directly instead of six one-line wrappers
- **PR #1433**: chore(loom): resync installed Loom to v0.20.187
- **PR #1430**: refactor: centralize UVLO closure trip measurements
- **PR #1428**: refactor(sim): derive the 1k UVLO trip requests from the PDK-resistor ones
- **PR #1426**: sim: record the 1 s collapse-low hold from the batch fleet
- **PR #1425**: refactor(sim): share the DUT include swap for UVLO derived decks
- **PR #1423**: sim: share the output-directory CLI launcher across the UVLO request tests
- **PR #1422**: Reuse case summaries and measurement rows in the logic-rail renderer
- **PR #1419**: sim: define the seven item-5 drive shards once in klt_drive
- **PR #1418**: Use one indexed point list for mismatch run counts and dispatch
- **PR #1417**: Drop the unread values in the logic-rail summarize.py
- **PR #1413**: Remove unused sequence_of helper from logic-rail summarize.py
- **PR #1411**: sim: build each UVLO startup deck and request together in main()
- **PR #1407**: sim: record the 45-point logic-rail grid from the batch fleet
- **PR #1409**: chore(loom): resync installed Loom to v0.20.186
- **Issue #1434** (closed): Call _load_harness directly instead of six one-line wrappers in the request-test library
- **Issue #1408** (closed): Call the shared corner-log writer directly in mismatch campaigns
- **Issue #1429** (closed): Declare the shared UVLO closure-trip grades once
- **Issue #1427** (closed): Derive both 1k UVLO trip requests alongside their decks from the PDK-resistor requests
- **Issue #1424** (closed): Share DUT include substitution for UVLO startup and 1k trip decks
- **Issue #1421** (closed): Share the output-directory CLI launcher across the two UVLO request tests
- **Issue #1420** (closed): Reuse case summaries and measurement rows in the logic-rail renderer
- **Issue #1416** (closed): Share the seven item-5 drive shards with the UVLO override study
- **Issue #1415** (closed): Use one indexed point list for mismatch run counts and dispatch
- **Issue #1414** (closed): Drop the unread values in the logic-rail summarize.py
- **Issue #1412** (closed): Remove the unused sequence_of helper from the logic-rail summarize.py
- **Issue #1410** (closed): Build each UVLO startup deck and request together in main()
- **Issue #1213** (closed): Measure what OUT does when the logic rail is absent or collapses while the drive rail is valid
- **Issue #1184** (closed): Probe the extracted UVLO clamp at the failing 27 °C low-line corner
- **Issue #1225** (closed): Measure a UVLO override that gates the pre-driver instead of overpowering the output stage

### 2026-12-25

- **PR #1406**: sim: drop the override test that compares a committed file with its own copy
- **PR #1404**: chore(loom): resync installed Loom to v0.20.184
- **PR #1252**: feat(sim): measure a gated pre-driver against the dominant UVLO clamp
- **Issue #1405** (closed): Remove a UVLO override test assertion that compares a committed file with its own copy
- **PR #1401**: sim: record batch evidence for the remaining UVLO clamp replay legs (#1184)
- **PR #1400**: sim: drop build-count and write-order checks from the request generator tests
- **Issue #1380** (closed): Drop build-count and write-order checks from the post-layout request generator tests
- **PR #1398**: sim: drop the unread trip-ramp-rate constant from the closure-test generator
- **Issue #1396** (closed): Drop the unread trip-ramp-rate constant from the UVLO closure-test generator
- **PR #1238**: docs(spec): record HV-device withstand ledger, closing §7's question
- **Issue #1194** (closed): Record the HV-device withstand ledger and close spec §7's open ceiling question in a decision record

### 2026-12-24

- **PR #1394**: sim: remove four unread names, including the closure test's response-time import
- **Issue #1392** (closed): Remove four unread names, including an unused response-time import in the UVLO closure-test generator
- **PR #1390**: docs(spec): define the closure test for the UVLO guaranteed-off window (record 0036, proposed)
- **Issue #1387** (closed): Define the closure test for the UVLO guaranteed-off window
- **PR #1384**: chore(loom): resync installed Loom to v0.20.176
- **PR #1383**: test(sim): record the UVLO clamp replay on the December extraction
- **PR #1368**: test: shorten filler target names in the git-clean guard suite
- **Issue #1366** (closed): Build the git-clean guard suite's long target lists from short names

### 2026-12-23

- **PR #1379**: fix(sim): derive the UVLO slow trip ramp from its request edge
- **PR #1377**: refactor(sim): name each UVLO mirror variant's netlist once
- **Issue #1378** (closed): Derive the UVLO slow-trip SPICE ramp from its measurement edge
- **Issue #1376** (closed): Use one netlist filename per mirror variant in UVLO trip and startup decks

### 2026-12-22

- **PR #1375**: chore(loom): unpin skill-router and methodology-inject hook suites
- **PR #1373**: feat(sim): read gzip-compressed klt sim sample sets in budget tools
- **PR #1372**: test(drc): consolidate runner and deck control tests on one harness
- **Issue #1374** (closed): Return the skill-router and methodology-inject hook suites to Loom's copies
- **Issue #1371** (closed): Commit new Monte Carlo sample sets as the compressed reports klt sim writes
- **Issue #1370** (closed): Test the DRC runner and its deck control through one harness
- **PR #1365**: docs(layout): describe per-unit resistor cards in LVS transform 7
- **PR #1363**: docs(sim): describe the UVLO trip record's runner in the past tense
- **PR #1361**: refactor(sim): retire the standalone UVLO trip runner
- **Issue #1364** (closed): Describe the LVS reference's resistor cards once, as the generator writes them
- **Issue #1362** (closed): Retire-runner residue: testbench/tb.json and uvlo_trip_tb.spice still name run_uvlo_trip.py
- **Issue #1284** (closed): Retire the standalone UVLO trip runner in favour of the klt sim requests
- **PR #1359**: test(sim): pin smoke report bodies to the mixed golden plus the note
- **PR #1358**: test(sim): read the UVLO study's trip requests from one typed list
- **PR #1355**: perf(sim): skip the campaign read when UVLO trip windows are invalid
- **Issue #1357** (closed): Check smoke mismatch report bodies against the mixed golden plus the smoke note
- **Issue #1356** (closed): Name the UVLO study's trip requests once in the generator tests
- **Issue #1354** (closed): Validate UVLO trip windows before loading the Monte Carlo campaign
- **PR #1351**: docs: correct the negative-control DUT path in the UVLO startup generator docstring
- **PR #1349**: refactor(sim): build each UVLO candidate's requests from one deck
- **PR #1346**: docs: describe the UVLO study generator's output families, not a file tally
- **Issue #1350** (closed): Correct the negative-control DUT path in the UVLO startup generator docstring
- **Issue #1347** (closed): Generate each UVLO candidate’s trip request, determinism control and mismatch campaign together
- **Issue #1344** (closed): Remove stale output totals from the UVLO reference-study generator guide
- **PR #1343**: docs(sim): trim history from klt_drive and klt_uvlo module docstrings
- **PR #1338**: feat(sim): measure UVLO mirror mismatch at 6 um and 8 um
- **Issue #1342** (closed): Trim the superseded-implementation history from the klt_drive.py and klt_uvlo.py module docstrings
- **Issue #1317** (closed): Measure the UVLO reference's mismatch at the mirror lengths between 2 um and 20 um
- **PR #1340**: test(sim): rename a startup grid by its constant, not the script text
- **PR #1339**: test(sim): discover UVLO study's generated bodies from the index
- **PR #1335**: test(sim): discover campaign specs from the index in generator tests
- **PR #1334**: test(sim): link the committed campaign in UVLO trip-budget fixture
- **Issue #1330** (closed): Keep the startup grid rename test independent of generator comments
- **Issue #1336** (closed): Remove the hand-maintained UVLO circuit-deck list from generator tests
- **Issue #1331** (closed): Discover generated campaign specs from Git in the request-generator tests
- **Issue #1332** (closed): Reuse the committed Monte Carlo file in UVLO trip-budget tests
- **PR #1329**: test: discover all request-generator tests on Python 3.9
- **PR #1328**: refactor(sim): derive each startup grid's decks and requests together
- **Issue #1308** (closed): Extend the Python 3.9 floor CI step to the per-area request-generator modules
- **Issue #1326** (closed): Generate each derived UVLO startup deck and request together
- **PR #1325**: chore(loom): resync installed Loom to v0.20.165
- **PR #1324**: test: merge the UVLO load-edit deck regressions into one run
- **PR #1321**: refactor: share the GF180 mismatch model across UVLO budget tools
- **PR #1322**: test(sim): share the UVLO candidate startup-grid parity checks
- **Issue #1316** (closed): Share one generator run for the UVLO reference-study load regressions
- **Issue #1319** (closed): Share the GF180 mismatch coefficients used by both UVLO budget tools
- **Issue #1318** (closed): Share UVLO candidate startup-grid parity assertions
- **PR #1313**: chore(loom): resync installed Loom to v0.20.164
- **PR #1314**: feat(sim): measure the UVLO reference with its core mirror resized
- **Issue #1219** (closed): Measure the UVLO reference's mismatch with its core current mirror resized
- **PR #1165**: Bump Repo Skills 0.29.20 -> 0.29.29
- **PR #1310**: refactor(sim): write the UVLO budget deck with the other bodies
- **PR #1311**: docs: point request-generator references to the tests that own each check
- **Issue #1307** (closed): Write the UVLO mismatch budget deck after generator validation
- **Issue #1309** (closed): Point the four non-README sources at the request-generator module that now holds each check
- **PR #1306**: test(sim): split request-generator self-tests into per-area modules
- **PR #1303**: test: run request-generator tests on the Python 3.9 floor in CI
- **PR #1304**: refactor(sim): declare each UVLO startup deck with its request call
- **Issue #1266** (closed): Split sim/test_gen_requests.py (9,379 lines) into per-area test modules
- **Issue #1299** (closed): Exercise the harness Python 3.9 floor in CI
- **Issue #1301** (closed): Declare each UVLO startup deck and request together
- **PR #1267**: feat(signoff): bind the input rows of item 5 to graded evidence
- **Issue #1260** (closed): Grade input transfer evidence and scope the measured receiver hysteresis shortfall
- **PR #1297**: fix(layout): widen the P+ poly resistor units to the PRES.1 minimum and regenerate the core
- **PR #1281**: refactor(sim): derive UVLO mismatch campaigns from the shared trip request
- **PR #1295**: refactor: derive 1k UVLO decks from rendered trip and startup bodies
- **Issue #1205** (closed): layout: the 271 P+ poly resistor units violate PRES.1, PRES.5, PRES.6 and PP.9 in gate_driver_core
- **Issue #1278** (closed): Generate UVLO mismatch campaigns from the shared trip request
- **Issue #1293** (closed): Generate the 1k UVLO reference decks from their rendered source bodies
- **PR #1282**: refactor(sim): render UVLO startup decks from shared trip boundary
- **PR #1292**: docs(sim): correct the ss/-40C lockout fraction to 253 of 1,000
- **Issue #1279** (closed): Generate UVLO startup decks from the shared trip boundary
- **Issue #1290** (closed): docs(sim): DR-0025 lockout fraction at ss/-40C is 25.3% in the envelope, not 'roughly a third'
- **PR #1289**: docs(sim): append study-3 correction and correct DR-0025 figures
- **PR #1287**: feat(sim): measure the lockout state with the drive rail ramped to each grid point
- **PR #1246**: test(sim): verify the full driver's guaranteed-off state at 3.2 V
- **Issue #1263** (closed): Correct three study-3 statements in the UVLO reference study README that disagree with their own evidence
- **Issue #1227** (closed): Measure the full driver's lockout state with the drive rail ramped to each grid point
- **Issue #1196** (closed): Verify the full driver's guaranteed-off behavior just below 3.3 V
- **PR #1285**: docs(chipalooza): restate brief's peak-current and taper-node rows
- **PR #1269**: feat(sim): re-measure UVLO reference in the buildable 1k poly flavour
- **Issue #1217** (closed): Chipalooza brief: peak-current and taper-node rows still cite the superseded August Challenge-rail record
- **Issue #1234** (closed): Re-measure the UVLO reference candidate with the high-sheet resistor gf180mcuD can build
- **PR #1198**: test(layout): share one entry-point sandbox across the runner suites
- **PR #1271**: fix(layout): grow Dualgate past DNWELL and move the P+ guard ring clear of it
- **Issue #1187** (closed): Share one entry-point sandbox across the ERC, LVS and PEX runner tests
- **Issue #1277** (closed): signoff: #1204 item-10 re-audit describes a layout/README.md post-layout row that was superseded by the DUT refresh
- **Issue #1204** (closed): layout: Dualgate does not enclose DNWELL (DV.1) and the P+ guard ring is 1.5 um from DNWELL (DF.18) in gate_driver_core
- **PR #1276**: refactor(sim): render UVLO study's variant decks from shared sources
- **PR #1274**: docs: add the manifest-entry step to extraction promotion
- **Issue #1273** (closed): Generate the UVLO study's copied trip and response decks
- **Issue #1270** (closed): Promoting an extraction now trips the stored-evidence manifest gate
- **PR #1268**: test: name UVLO request sets instead of counting them
- **PR #1248**: feat(sim): measure a weak IN pull-down for the floating-pin default
- **PR #1264**: fix: read UVLO trip budget windows from the pinned envelope
- **Issue #1235** (closed): Name the UVLO requests instead of counting them in the generator tests
- **Issue #1209** (closed): Demonstrate a weak pull-down for the powered, undriven IN pin
- **Issue #1262** (closed): Replay the UVLO mismatch budget with the trip limits recorded in its reference envelope
- **PR #1230**: feat(sim): measure UVLO trip mismatch with a 25x larger input pair
- **PR #1244**: feat(sim): measure the gate driver behind per-pin package inductance
- **PR #1261**: docs: move signoff item 9 dirty-tree caveat to superseded records
- **PR #1242**: test(sim): measure gate-driver logic-rail sequencing at nominal PVT
- **PR #1258**: fix(drc): capture klayout engine reports from one run
- **Issue #1183** (closed): Measure how input-pair area affects UVLO reference mismatch
- **Issue #1224** (closed): Measure the driver with package inductance on the supply, ground and output pins
- **Issue #1249** (closed): Correct the item 9 dirty-tree statement in verification/signoff/README.md, which the primary post-layout record contradicts
- **Issue #1253** (closed): run_drc.py --engine klayout runs the native runset twice per record, and the two runs can disagree

### 2026-12-21

- **PR #1220**: feat(sim): add a 200 us UVLO trip grid and record the sigma budget
- **PR #1243**: test(sim): add input transfer-characteristic bench and verdicts
- **PR #1218**: docs(chipalooza): restate timing rows from a rail-relative re-run of the 45 Challenge rail points
- **PR #1181**: docs: refresh the roadmap to 2026-12-21
- **PR #1256**: refactor(sim): derive lockout-hold operands from the last windows
- **PR #1231**: test(sim): measure UVLO reference candidates' lockout response time
- **Issue #1201** (closed): Measure the UVLO reference candidate's trip placement and the mismatch it leaves room for
- **Issue #1210** (closed): Measure input switching thresholds against the 330 mV hysteresis target
- **Issue #1197** (closed): Recheck Chipalooza timing at the 45 Challenge rail points using rail-relative crossings
- **Issue #1254** (closed): Use the final UVLO hold windows for the operating-point comparisons
- **Issue #1202** (closed): Measure the UVLO reference candidate's lockout response time at the 15 corners
- **PR #1211**: feat(layout): record and triage the PDK-native DRC runset
- **PR #1229**: docs(sim): link post-layout klt README generator rows to the builder
- **PR #1251**: test(sim): reuse the empty-output refusal assertion for oxide-safety bound tests
- **PR #1221**: feat(sim): measure the UVLO trip mismatch budget per device
- **PR #1247**: test(sim): share the JSON number parser across request comparisons
- **PR #1237**: docs: restate three stale README statements from committed evidence
- **Issue #1189** (closed): Triage the PDK-native DRC runset's findings on the committed layout, medium-voltage rules first
- **Issue #1203** (closed): Point the post-layout klt README generator rows at the builder instead of restating it
- **Issue #1241** (closed): Reuse the empty-output assertion for oxide-safety bound refusals
- **Issue #1214** (closed): Attribute the UVLO reference candidate's trip sigma to its devices
- **Issue #1239** (closed): Reuse the JSON number parser across request comparison tests
- **Issue #1226** (closed): Correct three README statements that committed post-layout and layout evidence has superseded
- **PR #1223**: feat(sim): measure drive-rail current while the UVLO clamp is asserted
- **PR #1240**: feat(signoff): declare input and oxide gap rows for item 5
- **PR #1216**: docs: trim the UVLO trip and startup request generator docstrings
- **PR #1236**: docs: price the UVLO reference layout cost at the node's 1k poly
- **Issue #1208** (closed): Characterize sustained drive-rail current during UVLO lockout
- **Issue #1232** (closed): Declare the ratified input-interface and gate-oxide rows in T1 item 5's row set
- **Issue #1207** (closed): Trim the module docstrings of the UVLO trip and UVLO startup request generators
- **Issue #1215** (closed): Re-derive the UVLO reference candidate's layout cost at resistor widths the PDK runset accepts
- **PR #1233**: docs(spec): propose DR-0016 sink floor for item 7 hot stretch rows
- **PR #1222**: docs(sim): trim post-layout drive CLI and UVLO constant docstrings
- **PR #1193**: fix: verify post-layout testbench inputs during signoff
- **PR #1228**: docs(chipalooza): cite the manifest-selected DRC and LVS reports in the layout-signoff row
- **PR #1195**: docs(sim): point the UVLO trip klt README at the generator self-test
- **PR #1191**: test(lvs): check extracted DUTs against the reports in their headers
- **Issue #1200** (closed): Prepare the item 7 grading decision for the two hot stretch sink-current rows
- **Issue #1188** (closed): Trim the docstrings of the post-layout drive CLIs and the UVLO constant modules
- **Issue #1185** (closed): Detect stale post-layout testbench inputs during signoff
- **Issue #1199** (closed): Correct the Chipalooza layout-signoff row using the reports for the committed GDS
- **Issue #1190** (closed): Point the UVLO trip klt README at the generator self-test instead of restating it
- **Issue #1186** (closed): Check each extracted DUT netlist against the report its own header names
- **PR #1192**: test(sim): prepare matched UVLO clamp probes for the December PEX deck
- **PR #1180**: test(sim): drop issue history from generator self-test docstrings
- **PR #1179**: test(sim): fold three post-layout drive bound cases into one run
- **Issue #1176** (closed): Trim issue-history narrative from test_gen_requests.py class and function docstrings
- **Issue #1178** (closed): Exercise three post-layout drive bound cases in one generator run
- **PR #1174**: test(sim): trim test_gen_requests module docstring to what it pins
- **PR #1172**: test(sim): derive the generator registry from its input mapping
- **Issue #1173** (closed): Trim test_gen_requests.py module docstring: 1,445-line issue changelog
- **Issue #1171** (closed): Use one registry for request generators and their sandbox inputs
- **PR #1169**: refactor(sim): read mismatch runners' PVT axes from harness corners
- **PR #1167**: test(sim): stage only the CLIs three edited-manifest sandboxes launch
- **Issue #1168** (closed): Reuse the harness PVT axes in the three transient mismatch runners
- **Issue #1164** (closed): Stage only the CLIs used by successful drive manifest regressions
- **PR #1163**: test: compare schematic shards and attribution controls as JSON
- **PR #1161**: test(sim): share refusal checks for empty oxide-safety request output
- **Issue #1162** (closed): Compare schematic shard and attribution builder outputs as parsed JSON
- **Issue #1159** (closed): Share the no-output assertion for oxide-safety manifest refusals

### 2026-12-20

- **PR #1158**: test(sim): fold the UVLO probe order check into the 200 ns probe test
- **PR #1156**: test(sim): stage only the generators each post-layout case launches
- **PR #1154**: refactor(lvs): make the post-layout RC extraction report-only
- **PR #1153**: test(sim): compare PEX builder requests as parsed JSON
- **Issue #1157** (closed): Check post-layout UVLO probe order alongside the probe commands
- **Issue #1155** (closed): Stage only the generators used by post-layout manifest tests
- **Issue #969** (closed): Skip the discarded SPICE file in post-layout RC extraction
- **Issue #948** (closed): Drop the duplicate PEX request renderer from the tests

### 2026-12-19

- **PR #712**: docs: link the README signoff bullet to the graded item table
- **Issue #702** (closed): Link the root README to the graded signoff items and remove the stale breakdown

### 2026-12-18

- **PR #1150**: test(sim): run the UVLO measurement renames once per generator
- **Issue #1043** (closed): Run UVLO measurement rename checks once per generator
- **PR #1149**: test(sim): assert the UVLO study trip parity on committed requests
- **Issue #955** (closed): Check UVLO study trip parity without a second JSON renderer
- **PR #1145**: test(sim): fold the drive parser check into the emitted-request run
- **Issue #956** (closed): Verify the drive transient parser in emitted requests
- **Issue #959** (closed): Compare post-layout drive requests without a second JSON formatter
- **PR #1142**: test(sim): compare post-layout drive requests parsed in the builder test
- **Issue #998** (closed): Use one evidence-compatible formatter for device corner IDs
- **PR #1146**: fix: keep decimal points in device corner IDs and use them in UVLO
- **Issue #941** (closed): Keep stored-evidence validation in Harness self-test
- **PR #1144**: ci: drop Lint's duplicate stored-evidence manifest step
- **Issue #981** (closed): Check UVLO rail and response supply axes in committed requests
- **PR #1143**: test(sim): assert the UVLO supply axes on the committed requests
- **PR #965**: chore(loom): resync installed Loom to v0.20.144

### 2026-12-17

- **PR #1140**: test(sim): reuse one unchanged-DUT sweep in the UVLO campaign tests
- **PR #1138**: test(sim): reuse the sandbox helpers in the UVLO rail tests
- **PR #1136**: test(sim): reuse _regenerate_under_edit for UVLO shared-input edits
- **PR #1112**: test(sim): run each malformed item-7 deck through PEX once
- **PR #1135**: refactor(lvs): share MOS card formatting in mk_extracted_dut
- **PR #1129**: test(sim): stage only the generators each refusal facet launches
- **PR #1133**: test(sim): stage committed UVLO request in the cold-lockout sandbox
- **PR #1132**: test(sim): check cold-lockout Markdown headings and deltas in one run
- **PR #1127**: refactor(sim): share the staged attribution CLI launcher
- **PR #1125**: test(sim): share the oxide-safety refusal check for malformed inputs
- **PR #1124**: refactor: share testbench manifest lookup with the corner CLI
- **PR #1113**: test(sim): run attribution refusals in the drive CLI sandboxes
- **PR #1093**: test(sim): read the startup parity checks' inputs off the git index
- **PR #1120**: test(sim): check PEX include placement in the scratch-body run
- **PR #1119**: test(sim): reuse _regenerate_under_edit in the release-crossing test
- **PR #1118**: test(sim): read the drive bounds requests from the git index
- **PR #1114**: test(sim): stage only the selected generators' inputs in a sandbox
- **PR #1110**: test(sim): reuse _rewindowed in four window-edit checks
- **PR #1111**: test(sim): read the committed hold window endpoints in one class
- **PR #1100**: test(sim): select the UVLO sweep evidence fixtures from the git index
- **PR #1104**: test(sim): reuse _written_requests in four sandbox checks
- **Issue #1139** (closed): Reuse one unchanged-DUT sweep in the UVLO campaign tests
- **Issue #1137** (closed): Reuse the generator sandbox and output checks in UVLO rail tests
- **Issue #1134** (closed): Reuse the request comparison for UVLO trigger and step-size edits
- **Issue #1107** (closed): Run each malformed item-7 deck through PEX once
- **Issue #1131** (closed): Share MOS card formatting in the extracted DUT generator
- **Issue #1126** (closed): Stage only the generators each malformed manifest test launches
- **Issue #1130** (closed): Reuse the verified UVLO request in the cold-lockout drive sandbox
- **Issue #1128** (closed): Run the cold-lockout Markdown report once for both heading checks
- **Issue #1123** (closed): Keep attribution subprocess settings in one helper
- **Issue #1121** (closed): Share the oxide-safety request preservation check for malformed inputs
- **Issue #1122** (closed): Use one testbench manifest lookup for run_corners and the loader
- **Issue #1109** (closed): Reuse malformed drive manifests for attribution refusal tests
- **Issue #1089** (closed): Ignore untracked files in UVLO startup parity checks
- **Issue #1117** (closed): Check PEX include placement in the existing scratch-body run
- **Issue #1115** (closed): Reuse the sandbox comparison for the startup release-crossing test
- **Issue #1116** (closed): Use the tracked request list for schematic drive bounds checks
- **Issue #1105** (closed): Keep oxide-safety setup independent of design.ngspice
- **Issue #1106** (closed): Use _rewindowed for expected UVLO measurement rows
- **Issue #1108** (closed): Check committed UVLO hold window endpoints once
- **Issue #1097** (closed): Select UVLO sweep evidence fixtures from the Git index
- **Issue #1103** (closed): Reuse the sandbox request listing in four remaining generator checks
- **PR #1101**: test: stage only the oxide-safety CLI in the oxide-safety manifest sandboxes
- **PR #1099**: test: stage only the item-5 generator in the empty-stretch sandbox
- **PR #1098**: fix(sim): build the attribution request before the generator writes
- **PR #1070**: refactor(sim): share the edited-run request comparison across startup timing tests
- **PR #997**: Bump Repo Skills 0.27.3 -> 0.29.20
- **Issue #1095** (closed): Isolate oxide-safety manifest regressions from sibling generators
- **Issue #1094** (closed): Stage only the two fixed-grid CLIs for the empty-stretch regression
- **Issue #1092** (closed): Attribution generator: refuse manifest faults before writing the derived DUT
- **Issue #1067** (closed): Share the generated-request comparison across UVLO startup timing tests
- **PR #1090**: refactor(sim): share one include lookup between the item-7 generators
- **PR #1091**: test: stand PEX include-refusal cases on one-script staging
- **PR #1085**: test(sim): check UVLO load and DUT placement on one deck render
- **PR #1088**: test(sim): share the byte comparison across oxide-safety edit tests
- **PR #1087**: test(layout): reuse the CLI fixture in the shared-function tests
- **PR #1083**: test(sim): tie the oxide-safety measure-map refusal to its guard
- **PR #1079**: test(sim): reuse untouched inputs in cold-lockout rename test
- **Issue #1078** (closed): Share active SPICE include lookup between PEX and attribution
- **Issue #1086** (closed): Isolate PEX include rejection cases from sibling CLIs
- **Issue #1080** (closed): Check the UVLO load and DUT placement in one deck render
- **Issue #1081** (closed): Share the byte comparison for oxide-safety manifest edits
- **Issue #1084** (closed): Reuse the ERC CLI fixture in the shared-function tests
- **Issue #1077** (closed): Reuse the edited-manifest fixture for the oxide-safety measure-map guard
- **Issue #1076** (closed): Reuse untouched cold-lockout replay fixtures when renaming a measurement
- **PR #1065**: refactor(sim): derive the klt pex body from the schematic deck
- **PR #1075**: test(sim): read both post-layout drive CLI invariants off one run per facet
- **PR #1074**: test(sim): stage only the edited SS envelope in cold-lockout tests
- **PR #1071**: fix(sim): drop the fixed probe time from cold-lockout report labels
- **PR #1050**: fix(sim): read oxide-safety aggregate maxima from the manifest lets
- **PR #1068**: refactor(sim): build the oxide-safety postlayout request once for both DUTs
- **PR #1066**: refactor(layout): share the ERC invocation between runner and control
- **PR #1064**: refactor(sim): format UVLO response timing when building decks and requests
- **PR #1059**: test(sim): give the UVLO startup sandbox edits one guard insertion
- **PR #1062**: fix(sim): drop the fixed baseline date from cold-lockout reports
- **PR #1058**: fix(sim): render the UVLO response deck target from the shared limit
- **PR #1056**: refactor(sim): build UVLO startup requests directly from their decks
- **PR #1051**: fix(sim): derive oxide-safety output ratios from manifest lets
- **PR #1053**: refactor(sim): share the PDK resistor trip deck with its control
- **PR #1029**: test(sim): stage the attribution parity inputs once
- **PR #1037**: refactor(sim): build post-layout drive requests once per tier
- **PR #1047**: test(sim): list the sandbox's written requests through one helper
- **PR #1017**: fix(sim): read oxide-safety peak probes from the manifest
- **PR #1023**: fix(sim): read post-layout drive voltage extrema from the manifest
- **PR #1045**: refactor: define cold-lockout UVLO input names once
- **PR #1042**: refactor(sim): derive UVLO startup request names from their decks
- **PR #1044**: refactor(sim): reuse TIMING_ROWS in cold-lockout timing cells
- **PR #1010**: refactor(sim): format the UVLO trip tran arguments from shared numbers
- **PR #1033**: refactor(sim): derive drive timing SPICE labels from measurement names
- **PR #1028**: refactor(layout): share the LVS comparison between runner and control
- **PR #1035**: test(sim): give the UVLO brownout regressions one sandbox fixture
- **PR #1030**: refactor(sim): share the standalone UVLO OUT load with its record
- **Issue #1057** (closed): Generate the PEX circuit body from the schematic deck
- **Issue #1072** (closed): Exercise both post-layout drive generator invariants in one run per facet
- **Issue #1073** (closed): Stage only the edited SS envelope in analyzer tests
- **Issue #1069** (closed): Remove the fixed UVLO probe time from cold-lockout reports
- **Issue #1046** (closed): Read oxide-safety aggregate maxima from the testbench
- **Issue #1063** (closed): Build the post-layout oxide-safety request once for both DUTs
- **Issue #1054** (closed): Share the ERC invocation between the runner and its negative control
- **Issue #1061** (closed): Remove the synthetic timing module from the UVLO response test
- **Issue #1052** (closed): Share the guard insertion for UVLO startup test edits
- **Issue #1060** (closed): Remove the fixed baseline date from cold-lockout Markdown reports
- **Issue #1055** (closed): Render the UVLO response deck target from the shared grading limit
- **Issue #1048** (closed): Build UVLO startup requests directly from their decks
- **Issue #1041** (closed): Generate oxide-safety ratios from the testbench formulas
- **Issue #1049** (closed): Use one deck selection for the UVLO nominal trip and its determinism control
- **Issue #1027** (closed): Stage attribution parity inputs once
- **Issue #1031** (closed): Build post-layout drive requests once per voltage tier
- **Issue #1036** (closed): Centralize sandbox request-path listings
- **Issue #1014** (closed): Read the oxide-safety peak probes from the testbench manifest
- **Issue #1020** (closed): Read post-layout drive voltage extrema from their testbench manifests
- **Issue #1040** (closed): Share the UVLO input names used by cold-lockout generation and reporting
- **Issue #1034** (closed): Derive UVLO startup request filenames from their SPICE decks
- **Issue #1039** (closed): Reuse the cold-lockout timing rows in the Markdown report
- **Issue #1006** (closed): Remove SPICE stop-time parsing from the standalone UVLO triangle
- **Issue #1032** (closed): Use one name for each fleet drive timing measurement
- **Issue #1022** (closed): Share the LVS comparison between the runner and its negative control
- **Issue #1024** (closed): Share the UVLO brownout request comparison across timing regressions
- **Issue #1026** (closed): Share the standalone UVLO OUT load values with its simulation record
- **PR #1011**: refactor(sim): stand the UVLO dead-init window tests on one fixture
- **PR #1025**: refactor(sim): give each UVLO trip and response measurement one name
- **PR #1021**: refactor(sim): share the UVLO startup release crossing with the brownout re-ramp
- **PR #1019**: refactor(sim): share the UVLO print order with its log parser
- **PR #1018**: refactor(layout): let the deck control read the DRC runner's report directly
- **Issue #1003** (closed): Reuse one regression fixture for the UVLO dead-init windows
- **Issue #1016** (closed): Use one name for each UVLO trip and response measurement
- **Issue #1013** (closed): Use one UVLO release measurement for startup and brownout recovery
- **Issue #1015** (closed): Share the standalone UVLO print order with its log parser
- **Issue #1012** (closed): Let the DRC deck control read the runner’s report directly

### 2026-12-16

- **PR #1009**: refactor(sim): give each UVLO startup measurement one name
- **PR #996**: refactor(sim): tie the UVLO brownout recovery window to the transient stop
- **PR #1004**: fix(sim): derive oxide waveform maxima from manifest lets
- **PR #1008**: refactor(sim): share the UVLO stuck-rail hold timing
- **PR #1005**: refactor(sim): share the UVLO startup settled lockout average
- **PR #1000**: refactor(sim): share the UVLO response stop between deck and analysis
- **PR #995**: refactor(sim): share the UVLO dead-init settled window start
- **PR #989**: refactor(sim): give the UVLO brownout hold readings one window
- **Issue #1007** (closed): Use one name for each startup measurement and its SPICE label
- **Issue #990** (closed): Share the UVLO brownout stop with the recovery measurement
- **Issue #1001** (closed): Read oxide-safety waveform expressions from the testbench manifest
- **Issue #1002** (closed): Share the timing of the three UVLO stuck-rail holds
- **Issue #999** (closed): Share the settled lockout average across UVLO startup requests
- **Issue #993** (closed): Use one stop time for the standalone UVLO response waveform and analysis
- **Issue #991** (closed): Share the UVLO dead-init settled window start
- **Issue #986** (closed): Share the UVLO brownout hold window across both probes

- **PR #988**: refactor(sim): tie the UVLO dead-init measurement windows to the transient stop
- **PR #985**: fix(sim): render UVLO sweep decks and snapshot from one DUT read
- **PR #984**: test(sim): run the UVLO ramp-stop regression with one generation pass
- **PR #977**: refactor(sim): define UVLO trip stimuli once for decks and record
- **Issue #992** (closed): Use one start time for the UVLO dead-init measurements
- **Issue #987** (closed): Tie dead-init measurement windows to the transient stop
- **Issue #983** (closed): Reuse one DUT snapshot for the standalone UVLO sweep
- **Issue #980** (closed): Run the UVLO ramp-stop regression with one generation pass
- **Issue #975** (closed): Render UVLO record waveforms from the standalone stimulus settings
- **PR #979**: test(sim): install the dead-init step edit before the generator runs
- **PR #974**: refactor(sim): give the UVLO startup ramps and holds one stop
- **Issue #976** (closed): Generate startup requests once under the dead-init step edit
- **Issue #972** (closed): Share the UVLO startup transient stop and settled measurement endpoint

- **PR #971**: refactor(layout): share one import walk for writer and checker
- **Issue #966** (closed): Share the generator import walk used to write and verify layout provenance
- **PR #970**: test(sim): drop the synthetic UVLO startup temperature test
- **Issue #968** (closed): Drop the synthetic UVLO startup temperature test
- **PR #964**: refactor(sim): read the unsharded grid axes off the default-key regeneration
- **Issue #963** (closed): Exercise corner-set selection and grid edits in one KLT regeneration
- **PR #962**: refactor(sim): share the KLT request JSON writer
- **Issue #961** (closed): Use one JSON writer for generated KLT requests
- **PR #960**: test(sim): read the UVLO startup grid and dead-init payloads off the committed requests
- **Issue #958** (closed): Check UVLO startup initial conditions in generated requests
- **PR #951**: test(sim): check the oxide-safety shared parser through both emitted requests
- **Issue #871** (closed): Trace the oxide-safety wave analysis through the fleet request CLI
- **PR #957**: test(sim): drive mismatch report fixtures through the reference-log lookup
- **Issue #954** (closed): Drive mismatch report tests with reference log inputs
- **PR #953**: test(sim): check the UVLO requests through marked shared builders instead of import identity
- **Issue #855** (closed): Verify shared UVLO request builders through generated JSON
- **PR #952**: test(sim): replace the bound prose source scan with a render check
- **Issue #878** (closed): Verify mismatch exception bounds through rendered reports
- **PR #950**: test(sim): check the drive bound resolver through consumer outputs
- **Issue #858** (closed): Check the shared drive bound resolver through consumer outputs
- **PR #949**: test(sim): check INDRV mismatch families through rendered output
- **Issue #852** (closed): Verify INDRV mismatch family prose through rendered output
- **PR #947**: test(sim): reuse the manifest restatement for both stop-time edits
- **Issue #946** (closed): Reuse the manifest command editor in request generator tests
- **PR #945**: refactor(sim): define the UVLO 2 V dead-init case and control once
- **Issue #943** (closed): Share the 2 V UVLO startup settings with its no-kick control
- **PR #944**: test(sim): check both post-layout single-facet edits in one sandbox
- **Issue #942** (closed): Share the single-facet manifest fixture for post-layout drive and UVLO
- **PR #939**: test(sim): match the UVLO deck reltol card by exact line
- **Issue #936** (closed): Simplify UVLO reltol deck test: drop test-side ngspice card parser
- **PR #940**: test(sim): consolidate malformed tran checks across five generators
- **Issue #938** (closed): Use one rejection test for malformed transient commands in fleet request generators

### 2026-12-15

- **PR #935**: test(sim): check both oxide-safety wave edits in one generator run
- **PR #933**: test(sim): check the schematic drive limit edit in the combined run
- **PR #931**: refactor(sim): reuse parsed cold-lockout requests
- **PR #928**: test(sim): check both drive manifest edits in one generator run
- **PR #926**: refactor(uvlo-trip): assemble both standalone decks through one renderer
- **Issue #934** (closed): Check oxide-safety wave timing and cards in one regeneration run
- **Issue #932** (closed): Check schematic and PEX current limits in the existing drive regeneration run
- **Issue #930** (closed): Remove redundant request copies in cold-lockout generation
- **Issue #925** (closed): Check drive transient and UVLO probe manifest edits in one run
- **Issue #923** (closed): Assemble both standalone UVLO decks through one renderer
- **PR #911**: test(sim): count only .options reltol assignments in UVLO decks
- **PR #922**: test(sim): reuse cold-lockout JSON report for committed evidence
- **PR #921**: refactor(sim): classify cold-lockout cases from one return path
- **Issue #907** (closed): Count only solver tolerance assignments in the UVLO deck test
- **Issue #920** (closed): Reuse the full cold-lockout JSON report for committed evidence assertions
- **Issue #918** (closed): Remove the redundant absent-timing branch from cold-lockout classification
- **PR #919**: test(signoff): use a scratch manifest in the tier-report drift test
- **PR #917**: test(sim): check both attribution manifest edits in one generator run
- **PR #915**: perf(signoff): hash the body netlist once per simulation citation
- **Issue #916** (closed): Use a scratch manifest in the signoff report-drift regression
- **Issue #913** (closed): Check both attribution manifest edits in one generator run
- **Issue #912** (closed): Reuse the item 5 body netlist digest within each signoff citation
- **Issue #906** (closed): Match lockout command casing in the UVLO invalid-card fixture
- **PR #910**: refactor(sim): render cold-lockout report from one evidence pass
- **PR #909**: test(sim): match the lockout card without regard to case in the UVLO invalid-card fixture
- **PR #903**: test(sim): read the UVLO DR-0001 targets off the rendered record
- **PR #901**: test(sim): resample the UVLO probe cards by token, not committed spelling
- **Issue #908** (closed): Validate cold-lockout evidence once per report
- **Issue #896** (closed): Check UVLO targets in the rendered record with the shared corner fixture
- **Issue #895** (closed): Set UVLO probe sample times without matching manifest spelling
- **PR #902**: refactor(sim): reuse the manifest fixture for schematic drive limits
- **PR #900**: fix(sim): validate cold-lockout closure entries before comparing bench paths
- **PR #899**: test(signoff): anchor the committed manifest in one regression test
- **Issue #897** (closed): Reuse the manifest fixture for the item 5 and item 7 drive limits regression
- **Issue #894** (closed): Report malformed closure paths in cold-lockout verification
- **Issue #892** (closed): Run the committed signoff manifest through one regression test
- **PR #898**: test(sim): fold baseline cold-lockout checks into the replay test
- **PR #891**: test(sim): empty the stretch grid through rail values, not source text
- **PR #889**: refactor(sim): share repo-scoped netlist closure checks across signoff and cold-lockout
- **Issue #893** (closed): Check the item-5 baseline and cold-lockout replay together
- **Issue #888** (closed): Remove literal source matching from the empty stretch grid test
- **Issue #887** (closed): Share repo-scoped netlist closure checks across signoff and cold-lockout reports
- **PR #886**: test(sim): fold the DUT-hash drift case into the report CLI test
- **PR #885**: refactor(sim): share the staged request generator launcher
- **PR #880**: test(signoff): fold the build-drift assertions into the exit test
- **PR #882**: test(sim): check attribution outputs from the isolated bare tree
- **PR #881**: fix(signoff): count citations in the anchor pass and fail cleanly on a missing evidence object
- **PR #853**: test(sim): pin UVLO sweep axes by a tt section edit, not identity
- **PR #879**: fix: report failed klt version probes once
- **PR #877**: fix(sim): read each simulation evidence record once during lint
- **PR #872**: fix(signoff): report the compared digest for stale simulation inputs
- **PR #869**: test: check full series resistor cards in both combine modes
- **PR #867**: refactor(sim): run the isolated CLI sandboxes through one helper
- **PR #863**: test(run_tests): merge the two all-passing scratch-repo scenarios
- **Issue #884** (closed): Exercise cold-lockout hash mismatches through the report CLI
- **Issue #883** (closed): Share request generator subprocess setup across test sandboxes
- **Issue #873** (closed): Consolidate the signoff build-drift assertions in the exit test
- **Issue #875** (closed): Reuse the isolated attribution run for output checks
- **Issue #874** (closed): Count signoff citations during the anchor pass
- **Issue #842** (closed): Retire direct-import assertions for the UVLO sweep axes
- **Issue #876** (closed): Keep failed klt version probes out of the missing-binary path
- **Issue #870** (closed): Read each simulation evidence record once during lint
- **Issue #866** (closed): Reuse the checked digest in stale simulation input diagnostics
- **Issue #865** (closed): Consolidate extracted-DUT series resistor regression checks
- **Issue #864** (closed): Reuse the committed-request CLI fixture for two harness overrides
- **Issue #860** (closed): Combine the passing test-runner header checks
- **PR #862**: test(sim): override the default corner set by append in the KLT sandbox
- **PR #850**: test(sim): replace UVLO grading-limit scans with verdict and request checks
- **PR #861**: test: override the drive rail by name in the UVLO rail sandboxes
- **Issue #857** (closed): Set the default process selector directly in the KLT regression sandbox
- **Issue #835** (closed): Replace UVLO grading-limit source scans with verdict and request checks
- **Issue #856** (closed): Override the drive rail by name in UVLO test sandboxes
- **PR #848**: test(sim): retire schematic-drive source-shape checks
- **PR #851**: ci: remove the empty hook-suite skip list from the test job
- **PR #847**: test(sim): retire the UVLO rail-table import-identity test
- **PR #845**: test(sim): retire post-layout drive CLI writer-binding tests
- **PR #846**: ci: drop the standalone testbench manifest --list check
- **PR #844**: ci: drop the unconditional --check-env step from the PDK-free test job
- **Issue #832** (closed): Retire schematic-drive request tests that reject equivalent calls to the shared builder
- **Issue #834** (closed): Let hook regression suites handle their own CI skips
- **Issue #839** (closed): Retire the UVLO rail request import-identity test
- **Issue #824** (closed): Retire post-layout request tests that reject equivalent writer calls
- **Issue #825** (closed): Remove the redundant CI testbench manifest listing check
- **Issue #827** (closed): Stop printing simulator setup instructions on PDK-free runners
- **PR #841**: test(sim): append corner-axis overrides instead of matching source text
- **Issue #840** (closed): Remove exact corner-axis source matching from two generator tests
- **PR #837**: test(sim): append UVLO tran overrides instead of matching assignments
- **Issue #836** (closed): Remove the exact assignment match from the UVLO transient test

### 2026-12-14

- **PR #833**: test(sim): replace UVLO axis source scan with harness-edit check
- **PR #830**: test(sim): check UVLO target edits through the rendered paragraph
- **Issue #831** (closed): Test UVLO sweep axes through campaign inputs and generated requests
- **Issue #829** (closed): Test UVLO target updates through the rendered report paragraph

### 2026-12-13

- **PR #818**: refactor(sim): use effective_limits in oxide-safety request generator
- **PR #822**: refactor(sim): share cold-lockout operating points in replay script
- **PR #817**: refactor(sim): check the default-key edit on one regeneration
- **PR #819**: test(sim): check shared UVLO measurement levels by output
- **Issue #816** (closed): Use the shared bound resolver for combined oxide-safety requests
- **Issue #821** (closed): Share cold-lockout operating points between requests and reports
- **Issue #814** (closed): Regenerate KLT requests once for the default process-set regression
- **Issue #812** (closed): Test shared UVLO measurement levels through their outputs
- **PR #811**: test: add three-point cold-lockout regression and live replay
- **PR #815**: test(sim): stage the attribution inputs file by file, not by tree
- **PR #810**: refactor(sim): share UVLO typical falling trip in uvlo_limits
- **Issue #807** (closed): T1 item 5 — reproduce both cold lockouts against the current UVLO trip sweep
- **Issue #813** (closed): Stage only the attribution test’s layout and netlist inputs
- **Issue #809** (closed): Define the typical UVLO falling trip once for records and KLT
- **PR #806**: refactor(sim): share transient meas_card validation across UVLO and oxide-safety requests
- **Issue #805** (closed): Share transient measurement validation between UVLO and oxide-safety requests

### 2026-12-10

- **PR #801**: refactor(sim): reuse the manifest fixture for post-layout grading
- **PR #799**: refactor(sim): give the manifest-edit tests one sandbox fixture
- **PR #797**: test(sim): check shared UVLO tran args by output, not source shape
- **PR #794**: fix(sim): read each post-layout drive manifest once per run
- **PR #795**: refactor(sim): check the attribution controls on one generator run
- **PR #791**: refactor(sim): read oxide-safety wave meas cards from its manifest
- **PR #790**: refactor(sim): read the drive UVLO probes from testbench manifests
- **PR #787**: refactor(sim): run the PEX request byte check in one test
- **PR #786**: refactor(sim): read the oxide-safety wave transient from its manifest
- **PR #785**: docs(sim): point the with-UVLO klt README test paragraph at SCRIPTS
- **Issue #800** (closed): Reuse the manifest fixture for post-layout drive grading tests
- **Issue #798** (closed): Share the edited-manifest sandbox in KLT request tests
- **Issue #796** (closed): Drop brittle source-shape checks from the UVLO transient tests
- **Issue #793** (closed): Read each post-layout drive manifest once
- **Issue #792** (closed): Generate the baseline attribution controls once in the request tests
- **Issue #789** (closed): Read the oxide-safety fleet timing and sample cards from the bench manifest
- **Issue #784** (closed): Read the drive UVLO probe commands from their testbench manifests
- **Issue #783** (closed): Run the PEX request byte check once
- **Issue #781** (closed): Read the oxide-safety fleet transient from its testbench manifest
- **Issue #780** (closed): Stale generator enumeration in the with-UVLO klt/ README's test paragraph
- **PR #779**: refactor(sim): share the schematic drive request builder in klt_drive
- **Issue #778** (closed): Remove the PEX and attribution generators' dependency on the schematic CLI

### 2026-12-09

- **PR #772**: chore(loom): resync installed Loom to v0.20.112

### 2026-12-08

- **PR #775**: refactor(sim): fold test_gen_requests loaders into two helpers
- **Issue #774** (closed): Collapse eleven copy-pasted module loaders in sim/test_gen_requests.py into two helpers
- **PR #770**: refactor(sim): share the post-layout drive builder in klt_drive
- **Issue #760** (closed): Remove the post-layout UVLO generator's dependency on the plain drive CLI
- **PR #769**: refactor(sim): share the UVLO transient arguments in harness/uvlo_transient
- **Issue #768** (closed): Share standalone and KLT UVLO transient arguments
- **PR #767**: refactor(sim): read the UVLO rail requests' stimulus from the harness
- **Issue #766** (closed): Source item-5 rail assertion stimuli from the harness

### 2026-12-07

- **PR #764**: refactor(sim): read the drive requests' transient command from the testbench manifests
- **Issue #761** (closed): Read drive request transient commands from the testbench manifests
- **PR #753**: refactor(sim): share ngspice scalar parsing with device runner
- **Issue #752** (closed): Share ngspice scalar parsing with the device characterization runner
- **PR #759**: refactor(sim): read the KLT default process set from corners.DEFAULT_CORNER_SET
- **PR #758**: fix(sim): copy the axis containers in klt_uvlo.base()
- **PR #756**: refactor(sim): read the oxide-safety request grid from klt_drive
- **PR #751**: refactor(sim): share the UVLO trip request and grid in klt_uvlo
- **PR #738**: refactor(sim): reuse the harness DEFAULT_TRAN_RELTOL in UVLO trip decks and record
- **PR #748**: refactor(sim): share the UVLO measurement levels in harness/uvlo_levels
- **PR #735**: refactor(sim): read unsharded drive request axes from the harness
- **PR #734**: chore(loom): resync installed Loom to v0.20.103
- **PR #749**: refactor(sim): read the UVLO sweep axes from harness corners
- **PR #740**: refactor(sim): share one stretch-bound resolver between the harness evaluator and KLT drive requests
- **PR #743**: refactor(sim): define repeated UVLO startup measurements once
- **Issue #757** (closed): Use one default process set for the harness and KLT requests
- **Issue #755** (closed): Reuse the klt_drive grid in the oxide-safety postlayout request generator
- **Issue #754** (closed): harness/klt_uvlo.py's "freshly-built containers" docstring claim is false for base()
- **Issue #750** (closed): Remove the reference study’s dependency on the UVLO sign-off script
- **Issue #745** (closed): Reuse harness corner axes for UVLO verification
- **Issue #744** (closed): Share the UVLO lockout crossing and OUT-low proxy levels
- **Issue #737** (closed): Share repeated UVLO startup measurement definitions
- **Issue #736** (closed): Reuse the harness transient tolerance in UVLO trip decks and reports
- **Issue #733** (closed): Share stretch-bound resolution between the harness and KLT drive requests
- **Issue #731** (closed): Reuse the harness grid in unsharded drive requests
- **PR #742**: refactor(sim): share the drive generators' UVLO probes in klt_drive
- **PR #728**: refactor: share UVLO grading limits between the runner and KLT generator
- **PR #729**: fix(sim): drop the fixed "inside the bound" clause from the inb, taper and IN_DRV verdict lines
- **PR #730**: ci: run the .loom/hooks/tests suites by glob with a skip list and retire the partition checker
- **Issue #741** (closed): Share the KLT drive generators' mid-pulse UVLO probes
- **Issue #727** (closed): Share UVLO trip and response grading limits between the runner and KLT generator
- **Issue #725** (closed): Drop the fixed "inside the bound" clause from the inb, taper and IN_DRV mismatch verdict lines
- **Issue #717** (closed): Run the .loom/hooks/tests suites by glob with a skip list and retire the partition checker
- **PR #724**: test(sim): derive request-generator outputs from the tracked tree
- **PR #722**: feat(signoff): report tier-report drift as a bounded JSON diff
- **PR #716**: chore(loom): resync installed Loom to v0.20.101
- **Issue #721** (closed): Read the schematic item-5 and PEX drive request bounds from the with-UVLO tb.json instead of re-typing them (extend #686 beyond the post-layout generators)
- **Issue #719** (closed): Use a bounded JSON diff for signoff report drift
- **Issue #718** (closed): Derive the request-generator output list in sim/test_gen_requests.py from the tree instead of hand-listing 39 request files
- **Issue #709** (closed): Run tracked tests via run_tests.py in CI and retire lint step 5/5
- **Issue #670** (closed): Drop the fixed simulator-version conclusion from IN_DRV mismatch reports
- **Issue #662** (closed): Remove the hardcoded slow/cold finding from new UVLO trip reports
- **PR #713**: fix: replace the hardcoded UVLO trip finding with a historical link
- **PR #715**: fix(sim): drop the simulator-version conclusion from IN_DRV mismatch reports
- **PR #720**: chore(ci): run tracked tests via run_tests.py and drop lint stage 5
- **PR #723**: fix(sim): read schematic and PEX drive limits from the manifest

### 2026-12-06

- **PR #710**: docs(roadmap): retire completed item 7 PEX investigations from Next
- **Issue #708** (closed): Retire the completed item 7 PEX investigations from the roadmap’s Next list

### 2026-12-05

- **PR #706**: chore(loom): resync installed Loom to v0.20.92
- **PR #628**: chore(hooks): route settings.json hook wirings through hook-wiring.sh
- **Issue #621** (closed): test-hook-wiring.sh fails 38/47: .claude/settings.json PreToolUse guards are not routed through hook-wiring.sh
- **PR #701**: chore(loom): resync installed Loom to v0.20.87

### 2026-12-04

- **PR #703**: test(signoff): record klt 0.10.1 PEX rerun and sink-current controls
- **Issue #557** (closed): T1 item 7: re-run klt pex on a current klt and attribute the layout-induced stretch sink-current miss (ss / 27 C, 0.9996 A vs >= 1 A)
- **PR #699**: fix(sim): share the PEX probe filter with attribution controls
- **PR #696**: docs: correct the signoff note claiming item 7 reuses item 5 bounds
- **Issue #698** (closed): Use one probe filter for PEX and the four item 7 attribution controls
- **Issue #695** (closed): Remove the stale claim that PEX and schematic signoff use identical bounds
- **PR #690**: chore(loom): resync installed Loom to v0.20.84

### 2026-12-03

- **PR #683**: fix(sim): give Ron·W mismatch reports the per-family 6 V coverage claim
- **Issue #681** (closed): Ron·W mismatch report also claims threshold-only mismatch for both 6 V families
- **PR #679**: test: record the live fleet submission of attribution control a
- **Issue #672** (closed): Route the item 7 PEX and sink-current runs to a batch submit worker
- **PR #687**: fix(sim): read post-layout drive request limits from each bench's manifest
- **Issue #686** (closed): Read post-layout drive grading limits from each testbench manifest
- **PR #685**: test: remove stale UVLO layout-transition prose from device-count tests
- **Issue #684** (closed): Remove the obsolete UVLO layout transition notes from the device-count tests
- **PR #682**: fix(sim): drop the false threshold-only pFET claim from taper mismatch reports
- **Issue #676** (closed): Remove the conflicting pFET coverage claim from taper mismatch reports
- **PR #680**: fix: drop stale ground-leg and finger counts from extracted DUT headers
- **Issue #675** (closed): Remove historical ground-leg and MOS counts from generated post-layout netlist headers
- **PR #678**: fix(sim): report the missing control behind a Ron·W mismatch ERROR
- **Issue #674** (closed): Ron·W mismatch report calls converged draws incomplete when controls lack the primary measurement
- **PR #673**: test: add matched sink-current controls and identify the PEX resistor model
- **PR #671**: fix(sim): use the materiality verdict in the Ron·W mismatch finding
- **Issue #668** (closed): Remove the fixed below-threshold conclusion from Ron·W mismatch reports
- **PR #660**: fix: remove stale test-guard-installed-file-writes exclusion from CI
- **Issue #661** (closed): Remove the stale secret-scan guard test exclusion from CI
- **Issue #659** (closed): Remove the stale installed-file guard test exclusion from CI
- **PR #618**: fix: wire loom-daemon secret-scan into pinned guard-loom-workflow.sh
- **PR #619**: fix: guard installed Loom files against Edit, Write, and Bash writes
- **PR #626**: fix(guard): defer a Stop to an active roll-pause in the pinned subagent guard
- **Issue #616** (closed): guard-loom-workflow.sh fork has no secret-scan wiring, and the suite that would catch it is not in CI
- **Issue #617** (closed): Pinned guard-worktree-paths.sh / guard-loom-workflow.sh forks lack the #7995 installed-file-write block (test-guard-installed-file-writes.sh: 23 FAIL)
- **Issue #622** (closed): Pinned guard-background-subagents.sh never defers a Stop to an active roll-pause (test-roll-pause.sh 17/18)

### 2026-12-02

- **PR #655**: refactor(sim): share mismatch record counts and reference reporting
- **Issue #654** (closed): Consolidate mismatch record-body scaffolding and pass-through wrappers onto sim/harness/campaign.py
- **PR #649**: refactor(sim): share drive timing and peak-current measurements
- **PR #648**: refactor: share signoff report persistence, LVS request builder and ERC parser seam
- **PR #646**: Bump Repo Skills 0.26.1 -> 0.27.3
- **Issue #645** (closed): Share the six drive timing and current measurements across schematic and post-layout generators
- **Issue #647** (closed): Share signoff report persistence, LVS request building, and ERC parser seam across layout runners
- **PR #641**: refactor(sim): share one log-banner frame, sigfig formatter and distribution-table loop across the harness and mismatch runners
- **PR #639**: refactor(sim): share one ordered batch loop, campaign leg skeleton, log banner and test fixtures
- **PR #637**: fix: share one fail-closed broker HTTP client and refuse malformed broker URLs
- **PR #635**: refactor(sim): route ronw's log writer through campaign.write_log and dedupe the record-body fixture (issue #634)
- **Issue #640** (closed): Share provenance log-banner frame, sigfig formatter, and single-node distribution table across sim/harness and mismatch runners
- **Issue #638** (closed): Deduplicate harness runner batch loops, campaign leg/banner helpers, and campaign test fixtures
- **Issue #636** (closed): Share check_artifact_manifests.py's Broker client with evidence_store.probe_broker and deduplicate lint-test scaffolding
- **Issue #634** (closed): Simplify mismatch-campaign log writing, fixture builders, and unused imports

### 2026-12-01

- **PR #630**: ci: enforce the .loom/hooks/tests wired/excluded partition in the lint job
- **PR #629**: refactor(sim): emit the reference-study trip requests from the trip generator
- **PR #623**: ci: wire the passing pinned hook suites and name the excluded ones
- **Issue #625** (closed): The .loom/hooks/tests wired/excluded partition is a hand-maintained comment with no forcing function
- **Issue #624** (closed): Deduplicate UVLO reference-study klt requests and clean up gen_startup_requests.py
- **Issue #620** (closed): 10 pinned .loom/hooks/tests suites are not in the ci.yml hook step — a resync that drops a local fix in them fails silently

### 2026-11-29

- **PR #611**: chore: resync installed Loom surfaces

### 2026-11-24

- **PR #608**: docs: replace generator's stale walkthrough with README pointer; refresh provenance pin
- **PR #607**: fix: enforce tb.json measure-expression parity in oxide-safety generator
- **PR #603**: fix: parse NUL-delimited git diff output in check_append_only so quoted paths can't escape
- **Issue #606** (closed): Collapse oxide-safety request generator's three column tables and wire up its dead MEASURE_SOURCE check
- **Issue #605** (closed): Remove the layout generator’s stale floorplan and signoff walkthrough
- **Issue #577** (closed): Append-only evidence lint parses display-formatted git diff output, so a C-quoted path escapes the check
- **PR #601**: refactor(layout): parse the extracted netlist once, with one MOS predicate
- **PR #599**: docs: re-derive characterization from #485 records and diagnose UVLO-locked ERROR corners
- **Issue #600** (closed): Share MOS recognition between the device and MiM layout checks
- **Issue #590** (closed): Diagnose drive post-layout failures on the regenerated extraction (ss/sf -40C low-rail ERROR corners; re-derive characterization tables)
- **PR #597**: docs: layout Status row states #485 FAIL verdict, all-four dirty-tree
- **PR #594**: docs: state current post-layout evidence in layout/README and re-attest item 10
- **PR #591**: sim: re-run both drive post-layout facets against the regenerated extraction (batch fleet)
- **Issue #596** (closed): layout/README.md Post-layout row: all four pre-#485 records are dirty-tree, and the #485 FAIL verdict is unstated
- **Issue #592** (closed): Reconcile layout/README.md Post-layout simulation status row and section after #485
- **Issue #485** (closed): Re-run the two drive post-layout facets against the current extraction

### 2026-11-23

- **PR #583**: docs: drop stale per-corner trip sigma figure from DR-0026 gate roll-up
- **Issue #569** (closed): DR-0026 cites DR-0025's per-corner trip sigma as 0.48-0.57 V; the measured value is 0.471-0.570 V
- **Issue #587** (closed): Suggestion: cross-record numeric-citation check in sim/check_records.py
- **PR #586**: refactor(sim): deduplicate the post-layout drive request generators
- **Issue #584** (closed): Deduplicate post-layout drive klt request generators: 95 of 106 code lines are identical
- **PR #581**: lvs: render the klt file envelope as a path in DUT headers and re-anchor the oxide-safety records
- **Issue #510** (closed): mk_extracted_dut.py renders the extract report's `file` field as a dict repr in the generated netlist header
- **PR #572**: docs: state klt yield figures are conditional on value-producing draws
- **Issue #567** (closed): uvlo-reference-study: state that the quoted klt yield figures are conditional on value-producing draws
- **PR #568**: sim: verify UVLO Vbe/dVbe startup path and estimate layout cost (DR-0026, 0024 gates 3-4)
- **Issue #556** (closed): UVLO Vbe/dVbe reference: startup-path verification and layout cost estimate (decision record 0024 adoption gates 3 and 4)
- **PR #579**: refactor(sim): share the PVT-point seed plan between the two campaign drivers
- **PR #576**: fix: parse NUL-delimited git status for the provenance dirty flag
- **PR #575**: layout: remove the MOS-only parse_netlist wrapper
- **PR #573**: sim: qualify the oxide-safety batch-fleet run against both extracted DUT baselines
- **Issue #578** (closed): Share Monte Carlo seed selection across the two campaign drivers
- **Issue #574** (closed): Read NUL-delimited Git status for simulation provenance
- **Issue #559** (closed): Qualify the oxide-safety fleet run against both extracted DUT baselines
- **Issue #558** (closed): Add klt sim request generators for the three post-layout facets so they can run on the batch fleet (unblocks #510 and #485)
- **Issue #487** (closed): Remove parse_netlist(): its MOS-only rationale no longer has a consumer

### 2026-11-21

- **PR #564**: sim: record UVLO Vbe/dVbe PDK-resistor pass and local-mismatch fail (DR-0025)
- **Issue #555** (closed): UVLO Vbe/dVbe reference: PDK-resistor re-measurement and local-mismatch Monte Carlo over the 15 corners (DR-0024 adoption gates 2 and 1)
- **PR #566**: feat: add post-layout drive fleet request generators
- **Issue #560** (closed): Generate nominal and stretch fleet requests for both post-layout drive benches

### 2026-11-20

- **PR #563**: refactor(evidence): validate klt manifests with the CI schema rule
- **Issue #562** (closed): Share manifest validation so the evidence writer rejects records CI would refuse

### 2026-11-19

- **Issue #547** (closed): Merge queue: add the merge_group trigger to the required-check workflow(s)

### 2026-11-18

- **PR #550**: feat(signoff): pin ci.yml by canonical YAML of jobs.signoff via klt --attest
- **Issue #511** (closed): verification/signoff hash chain serializes every PR that touches an inventory-listed file
- **PR #549**: ci: report the lint gate on merge_group trial merges (merge queue readiness)

### 2026-11-17

- **Issue #458** (closed): Complete the sim/README.md facet table and fix the stale post-layout row in layout/README.md
- **PR #542**: fix: disclose a dirty input tree at the run_corners.py entry point
- **Issue #541** (closed): run_corners.py (harness/cli.py) mints records outside the shared run envelope and never discloses a dirty tree
- **PR #539**: refactor: route every recorded run through a shared campaign envelope
- **Issue #483** (closed): Route the ronw mismatch runner's private main() onto a shared campaign envelope: 46 of its 101 lines already exist in run_mismatch_main
- **PR #462**: refactor(sim): share one device-runner driver via campaign.run_device_main
- **Issue #502** (closed): layout: provenance generator.sha256 stale after #478's generator refactor (signoff CI red on main)
- **Issue #450** (closed): Share one device-runner driver in harness/campaign.py: three hand-rolled main() copies and a dead write_device_corner_log alias
- **PR #535**: chore(loom): resync installed Loom to v0.19.1306
- **PR #513**: fix: flush run_tests.py per-module headers so captured output stays labelled
- **PR #512**: docs: reconcile ROADMAP Now list with completed work
- **PR #498**: layout: add --klt flag to run_lvs, run_pex_extract and run_drc
- **Issue #500** (closed): Reconcile docs/ROADMAP.md "Now" list: four of five items are complete
- **Issue #499** (closed): run_tests.py: flush the per-module == header so it labels its module in captured output
- **Issue #486** (closed): run_lvs.py and run_pex_extract.py have no --klt flag, so pinning a klt build for an extraction is PATH-only
- **PR #533**: layout: pin the generator's layout/common/ import closure in provenance freshness
- **PR #517**: refactor: share the single-format klt json driver via klt_report.run_klt_json
- **Issue #528** (closed): layout: the provenance freshness check pins the generator but not its klt_report/klt_env dependencies
- **Issue #480** (closed): Promote the generator's private _klt out of gen_gate_driver_core.py: 14 call sites in 3 modules reach it by private name, bypassing klt_env

### 2026-11-16

- **PR #514**: chore(loom): resync installed Loom to v0.19.1302
- **PR #529**: sim: hoist the ngspice .control preamble into script_helpers (pins num_threads=1 everywhere)
- **Issue #515** (closed): Dedupe hand-written ngspice .control preambles in sim run scripts (device-mv-fet lacks num_threads=1)
- **PR #461**: refactor(layout): draw both negative-control fixtures with the resolved klt
- **Issue #451** (closed): Route the two hand-rolled klt draw calls through klt_report.run_klt: both ignore the resolved klt binary
- **PR #526**: fix: exempt run evidence manifests from the sim harness dirty-tree check
- **Issue #516** (closed): sim harness: evidence manifests under manifests/artifacts/ are outside the dirty-tree exclusion, so any run after a sibling run is flagged 'taken against a dirty working tree'
- **PR #525**: fix: call campaign.dropped_note instead of the last inline copy
- **Issue #508** (closed): ronw mismatch runner hand-rolls campaign.dropped_note, the last inline copy in the family
- **PR #471**: refactor(layout): share the negative-control pass/fail epilogue across the four controls
- **Issue #468** (closed): Share the negative-control pass/fail epilogue: 4 copies in layout/, already drifted in loop placement
- **PR #522**: sim: guard mismatch runners' bound prose against re-typed f-string literals
- **Issue #520** (closed): No source-level guard stops the mismatch runners' bound prose from being re-typed as literals (goldens cannot catch it)
- **PR #519**: sim: interpolate Exception 1/2/3 bound literals in mismatch runners' emitted record prose
- **PR #501**: refactor: render indrv record prose family names from MISMATCH_FAMILIES
- **Issue #509** (closed): Three mismatch runners still state Exception 1/2/3's ratified bounds as literals in emitted record prose (32 sites)
- **Issue #464** (closed): Wire up montecarlo.py's MISMATCH_FAMILIES into the record prose that re-types the same six wrapper names
- **PR #507**: sim: bind mc_to_yield and the runners to script_helpers' ratified bounds
- **PR #504**: refactor: route ronw mismatch record body through shared campaign helpers
- **PR #503**: docs: restate the pinned-klt recipe in throwaway-environment form
- **PR #489**: fix(lvs): regenerate both extracted DUTs from the current GDS and re-run the oxide-safety facet
- **PR #473**: refactor(layout): check both klt report legs through one failure block
- **Issue #492** (closed): layout/README.md pinning section tells agents to run `uv tool install`, which the fleet host rules forbid
- **Issue #477** (closed): sim/mc_to_yield.py re-types the ratified gate ceiling and both exception bounds now that script_helpers.py is their one home
- **Issue #472** (closed): Collapse run_klt_report onto run_klt: duplicated failure block, and the --format text leg's exit code is discarded into committed evidence
- **Issue #459** (closed): ronw mismatch runner keeps two inline copies the shared campaign helpers already cover (ERROR verdict line, context-table loop)
- **Issue #456** (closed): Regenerate the extracted netlists from the current GDS and re-run the oxide-safety post-layout facet

### 2026-11-15

- **PR #506**: signoff: refresh generator.sha256 pin for the post-#478 generator; record the same-klt GDS comparison
- **PR #484**: refactor(sim): drop unused write_record() record writer from report.py
- **Issue #449** (closed): Remove sim/harness/report.py write_record(): dead bootstrap path that bypasses the evidence store
- **PR #494**: refactor: rename the two colliding sim-harness fmt() formatters to fixed() and sigfig()
- **Issue #479** (closed): Disambiguate the two sim-harness fmt() helpers: one name, two incompatible number formats
- **PR #496**: refactor(sim): share the mismatch Statistical-convention head via campaign.convention_head and route ronw through convention_tail
- **Issue #460** (closed): Share the mismatch Statistical-convention head (4 copies) and route ronw through convention_tail: its inline tail drops the control's defining property
- **PR #478**: refactor: route power_array_folded's shape helpers through the generator's
- **Issue #467** (closed): power_array_folded keeps three duplicate copies of the generator's shape helpers: one drops _rect's rounding, and _vbar's argument order is swapped
- **PR #493**: fix: make npm test run the tracked test suite instead of printing the sim catalogue
- **Issue #482** (closed): Make npm test run the test suite, or remove it: it runs sim/run_corners.py --list and exits 0 having run zero tests
- **PR #490**: docs: complete the sim facet table and restate the post-layout status row against committed evidence
- **PR #495**: signoff: check layout provenance hashes in CI; rest T1 item-2 attestation on the documented-provenance arm
- **Issue #463** (closed): T1 item-2 GDS reproducibility attestation no longer holds under the host klt (0.9.2 renames generated sub-cells)
- **Issue #470** (closed): bug: erc_negative_control's deck-clean arm grades 'violations' on main under klt 0.9.2 — the ERC control fails closed
- **PR #488**: fix(erc): stop the substrate tie's asserted band from welding GND to the 3.3 V Nwell well
- **PR #466**: refactor: read DR-0001 typ targets and the guard-ring stroke count from their constants
- **Issue #454** (closed): Wire up (or retire) four declared-but-unread constants; DR-0001 typ targets are typed twice

### 2026-11-14

- **PR #476**: refactor: share evidence_store's staging core and fail-closed epilogue across signoff_store and cli
- **Issue #469** (closed): Share evidence_store's staging core and fail-closed epilogue: signoff_store's copied manifest guard drifted to .exists(), epilogue has 3 copies
- **PR #474**: refactor: share the per-node worst-case reduction and three ratified spec values
- **Issue #465** (closed): Dedupe the taper-node worst-case loop and three ratified constants shared by the indrv and taper mismatch runners
- **PR #452**: fix: disclose partial reference coverage in indrv's ngspice-version finding
- **Issue #447** (closed): indrv mismatch runner's ngspice-version Finding is emitted from a partial reference cross-check without disclosing coverage
- **PR #475**: sim: measure a Vbe/dVbe UVLO reference over 15 corners — 15/15 pass, 91 mV falling-trip spread
- **Issue #457** (closed): Second UVLO reference study: measure a reference that does not track Vgs over the 15 corners (follow-up to decision record 0023)
- **PR #453**: fix: render an ERROR record instead of crashing when no ronw draw converges
- **Issue #446** (closed): bug: ronw mismatch runner crashes with TypeError instead of writing an ERROR record when no draw converges
- **PR #455**: docs: roadmap as of 2026-11-13

### 2026-11-13

- **PR #445**: fix: report a skipped reference cross-check instead of a 0.00 residual
- **Issue #442** (closed): Mismatch campaigns report a 0.00 reference residual when no reference log was found: make the skipped cross-check explicit and drop the ronw script's inline copy of control_table_rows
- **PR #444**: refactor: share the klt request process table and envelope, test all three generators
- **Issue #441** (closed): Consolidate the two klt gen_requests.py generators: UVLO copy duplicates the process table and request envelope and is outside the reproduction test
- **PR #440**: fix: extend the append-only evidence check to artifact manifests
- **Issue #437** (closed): Enforce the manifest append-only rule: an edited or deleted manifests/artifacts/*.manifest.json passes every CI check
- **PR #434**: test: convert script_helpers tests to unittest and run them in CI
- **Issue #429** (closed): Wire sim/test_harness_script_helpers.py into CI: 20 pytest-style tests that no CI step or stdlib runner ever executes
- **PR #438**: chore: gitignore klt's .klt/ working state, document the tracked batch receipt
- **Issue #435** (closed): Gitignore .klt/ (klt working state) and document the one tracked batch receipt in sim/uvlo-trip-verification/klt
- **PR #432**: refactor: route the Ron·W sample emitter through mc_to_yield's row selection
- **Issue #427** (closed): Consolidate the two samples-csv to klt-yield converters: derive_ronw_bound.py --emit-samples drifts from sim/mc_to_yield.py
- **PR #436**: chore: delete the retired ratification/ key trees
- **Issue #426** (closed): Remove the retired ratification/ key trees (follow-on from PR #389)
- **PR #433**: fix: call gen_requests.request() with its post-shard signature in the PEX generator
- **Issue #424** (closed): Repair or remove gen_pex_requests.py: calls gen_requests.request() with a stale signature and cannot run
- **PR #431**: chore: remove dead worktree:return npm script
- **Issue #428** (closed): Remove dead worktree:return npm script: its target .loom/scripts/worktree-return.sh no longer exists
- **PR #389**: docs: define ratification key non-author check as session separation
- **Issue #388** (closed): Ratification keys: non-author means a fresh session, not a distinct GitHub identity

### 2026-11-12

- **PR #421**: Bump Repo Skills 0.25.10 -> 0.26.1

### 2026-11-07

- **PR #418**: Bump Repo Skills 0.25.1 -> 0.25.10

### 2026-11-06

- **PR #416**: refactor: hoist duplicated reference_measurements and claim progress/sigma helpers into script_helpers
- **Issue #343** (closed): Hoist duplicated reference_measurements and claim progress/sigma helpers into script_helpers
- **PR #414**: sim: 3-diode stacked UVLO reference measured over 15 corners (negative), DR-0023 proposed
- **Issue #412** (closed): Prototype a stacked-diode UVLO reference and measure its 15-corner trip spread (DR-0018)

### 2026-11-02

- **PR #410**: refactor: remove unused report_stored helper from signoff_store
- **Issue #409** (closed): Remove report_stored: unused helper duplicated inline by its callers

### 2026-11-01

- **PR #392**: docs(decision-records): ratify 0021, Ron·W statistical row for item 6
- **PR #404**: Bump Repo Skills 0.24.7 -> 0.25.1

