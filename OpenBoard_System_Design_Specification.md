# OpenBoard — Offline AI Chessboard
## System design specification and implementation plan

**Document status:** Proposed design baseline, version 0.1  
**Prepared for:** Jonah Karafotis — Computer Engineering, Virginia Commonwealth University  
**Date:** December 26, 2026  
**Working project name:** OpenBoard (placeholder; confirm availability before publishing)  
**Intended audience:** Project owner, contributors, and coding agents such as Codex  
**Target:** Open-source, reproducible, standalone electronic chess training system

> **How to use this document:** Treat this as the project's initial requirements and engineering design specification. It separates confirmed user requirements from proposed implementation choices. Codex should use it to create a staged implementation plan, not as permission to purchase parts, fabricate an untested PCB, or implement every feature at once. Begin with a software simulator and a small sensor proof of concept. Revise this specification using architectural decision records (ADRs) and measured prototype results.

---

## Contents

1. Executive summary
2. Product vision and user experience
3. Requirements and scope
4. System architecture
5. Physical board and piece-identification electronics
6. Embedded firmware and communication protocol
7. Chess state, move recognition and game modes
8. Local chess engine and AI coach
9. Local inference hardware and performance strategy
10. Touchscreen and optional companion application
11. Storage, data and offline operation
12. Hardware bill of materials, power and cost
13. Repository, software engineering and licensing
14. Testing, validation and acceptance criteria
15. Development roadmap and milestone gates
16. Risk register and unresolved decisions
17. Codex kickoff instructions
18. References

---

# 1. Executive summary

OpenBoard is a proposed modular physical chessboard that recognizes chess pieces, plays against an adjustable computer opponent, teaches chess openings and tactics, and explains mistakes through an offline AI coaching system. The board will illuminate physical squares with RGB LEDs, and a small integrated touchscreen will display the currently detected position, expected setup positions, move instructions, analysis, and personalized exercises.

The project should be self-contained: the finished board must operate without an Internet connection, remote AI service, subscription, or external computer. A development PC may be used temporarily for writing, testing and benchmarking software, but it must not be a runtime dependency of the final basic system.

The design deliberately separates four distinct responsibilities:

- **Physical sensing and LED control:** a low-cost microcontroller scans the playing surface and reports piece identities.
- **Chess logic and analysis:** a host computer maintains the legal game state and uses Stockfish for evaluation, analysis, and adjustable opponent strength.
- **Instructional intelligence:** deterministic software identifies pedagogically useful mistakes, selects drills, tracks progress, and constructs fact-based explanations.
- **Natural-language coaching:** an optional small local language model transforms verified chess facts into concise, accessible explanations and supports contextual questions.

A Raspberry Pi running Linux is the preferred main computer. A Raspberry Pi Pico or compatible microcontroller handles real-time I/O. The main application should initially be hardware-independent through a simulator interface so the user can make substantial progress before purchasing any electronics.

The most uncertain research-and-development task is **reliable identification of piece type and color on all 64 squares**. The proposed low-cost baseline is resistor-coded piece bases and electrical contacts; a passive NFC/RFID approach is a higher-complexity alternative for contactless sensing. Neither has been validated for this specific board. A one-square and adjacent-square test must precede the final sensor choice.

The greatest budget challenge is local language-model inference. A Pi can run chess engines and the core application comfortably, but a small LLM may be slow or produce weak explanations. At pricing observed during initial research, a Pi 5 with 8 GB of RAM plus all board hardware is unlikely to fit the requested $100–$200 total. The project should therefore define a reliable, fully offline, rule-based coaching baseline and treat LLM coaching as a modular upgrade until hardware and model benchmarks demonstrate adequate performance within budget.

## 1.1 Design principles

1. **Chess correctness over generative AI novelty.** Never rely on an LLM to enforce rules or independently choose the objectively best move.
2. **Offline-first.** All essential runtime data, rules, engines and UI assets reside locally.
3. **Hardware/software decoupling.** A simulator, physical board, and future sensor backend must share a common interface.
4. **Reproducibility.** Publish schematics, CAD, firmware, source, BOM, tests, and setup instructions.
5. **Repairability.** Make board tiles and the processing/display assembly replaceable.
6. **Incremental delivery.** Validate the riskiest components cheaply before scaling them to 64 squares.
7. **Graceful degradation.** Engine play and training must remain functional if the optional LLM is disabled, slow, unavailable, or returns erroneous output.

## 1.2 Definition of success

A finished first release should allow a user to:

1. Power on the board with no network access.
2. Place physical pieces in either the normal starting position or a chosen puzzle position.
3. See the board's measured state on its display and resolve any setup discrepancies.
4. Play a complete standard chess game against Stockfish, following LED-guided opponent moves.
5. Practice openings and solve tactical puzzles on the physical board.
6. Review mistakes and receive explanations grounded in chess-engine analysis and rules.
7. Store games, puzzle performance and coaching history locally.
8. Rebuild the system from the public repository and reproducible documentation.

An enhanced release would add conversational language-model coaching, richer adaptive training, and optionally contactless piece identification. The enhanced release is a desired outcome, not a claim that it fits the initial budget.

# 2. Product vision and user experience

## 2.1 Confirmed user requirements

The project owner has explicitly requested the following:

| Area | Requirement |
|---|---|
| Primary use cases | Play against AI, practice openings and tactical puzzles, interactive AI chess coach |
| Sensing | Identify the exact chess piece on every occupied square |
| Move output | RGB LED guidance and a connected application |
| AI | Explain why a move is good or bad, adapt to skill level, generate personalized training exercises |
| Runtime | Standalone offline operation |
| Construction | Modular, 3D-printed physical board |
| Budget | Approximately US $100–$200 for the hardware |
| Available tools | 3D printer and VCU Maker Studio |
| Processor preference | Raspberry Pi |
| Display | An integrated side screen showing detected board state or the required setup for training |
| Long-term goal | Open-source project others can build |

"Exact piece" is interpreted for the minimum release as **piece type and color**, i.e., 12 classes plus empty. For example, white pawn and black pawn must be distinguishable. Individually identifying each of eight identical white pawns is not needed for correct standard chess play, but may be supported by a UID-based sensor. Confirm whether individual physical-piece serial identity is also required.

"Connected application" is interpreted as an integrated, local touchscreen UI, with an optional local browser interface for a phone or computer if connectivity is desired. Remote networking is not required.

## 2.2 Main user journeys

### A. Play against the computer

1. Select Play and choose color, desired difficulty and optional time control.
2. Display the standard starting position; highlight mismatched physical squares.
3. Enter PLAYING only when the measured placement matches the expected position.
4. User moves a piece. Board detects the placement change and checks whether it corresponds to one legal move.
5. Update the logical game state and show the move in algebraic notation.
6. Stockfish chooses its reply.
7. Illuminate the engine's origin square and destination (plus any necessary capture/castling instructions).
8. The human physically executes the opponent's move, and the board verifies the resulting position.
9. Repeat until the game ends; save PGN and analysis locally.

The board does not move pieces mechanically. The user executes computer moves.

### B. Tactical puzzle

1. Choose puzzle motif or difficulty; retrieve a locally stored challenge.
2. Display the exact target placement, active side, and orientation.
3. Highlight missing, unexpected, and wrong-type pieces; avoid treating setup changes as game moves.
4. When the board matches, enter puzzle-solving mode.
5. Validate the user's move and provide opponent replies if the puzzle has multiple plies.
6. Offer progressively stronger hints on request.
7. Show the reason for the solution, save the attempt, and schedule review when appropriate.

### C. Opening practice

1. Pick an opening and a side.
2. Start at the initial position or a known variation position.
3. Display expected opponent moves and detect player moves.
4. Accept any continuation supported by the selected repertoire, or explain a deviation and offer retry/continue.
5. Store success by opening line and position for spaced repetition.

### D. Coach and game review

1. Ask for a hint before moving, or request a review after a committed move.
2. Show the relevant squares or variation and a short explanation.
3. Offer an optional follow-up on the same verified position.
4. Record useful facts from the mistake and recommend a relevant practice exercise.
5. Replay saved matches by guiding physical pieces through the selected game or restoring a recorded position.

### E. Free position analysis

1. Place arbitrary pieces or enter/import a FEN.
2. Confirm side to move and relevant game-state metadata before analysis.
3. Show detected and expected placements separately.
4. Validate legality and offer analysis only after a valid position is established.

# 3. Requirements and scope

Requirements below use stable identifiers. **MUST** indicates a release-blocking requirement for the core product. **SHOULD** indicates a target that may be deferred with a documented reason. **COULD** indicates an optional enhancement. Requirements are not a statement of completed implementation.

## 3.1 Functional requirements

| ID | Priority | Requirement |
|---|---|---|
| FR-01 | MUST | Read occupancy, piece type and color for all 64 squares; distinguish 12 piece classes plus empty. |
| FR-02 | MUST | Detect arbitrary static piece placements without requiring the standard starting layout. |
| FR-03 | MUST | Display measured board state and expected logical/target state independently. |
| FR-04 | MUST | Highlight position mismatches and guide setup for games, openings and puzzles. |
| FR-05 | MUST | Represent standard chess states; validate legal moves, check, checkmate, stalemate, captures, castling, en passant and promotion. |
| FR-06 | MUST | Recognize physical moves as completed transactions; do not commit intermediate lifting or capture states. |
| FR-07 | MUST | Play against a local Stockfish engine and guide the player's execution of opponent moves. |
| FR-08 | MUST | Provide adjustable opponent strength and optional user skill selection. |
| FR-09 | MUST | Provide local tactical puzzle training, with correct/incorrect feedback and verified hints. |
| FR-10 | MUST | Provide opening training against a locally stored repertoire. |
| FR-11 | MUST | Provide reliable, understandable, engine-grounded explanations using rules or templates; support useful basic hints. |
| FR-12 | SHOULD | Provide interactive local LLM explanations and bounded follow-up questions, evaluated for chess accuracy. |
| FR-13 | MUST | Record games and game results locally; support PGN export. |
| FR-14 | SHOULD | Track recurring weaknesses, progress, puzzle outcomes and spaced repetition; recommend personalized training from verified positions. |
| FR-15 | MUST | Operate from a local touch UI and physical pieces alone, once installed. |
| FR-16 | MUST | Recover after a restart or controller disconnect without silently corrupting history or inventing moves. |
| FR-17 | MUST | Indicate invalid/ambiguous/unknown sensing events rather than guessing. |
| FR-18 | SHOULD | Provide an optional companion UI on the user's own local network, disabled or local-only by default. |
| FR-19 | SHOULD | Provide calibration and hardware diagnostic screens and per-module status. |
| FR-20 | COULD | Support unique physical piece UIDs, additional sets, richer voice output, online integration or alternative AI opponents in future versions. |

## 3.2 Nonfunctional requirements

| ID | Priority | Proposed measurable target |
|---|---|---|
| NFR-01 | MUST | No Internet or external API required to boot or use any advertised offline mode. |
| NFR-02 | MUST | Hardware components and code reproducible from documented parts, source, CAD, assembly instructions and license notices. |
| NFR-03 | MUST | Main UI remains responsive while engine or LLM jobs execute; cancellation and visible progress supported. |
| NFR-04 | MUST | Correctness of physical state and move validation takes priority over latency. |
| NFR-05 | SHOULD | Sensor scan at least 10 complete frames/s for the resistor design; for NFC, prove a practical stable update within 500 ms if possible. These are targets to measure, not guaranteed. |
| NFR-06 | SHOULD | After physical placement settles, show an unambiguous measured state within 500 ms; no automatic commitment of transient captures. |
| NFR-07 | SHOULD | Normal opponent reply within approximately 1–3 seconds on target hardware at the selected difficulty, configurable. |
| NFR-08 | SHOULD | Coaching explanation of approximately 50–100 generated tokens preferably within 30 seconds end-to-end. Show deterministic feedback immediately; permit shorter responses or slower optional generation. |
| NFR-09 | SHOULD | Complete core hardware near $100–$200 using owner-supplied fabrication access; document actual costs and deviations. |
| NFR-10 | MUST | No reliance on a user-supplied API key, subscription or account for core offline operation. |
| NFR-11 | MUST | Safe low-voltage distribution, no direct LED load on GPIO, secured wiring, adequate ventilation and protection against backfeeding. |
| NFR-12 | SHOULD | Firmware can be updated and diagnosed without rebuilding the entire board. |
| NFR-13 | MUST | No online live-game assistance integration in the first release; any future platform integration must comply with fair-play and platform rules. |
| NFR-14 | SHOULD | Text size, icons and LED patterns readable without relying on color alone. |

## 3.3 In scope and out of scope

**First core release (MVP):**

- Standard chess only.
- Fixed physical chess orientation with an optional display orientation setting.
- A sensor-agnostic software core and simulated board.
- A validated 64-square piece detection and RGB LED system.
- Standard games vs Stockfish, offline puzzles and opening repertoire practice.
- Board setup, discrepancy reporting, legal move transactions, game logging.
- Rule-based or template-based coach.
- Single local touchscreen application.

**Enhanced release:**

- Local LLM coach after quality and latency benchmarking.
- Player adaptation, personalized curated exercises and review scheduling.
- Optional local companion app; optional contactless sensor alternative.

**Explicitly not in scope initially:** mechanically self-moving pieces, motorized gantries, battery-powered portability, cloud accounts, subscriptions, voice interaction, Internet opponents, custom model training from scratch, simultaneous multiplayer application services, and commercial production certification.

# 4. System architecture

## 4.1 Logical architecture

```mermaid
flowchart TB
    P["Tagged / coded physical chess pieces"] --> S["64-square sensor surface"]
    S --> MCU["Pico / RP2040 firmware"]
    MCU --> L["64 addressable RGB LEDs"]
    MCU <-->|"USB serial: snapshots, commands, acknowledgements"| H["Board gateway on Linux host"]
    SIM["Simulated board adapter"] <--> H
    H <--> G["Physical/logical reconciliation and game state machine"]
    G <--> C["Chess rules: python-chess"]
    G <--> E["Stockfish UCI worker"]
    G <--> T["Training / puzzle / opening service"]
    E --> F["Verified coaching facts"]
    G --> F
    F --> R["Deterministic coach"]
    F --> A["Optional local LLM worker"]
    R --> U["Touchscreen web UI"]
    A --> U
    T <--> D[("SQLite and local content")]
    G <--> D
    U <--> G
```

The diagram is intentionally technology-agnostic at the physical sensor boundary. No implementation depends directly on a particular sensor type, except its driver and calibration.

## 4.2 Proposed hardware roles

| Device | Responsibility |
|---|---|
| Raspberry Pi 5 or comparable Linux host | UI, game rules, engine, training, game storage and optional LLM |
| Raspberry Pi Pico (RP2040) or comparable MCU | Deterministic acquisition, debouncing/filtering, LED driving and host communication |
| Four sensor/LED modules | 16 squares each, independent wiring, per-module calibration |
| Touchscreen | Local visual interface and user input |
| Regulated low-voltage supplies | Separate safely sized host and LED power budgets |
| 32 coded/tagged pieces plus promotion spares | Passive piece identification |

The RP2040 is a proposed controller, not a required dependency for every future sensor option. Pin assignments, electrical levels, and scan timing must be determined against actual hardware before fabrication.

## 4.3 Process architecture

Use one Python backend as the initial application, organized into modules rather than deploying multiple containers or microservices. Run Stockfish as a separate UCI subprocess; optionally run llama.cpp as another local process. Keep engine and LLM work off the web request path.

- **Board adapter:** simulator or real serial controller; converts device traffic into typed snapshots and accepts LED commands.
- **Game manager:** sole authority over logical game state and mode transitions.
- **Reconciliation:** interprets measured physical states against legal candidate moves and expected setups.
- **Engine service:** manages Stockfish startup, limits, cancellation and evaluation requests.
- **Content/training service:** selects puzzles/openings, executes drill rules, schedules reviews.
- **Coach service:** builds verified facts, chooses template explanation, optionally invokes LLM.
- **Persistence:** SQLite transaction boundaries and migrations; stores games, profiles and training history.
- **API and UI:** exposes state and commands in a responsive local application.

Use an event loop/queue for sensor frames and application commands. The game manager should serialize state transitions. Engine results must carry a position identifier and be discarded if stale. Do not allow a slow language model to block sensor scanning, game state updates or UI interaction.

## 4.4 Key invariants

- Measured placement is not the same as the committed chess position.
- Only a validated, completed legal move may update logical game history.
- Never infer missing FEN metadata from placement alone.
- Board/device events never grant authority to the LLM.
- The engine plays against the logical state, not an unstable sensor snapshot.
- A move suggested on the physical board is not committed until its expected placement is verified (or an explicit simulated-board move is executed).
- The core system must function with the LLM process absent.

# 5. Physical board and piece-identification electronics

## 5.1 Mechanical concept

Build the playing surface from four 4×4 modules arranged as a 2×2 assembly. Use a detachable processing/display sidecar so host hardware can be upgraded independently.

| Parameter | Initial proposal | Validation |
|---|---|---|
| Square pitch | 40–45 mm | Measure against piece base diameters and sensor working range |
| 16-square module | 160–180 mm nominal playing area | Confirm printer build volume and connector clearance |
| Playing area | 320–360 mm square excluding frame | Verify assembled square pitch is uniform across seams |
| Board height | Approximately 25–40 mm, not including raised screen | Prototype with actual PCB, wiring, LED diffusion and mechanical supports |
| Side screen | 5-inch touchscreen; portrait orientation initially | Confirm readability and physical mounting |
| Piece base | Printed, standardized flat footprint | Test tolerance, rotation, placement offset and stability |
| Serviceability | Removable base cover, replaceable modules | Validate disassembly and reassembly |

Design the seams so adjacent squares maintain the same center-to-center pitch. Use fasteners or alignment features instead of irreversible adhesive where practical. Provide enough connector clearance, strain relief, wire channels, ventilation and access for calibration.

Separate opaque square covers, light diffusion features, and the electronics cavity. Avoid LED light leakage into neighboring squares. In the resistor design, choose materials and contact finishes compatible with repeated handling. In the NFC design, avoid inappropriate metallic weights, shielding, or magnets near antennas until RF testing demonstrates compatibility.

Make parametric CAD source available; release printable STL/3MF files in addition to native design files. Do not model 64 squares until the one-square proof of concept establishes sensor distance, tolerance, LED geometry and piece-base dimensions.

## 5.2 Sensor decision

The user needs actual piece recognition, not merely a board that assumes every move begins from the starting position. Occupancy-only reed switch and digital Hall-effect designs must not be the core sensor solution.

| Method | Identifies actual piece? | Contactless? | Advantages | Primary concerns |
|---|---|---|---|---|
| Resistor-coded bases | Yes, type/color; possibly individual codes if validated | No | Inexpensive, simple passive pieces, familiar circuits | Contacts, mechanical tolerance, oxidation, ADC noise |
| Passive NFC/RFID | Yes, unique tag ID | Yes | Automatic identity, mapping to individual pieces | 64 antennas, reader switching/tuning, cross-read, scan time, RF expertise |
| Magnetic multibit coding | Potentially | Yes | Sealed board surface | Many sensors or analog calibration; adjacent field interference |
| Occupancy-only magnet/reed/Hall | No | Yes | Inexpensive, easy | Cannot recognize arbitrary setups without auxiliary identification |
| Overhead computer vision | Potentially | Yes | Fewer per-square electronics | Camera mount, occlusion, lighting, misclassification, compute |

**Proposed baseline:** resistor-coded pieces, pending an explicit decision on whether visible/underside electrical contacts are acceptable. If contactless recognition is mandatory, evaluate NFC as the preferred alternative instead. Keep the software independent of either choice.

## 5.3 Resistor-coded proof of concept

Each physical piece base contains one passive precision resistor connecting a center electrical contact and a concentric ring. The corresponding square includes matching contacts. This geometry aims to make rotation irrelevant, but alignment, contact force and finish must be tested. In the empty state the circuit is open.

Proposed one-square circuit:

```text
             3.3 V reference/supply
                     |
                  Rfixed
                     |
                     +------ ADC input (or mux input)
                     |
              square center contact
                     |
             Rpiece (inside base)
                     |
              square outer ring
                     |
                    GND
```

With ideal contacts and a high-impedance measurement,

```text
Vout = Vref × Rpiece / (Rfixed + Rpiece)
Rpiece = Rfixed × Vout / (Vref - Vout)
```

An open circuit produces a voltage close to Vref. A short or out-of-range reading is a fault condition, not a valid piece.

Start with Rfixed = 10 kΩ and a 3.3 V ratiometric measurement. Use 1% resistor tolerances or better where appropriate. Choose the 12 code values to spread the *voltages* approximately evenly over a safe range, not merely to spread resistances evenly. Example design targets at 0.25 V, 0.50 V, …, 3.00 V create nominal separation between adjacent classes; use the inverse equation to compute candidate resistances and nearest available standard values. This is an illustrative design, not a final resistor BOM. Leave margins for empty, short, uncertain readings and component tolerances. Recompute margins with measured circuit behavior.

For a square, plausible initial states are:

- EMPTY: open circuit with reliable high reading.
- PIECE(type, color): voltage inside a calibrated class window.
- UNKNOWN: unstable, out-of-window, or ambiguous measurement.
- FAULT: electrical failure, stuck input, invalid reading, or disconnected module.

Do not use nearest-neighbor classification without a rejection window. A reading between classes should be marked unknown.

### Scaling to 64 squares

One candidate uses one pull-up resistor per square, one 16:1 analog multiplexer per 4×4 module (such as CD74HC4067), and a fifth analog selector to route four module outputs to a single MCU ADC input. Address lines may be shared for the 16-square channel index. A properly designed common ground and per-module connector complete the signal path. Alternatively, use a multichannel external ADC or additional controller, if test results justify it.

This is a conceptual topology. Analyze actual analog switch leakage, on-resistance, settling time, GPIO logic levels, ADC sampling capacitance, decoupling, tolerances and cable noise. Use a high-impedance ADC path; sample after settling and consider discarding the first post-switch sample. A Pico exposes fewer than four general external ADC inputs, so reading four separate module outputs directly without additional hardware is not the default plan.

Acquire multiple readings, use median or similar robust filtering, and require stable readings over consecutive frames before reporting a piece change. Log raw voltages and class confidence in diagnostic mode. Calibration data must be versioned and associated with module/square identity. Make a clear recalibration procedure part of the final build.

### Prototype experiment

1. Breadboard a single voltage divider with one square contact and several known resistors.
2. Measure all 12 candidate values, empty, and short across repeated placements.
3. Record ADC values with piece rotated, displaced, pressed lightly and after numerous contacts.
4. Measure with adjacent LEDs off and on at the maximum intended brightness.
5. Measure representative temperature and supply variations.
6. Expand to two adjacent squares, then 2×2 to exercise routing and interference.
7. Compare measured distributions and choose non-overlapping thresholds with sufficient margin.
8. Only then design a repeatable 4×4 sensor PCB or wiring module.

If normal handling produces frequent ambiguous readings, redesign the contacts or reevaluate NFC. No assumption regarding the durability of printed contacts should be treated as proven.

## 5.4 NFC/RFID proof of concept (alternative)

Each piece contains a passive NFC tag. Map its UID to a piece class, using a local registry:

```json
{
  "uid": "example-tag-id",
  "piece_type": "knight",
  "color": "white",
  "set_id": "standard-01"
}
```

The desired architecture is a per-square antenna array with one or more reader front ends, an RF-appropriate switching network, and tags placed consistently in each piece. Do not purchase 64 independent readers or assume a generic digital multiplexer will work correctly at the RF carrier frequency. Check reader and tag protocol compatibility, antenna sizing, impedance/matching, switch parasitics, tag coupling, and regulatory considerations.

Proof of concept:

- Begin with one reader/tag and measure read range through the proposed top material.
- Test two adjacent antennas with tags placed on both squares.
- Evaluate neighbor cross-reads, orientation, tag/antenna displacement, and simultaneous pieces.
- Compare the scanned frame rate at realistic piece densities (including 32 occupied squares).
- Prototype a 2×2 or 4×4 antenna switching tile and characterize RF performance.
- Choose antenna/reader architecture only after measured accuracy, latency, and cost.

Existing research projects such as michess and eChessBoard may offer reference ideas, but their design performance, availability and licensing must be assessed rather than assumed.

## 5.5 RGB square indicators

Use one addressable RGB LED per square as an initial design target (WS2812-family or equivalent), with diffusion or a small perimeter light guide visible when a piece occupies the square. Consider LED location, glare, hot spots, neighboring square leakage and gameplay visibility.

Suggested status convention:

| Visual state | Meaning |
|---|---|
| Blue / pulsing | Origin square; lift or move this piece |
| Green / steady | Expected destination or correct placement |
| Red / pulsing | Wrong piece, invalid placement or reconciliation problem |
| Amber / steady or pulsing | Setup requirement, missing piece, hint |
| Purple / distinct pattern | Tactical attention, requested analysis or threat |
| Off | No guidance needed |

Color must not be the only cue. Mirror meaning in text and on-screen symbols. Keep animation low intensity and limit brightness. Store physical-to-logical LED index mapping in firmware/config; test all 64 squares.

# 6. Embedded firmware and communication protocol

## 6.1 Firmware structure

Use the Pico SDK with C/C++ as proposed. No Linux or chess-engine dependency should exist in firmware. Responsibilities:

- GPIO/multiplexer or NFC reader drivers.
- Raw sample acquisition and scan scheduling.
- Calibration, filtering, classification, debounce and unknown state.
- Logical square-to-channel mapping and module health metrics.
- RGB LED output, brightness limit and nonblocking animations.
- Serial connection, protocol versioning, diagnostics and command acknowledgement.
- Watchdog and safe startup behavior, where supported.

The firmware should not know chess rules or choose moves. Keep sensor-driver interfaces narrow, e.g., `scan_squares()`, `get_diagnostics()`, and `load_calibration()`.

## 6.2 Protocol proposal

For the first prototype, use USB CDC serial with newline-delimited UTF-8 JSON (NDJSON). The choice favors debuggability over maximum throughput. Choose the baud setting appropriate to the transport; with USB CDC the nominal baud value may not control actual transfer speed. Retain compatibility versioning and a maximum frame length. Do not introduce a custom binary format unless measured throughput requires it.

Canonical board encoding:

- 64 elements in a1–h1, a2–h2 … a8–h8 order.
- Characters: P/N/B/R/Q/K for white, p/n/b/r/q/k for black, `.` empty, `?` unknown.
- FEN ranks are ordered differently (rank 8 first). Explicitly convert in one shared utility and test every coordinate.
- Physical orientation mapping is configuration, not a change in logical chess coordinate semantics.

Example messages (abbreviated for readability; production snapshots carry exactly 64 entries):

```json
{"v":1,"type":"hello","device":"openboard-pico","fw":"0.1.0","sensor":"resistor","session":"device-boot-9"}
{"v":1,"type":"snapshot","seq":142,"session":"device-boot-9","t_ms":123456,"placement":"RNBQKBNRPPPPPPPP................................pppppppprnbqkbnr","stable":true,"faults":[]}
{"v":1,"type":"set_leds","request_id":"L042","brightness":20,"squares":[{"sq":"e2","rgb":[0,90,255],"pattern":"pulse"},{"sq":"e4","rgb":[0,220,60],"pattern":"steady"}]}
{"v":1,"type":"ack","request_id":"L042","ok":true}
{"v":1,"type":"error","code":"SENSOR_MODULE_OFFLINE","details":{"module":2}}
```

Required command and event classes:

| Message | Direction | Purpose |
|---|---|---|
| hello | MCU → host | Version, sensor capabilities, boot/session ID |
| snapshot | MCU → host | Entire classified physical placement and stability information |
| status/diagnostics | MCU → host | Calibration/health; raw readings on request |
| set_leds / clear_leds | host → MCU | Render desired complete LED state |
| get_snapshot | host → MCU | Request current full state after reconnect |
| set_mode / calibrate | host → MCU | Explicit diagnostic/calibration requests when supported |
| ack / error | MCU → host | Command result and faults |

Version the schema; validate types, allowed square indices, value ranges, length, and unknown message types. Use bounded buffering and an idempotent set-led state. The host must tolerate partial reads, multiple frames per buffer, malformed messages, duplicates, delayed/stale frames, disconnects and device reboot. Handle a new session by resetting sequence tracking and asking for a full snapshot. A missing sequence triggers resynchronization rather than guessed board changes.

Controller timestamps are relative to that device session, not wall-clock time. Use host timestamps for persistence. Transport integrity such as checksum may be added after testing if necessary; do not confuse reliable USB framing with application-level validation.

## 6.3 Hardware abstraction interface

Define a stable software interface before working on serial hardware. Example pseudocode:

```python
class BoardAdapter(Protocol):
    async def connect(self) -> None: ...
    async def snapshots(self) -> AsyncIterator[BoardSnapshot]: ...
    async def set_leds(self, command: LedState) -> None: ...
    async def diagnostics(self) -> BoardDiagnostics: ...
    async def close(self) -> None: ...
```

Implement:

- `SimulatedBoardAdapter`: in-memory 64-square placement, manual square editing, simulated lifts/delays/errors.
- `SerialBoardAdapter`: device protocol parser and validated snapshot conversion.
- Optional future `ReplayBoardAdapter`: recorded sensor traces for regression testing.

In the simulator, users move pieces in the UI and receive the same events as real hardware. Use it for unit, integration, and end-to-end testing. This avoids making software progress dependent on the physical board.

# 7. Chess state, move recognition and game modes

## 7.1 Logical versus physical state

Maintain separate typed records:

- **Measured placement:** latest sensor-classified 64-square array, confidence, stability, timestamp, sequence and faults.
- **Committed game state:** legal FEN including active color, castling rights, en passant square, halfmove clock and fullmove number; history and result.
- **Target placement:** expected piece array during setup, engine move execution, puzzle or replay.
- **Pending physical transaction:** baseline FEN, stable snapshot, candidate move set, timeout/status and optional confirmation.

Use `python-chess` for legal move generation, FEN parsing/validation, PGN and move notation. Do not implement the chess rule set manually.

## 7.2 State machine

```mermaid
stateDiagram-v2
    [*] --> Boot
    Boot --> Setup: adapter and content ready
    Setup --> Ready: stable placement matches target
    Ready --> AwaitMove: start session
    AwaitMove --> Reconciling: physical change
    Reconciling --> AwaitMove: baseline restored
    Reconciling --> AwaitEngine: valid human move committed
    Reconciling --> Recovery: unknown, ambiguous or invalid final placement
    AwaitEngine --> GuideEngineMove: engine returns current-position move
    GuideEngineMove --> AwaitMove: expected reply physically completed
    GuideEngineMove --> Recovery: incorrect stable placement
    AwaitMove --> Finished: result reached
    AwaitEngine --> Finished: result reached
    GuideEngineMove --> Finished: result reached
    Recovery --> Setup: reset or choose target
    Recovery --> AwaitMove: restore valid baseline
    Finished --> Setup: start new session
```

This illustrates game flow, not every pause/exit/puzzle transition. Model states using enums and explicit transitions. Store what state may resume after a recoverable mismatch; e.g., a guided engine reply should not be lost when the user places a piece incorrectly.

## 7.3 Reconciliation algorithm

At the start of a player's turn:

1. Freeze the committed legal position as the transaction baseline.
2. Enumerate legal moves from the baseline.
3. For each legal move, apply it on a temporary board and encode the resulting piece placement.
4. Compare stable sensor snapshots to the baseline and candidate resulting placements.
5. If the baseline is restored, treat it as an aborted move, not game history.
6. While a piece is in the air or a capture is in progress, preserve the baseline. Do not advance the turn based on an incomplete board.
7. When the stable placement uniquely matches a legal result, commit the corresponding move only after the defined completion policy.
8. If no candidate matches, guide the user to restore the baseline or finish the intended move. If more than one candidate matches, prompt for an explicit choice rather than guessing.
9. If a square is unknown, refuse to commit and show the diagnostic condition.
10. Settle/debounce timing must be measured. A user's long pause during a multistep move is not a reason to fabricate a move.

**Important subtlety:** a stable placement can be a legal ordinary move but also an intermediate state of a different intended transaction, such as moving the rook first when castling. Default to a conservative explicit Confirm/Done option for ambiguous sequencing; define supported physical castling/capture order and test it. Offer automatic commitment only once its behavior is demonstrably robust. A consistent "lift king first" castling convention or confirmation on special moves may be appropriate.

For engine replies, compare only to the placement resulting from the engine's verified selected move. For puzzles/openings, constrain acceptance according to the verified exercise/repertoire rules rather than arbitrary legal moves. Never commit an engine-selected reply merely because the engine returned it.

## 7.4 Move examples

| Case | Expected behavior |
|---|---|
| e2–e4 | e2 becomes empty, e4 becomes white pawn; one move recorded |
| User lifts e2 then returns it | No move, same turn |
| Capture | Captured piece removed and moving piece reaches destination; final placement matches capture, intermediate states ignored |
| Castling | Both king and rook reach legal final squares; commit one castling move |
| En passant | Pawns move/remove at three distinct squares; commit one legal move |
| Promotion | User selects desired replacement if prompted, physically places corresponding piece, verify final state before commit |
| User places wrong-color piece | Mismatch indicated, no logical move committed |
| User lifts multiple pieces | Reconcile only after stable valid completion/confirmation; otherwise recover |
| Reconnect while moving | Restore logical baseline, request fresh measured state, guide recovery; no duplicate move |

Supply additional spare queens (and a practical policy for promotion to other pieces) in the physical set. A pseudo-piece representing promotion should not be accepted as a real sensor identity unless physically coded and explicitly supported.

## 7.5 Arbitrary setup

The sensor system measures placement, not the entire legal state. For a new position entered manually:

- Ask for side to move.
- Set or explicitly confirm castling rights.
- Set en passant availability only if valid and supplied.
- Initialize or confirm remaining counters.
- Validate a position before engine analysis; reject impossible configurations and report the reason.

For a known puzzle or imported FEN, metadata is provided by content, so the system needs only to verify placement. Never derive castling rights solely from king/rook locations.

## 7.6 Rules for training modes

- **Puzzles:** Import verified Lichess-style puzzle data, including solution UCI moves and rating. Understand the dataset convention that the first move is the opponent's move leading to the displayed puzzle position. Replay that move on a copy, present the resulting position, and ask the player to find the next move. Verify imported records against a chess rules library. Do not treat every alternative Stockfish move with a similar score as the same stored puzzle solution without implementing an explicit alternative-solution policy.
- **Openings:** Store a position-indexed repertoire graph (or PGN variation tree), not only a linear list of moves. Support transpositions where appropriate. Validate all lines and display an opening name from properly licensed local data.
- **Review:** Save a game as PGN; derive replay positions from move history. For reviewed positions, verify physical placement before resuming the replay.
- **AI difficulty:** Initial difficulty can use Stockfish skill or limited-strength UCI options, after consulting available engine options. Strength numbers are approximations, not certified correspondence to online ratings. Future adaptive opponent may use human-like Maia models, but that is not required for MVP.

# 8. Local chess engine and AI coach

## 8.1 Stockfish integration

Stockfish is an established open-source chess engine with ARM64 builds and UCI support. Use its available native Linux ARM64 executable on the target Pi and an appropriate native build on the development PC. Pin a tested engine version and verification checksum; do not require network downloads at product runtime.

Use `python-chess`'s engine interface or an equivalent UCI wrapper. Manage one worker for gameplay and analysis initially; serialize requests or use a controlled pool only if benchmarks justify concurrency.

- Apply time, node or depth limits. Start with configurable short moves/analysis; do not block indefinitely.
- Inspect supported UCI options at startup; configure a conservative thread count and hash size appropriate for available RAM.
- Use the committed FEN and history for correct engine analysis.
- Cancel stale analyses on position/mode change and reject stale results from old session/position IDs.
- On errors or invalid positions, fail gracefully and keep the board usable.
- For the final product, benchmark both engine-only latency and simultaneous coach inference.

## 8.2 Coaching analysis pipeline

Use a deterministic, three-stage coaching pipeline.

1. **Analyze.** Analyze the pre-move position (best candidate moves and scores), compare with analysis constrained to the actual move or post-move position, and use a consistent evaluation budget. Obtain legal principal variations and a root position ID.
2. **Extract verified facts.** Use the chess rules library and analysis lines to identify concrete evidence of what changed: pieces attacked/defended, immediate captures, checks, material change, mate threats, development, simple tactics. Only label patterns if supported.
3. **Explain.** Select a concise rule-based explanation, optionally rephrase or expand with a local LLM.

Measure scores from the same perspective, preferably the player whose move is being reviewed. Normalize before and after comparisons. Treat mate scores explicitly rather than converting them to arbitrary centipawn values. Evaluation swings are noisy and depend on engine depth, so classify errors with configurable thresholds, context and confidence. Do not label every small evaluation change a mistake. A move can be legal and objectively sound even if it differs from the engine's first choice.

Initial fact categories:

- Verified immediate material loss or capture sequence.
- Missed checkmate and actual forced mate supported by engine lines.
- Hanging/unprotected piece, where a legal capture is actually possible and relevant.
- Fork, pin, skewer and discovered attack only if verified with board features and legal variations.
- Development/king-safety guidance, with limitations on causal certainty.
- Opening deviation from the selected repertoire (not automatically a blunder).
- Endgame or puzzle motif from verified data.

An example internal data contract (the values are illustrative, not claims about an actual position):

```json
{
  "schema_version": 1,
  "position_id": "game-42-ply-18",
  "player": {"level": "beginner", "explanation_length": "short"},
  "move_played_uci": "example-uci-move",
  "best_move_uci": "example-best-uci-move",
  "score_before": {"kind": "cp", "value": 40, "pov": "white"},
  "score_after": {"kind": "cp", "value": -270, "pov": "white"},
  "classification": "major_error",
  "verified_facts": [],
  "verified_variations": [],
  "highlight_squares": [],
  "uncertainties": ["reason not established"]
}
```

The application must populate real move fields with valid UCI moves or null. The example is a schema sketch, not a test fixture. If there is no reliable evidence explaining *why*, fall back to "the engine prefers ...; here is its verified continuation" rather than inventing a reason.

## 8.3 Rule-based coaching baseline

A deterministic coach is not a lesser substitute; it is the dependable core product. Define a small library of templates indexed by verified facts and player level.

Example patterns:

- "Your piece on [square] can be captured by [piece] in the verified line. Check whether it is protected before moving."
- "You missed a forced checkmate. Look for checks first; the solution begins with [move]."
- "This move changes the opening line we are practicing. The repertoire accepts [moves]; your move is legal, but it is a different continuation."
- "The engine prefers [move] at the current search depth. Compare these two continuations."

Show hints in stages:
1. Identify the relevant feature or square.
2. Offer a more specific clue.
3. Show the move and continuation on request.

Avoid revealing puzzle solutions prematurely. Allow users to disable coaching during games and request review later.

## 8.4 Local conversational AI

Use `llama.cpp` with a selected quantized GGUF instruction model as a candidate provider. Ollama may be convenient on the PC during experimentation, but use a tested, lightweight runtime on the Pi. Choose a model based on measured quality, speed, memory use and distribution license. Candidate families include Qwen and Llama; verify the exact model license and terms before bundling weights. A model name or parameter count alone is not an accuracy guarantee.

Run the model locally as a subprocess or loopback-only server. Use a bounded request queue, context and output token limits, cancellation, and a timeout. The rest of the application must continue operating.

Suggested input to the model:

- Compact position description or FEN plus verified facts.
- Verified move labels and principal variations that the application has already checked.
- User skill level, selected explanation mode and question.
- A short, bounded conversation history tied to the current position.

Suggested instruction:

```text
You are a chess tutor. Teach from the supplied verified analysis only.
Explain the most important point at the player's current skill level.
Do not invent tactical claims, scores, moves, or piece locations.
Only refer to moves supplied in the allowed evidence. If the evidence is
insufficient, say so and recommend reviewing the engine line. Be concise.
Return a short explanation and an optional takeaway. Never issue device,
shell, network, database, or engine commands.
```

The output is **untrusted presentation text**. Do not allow the LLM to send commands to firmware, write arbitrary files, execute code, choose authoritative moves, or modify game records. If a model wants to discuss a new line, the application must validate the line against chess rules and engine analysis before presenting it. Parse structured output where useful; verify any mentioned move sequence by replaying it. Semantic claims may still be wrong even if moves are legal, so maintain a template fallback and quality evaluation.

A narrowly scoped, application-controlled tool interface may be added later for asking for a different verified line. Never give a generic agent shell or unrestricted network access inside the embedded product.

## 8.5 Skill adaptation and personalized exercises

Maintain an approximate local skill profile, separate from any externally published chess rating. Start with a user self-assessment and puzzle outcomes, and adjust according to evidence.

Track:

- Puzzle rating/difficulty, first-attempt success, time and hint usage.
- Typical evaluation loss and errors by game phase.
- Repeated verified tactical motifs.
- Repertoire deviations and success by opening position.
- Proven endgame or conversion weaknesses.
- Recent exercises and scheduled reviews.

First implement deterministic recommendations using filtered local puzzles and spaced repetition. Example policy: select a majority of drills from the user's most recurrent verified weaknesses, with remaining drills from diversified motifs and occasional review. Tune difficulty using success rates; avoid presenting too many hard puzzles after repeated failures.

For "generated personalized exercises," the safest first implementation is to generate a verified exercise from a reviewed mistake or select a similar existing puzzle from the local database. Validate that the position is legal, solution is valid and preferably uniquely appropriate, and opponent replies are evaluated. The LLM may write instructions, but must not invent the puzzle solution. Save provenance and engine settings with generated records.

# 9. Local inference hardware and performance strategy

## 9.1 What requires compute?

| Workload | Hardware expectation |
|---|---|
| Sensor and LED control | Low-cost microcontroller |
| Chess rules, application, local database | Modest Linux host |
| Stockfish play and analysis | CPU; ARM64 builds available |
| 2D touchscreen UI | Modest graphics/CPU; use a lightweight kiosk |
| Adaptive training and deterministic coach | CPU and local storage |
| Conversational LLM | Most demanding RAM/CPU workload; optional |

A discrete GPU is not a prerequisite for chess intelligence. The Pi's CPU can run Stockfish and a small quantized LLM, but memory bandwidth and generation speed limit the quality/latency tradeoff.

## 9.2 Hardware tiers

| Tier | Suggested host | Intended capability |
|---|---|---|
| Development | Existing Windows PC with RTX 2070 Super; CPU-only comparisons as needed | Full software simulator, engine and model experimentation; no incremental host purchase |
| Budget core | Pi 5 2 GB or available Pi 4-class hardware | Offline engine, lightweight UI and deterministic coach; no dependable LLM expectation |
| Experimental onboard LLM | Pi 5 4 GB | Test 0.6–1.7B quantized models and short context; monitor actual RAM |
| Preferred enhanced target | Pi 5 8 GB | More headroom for 1–4B quantized models plus engine and UI; still benchmark quality/latency |
| Higher-end alternative | 16 GB Pi or comparable mini PC | More model-memory flexibility, but not necessarily faster and may exceed budget |
| Accelerator option | Pi AI HAT+ 2 with compatible local generative models | Higher-cost alternative; confirm supported model/runtime rather than assuming all models run |

All tiers are proposed, not measured minimum specifications. Four-bit weight files use roughly 0.5 bytes per parameter before format/quantization overhead; **runtime memory is larger** due to KV cache, buffers, model runtime, OS, UI, engine, and other processes. RAM capacity alone does not determine throughput.

Initial research found the Pi 5 official list prices at approximately $77.50 (2 GB), $110 (4 GB), $175 (8 GB), and $385 (16 GB). These are a dated planning snapshot; recheck before purchase. The 5-inch official Pi Touch Display 2 was listed at $40. The AI HAT+ 2 was listed at $200, which makes it inappropriate for the initial $200-total build. The older AI HAT+ does not officially support LLM inference; the HAT+ 2 has a different accelerator and model compatibility constraints. See References.

## 9.3 Evidence-informed latency expectations

A published ICCV 2025 workshop supplemental benchmark measured Raspberry Pi 5 llama.cpp generation throughput with INT8 weights. Example reported results:

| Model | Reported tokens/s | Time for 100 new tokens* |
|---|---:|---:|
| Qwen3 0.6B | 13.9 | 7.2 s |
| TinyLlama 1.1B | 8.13 | 12.3 s |
| Llama 3.2 1B | 6.86 | 14.6 s |
| Llama 3.2 3B | 2.6 | 38.5 s |

*Arithmetic estimate from generation throughput alone; excludes model loading, prompt prefill, engine processing, reasoning tokens, concurrent workloads and thermal effects. These experiments are not OpenBoard benchmarks. Four-bit variants and different runtimes may perform differently.

Do not make product decisions based solely on this table. The relevant benchmark is whether a particular model writes a *correct, useful* short explanation when fed OpenBoard's verified facts on the actual hardware.

## 9.4 Benchmark plan and purchase gate

Before buying a final host:

1. Build a small fixed corpus of at least 30 representative chess positions, including beginner mistakes, quiet improvements, tactics, ambiguous positions and endgames.
2. Generate consistent, verified evidence with Stockfish.
3. Test a deterministic baseline and at least two small local models using the same facts.
4. Compare model output against a human-reviewed rubric: factual accuracy, legal move references, usefulness at target level, concision and unsupported claims.
5. Log model, format, quantization, context/output limits, runtime version, hardware, threads, peak RAM, time to first token, total latency, output tokens, score and errors.
6. Prefer a small accurate model with short answers to a larger but impractical one. Disable extended thinking if supported and appropriate for this bounded task.
7. Repeat on representative Pi hardware when available or borrowed. Run the full application, Stockfish and UI together; verify memory headroom and responsiveness for sustained operation.
8. If no local LLM meets accuracy and latency targets, ship the deterministic baseline and retain the LLM provider interface. Decide whether to relax budget, accept longer responses, or improve the evidence/template system.

The finish target is standalone. Do not silently replace local inference with a remote PC or cloud model. A temporary desktop backend during development is acceptable only when clearly labeled and not a dependency of the released board.

# 10. Touchscreen and optional companion application

## 10.1 UI architecture

Use a local web application as the proposed simplest portable interface: Python/FastAPI backend, minimal React + TypeScript UI, and a kiosk browser on Linux. Serve the front-end assets locally. For the lowest-RAM Pi tier, benchmark kiosk overhead; if needed, use a simpler static UI or a lightweight native toolkit rather than assuming a full browser fits.

UI should be usable with touch input and no keyboard or mouse. Design for a small 5-inch screen first. Keep controls large, text legible and touch targets obvious. Avoid unnecessary animated visuals and long paragraphs. Make the game state visible and keep active-player and expected-action indicators persistent.

## 10.2 Screens

| Screen | Key components |
|---|---|
| Home | Play AI, puzzles, openings, coach/review, settings |
| Setup | Detected position, target position toggle, discrepancy indicators, setup status |
| Live game | Board, current turn, move list, engine move instructions, hint/review actions |
| Puzzle | Position, objective, setup validation, hint stages, result, next exercise |
| Opening | Opening name, selected side, accepted continuation, feedback and progress |
| Coach | Verified position, concise explanation, evidence/continuation, follow-up input |
| Review | Game list, move navigation, mistake markers, restore selected position |
| Settings | Difficulty, orientation, display brightness, LED brightness, coach mode |
| Diagnostics | Board connection, module health, raw readings/calibration, LED test |
| Recovery | Mismatch details, cancel/resume/reconcile options, clear instructions |

## 10.3 Board display rules

- **Detected mode:** show exactly what the sensors report, including unknown squares. Never pretend the board is synchronized if it is not.
- **Target mode:** show expected placement and instructions for arranging pieces.
- **Comparison mode:** mark missing, extra or incorrect pieces distinctly, plus text labels usable with color-vision differences.
- During normal play, show the committed game position if synchronized; indicate discrepancies otherwise.
- For engine replies, highlight origin, destination and special-move instructions on both physical board and screen.
- Keep the coach panel separate from the move validation authority. Display state and provenance (e.g., "analyzing", "verified engine line", "AI explanation unavailable").
- Do not introduce a giant chat panel that obscures a necessary setup diagram.

## 10.4 API sketch

Use versioned local JSON endpoints and a WebSocket or server-sent event stream for updates; define typed schemas. Proposed endpoints:

| Method | Path | Purpose |
|---|---|---|
| GET | /api/v1/status | Health and connection state |
| GET | /api/v1/state | Current measured, committed and expected state |
| POST | /api/v1/session | Begin a game/training session |
| POST | /api/v1/actions/confirm | Confirm pending transaction when needed |
| POST | /api/v1/actions/reset | Restore/reset guided state with user confirmation |
| POST | /api/v1/coach/hint | Request hint for current position ID |
| POST | /api/v1/coach/question | Request bounded grounded explanation |
| GET | /api/v1/games | List saved local games |
| GET | /api/v1/games/{id}/pgn | Export PGN |
| GET | /api/v1/training/recommendations | Local personalized recommendations |
| GET | /api/v1/diagnostics | Sensor/host status |
| WS | /api/v1/events | Versioned state updates |

Keep all actions explicit and validate mode, state and position ID server-side. UI is not the source of chess legality. Internal scan frequency must not flood the UI: publish only meaningful state changes or a throttled snapshot. Handle loss of connection and resync with GET state.

## 10.5 Networking and offline policy

Start with the backend bound to localhost only. No Internet dependency and no public listening port. If optional companion access is later enabled, expose the app only to an intentionally configured local network, use authentication or pairing as appropriate, and require explicit user opt-in. Keep Internet/cloud integrations separate and off by default. Do not include analytics or telemetry in the initial project.

# 11. Storage, data and offline operation

## 11.1 Local data model

Use SQLite with explicit migrations and transaction boundaries. The following are proposed tables; implementation names can change if the semantics remain clear.

| Entity | Essential fields |
|---|---|
| profiles | ID, display name, self-rated skill, settings, created time |
| games | ID, profile ID, initial FEN, result, mode, engine configuration, PGN, timestamps |
| moves | Game ID, ply, UCI, SAN, before/after FEN, timing |
| analyses | Position ID, engine version, limits, perspective, candidate moves and evaluations, verified facts |
| puzzles | ID, source/provenance, starting FEN, solution, rating, themes |
| puzzle_attempts | Profile, puzzle ID, outcome, duration, hints, mistakes, timestamp |
| openings | Repertoire ID, label, position key, allowed continuation, comments, provenance |
| practice_schedule | Profile, training item ID, due date, interval, review score |
| coach_feedback | Position ID, verified facts, template/model version, output, quality/timeout status |
| calibration | Device/module, sensor type, version, threshold data, created time |
| settings | Local preferences and device configuration |

Do not store raw continuous scan data indefinitely; offer an opt-in diagnostic trace and limit retention. Persist valid moves transactionally and recover from the last committed position. Test crash consistency. On startup, compare sensed position against saved expected state before resuming. Export games in PGN and optionally settings/training history in documented JSON.

## 11.2 Content sourcing

Use a small versioned subset of the Lichess open puzzle data, selected by rating and theme; the source exports use CC0. Store provenance, import date, original puzzle ID and license. Do not require a full multi-gigabyte dataset on the Pi. Create a repeatable offline import/preprocessing script that validates FEN, moves and solution sequence with the rules library.

For opening training, start with a small, curated, properly licensed PGN set or user-supplied repertoire. Validate all imported lines, handle transpositions deliberately, and document data licensing. Do not scrape proprietary paid chess courses or reproduce their content.

Engine and model data should be bundled only where distribution terms permit; otherwise provide reproducible explicit setup instructions and integrity checks. The finished device must be able to run once models and assets have been downloaded during installation.

## 11.3 Boot, logging, backup

Use a supported 64-bit Linux OS (Raspberry Pi OS preferred on Pi). Pin dependencies in versioned lockfiles. A later target-specific installer should provision the local app, Stockfish, database content, firmware connection rules, and kiosk startup service. Prefer a non-root service account. Do not install unnecessary background services.

Provide:

- Boot health screen with board/engine/content/coach status.
- Offline mode verification and clear error messages.
- Graceful shutdown from the UI; avoid encouraging unsafe abrupt power removal.
- Log rotation, configurable diagnostic verbosity, no secret logging.
- Database export/backup and a documented restore procedure.
- Optional update mechanism that is deliberate; no automatic Internet dependency.
- Sufficient storage headroom for models, application, logs and updates. Plan 32–64 GB minimum depending on model choice; benchmark before locking the size.

# 12. Hardware bill of materials, power and cost

## 12.1 Preliminary bill of materials

The following is a planning allowance, not a supplier quotation or fabrication-ready BOM. Prices from the initial research snapshot are distinguished from engineering estimates; all other values are provisional. Actual quantities, ratings, connectors, mechanical details, and suppliers must be chosen after sensor prototyping.

| Component | Target quantity | Estimated cost (USD) | Notes |
|---|---:|---:|---|
| Raspberry Pi 5, 2 GB | 1 | 77.50 | Core baseline, official list-price snapshot |
| Raspberry Pi Pico or compatible MCU | 1 | 5 | Firmware controller, estimate |
| 5-inch Pi touchscreen | 1 | 40 | Official list-price snapshot |
| Resistor identification subsystem | 1 set | 25 | 32+ piece resistors, 64 pull-ups, contacts, muxes, small passives/wiring; optimistic full-board prototype allowance |
| Addressable RGB LEDs | 64 + spares | 12 | Includes basic driver/level shifter allowance |
| Reliable microSD or storage | 1 | 10 | Capacity and price depend on exact model |
| Low-voltage power and cooling | 1 set | 20 | Optimistic allowance; must be sized against actual loads |
| Printed parts/materials | 1 set | 10 | Assumes favorable Maker Studio access and efficient printing |
| **Core subtotal (2 GB host)** | | **199.50** | Excludes tax, shipping, tooling, spare/failed prototypes and PCB fabrication |

Alternate scenarios with the same optimistic non-host hardware allowance ($122):

| Configuration | Estimated subtotal |
|---|---:|
| Development hardware using already-owned host (not standalone final build; display compatibility may differ) | $122 |
| Pi 5 2 GB core | $199.50 |
| Pi 5 4 GB experimental LLM | $232 |
| Pi 5 8 GB enhanced | $297 |
| Pi 5 16 GB | $507 |
| NFC prototype allowance instead of resistor subsystem, if it can be achieved for $70 | Add $45 to corresponding subtotal |

NFC cost is especially uncertain; a correctly designed 64-antenna system may cost materially more than that allowance. Custom PCB fabrication, replacement parts, shipping, tax, printer usage, and contingency can push totals beyond these estimates. Do not advertise the $200 target as achieved until a complete real BOM has been costed. Maintaining the original budget may require borrowing/reusing the Pi, display or power supplies, starting with a software-only/partial-board prototype, or funding enhanced LLM coaching in a later revision.

**First purchasing milestone:** acquire or borrow only enough components to validate one and then four squares: MCU, precision resistor assortment, contact samples, small breadboard/perfboard, 16-channel mux, LED samples, level translator and appropriate low-voltage power. Alternatively, borrow an NFC reader and tags for contactless testing. Do not purchase 64 readers, order all PCBs, or print all board modules yet.

## 12.2 Electrical power and protection

Keep the system at safe extra-low DC voltages; use certified external power adapters. Do not design a mains-voltage supply. The Pi host, display and LED array have distinct loads.

A conservative example for 64 addressable RGB LEDs whose specified maximum is 60 mA at full white:

```text
I_max = 64 × 0.060 A = 3.84 A
P_max = 5 V × 3.84 A = 19.2 W
```

Actual LED parts may have substantially different current ratings; calculate using the selected datasheet and measured operating conditions. Keep global brightness limited in firmware; do not rely solely on software as the electrical protection mechanism. Size regulators, adapters, conductors, connector ratings, protection and power distribution for plausible faults and intended maximum load. Avoid powering LEDs from Pico or Pi GPIO or small logic regulators. A properly sized separate 5 V LED supply may be practical for the prototype; connect logic grounds at the appropriate reference point, but prevent backfeeding between supply rails. Include supply decoupling, input protection/fusing as appropriate, and level shifting for addressable LED logic where required by the selected component.

The Pi uses its own appropriate USB-C power supply (consult the exact Pi model and display documentation). Test cooling, power stability, electrical noise from LEDs, voltage drop along wiring, connector temperature and brownouts with realistic simultaneous engine/LLM activity. Include a safe power-off workflow.

## 12.3 Tools and fabrication

Likely tools in addition to 3D printing:

- Digital multimeter, breadboard, jumper wires, resistor assortment.
- Soldering equipment and basic hand tools (confirm access at Maker Studio).
- Oscilloscope or logic analyzer for signal/scan timing and LED noise, if available.
- KiCad for schematics and PCB layout.
- FreeCAD or other exportable parametric CAD tool.
- Calipers, test jigs, label printer/marking and mechanical fasteners.
- For NFC: appropriate RF test equipment or reader/antenna documentation and measurement tools.

Confirm Maker Studio access, training requirements, printer dimensions, material availability, and electronics tool availability. The project assumes access to 3D printing but not unlimited free materials or all lab instruments.

# 13. Repository, software engineering and licensing

## 13.1 Recommended stack

Favor mainstream, portable, well-documented tools. The following stack is proposed unless a measured limitation warrants a change:

| Domain | Technology |
|---|---|
| Host OS | Raspberry Pi OS 64-bit / Linux; Windows development support |
| Core backend | Python 3, typed dataclasses/Pydantic, FastAPI |
| Chess authority | python-chess and native Stockfish via UCI |
| Database | SQLite, migration scripts |
| Frontend | React + TypeScript, local assets; minimal responsive kiosk layout |
| Local LLM | llama.cpp/GGUF adapter; optional provider interface |
| MCU | Pico SDK, C/C++ |
| Test framework | pytest for host, frontend component/end-to-end tests, C/C++ firmware tests where feasible |
| CAD and PCB | FreeCAD and KiCad |
| Formatting/lint | Ruff, Python type checking, frontend formatter/linter, firmware compiler warnings |

Pin tested versions in the repository. Use only packages that support the target architecture and meet the chosen licensing policy. Verify installation on the PC and Pi separately. Do not embed OS-specific paths in core source.

## 13.2 Proposed repository layout

```text
OpenBoard/
├── README.md
├── AGENTS.md                       # coding-agent instructions
├── LICENSE
├── THIRD_PARTY_NOTICES.md
├── docs/
│   ├── design-specification.md
│   ├── requirements-traceability.md
│   ├── architecture.md
│   ├── protocol-v1.md
│   ├── hardware-setup.md
│   ├── offline-installation.md
│   ├── testing.md
│   ├── benchmark-results.md
│   └── adr/
├── backend/
│   ├── pyproject.toml
│   ├── src/openboard/
│   │   ├── domain/                 # models, coordinates, invariants
│   │   ├── adapters/               # simulator, serial, replay
│   │   ├── games/                  # states and reconciliation
│   │   ├── engine/                 # UCI worker
│   │   ├── coach/                  # facts, templates, local LLM
│   │   ├── training/               # puzzles, openings, scheduling
│   │   ├── persistence/            # schema/migrations
│   │   └── api/
│   └── tests/
├── frontend/
│   ├── src/
│   └── tests/
├── firmware/
│   ├── CMakeLists.txt
│   ├── src/
│   │   ├── sensors/
│   │   ├── leds/
│   │   └── transport/
│   └── tests/
├── hardware/
│   ├── prototypes/
│   ├── schematics/
│   ├── pcb/
│   ├── cad/
│   ├── printable/
│   └── bom/
├── data/
│   ├── sample_fixtures/
│   └── content_manifest.json
├── scripts/
│   ├── import_content.py
│   ├── run_dev.*
│   └── install_pi.*
├── benchmarks/
├── integration_tests/
└── .github/workflows/
```

This is a future structure. In the first implementation, create only directories with real source, tests or documentation needed for the active milestone. Avoid scaffolding many empty components or creating several services before a working vertical slice exists.

## 13.3 Architectural decision records

Record decisions with status, context, alternatives, reasoning, consequences, test evidence and revisit criteria. Initial list:

- ADR-001: Separate physical acquisition from logical game state.
- ADR-002: Baseline deterministic coaching + optional local LLM.
- ADR-003: Piece identification selection (open until prototype).
- ADR-004: Host computer and RAM tier (open until benchmark and BOM).
- ADR-005: Versioned NDJSON protocol (proposed).
- ADR-006: Local touchscreen web kiosk (proposed; benchmark memory).
- ADR-007: License and distribution policy (open until dependency review).

## 13.4 Development and code quality rules

- Keep the pure domain layer independent of device drivers, FastAPI, React and the LLM.
- Add automated tests before or alongside behavior changes. Include sensor trace fixtures.
- Use explicit datatypes and state transitions; reject malformed events.
- Prefer small, reviewable diffs and documented public interfaces.
- Keep development secrets out of Git; core offline mode needs none.
- Store large datasets, models, binaries and generated artifacts outside normal Git history; use manifests and checksums, and provide repeatable generation/import instructions.
- Use a documented local run command for the simulator as soon as a minimal vertical slice works.
- Use CI for linting, tests and build checks; a physical hardware-in-the-loop test suite can run manually at first.
- Do not falsely label a prototype as standalone, calibrated or validated before acceptance tests pass.

## 13.5 Licensing and open-source release

A proposed policy is GPL-3.0-or-later for application code, a clearly chosen compatible firmware license, CERN-OHL-S-2.0 (or an appropriately selected open hardware license) for PCB/CAD designs, and explicit documentation/data licenses. This is a starting proposal, not legal advice. Review each dependency and actual distribution method before publishing.

Stockfish uses GPL-3.0; python-chess is GPL-3.0-or-later; Lichess database exports are CC0. Local model weights may have different licenses and redistribution conditions. Keep license notices, source availability obligations, attribution, model terms and third-party assets documented. Do not assume a model is unrestricted simply because its weights can be downloaded. Choose original or properly licensed chess piece graphics and CAD models. The project name is provisional; check naming/trademark conflicts before public release.

Publish native CAD source, printable files, KiCad schematics and PCB source, firmware source and build instructions, software source, versioned protocol, exact part numbers and measured BOM, calibration workflow, known limitations, and a contribution guide.

# 14. Testing, validation and acceptance criteria

## 14.1 Test strategy

Use a test pyramid: many pure domain tests, integration tests for adapters, engine and persistence, frontend tests for the key user journeys, and smaller physical hardware acceptance tests. Keep recorded physical sensor traces as replayable regression fixtures.

Recommended test doubles:

- Mock engine returning known legal moves and controlled scores.
- Fake coach provider returning valid, malformed, delayed and unsupported outputs.
- Simulated board adapter and replay adapter.
- Temporary SQLite database and fixture puzzle/repertoire content.

Test with the real Stockfish executable separately. CI should not require a physical board, network, GPU, or large model to validate core functionality.

## 14.2 Representative acceptance test matrix

| ID | Scenario / method | Pass criterion |
|---|---|---|
| AT-01 | Coordinate round-trip for a1, h1, a8, h8 and all squares | No transposition, rank reversal or LED mapping errors |
| AT-02 | All 12 piece classes + empty in randomized simulated placements | Expected 64-square state displayed accurately |
| AT-03 | On actual hardware, place each class on each square at least five times | At least 3,840 occupied-square trials; target ≥99.5% stable correct classifications and no silent wrong-class result in acceptance sample; log unknowns and retests |
| AT-04 | Empty squares, rotated/offset pieces, LED on/off, multiple adjacent occupied squares | No persistent cross-read; uncertain results flagged; measured margins recorded |
| AT-05 | Simulated simple moves, captures, lift-return, wrong placement | Exactly one record for completed legal move, zero for incomplete/invalid action |
| AT-06 | Legal castling, en passant and all four promotion types | Exact resulting FEN and one logical move recorded |
| AT-07 | Rook-first castling ambiguity; multiple pieces lifted; long pause | Conservative completion/confirmation behavior, no silent incorrect move |
| AT-08 | Unknown/faulty square, malformed frame, duplicate sequence | No move commit from corrupted evidence |
| AT-09 | Device reconnect during setup/turn/engine execution | Fresh snapshot, recover or guide discrepancy; no duplicate move |
| AT-10 | Play full game against real Stockfish | Engine returns legal moves; guided completion, result and PGN correct |
| AT-11 | Puzzle imported from fixture, initial opponent move and solution line | Correct target FEN, correct solution verification, attempt saved |
| AT-12 | Opening repertoire with branching moves/transposition | Accepted continuations recognized; legal deviations handled intentionally |
| AT-13 | Coach fixture with unsupported or illegal LLM move | Reject/replace unsupported output; deterministic explanation still available |
| AT-14 | Cancel analysis, change game while engine/LLM pending | Stale outputs discarded; UI responsive |
| AT-15 | Persistence/restart after move commit and unexpected interruption | Prior committed moves preserved, board reconciliation required |
| AT-16 | Disable Wi-Fi and unplug Ethernet after installation | All advertised offline modes work without external request |
| AT-17 | Sustained simultaneous Stockfish, UI, sensors, LEDs and optional LLM | No crashes/brownouts; thermal, RAM, latency and power measurements logged |
| AT-18 | Full module removal/replacement and recalibration | Documented process restores expected functionality |
| AT-19 | Rebuild from clean checkout on a second supported host | Documented install/run, fixtures and tests succeed |
| AT-20 | Touchscreen setup/game/puzzle with color-blind-friendly cues | User completes tasks without needing keyboard or relying solely on color |

AT-03's target is a design acceptance threshold, not evidence of actual sensor accuracy. A single silent wrong-class result should be logged and treated as a defect to correct, not averaged away. Quantify rejected/unknown readings, retry rate and placement latency separately. Before claiming real reliability, use repeated normal handling, multiple piece sets or representative spares, varied orientations and enough trials to report uncertainty.

## 14.3 Useful standard-chess fixtures

Include known legal FEN fixtures and programmatically validate every example with python-chess during tests:

| Test | FEN or setup | Expected move |
|---|---|---|
| Normal start | Standard initial position | e2e4 |
| Kingside castling | r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1 | e1g1 |
| En passant | 4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 2 | e5d6 |
| Promotion | 4k3/P7/8/8/8/8/8/4K3 w - - 0 1 | a7a8q, a7a8r, a7a8b, a7a8n |
| Illegal move | Standard initial position | e2e5 rejected |

Fixture tests should assert complete resulting FEN, move list, correct turn, physical target and unexpected snapshot handling. Add pathological cases for castling through check, promotion replacement order, en passant expiration, threefold repetition, and insufficient material. Use legal rules from the library, including explicit game-ending claim/automatic policies where applicable.

## 14.4 Performance and quality measurements

Record at least:

- Sensor scan time, stable identification latency, wrong-class rate, unknown/retry rate.
- Serial update latency, dropped/malformed frames, recovery behavior.
- UI responsiveness during engine and LLM work.
- Stockfish think time, chosen limits, peak memory.
- LLM model/version, quantization, RAM, prompt prefill, time to first token, generation TPS, total latency, cancellation rate.
- Coach factual errors, unsupported tactical claims and user-level usefulness against a reviewed test corpus.
- Total power/current, temperatures and stability at realistic LED settings.
- Actual hardware cost and build time.

Suggested model release gate: evaluate at least 30 reviewed positions from multiple categories; no illegal move references or unsupported high-confidence factual claims in the accepted sample, and a useful explanation on a documented majority of examples. Require human review of claims not mechanically verifiable. The gate is a minimum empirical check, not proof of future hallucination-free behavior. Keep fallback enabled.

# 15. Development roadmap and milestone gates

Timeline below is an initial student-project estimate. Maker Studio availability, coursework, shipping and sensor failures can substantially change it. Work in vertical slices, not thousands of speculative lines.

| Phase | Target duration | Scope | Exit gate |
|---|---:|---|---|
| 0. Project bootstrap | 1–3 days | Initialize repository, add design doc, AGENTS.md, ADRs, environment and tests | Clean run of a minimal tested project |
| 1. Software simulator | 1–2 weeks | Domain model, coordinates, adapter, state machine, setup, board visualization | Simulate a complete legal move with mismatch handling and tests |
| 2. Engine and training core | 1–2 weeks | UCI integration, game vs engine, puzzle import, opening fixture, PGN | Complete simulated AI game and local puzzle/opening |
| 3. Sensor proof of concept | 1–2 weeks, parallel with software | Breadboard and 3D-print one piece/square, then 2×2; compare options | Measured class separation, adjacent-square performance, explicit sensor decision |
| 4. Firmware and modular prototype | 2–3 weeks | Controller, stable scan, serial protocol, LEDs, 4×4 module | Test tile identifies all classes, serial/reconnect tests pass; BOM updated |
| 5. Full board assembly | 1–3 weeks | Scale to four modules and 64 LEDs, verify mechanical fit and power | 64-square sensing acceptance and full physical game |
| 6. Local host and kiosk | 1–2 weeks | Select/obtain host, install offline application/display, cooling, boot/recovery | Standalone board works disconnected from network |
| 7. Enhanced AI and personalization | 2–3 weeks | Benchmark candidate model, fact extraction, profile/scheduling, grounded coach | Quality/performance gates; choose enable/disable local LLM |
| 8. Release preparation | 1–2 weeks | Documentation, licensing, source, regression tests, reproducible build | Second build or review against documented instructions |

Phases may overlap only where interfaces and tests are established. The model benchmark can be done early on the available PC while the sensor prototype is being researched; the final decision still requires target hardware evidence.

## 15.1 Recommended first sprint: concrete work items

The first sprint should require **no hardware purchases**.

1. Create or initialize a Git repository named provisionally OpenBoard.
2. Add this document as `docs/design-specification.md` and a concise `AGENTS.md`.
3. Create the Python project and test tooling.
4. Define immutable typed piece, square, physical snapshot and logical position models.
5. Implement canonical square mapping and unit tests for all 64 indices.
6. Implement a simulated board adapter with full snapshots, unknown square, lift and place events.
7. Implement setup reconciliation: measured vs target placement and missing/wrong/extra squares.
8. Implement legal move candidate matching for simple moves; add tests for incomplete lift, cancellation, illegal move, and a capture trace.
9. Create a minimal local web UI for the detected and expected board, connection status, setup and simulation commands (do not build every screen).
10. Add a basic real/mock Stockfish integration and prove one simulated human/computer turn; confirm stale replies cannot mutate a newer game.
11. Add a simple fixture puzzle and deterministic explanation.
12. Document how to run the simulator and tests from a fresh checkout.
13. Write ADRs and the single-square experiment plan. Present unresolved choices to the project owner before proceeding.

**Sprint completion demo:** launch the software without any PCB, Pi or LLM, set up an initial board, simulate e2–e4, show the recognized move, let the engine choose a reply, simulate physical completion of that reply, and log the game state. Demonstrate a wrong physical placement that is rejected and then recovered.

## 15.2 Hardware procurement/fabrication gates

- No bulk purchase before deciding whether electrical contacts are acceptable.
- No 64-square fabrication before a validated 4×4 tile.
- No final Pi/accelerator purchase merely because model weights fit into RAM; benchmark usable performance and revise the budget.
- No board PCB freeze before verifying physical sensor tolerances, electrical routing, LED current and module dimensions.
- No "finished offline system" claim before a network-disconnected acceptance run.
- No LLM release default before evidence of coaching usefulness and correctness.

# 16. Risk register and unresolved decisions

## 16.1 Risks

| Risk | Impact | Mitigation / trigger |
|---|---|---|
| Contact reliability or resistor-class overlap | High | Prototype and log distributions; introduce mechanical improvements or switch to NFC if inadequate |
| NFC cross-read/tuning challenges | High | Adjacent-antenna experiment, appropriate RF switching, measured whole-board scan budget |
| Incorrect move commitment | High | Separate logical and measured states, legal candidate matching, explicit confirm, sensor trace tests |
| Model hallucinations | High | Grounded facts, deterministic baseline, verification and fallback; LLM never authoritative |
| Model too slow or memory pressure | High | Benchmark against project corpus; bound context/output; separate processes; delay enhanced tier |
| Budget overrun | High | Stage funding; reuse development host; prototype before purchase; actual BOM and contingency |
| LED interference / brownout | High | Power and signal integrity tests, appropriate supplies/level shifting, decoupling and brightness caps |
| Physical seams/misalignment | Medium | Parametric CAD, one-tile tolerances, fastening and registration tests |
| Unknown FEN metadata | High | Explicit entry/known content; do not infer unavailable state |
| Dependency incompatibility on ARM | Medium | Pin versions and test fresh Pi installs; choose lightweight alternatives |
| Licensing/distribution | Medium | Track licenses/provenance early and do not bundle unapproved model weights/assets |
| Project complexity and coursework | Medium | Vertical slices, small issues, acceptance gates; defer optional features |
| Failure after power loss | Medium | Transactional persistence, resume only after setup reconciliation, backup and graceful shutdown |
| UI difficult on 5-inch display | Medium | Test real readable touch layout; use compact screens, not a full desktop UI |

## 16.2 Project-owner decisions still required

These are deliberately unresolved rather than assumed as immutable requirements:

1. **Physical contacts or contactless?** Are small electrical contacts in squares and piece bases acceptable? If not, choose the NFC research path and revise budget/timeline.
2. **Meaning of exact identity:** Is type+color sufficient, or should all 32 individual pieces have unique UIDs?
3. **Latency:** Would detailed AI explanations taking approximately 10–30 seconds be acceptable, with immediate deterministic feedback? Must conversation feel nearly instantaneous?
4. **Budget:** Is $200 a hard all-in cap, or may enhanced capabilities be funded in a future revision? Do you already have or have access to a Pi, display or power supplies?
5. **Completion policy:** Should users confirm moves on the touchscreen initially, or is fully automatic recognition from day one essential? Can special moves require confirmation?
6. **Piece design and size:** Will custom printed chess pieces be acceptable, or must existing commercial pieces be retrofitted?
7. **Screen orientation and UI:** Portrait side panel or landscape? Is touchscreen required, or are buttons sufficient? (Touchscreen is the proposed default.)
8. **Local connectivity:** Should a finished board also expose a companion UI via optional local Wi-Fi, or remain self-contained only?
9. **Open-source license:** Confirm before public distribution.
10. **Initial training audience:** Beginner through intermediate is assumed initially; specify desired rating range and preferred explanation style.

The first two choices materially affect sensing hardware. The next two affect model/host selection. The software simulator and pure domain implementation can proceed in parallel without resolving them.

# 17. Codex kickoff instructions

## 17.1 Suggested opening prompt to paste into Codex

```text
I am building OpenBoard, an open-source, modular, fully offline physical
AI chessboard and training system. Read docs/design-specification.md
(or the attached OpenBoard_System_Design_Specification.md) in full.

Treat it as the product requirements and proposed engineering baseline.
Do not assume unvalidated sensor, PCB, power, cost, or local-LLM choices
are final. Tell me which decisions affect your next implementation step.

Start with Phase 0 and Phase 1 only. Inspect the repository before making
changes. If empty, initialize a minimal Python project, test structure,
README, AGENTS.md, and short architectural decision records. Use source
control without overwriting existing user work.

Implement a test-driven software simulator with:
- 64-square canonical coordinate and piece encoding,
- separate measured placement and committed legal game state,
- simulated board adapter,
- target setup comparison and discrepancy reporting,
- legal move reconciliation using python-chess,
- a minimal local UI or runnable demonstration,
- unit and integration tests for normal moves, incomplete lifts,
  capture, wrong placements, duplicate events, and recovery.

Keep the game domain independent of hardware and the AI model.
Do not yet write full-board firmware, order parts, design a custom PCB,
install large models, or build all planned application screens. Ask me
before any material architecture change or unresolved hardware decision.
Do not require external API keys or accounts. The final board must run
offline, though the simulator can be developed on my existing PC.

Provide a milestone checklist and concise explanation of your proposed
initial implementation before beginning. Make small reviewable changes,
run tests, report failures honestly, and update docs with verified work.
Once the first vertical slice works, propose the next milestone and ask
me to review it.
```

## 17.2 Suggested AGENTS.md contents

These instructions can be copied to the repository root and revised with the owner:

```markdown
# OpenBoard agent guidance

- Read docs/design-specification.md and active ADRs before changes.
- User-confirmed requirements take priority over proposed design choices.
- Use a simulated board first; hardware drivers must implement the same interface.
- Preserve measured placement separately from committed legal chess state.
- Use python-chess as legality authority and Stockfish as engine analysis authority.
- A local LLM may explain verified facts but is not authoritative.
- Never require internet or API credentials for core runtime behavior.
- Keep changes small, typed, tested, and documented.
- Validate input, coordinate mappings, state transitions and error recovery.
- Prefer explicit failures and recovery guidance over silent guessed moves.
- Do not make fabrication, hardware purchase, licensing, or model-distribution
  decisions without owner review and documented evidence.
- Add test fixtures and report the actual tests run and limitations.
- Do not alter unrelated files or commit secrets, model binaries,
  proprietary data, or large generated files.
```

## 17.3 Definition of done for each issue

- The change serves a stated requirement or justified ADR.
- Implementation is small enough to review.
- Tests cover expected behavior and relevant failure modes.
- No new unsupported online runtime requirement.
- Docs/config/schema updated if interface or behavior changes.
- Tests actually run and results reported; hardware behavior labeled untested unless measured.
- Any assumptions or deviations disclosed to the project owner.

# 18. References

The references below are suitable starting points and support the researched component/functionality claims. Prices, release versions and project status can change. Check official documentation and exact component datasheets when implementing. Community projects are inspiration, not validated source designs for this board.

1. Raspberry Pi 5 product brief (processor, RAM variants, power and dated list-price reference): https://pip-assets.raspberrypi.com/categories/892-raspberry-pi-5/documents/RP-008348-DS-5-raspberry-pi-5-product-brief.pdf
2. Raspberry Pi Touch Display 2 product page (5-inch display): https://www.raspberrypi.com/products/touch-display-2/
3. Raspberry Pi AI HAT documentation (comparison of HAT+ and HAT+ 2 local inference support): https://www.raspberrypi.com/documentation/accessories/ai-hat-plus.html
4. Raspberry Pi AI HAT+ 2 product page: https://www.raspberrypi.com/products/ai-hat-plus-2/
5. Stockfish official site and download information: https://stockfishchess.org/ and https://stockfishchess.org/download/
6. Stockfish source: https://github.com/official-stockfish/Stockfish
7. python-chess documentation (rules, engines, formats and license): https://python-chess.readthedocs.io/en/stable/
8. llama.cpp source and model documentation: https://github.com/ggml-org/llama.cpp and https://github.com/ggml-org/llama.cpp/blob/master/docs/models.md
9. Yoon et al., ICCV 2025 workshop supplemental material, LiteRT-Optimized INT8 LLMs, Table 3 (Pi 4 and Pi 5 llama.cpp throughput): https://openaccess.thecvf.com/content/ICCV2025W/AIM/supplemental/Yoon_LiteRT-Optimized_INT8_LLM_ICCVW_2025_supplemental.pdf
10. Lichess open database (puzzle format and CC0 data): https://database.lichess.org/
11. Texas Instruments CD74HC4067 product and datasheet: https://www.ti.com/product/CD74HC4067
12. michess NFC-based chessboard reference project: https://github.com/lexidays/michess
13. eChessBoard piece-recognition experimentation: https://github.com/fdraeger/eChessBoard
14. Maia human-like chess engine (future opponent alternative): https://github.com/CSSLab/maia-chess
15. Pico SDK and microcontroller documentation (consult for implementation): https://github.com/raspberrypi/pico-sdk

---

## Final implementation recommendation

Begin with the simulator and Stockfish integration on the existing computer, then benchmark a small evidence-grounded LLM while building a one-square identification prototype. Do not hold the software hostage to hardware availability. Make the final processor and sensing choice after measuring cost, reliability, coaching quality, and latency.

The preferred long-term architecture is a modular 64-square board, separate MCU, Linux host, 5-inch side touchscreen, Stockfish, a deterministic teaching engine, and an optional local language model. The exact sensor circuit, mechanical geometry, Pi RAM capacity, and model are open engineering decisions. No claim in this document represents a fabricated or tested completed system. The goal is to deliver a reliable open-source core first, then improve the local AI experience without sacrificing chess correctness, offline functionality, repairability, or cost transparency.
