"""Build the documented BuildGen UML set with PlantUML and ReportLab.

Run with the bundled Python runtime. Place an official PlantUML jar at
_build/plantuml.jar, then run this file. No application files are changed.
"""
from pathlib import Path
import html
import json
import os
import subprocess
import textwrap
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parent
DIAGRAMS = []


def add(id, title, ucs, endpoints, scope, caption, body):
    DIAGRAMS.append(dict(id=id, title=title, ucs=ucs, endpoints=endpoints,
                         scope=scope, caption=caption, body=textwrap.dedent(body).strip()))


add('A01', 'Residential design workflow', 'UC01-UC18', 'See detailed diagrams', 'Full planned system',
    'Overview of the design lifecycle. Each referenced sub-activity has a detailed diagram; outputs do not alter saved geometry.', r'''
start
:Authenticate and open an owned project\n(A02 / S01);
:Review and confirm versioned requirements\n(A03 / S02);
if (Starting geometry?) then (Retrieve / generate)
  :Request and review a candidate\n(A03 / S02);
  if (Adopt candidate?) then (Yes)
    :Create revision after head check;
  else (No)
    :Keep candidate; no head change;
    stop
  endif
else (Manual / trace / history)
  :Prepare local geometry draft\n(A04, A11 / S03, S10);
  :Review and save a new revision;
endif
repeat
  :Validate the selected saved revision\n(A05 / S04);
  if (Correction needed?) then (Yes)
    if (Correction method?) then (Manual edit)
      :Edit local draft and save new revision\n(A04 / S03);
    else (Bounded repair)
      :Review repair proposal; adopt only if usable\n(A05 / S04);
    endif
  else (No)
    :Retain validation evidence;
  endif
repeat while (Continue correcting?) is (Yes) not (No)
:Inspect live draft 3D / measurements while editing;\nconfirm saved-revision outputs after Save (A06 / S05);
:Optionally preview basic IFC / sample rule in FYP-I;\nfull IFC, verified rules and costing in FYP-II\n(A07-A09 / S06-S08);
:Optionally compare two candidates in FYP-I preview;\nfull alternatives in FYP-II (A10 / S09);\nRevalidate any newly adopted revision;
:Keep immutable revision and report history;
stop
''')

add('A02', 'Account access and project setup', 'UC01, UC02, UC04, UC05', 'E01-E04, E07-E11, E15', 'Planned foundation',
    'Registration does not imply login. Project deletion requires explicit confirmation and the current project version.', r'''
|Residential designer|
start
if (New account?) then (Yes)
  :Submit registration details;
  |BuildGen|
  if (Valid and email available?) then (Yes)
    :Store account and profile; return 201;
  else (No)
    :Show validation / duplicate-email error;
    stop
  endif
endif
|BuildGen|
if (Valid existing session?) then (Yes)
  :Restore session and CSRF token;
else (No)
  |Residential designer|
  :Enter credentials;
  |BuildGen|
  if (Credentials accepted within rate limit?) then (Yes)
    :Rotate session; issue HttpOnly cookie;
  else (No)
    :Show generic failure / rate-limit response;
    stop
  endif
endif
:List projects owned by signed-in account;
|Residential designer|
if (Project action?) then (Create)
  :Enter project details;
  |BuildGen|
  :Create owned project and an empty plan;
else (Open existing)
  |BuildGen|
  :Resolve project ownership; load project;
endif
|Residential designer|
if (Delete project?) then (Yes)
  :Review deletion and confirm;
  |BuildGen|
  if (Owner and project version match?) then (Yes)
    :Delete aggregate metadata;\nprivate bytes eligible for cleanup;
  else (No)
    :Return 404 / 409; retain project;
  endif
else (No)
  :Open project workspace;
endif
stop
''')

add('A03', 'Confirm requirements and adopt a layout', 'UC06, UC07', 'E12, E15, E21, E24, E43', 'FYP-I prompted generation + retrieval fallback',
    'Interpretation proposes fields only. Candidate creation never changes the plan head; adoption requires explicit review.', r'''
|Residential designer|
start
:Open owned project; enter design brief;
if (Interpret natural language?) then (Yes)
  |BuildGen|
  :Propose editable requirements (E43);\nmark unknown fields; do not confirm;
endif
|Residential designer|
:Review plot, room instances, bounds\nand adjacency; confirm fields;
|BuildGen|
if (Valid fields and previous version matches?) then (Yes)
  :Persist immutable requirements version (E12);
else (No)
  :Return 422 / 409; retain entered fields;
  stop
endif
:Ensure owned plan exists (E15 if needed);
|Residential designer|
:Choose prompted generation or explicit retrieval;
repeat
  |BuildGen|
  :Run selected provider and common checks (E21);\nno automatic substitution of retrieval for AI;
  if (Structurally valid candidate returned?) then (Yes)
    :Store candidate, checks and truthful method / source;
  else (No)
    :Show provider failure; no head change;
    if (Prompted generation unavailable or failed?) then (Yes)
      :Offer separate labelled retrieval fallback;
    else (Retrieval failed)
      :Show no compatible plan / retrieval error;
      stop
    endif
  endif
  |Residential designer|
repeat while (No candidate and offered retrieval selected?) is (Yes) not (No)
if (Candidate available?) then (Yes)
  :Review geometry, source and failed / unknown checks;
else (No)
  :Retain current saved plan;
  stop
endif
if (Adopt and acknowledge issues where permitted?) then (Yes)
  |BuildGen|
  if (Schema, adoption rules and expected head valid?) then (Yes)
    :Atomically insert revision and move head (E24);
    :Show saved revision; keep old history;
  else (No)
    :Return 409 / 422; retain candidate;
  endif
else (No)
  :Keep candidate without changing saved plan;
endif
stop
''')

add('A04', 'Edit, save and reuse revision history', 'UC08, UC17', 'E18-E20, E44', 'Planned revision workflow',
    'Structural validity is required for saving. Geometric defects may be saved as needing correction; downstream outputs apply their own checks.', r'''
|Residential designer|
start
:Open saved revision or revision history;
if (Reuse historical geometry?) then (Yes)
  |BuildGen|
  :Load immutable historical snapshot and results;
  |Residential designer|
  :Choose Copy to draft; review lineage;
else (No)
  :Create local draft from selected geometry;
endif
:Apply 2D edits; undo / redo locally;\nrefresh draft 3D and provisional measurements\nfrom the same geometry; label unsaved (A06 / S05);
if (Save draft?) then (Yes)
  |BuildGen|
  :Authorize; check successful idempotency receipt;
  if (Matching successful receipt exists?) then (Yes)
    :Return original saved revision;\nno second revision or head comparison;
    stop
  endif
  :Lock plan and compare expected current head;
  if (Head matches?) then (Yes)
    if (Schema and reference integrity valid?) then (Yes)
      :Insert immutable revision with current parent;\nmove head and write receipt atomically (E18);
      :Mark known geometry defects as needing correction;\nclear draft only after persistence succeeds;
      :Invalidate revision-dependent panels;
    else (No)
      :Return 422; preserve local draft;
    endif
  else (No)
    :Return 409 and current head; preserve draft;
    :Offer reload and explicit review / reapplication;
  endif
else (No)
  :Keep local draft or explicitly discard it;
endif
stop
''')

add('A05', 'Validate and approve bounded repair', 'UC09, UC10', 'E25-E28, E24', 'FYP-I one-case preview; full repair FYP-II',
    'Unknown is distinct from pass and infeasible_model. Repair adoption additionally requires its base revision to remain the current head.', r'''
|Residential designer|
start
:Select saved revision and request validation;
|BuildGen|
:Load exact geometry and requirements;\nrun shared checks; persist report (E25);
:Display pass / fail / unknown with element evidence;
|Residential designer|
if (Request bounded repair?) then (Yes)
  :Set locks and displacement / time bounds;
  |BuildGen|
  if (Supported geometry and solver available?) then (Yes)
    :Run bounded CP-SAT; preserve base revision (E27);
    if (Feasible / optimal solution?) then (Yes)
      :Reconstruct geometry and revalidate\nall original hard constraints and locks;
      if (All required hard checks pass?) then (Yes)
        :Persist repair run and usable candidate;
      else (No)
        :Persist unusable result; no candidate to adopt;
        stop
      endif
    else (No)
      :Record infeasible_model / unknown / model_invalid;\nshow outcome; do not change head;
      stop
    endif
  else (No)
    :Show unsupported / unavailable; no head change;
    stop
  endif
  |Residential designer|
  :Review full diff and before / after checks;
  if (Accept proposal?) then (Yes)
    |BuildGen|
    if (Expected head AND repair base equal current head?) then (Yes)
      :Recheck requirements, locks and hard checks;\nadopt via revision writer (E24);
    else (No)
      :Return 409; recompute stale repair;
    endif
  else (No)
    :Retain original; no revision created;
  endif
else (No)
  :Show findings for inspection or manual editing;
endif
stop
''')

add('A06', 'Inspect synchronized 3D and measurements', 'UC11, UC12', 'E29, E30', 'FYP-I live draft and saved revision views',
    'Applied 2D edits refresh labelled unsaved previews. Saved reads remain revision-bound; late responses cannot replace a different current context.', r'''
|Residential designer|
start
:Select draft / saved context; choose 3D or measurements;
if (Apply an unsaved 2D edit?) then (Yes)
  :Apply move / resize / undo / redo in editor;
  |BuildGen|
  :Refresh 3D and provisional measurements\nfrom that same local draft geometry;
  if (Draft supports requested preview?) then (Yes)
    :Display updated preview labelled UNSAVED;\nconvert mm to m once for Three.js;
  else (No)
    :Show unsupported draft state;\ndo not relabel an old view as current;
  endif
  |Residential designer|
  if (Save reviewed draft?) then (Yes)
    |BuildGen|
    :Save with ordinary revision checks (A04 / S03);
    if (Persistence succeeded?) then (Yes)
      :Select new saved revision; clear draft label;
    else (No)
      :Retain local draft and unsaved state;
      stop
    endif
  else (No)
    :Keep unsaved preview; no persisted outputs;
    stop
  endif
endif
|BuildGen|
:Authorize selected saved revision and load snapshot;
if (Requested output preconditions satisfied?) then (Yes)
  if (Output requested?) then (3D)
    :Derive scene from canonical geometry (E30);\nconvert mm to m once in Three.js adapter;
  else (Measurements)
    :Compute dimensions, area and perimeter (E29);\nnonrectangular width / depth remain unknown;
  endif
  if (Response matches active saved context with no draft?) then (Yes)
    :Display output and saved-revision identity;
  else (No)
    :Retain historical result; do not replace active preview;
  endif
else (No)
  :Show unsupported / invalid geometry response;
endif
stop
''')

add('A07', 'Create and download an IFC model', 'UC13', 'E31, E34', 'FYP-I basic preview; full IFC FYP-II',
    'Artifact metadata is published only after the staged IFC passes verification. A download rechecks ownership.', r'''
|Residential designer|
start
:Select saved revision and request IFC4 export;
|BuildGen|
:Authorize revision; load canonical geometry;
if (Geometry supported and exporter available?) then (Yes)
  :Create staged private IFC file (E31);\nconvert units once;
  :Re-open IFC and verify structure / selected geometry;
  if (Verification succeeds within deadline?) then (Yes)
    :Finalize artifact; persist revision-bound metadata\nand successful receipt;
  else (No)
    :Discard unpublished staged result;\nshow error / timeout; no artifact published;
    stop
  endif
else (No)
  :Show IFC_UNSUPPORTED / EXPORTER_UNAVAILABLE;
  stop
endif
|Residential designer|
:Request artifact download;
|BuildGen|
:Resolve artifact to owner and private file (E34);
if (Authorized bytes available?) then (Yes)
  :Stream IFC with safe download name;
else (No)
  :Return 404 / ARTIFACT_MISSING;
endif
stop
''')

add('A08', 'Create preliminary quantities and costs', 'UC14', 'E29, E32, E33, E39', 'FYP-II quantities and preliminary costing',
    'Unpriced items remain explicit. Compatible units alone do not establish matching material specifications.', r'''
|Residential designer|
start
:Select saved revision and quantity method;
if (Use a reviewed rate set?) then (Yes)
  :Review provenance and specification assumptions;\nexplicitly confirm compatible set (E39);
else (No)
  :Choose quantities without prices;
endif
|BuildGen|
:Authorize; load revision and optional immutable rates;
if (Geometry measurable?) then (Yes)
  :Derive supported clear-floor, net-wall and opening items;
else (No)
  :Return GEOMETRY_NOT_MEASURABLE;
  stop
endif
if (Selected rate units / categories valid?) then (Yes / no rates)
  :Price only compatible confirmed specifications;\nmark missing matches as unpriced;
else (No)
  :Return RATE_UNIT_MISMATCH;
  stop
endif
:Round each priced line once in decimal PKR;\nsum rounded lines as partial total;
:Persist revision-bound report, assumptions\nand rate references (E32);
if (Response matches selected revision?) then (Yes)
  :Display quantities, partial total and exclusions;\nnever present missing prices as free construction;
else (No)
  :Retain historical report only;
endif
stop
''')

add('A09', 'Evaluate applicable building rules', 'UC15', 'E35, E36, E45', 'FYP-I sample preview; verified rules FYP-II',
    'The labelled sample demo is separate from verified local assessment. No legal threshold or new sample API contract is invented.', r'''
|Residential designer|
start
:Select saved revision and assessment mode;
if (Assessment mode?) then (FYP-I sample demo)
  :Review labelled configurable sample threshold;
  |BuildGen|
  :Evaluate supported sample predicate on selected geometry;\nmissing inputs or unsupported geometry remain unknown;
  :Display SAMPLE DEMO result and threshold;\nexclude it from local compliance conclusions;
  note right
    Demo interaction is specified by updated SRS UC15.
    Its API / DTO / persistence contract is not yet defined.
    No numeric or legal threshold is invented here.
  end note
  stop
else (Verified local assessment)
  :Select jurisdiction / category and versioned pack (E35);
endif
|BuildGen|
:Authorize; load geometry, requirements and pack;
repeat
if (Pack verified and relevant inputs available?) then (Yes)
  :Evaluate rule applicability;
  if (Rule applicable?) then (Yes)
    if (Supported predicate with resolved exceptions?) then (Yes)
      :Evaluate geometry; record pass / fail and clause evidence;
    else (No)
      :Record unknown with manual-review reason;
    endif
  else (No)
    :Record not_applicable with reason;
  endif
else (No)
  :Record unknown with missing-source / input reason;
endif
repeat while (Another rule?) is (Yes) not (No)
:Persist revision-bound local-rule report and pack version (E36);
:Display evidence and concept-review limitations;\nno permit or structural certification claim;
stop
''')

add('A10', 'Generate, compare and choose alternatives', 'UC16', 'E37, E38, E24', 'FYP-I two-candidate preview; full FYP-II',
    'Alternatives reuse the candidate and revision contracts. Missing candidates and unknown metrics remain visible.', r'''
|Residential designer|
start
:Choose confirmed requirements, modes, count and seed;\nFYP-I demo compares two candidates; full set in FYP-II;
|BuildGen|
:Authorize plan and requirements;
:Run selected bounded providers within total deadline;
if (Usable structurally valid candidates returned?) then (Yes)
  :Run common checks; remove duplicate geometry hashes;
  :Compute comparable metrics; unknown stays unknown;
  :Persist alternative set, candidates and members (E37);\nretain missing-candidate / provider failures;
else (No)
  :Show no usable result / unavailable / timeout;\nno head change;
  stop
endif
|Residential designer|
:Compare source, geometry, hard checks and metrics;
if (Choose candidate to adopt?) then (Yes)
  |BuildGen|
  if (Adoption gates and expected head match?) then (Yes)
    :Create revision through shared writer (E24);\nretain alternatives and old revisions;
  else (No)
    :Return 409 / 422; retain comparison;
  endif
else (No)
  :Keep comparison; do not change saved plan;
endif
stop
''')

add('A11', 'Calibrate and trace visual input', 'UC18', 'E41, E42, E18', 'Trace primarily FYP-II; manual geometry supported',
    'Image calibration is explicit. Automatic sketch interpretation is optional and is not part of this workflow.', r'''
|Residential designer|
start
:Open owned project;
if (Use reference image?) then (Yes)
  :Select permitted PNG / JPEG image;
  |BuildGen|
  if (Type and size valid?) then (Yes)
    :Store private trace asset (E41);
  else (No)
    :Reject upload with 413 / 415;
    stop
  endif
  |Residential designer|
  :Mark two distinct pixel points; enter known distance;
  if (Distance known and calibration valid?) then (Yes)
    :Review proposed scale; explicitly confirm;
    :Trace rooms, walls and openings;
    |BuildGen|
    :Convert to integer mm; preview 10 mm grid snap;\nattach asset and calibration provenance;
  else (No)
    :Retain image as background only;\nno measured trace import;
    stop
  endif
else (No)
  |Residential designer|
  :Draw structured geometry directly in metric units;
endif
|Residential designer|
:Review geometry and save draft;
|BuildGen|
:Use ordinary revision save checks (A04 / S03);\nreturn saved revision or preserve draft on error;
stop
''')

# Sequence diagrams show in-process module calls. API is the only HTTP boundary.
add('S01', 'Authenticate and open a project', 'UC01, UC02, UC04', 'E01-E03, E07-E09, E15', 'Planned session-based architecture',
    'Registration creates no logged-in session. Authenticated project mutations carry CSRF, Origin and an idempotency key.', r'''
actor "Residential designer" as U
boundary "React UI" as UI
control "FastAPI API" as API
control "Identity / project services" as S
database PostgreSQL as DB
opt New account
  U -> UI : Enter registration details
  UI -> API : E01 POST /auth/register
  API -> S : Validate and normalize account details
  S -> DB : Insert account, profile and receipt atomically
  DB --> S : Created / email conflict
  S --> API : User / error
  API --> UI : 201 User / 409 EMAIL_EXISTS / 422
end
U -> UI : Log in
UI -> API : E02 POST /auth/login
API -> S : Check limit and verify password
S -> DB : Read account and password hash
DB --> S : Account or missing
alt Invalid credentials / rate limit
  S --> API : Generic 401 / 429
  API --> UI : Display error; stop login flow
else Accepted
  S -> DB : Rotate session; store token hash
  DB --> S : Committed session
  S --> API : Session and CSRF token
  API --> UI : 200 + HttpOnly session cookie
  opt Browser reload
    UI -> API : E03 GET /auth/session
    API -> S : Restore valid session
    S -> DB : Read session and profile
    DB --> S : Session state
    S --> API : Session / expired
    API --> UI : 200 / 401; login required if expired
  end
  group With a valid session
    UI -> API : E08 GET /projects
    API -> S : List projects for session owner
    S -> DB : Select owned projects
    DB --> S : Project page
    S --> API : Project page
    API --> UI : 200 ProjectPage
    U -> UI : Create or open a project
    UI -> API : E07 POST /projects OR E09 GET /projects/{id}
    API -> S : Authorize and create / load
    S -> DB : Owner-scoped write / read
    DB --> S : Project / missing
    S --> API : Project / 404
    API --> UI : 201 / 200 Project OR 404
    opt Created project needs an empty plan
      UI -> API : E15 POST .../plans
      API -> S : Create owned plan
      S -> DB : Insert floor_plan with null head
      DB --> S : Plan
      S --> API : Plan
      API --> UI : 201 Plan
    end
  end
end
''')

add('S02', 'Requirements, generation and adoption', 'UC06, UC07', 'E12, E21, E24, E43', 'FYP-I generation + explicit retrieval fallback',
    'Adopt runs only after candidate creation succeeds. All stored candidates retain method and source; the revision writer alone changes head.', r'''
actor Designer as U
boundary "React UI" as UI
control "FastAPI API" as API
control "Requirements / generation" as G
control "Provider + validator" as P
control "Revision writer" as R
database PostgreSQL as DB
opt Interpret brief (proposal only)
  U -> UI : Enter natural-language brief
  UI -> API : E43 POST .../requirements/interpret
  API -> G : Interpret within deadline
  G -> P : Propose editable fields
  P --> G : Draft + unknowns / unavailable
  G --> API : Draft / error; no confirmed version
  API --> UI : 200 RequirementsDraft / 503 / 504
end
U -> UI : Review structured fields and confirm
UI -> API : E12 POST .../requirements + expected_previous_id
API -> G : Authorize; validate bounds and references
G -> DB : Lock project; compare latest; insert version + receipt
DB --> G : RequirementsVersion / conflict
G --> API : Confirmed version / error
API --> UI : 201 / 409 / 422
group Only after requirements confirmation succeeds
  U -> UI : Choose prompted generation or explicit retrieval
  loop Initial request; one retrieval fallback only if user selects it
    UI -> API : E21 POST .../candidates (requirements ID, mode, seed) + key
    API -> G : Load owned plan and confirmed requirements
    G -> DB : Read exact requirements and optional base
    DB --> G : Immutable inputs
    G -> P : Produce geometry within bounded deadline
    P -> P : Check schema and shared geometry rules
    alt No match / invalid / unavailable / timeout / busy
      P --> G : Controlled failure
      G --> API : 422 / 503 / 504 / 409; no head change
      API --> UI : Explain failed mode; no candidate
      alt Prompted generation unavailable or failed
        UI --> U : Offer labelled retrieval fallback
        opt User explicitly selects fallback
          U -> UI : Select retrieval mode for next E21 request
          UI -> UI : New mode / body uses a new idempotency key
        end
      else Retrieval failed
        UI --> U : No compatible plan / retrieval error; exit loop
      end
    else Structurally valid candidate
      P --> G : Geometry + checks + provenance
      G -> DB : Reauthorize; insert candidate + receipt
      DB --> G : Candidate; head unchanged
      G --> API : Candidate
      API --> UI : 201 Candidate; label actual method and checks
    end
  end
  opt Candidate exists and designer explicitly chooses Adopt
    U -> UI : Review source and checks; acknowledge permitted issues
    UI -> API : E24 POST .../candidates/{id}/adopt + expected head
    API -> R : Authorize; schema / acknowledgement gates
    R -> DB : Replay receipt, else lock head and compare
    alt Conflict / unusable candidate
      DB --> R : Current head / failed gate
      R --> API : 409 / 422
      API --> UI : Preserve candidate; review before retry
    else Accepted
      R -> DB : Insert immutable revision + move head + receipt; commit
      DB --> R : New revision
      R --> API : Revision
      API --> UI : 201; select revision; invalidate dependent panels
    end
  end
end
''')

add('S03', 'Save edits and reuse history safely', 'UC08, UC17', 'E18-E20, E44', 'Single immutable revision writer',
    'Receipt replay occurs before head comparison. A history copy keeps the current head as expected parent and records source lineage.', r'''
actor Designer as U
boundary "Editor + history UI" as UI
control "FastAPI API" as API
control "Revision service" as R
control "Geometry checks" as V
database PostgreSQL as DB
opt Browse and reuse history
  U -> UI : Select old revision
  UI -> API : E19 list; E20 read revision; E44 read results
  API -> R : Authorize nested IDs and load history
  R -> DB : Read immutable snapshots / result manifest
  DB --> R : Historical content
  R --> API : Revision and results
  API --> UI : 200; viewing does not move head
  U -> UI : Copy to draft; retain current head as expected parent
end
U -> UI : Apply 2D edit; undo / redo locally
ref over UI : S05 refresh unsaved 3D + provisional measurements
U -> UI : Save reviewed draft
UI -> API : E18 POST .../revisions (draft, expected head) + key
API -> R : Authorize owner, plan and referenced requirements
R -> DB : Begin; lock receipt scope; check successful receipt
alt Matching receipt exists
  DB --> R : Original successful response
  R --> API : Replay original Revision
  API --> UI : Original success; no duplicate revision
else New request
  R -> DB : Lock floor_plan; compare expected current head
  DB --> R : Locked current head
  alt Head differs / key reused with different body
    R --> API : 409 REVISION_CONFLICT / IDEMPOTENCY_CONFLICT
    API --> UI : Preserve draft; show current head
  else Head matches
    R -> V : Validate DTO, references, plot and requirements binding
    V --> R : Structural status + known geometry defects
    alt Invalid schema / references
      R --> API : 422 SCHEMA_INVALID
      API --> UI : Highlight errors; retain unsaved draft
    else Structurally valid
      R -> DB : Assign IDs / parent / sequence / hash; insert snapshot
      R -> DB : Move head; write receipt; COMMIT atomically
      DB --> R : Persisted Revision
      R --> API : Revision (may need geometric correction)
      API --> UI : 201; clear draft; invalidate derived panels
    end
  end
end
''')

add('S04', 'Validate, propose repair and adopt', 'UC09, UC10', 'E25, E27, E24', 'FYP-I one-case preview; full repair FYP-II',
    'Solver work occurs outside a long database transaction. Adoption rechecks base=head, requirements, original locks and all hard checks.', r'''
actor Designer as U
boundary "Validation / repair UI" as UI
control "FastAPI API" as API
control "Validation / repair service" as S
control "Validator + bounded CP-SAT" as V
control "Revision writer" as R
database PostgreSQL as DB
U -> UI : Validate selected saved revision
UI -> API : E25 POST .../revisions/{r}/validations
API -> S : Authorize and load exact snapshot
S -> DB : Read geometry and bound requirements
DB --> S : Immutable inputs
S -> V : Run common check registry
V --> S : Checks + pass / fail / unknown
S -> DB : Reauthorize; persist report + receipt
DB --> S : Validation report
S --> API : Report
API --> UI : 201; display element evidence
opt Designer requests repair
  U -> UI : Set locks, displacement and time limit
  UI -> API : E27 POST .../revisions/{r}/repairs
  API -> S : Load owned base revision and immutable requirements
  S -> V : Solve supported model within deadline; revalidate result
  V --> S : Outcome + diff; candidate only if usable
  S -> DB : Reauthorize; persist run and optional candidate + receipt
  DB --> S : Repair result; no head change
  S --> API : Repair / busy / unavailable
  API --> UI : 201 outcome OR 409 / 503
  alt Usable feasible / optimal candidate
    U -> UI : Review diff; explicitly accept
    UI -> API : E24 POST .../candidates/{c}/adopt + expected head
    API -> R : Authorize; replay receipt or begin adoption
    R -> DB : Lock plan; compare expected head AND repair base
    DB --> R : Locked head and candidate inputs
    alt Stale base / expected head mismatch
      R --> API : 409 REVISION_CONFLICT
      API --> UI : Recompute repair from current head
    else Same base and head
      R -> V : Recheck requirements, original locks and all hard checks
      V --> R : All pass / unusable
      alt All hard checks pass
        R -> DB : Insert revision; move head; receipt; COMMIT
        DB --> R : New immutable revision
        R --> API : Revision
        API --> UI : 201; select accepted revision
      else Candidate unusable
        R --> API : 422 CANDIDATE_UNUSABLE
        API --> UI : Keep original revision
      end
    end
  else No usable result / cancelled
    UI -> UI : Distinguish unsupported, infeasible_model, unknown,\nmodel_invalid or provider error; retain original
  end
end
''')

add('S05', 'Read synchronized 3D and measurements', 'UC11, UC12', 'E29, E30', 'FYP-I live previews + authoritative saved reads',
    'Local previews use the current draft; E29/E30 remain saved-revision reads. A late saved response cannot replace an active draft preview.', r'''
actor Designer as U
boundary "Editor / Three.js UI" as UI
control "Local draft preview adapter" as L
control "FastAPI API" as API
control "Derived-view service" as S
control "Pure geometry functions" as G
database PostgreSQL as DB
opt Applied 2D edit / undo / redo
  U -> UI : Change local draft geometry D
  UI -> L : Derive scene and provisional measurements from D
  L --> UI : Preview data / explicit unsupported state
  UI -> UI : Refresh 3D + measurements; label UNSAVED
  note over UI,L
    Local previews create no saved revision.
    Three.js converts mm to m once.
  end note
  opt User saves reviewed draft
    U -> UI : Save
    ref over UI,DB : S03 save transaction; errors retain unsaved state
    UI -> UI : On success select new saved revision R
  end
end
group Selected saved context R (after save or historical selection)
  U -> UI : Inspect saved revision R
  par Measurements requested
    UI -> API : E29 GET .../revisions/{R}/measurements
    API -> S : Authorize and load R
    S -> DB : Read owned immutable revision R
    DB --> S : Canonical geometry
    S -> G : Check measurability; derive measurements
    G --> S : Measurement / unsupported
    S --> API : Measurement / error
    API --> UI : 200 / 422 GEOMETRY_NOT_MEASURABLE
  else 3D requested
    UI -> API : E30 GET .../revisions/{R}/scene
    API -> S : Authorize and load R
    S -> DB : Read owned immutable revision R
    DB --> S : Canonical geometry
    S -> G : Check renderable envelope / walls / openings
    G --> S : Scene in mm / unsupported
    S --> API : Scene / error
    API --> UI : 200 / 422 GEOMETRY_NOT_RENDERABLE
  end
  alt Result matches active saved revision and no draft preview is active
    UI -> UI : Display canonical output; identify saved revision
    UI --> U : Saved label + output / explicit unsupported state
  else Selection changed or an unsaved draft is active
    UI -> UI : Cache historical response; do not replace current preview
  end
end
''')

add('S06', 'Export and download verified IFC', 'UC13', 'E31, E34', 'FYP-I basic preview; full IFC FYP-II',
    'The exporter uses the shared outer-envelope geometry. Verification precedes metadata publication and authorized download.', r'''
actor Designer as U
boundary "Export UI" as UI
control "FastAPI API" as API
control "IFC / artifact services" as S
control "IfcOpenShell adapter" as X
database PostgreSQL as DB
collections "Private artifact directory" as F
U -> UI : Export selected saved revision R
UI -> API : E31 POST .../revisions/{R}/exports/ifc + key
API -> S : Authorize; check receipt and exact revision
S -> DB : Read owned revision and requirements
DB --> S : Canonical inputs
S -> X : Check support; build IFC4 within deadline
opt Supported input and available exporter
  X -> F : Write private staged IFC
  X -> F : Re-open staged IFC
  F --> X : IFC bytes
  X -> X : Verify entities, dimensions / areas and units
end
X --> S : Verified manifest and staged path / controlled error
alt Unsupported / unavailable / timeout / verification failure
  S -> F : Remove unpublished staged bytes if present
  S --> API : No artifact published
  API --> UI : 422 / 503 / 504 / controlled verification error
else Export verified
  S -> F : Finalize server-generated private key
  S -> DB : Reauthorize; insert artifact metadata + receipt; COMMIT
  DB --> S : Artifact bound to R
  S --> API : Artifact metadata
  API --> UI : 201 Artifact + download_path
  U -> UI : Download IFC
  UI -> API : E34 GET /artifacts/{id}/content
  API -> S : Recheck artifact-to-project owner
  S -> DB : Read authorized artifact metadata
  DB --> S : Private key / missing or foreign
  S -> F : Open authorized file
  F --> S : Bytes / file missing
  S --> API : Stream / 404 / 503 ARTIFACT_MISSING
  API --> UI : Safe binary download / error
end
''')

add('S07', 'Calculate quantities and partial costs', 'UC14', 'E32, E33, E39', 'FYP-II quantities; reviewed rates optional',
    'The rate set is immutable. Reports preserve unpriced items, explicit specification assumptions and the selected revision.', r'''
actor Designer as U
boundary "Quantity UI" as UI
control "FastAPI API" as API
control "Quantity service" as Q
control "Geometry + decimal pricing" as G
database PostgreSQL as DB
opt Choose optional rate set
  UI -> API : E39 GET /rate-sets
  API -> Q : List immutable rate-set metadata
  Q -> DB : Read rate sets
  DB --> Q : Provenance and specifications
  Q --> API : RateSetPage
  API --> UI : 200; display assumptions
  U -> UI : Explicitly confirm compatible specification
end
U -> UI : Request report for saved revision R
UI -> API : E32 POST .../revisions/{R}/quantity-reports + key
API -> Q : Authorize exact revision and optional rate set
Q -> DB : Read immutable geometry + selected rates
DB --> Q : Geometry, rates and specification assumptions
Q -> G : Check measurable geometry; derive supported quantities
alt Unsupported geometry / rate unit or category mismatch
  G --> Q : Controlled failure
  Q --> API : 422 GEOMETRY_NOT_MEASURABLE / RATE_UNIT_MISMATCH
  API --> UI : Explain failure; no successful report
else Measurable and rate units valid
  G -> G : Match confirmed specifications; mark others unpriced
  G -> G : Decimal line pricing; round each line; partial PKR total
  G --> Q : Items + missing rates + assumptions + partial total
  Q -> DB : Reauthorize; insert report snapshot + receipt; COMMIT
  DB --> Q : Revision-bound QuantityReport
  Q --> API : Report
  API --> UI : 201; show only in matching revision panel
  UI --> U : Quantities, exclusions and partial cost status
  opt Reopen stored report
    UI -> API : E33 GET .../quantity-reports/{id}
    API -> Q : Authorize and read stored snapshot
    Q -> DB : Read report for owned revision
    DB --> Q : Original immutable report
    Q --> API : QuantityReport
    API --> UI : 200; historical rates remain unchanged
  end
end
''')

add('S08', 'Evaluate a versioned rule pack', 'UC15', 'E35, E36, E45', 'FYP-I sample preview; verified rules FYP-II',
    'UC15 now includes a separate sample-rule demo. Its hosting and API contract remain open; verified local assessment still requires reviewed packs.', r'''
actor Designer as U
boundary "Rule review UI" as UI
control "FastAPI API" as API
control "Compliance service" as C
control "Rule evaluator" as V
database PostgreSQL as DB
U -> UI : Select saved revision and assessment mode
alt Labelled FYP-I sample demo
  U -> UI : Review configurable sample threshold
  ref over UI,API : Evaluate sample predicate on selected geometry (hosting / API TBD)
  UI --> U : SAMPLE DEMO outcome / unknown + threshold
  note over UI,API
    Conceptual demo path from SRS UC15.
    Hosting, API / DTO and persistence are not specified.
    This frame assumes no new REST endpoint.
    Sample results are separate from local compliance.
  end note
else Verified local assessment (full FYP-II)
  UI -> API : E35 GET /rule-packs
  API -> C : List available versioned packs
  C -> DB : Read pack metadata
  DB --> C : Pack provenance and applicability
  C --> API : RulePackPage
  API --> UI : 200 available packs
  U -> UI : Select versioned pack
  UI -> API : E36 POST .../revisions/{R}/compliance-reports
  API -> C : Authorize revision; validate pack binding
  C -> DB : Read geometry, requirements and immutable pack
  DB --> C : Inputs and evidence
  C -> V : Evaluate verification and applicability
  loop Each rule
    alt Unverified pack / missing input / unresolved exception
      V -> V : Record unknown + reason
    else Outside reviewed applicability
      V -> V : Record not_applicable + reason
    else Applicable supported predicate
      V -> V : Evaluate geometry; record pass / fail + clause evidence
    end
  end
  V --> C : Outcomes and manual-review reasons
  C -> DB : Reauthorize; insert report with pack version + receipt
  DB --> C : Stored compliance report
  C --> API : Compliance
  API --> UI : 201 report (may contain unknowns)
  UI --> U : Revision-bound evidence; concept review only
end
note over API,C
Invalid pack binding returns 422 RULE_PACK_MISMATCH.
Missing verification is not a legal pass.
end note
''')

add('S09', 'Compare alternatives and choose a candidate', 'UC16', 'E37, E38, E24', 'FYP-I two-candidate preview; full FYP-II',
    'All candidates use the existing provider, validator and adoption path. The set may contain fewer candidates than requested.', r'''
actor Designer as U
boundary "Alternatives UI" as UI
control "FastAPI API" as API
control "Alternatives service" as A
control "Providers + validator" as P
control "Revision writer" as R
database PostgreSQL as DB
U -> UI : Select requirements, modes, count and seed
note over UI,A : FYP-I demo compares two candidates; full feature in FYP-II
UI -> API : E37 POST .../alternatives + key
API -> A : Authorize plan and requirements
A -> DB : Read exact requirements and optional base
DB --> A : Immutable inputs
loop Selected providers within one total deadline
  A -> P : Produce candidate; check schema and geometry
  P --> A : Candidate / controlled failure
end
A -> A : Deduplicate geometry; compare common metrics; retain unknowns
alt Usable candidate set
  A -> DB : Reauthorize; insert set, candidates, members + receipt
  DB --> A : AlternativeSet with metrics and missing-result reasons
  A --> API : AlternativeSet
  API --> UI : 201; head unchanged
  U -> UI : Compare source, checks and metrics
  opt Designer explicitly selects Adopt
    UI -> API : E24 POST .../candidates/{id}/adopt + expected head
    API -> R : Apply shared schema / acknowledgement gates
    R -> DB : Replay receipt else lock and compare head
    alt Conflict / unusable
      R --> API : 409 / 422
      API --> UI : Retain comparison; require review
    else Accepted
      R -> DB : Insert revision + move head + receipt; COMMIT
      DB --> R : New revision
      R --> API : Revision
      API --> UI : 201; select adopted revision
    end
  end
else No usable result / provider unavailable / deadline
  A --> API : Controlled failure; no head change
  API --> UI : Failure details / 503 / 504
end
''')

add('S10', 'Calibrate an image and save traced geometry', 'UC18', 'E41, E42, E18', 'Private trace input; ordinary revision save',
    'Tracing is a deliberate user action. The backend checks submitted calibration metadata and geometry references before saving.', r'''
actor Designer as U
boundary "Trace canvas UI" as UI
control "FastAPI API" as API
control "Trace asset service" as T
control "Revision writer" as R
database PostgreSQL as DB
collections "Private artifact directory" as F
U -> UI : Select permitted PNG / JPEG
UI -> API : E41 POST .../trace-assets (multipart) + key
API -> T : Authorize; validate type and size
alt Invalid / too large
  T --> API : 415 / 413
  API --> UI : Reject upload; correct input
else Accepted asset
  T -> F : Store private image under server-generated key
  T -> DB : Insert trace_asset metadata + receipt
  DB --> T : TraceAsset
  T --> API : TraceAsset
  API --> UI : 201 asset ID
  UI -> API : E42 GET .../trace-assets/{id}/content
  API -> T : Resolve owner-scoped asset
  T -> F : Read authorized image
  F --> T : Bytes
  T --> API : Image stream
  API --> UI : 200 private image
  U -> UI : Mark two points; supply known distance
  alt Distinct points and valid known distance
    UI -> UI : Calculate proposed scale
    U -> UI : Confirm scale; trace rooms, walls and openings
    UI -> UI : Convert pixels to mm; preview 10 mm snap
    U -> UI : Review and Save
    UI -> API : E18 POST .../revisions (traced geometry, calibration, expected head)
    API -> R : Verify owner, asset, calibration and schema
    ref over R,DB : S03 shared immutable revision transaction
    R --> API : Revision / 409 conflict / 422 invalid
    API --> UI : 201 clears draft; error preserves draft
  else Missing distance / degenerate points / no confirmation
    UI --> U : Background image only; no measured trace import
  end
end
''')


SKIN = '''skinparam backgroundColor white
skinparam defaultFontName Arial
skinparam defaultFontSize 15
skinparam shadowing false
skinparam roundcorner 9
skinparam ArrowColor #263C50
skinparam ArrowThickness 1.2
skinparam activity {
  BackgroundColor #F2F6FA
  BorderColor #263C50
  FontColor #14283A
  DiamondBackgroundColor #FFF4D6
  DiamondBorderColor #6E5724
  StartColor #263C50
  EndColor #263C50
}
skinparam sequence {
  ParticipantBackgroundColor #F2F6FA
  ParticipantBorderColor #263C50
  LifeLineBorderColor #718398
  GroupBackgroundColor #F8FAFC
  GroupBorderColor #718398
  GroupHeaderFontSize 13
  MessageAlign center
}
skinparam NoteBackgroundColor #FFF8E4
skinparam NoteBorderColor #8E783D
skinparam maxMessageSize 260
hide footbox
'''


def write_sources():
    for d in DIAGRAMS:
        name = f"{d['id']}-{d['title'].lower().replace(',', '').replace(' / ', '-').replace(' ', '-')}"
        d['stem'] = name
        source = f"@startuml {name}\n{SKIN}\ntitle {d['id']}  {d['title']}\ncaption Planned design: {d['scope']}\n\n{d['body']}\n\n@enduml\n"
        (ROOT / 'sources' / f'{name}.puml').write_text(source, encoding='utf-8')
    (ROOT / 'diagram-manifest.json').write_text(json.dumps([
        {k: v for k, v in d.items() if k != 'body'} for d in DIAGRAMS
    ], indent=2), encoding='utf-8')


def render():
    jar = ROOT / '_build' / 'plantuml.jar'
    env = dict(os.environ, PLANTUML_LIMIT_SIZE='16000')
    sources = [str(ROOT / 'sources' / (d['stem'] + '.puml')) for d in DIAGRAMS]
    for fmt in ['svg', 'png']:
        cmd = ['java', '-Djava.awt.headless=true', '-jar', str(jar),
               '-charset', 'UTF-8', '-failfast2', '-t' + fmt,
               '-o', str(ROOT / fmt)]
        if fmt == 'png':
            cmd += ['-Sdpi=180']
        p = subprocess.run(cmd + sources, env=env, capture_output=True, text=True)
        if p.returncode:
            raise RuntimeError(p.stdout + p.stderr)
        print(f'Rendered {len(sources)} {fmt.upper()} files', flush=True)
    for d in DIAGRAMS:
        svg = (ROOT / 'svg' / (d['stem'] + '.svg')).read_text(encoding='utf-8')
        if 'Syntax Error' in svg or 'An error has occurred' in svg:
            raise RuntimeError('PlantUML error in ' + d['id'])


SOURCES = [
    'SRS.docx (updated copy), Sections 2-5 and use cases UC01-UC18; current behavior and preview scope.',
    'FYP Project Proposal.docx, Sections 5-6, 9 and 11-12; methodology, full scope and stack. Schedule differences are recorded in UPDATE_REVIEW.md.',
    'Document_B_Final_Implementation_Blueprint.md, Sections 2, 6-7 and tickets T19-T20, T47-T48.',
    'Document_C_Technical_Contract_Reference.md, C1-C2, C4-C5 and C7; retained technical contracts where consistent with updated SRS.',
    'use-cases.puml and Source_Audit.md, use-case identifiers and source precedence.',
    'guide for Activity and Sequence Diagram.docx (user-supplied): selection guidance only; e-commerce examples are not project requirements.',
]


def make_pdf():
    from reportlab.pdfgen import canvas
    from reportlab.lib.utils import ImageReader
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A3, landscape
    from reportlab.platypus import Paragraph, Table, TableStyle
    from reportlab.lib.styles import ParagraphStyle
    from PIL import Image

    pdf = ROOT / 'BuildGen_Activity_and_Sequence_Diagrams.pdf'
    c = canvas.Canvas(str(pdf), pagesize=landscape(A3), pageCompression=1)
    c.setTitle('BuildGen Activity and Sequence Diagrams')
    c.setAuthor('BuildGen project documentation')
    navy, muted = HexColor('#14283A'), HexColor('#526579')
    W, H = landscape(A3)
    def footer(page):
        c.setStrokeColor(HexColor('#D5DFE8')); c.line(38, 32, W - 38, 32)
        c.setFont('Helvetica', 9); c.setFillColor(muted)
        c.drawString(38, 18, 'BuildGen | Documented target design | 4 December 2026')
        c.drawRightString(W - 38, 18, str(page))
    style = ParagraphStyle('body', fontName='Helvetica', fontSize=12, leading=18, textColor=navy)
    def para(text, x, y, width, sty=style):
        p = Paragraph(text, sty); _, h = p.wrap(width, 1000); p.drawOn(c, x, y-h)
        return y-h

    c.setFillColor(navy); c.setFont('Helvetica-Bold', 30)
    c.drawString(48, H-70, 'BuildGen')
    c.setFont('Helvetica', 24); c.drawString(48, H-106, 'Activity and sequence diagrams')
    y = para('21 UML diagrams covering the residential design lifecycle and all 18 documented use cases. '
             'Activity diagrams show decisions and responsibilities. Sequence diagrams show messages across '
             'the browser, API, in-process modules, database and private artifact storage.', 48, H-145, W-96)
    y = para('<b>Scope.</b> Updated against SRS.docx and FYP Project Proposal.docx on 4 December 2026. These diagrams describe the planned full system, including FYP-I previews '
             'and FYP-II completion. They do not assert that these features are implemented. The current web '
             'application uses Next.js and Supabase; the specification describes React, FastAPI and PostgreSQL. '
             'This collection follows the specification rather than mixing the two architectures.', 48, y-22, W-96)
    y = para('<b>Reading conventions.</b> Filled circles mark activity start; bullseyes mark completion. '
             'Rounded boxes are actions; diamonds are guarded decisions; swimlanes assign responsibility. '
             'Sequence time runs downward. Solid arrows are calls, dashed arrows are responses; alt, opt, loop, '
             'par and ref frames show branching, optional work, repetition, independent requests and reuse. '
             'Participants inside the backend are modules in one process, not network services.', 48, y-22, W-96)
    y = para('<b>Shared contracts.</b> Protected calls authorize the session owner and every nested resource. '
             'Authenticated mutations require CSRF and allowed Origin. Creation requests use idempotency keys; '
             'successful replay precedes version comparison. Database writes shown as a single message include '
             'the short transaction and receipt unless expanded. Long pure computation is outside write transactions. '
             'Only the revision writer inserts geometry revisions and moves the plan head. Derived results always '
             'name a saved revision; local draft previews remain visibly unsaved. Unknown never means pass. Sample-rule demo results are separate from local compliance. Detailed HTTP paths are abbreviated after /api/v1.',
             48, y-22, W-96)
    y = para('<b>Diagram selection.</b> The attached guide recommends diagrams for complex or central use cases. '
             'Simple profile edits, project renaming and logout therefore reuse the shared access/CRUD behavior; '
             'project deletion is shown in A02. UC03 has no standalone diagram. See the coverage page for all IDs.',
             48, y-22, W-96)
    y = para('<b>Source basis</b>', 48, y-22, W-96)
    for i, s in enumerate(SOURCES, 1):
        y = para(f'{i}. {html.escape(s)}', 48, y-5, W-96)
    footer(1); c.showPage()

    c.setFillColor(navy); c.setFont('Helvetica-Bold', 22)
    c.drawString(38, H-48, 'Diagram index and use-case coverage')
    small = ParagraphStyle('small', fontName='Helvetica', fontSize=10, leading=13, textColor=navy)
    rows = [[Paragraph(x, small) for x in ['ID', 'Diagram', 'Use cases', 'Scope', 'Page']]]
    for i,d in enumerate(DIAGRAMS, 3):
        rows.append([Paragraph(html.escape(str(x)), small) for x in
                    [d['id'], d['title'], d['ucs'], d['scope'], i]])
    table = Table(rows, colWidths=[45, 365, 155, 450, 60], rowHeights=None)
    table.setStyle(TableStyle([
        ('BACKGROUND',(0,0),(-1,0),HexColor('#E6EDF4')),
        ('ROWBACKGROUNDS',(0,1),(-1,-1),[HexColor('#FFFFFF'),HexColor('#F7F9FB')]),
        ('GRID',(0,0),(-1,-1),0.4,HexColor('#D5DFE8')),
        ('VALIGN',(0,0),(-1,-1),'TOP'),
        ('LEFTPADDING',(0,0),(-1,-1),8),('RIGHTPADDING',(0,0),(-1,-1),8),
        ('TOPPADDING',(0,0),(-1,-1),6),('BOTTOMPADDING',(0,0),(-1,-1),6),
    ]))
    _, th = table.wrap(W-76,H-100); table.drawOn(c,38,H-76-th)
    para('UC03 (manage own profile) uses the authenticated read/update pattern of S01 with E05/E06. '
         'UC02 logout uses E04 to revoke the session, clear its cookie and clear user-specific frontend caches. '
         'UC04 rename uses E10 with a project-version comparison; UC05 delete uses E11 with confirmation and If-Match. '
         'These supporting actions do not need separate sequence diagrams under the supplied guide.',
         38,H-95-th,W-76,small)
    footer(2); c.showPage()

    dimensions = []
    for page,d in enumerate(DIAGRAMS,3):
        path = ROOT / 'png' / (d['stem']+'.png')
        with Image.open(path) as im:
            iw,ih = im.size
        # Use large pages only when the diagram needs them to keep labels legible.
        # Scale at 0.72 points per PlantUML logical pixel (180/96 pixel ratio).
        logical_w,logical_h = iw/1.875,ih/1.875
        scale = max(0.64, min(0.9, 1060/logical_w))
        page_w = max(842, logical_w*scale + 76)
        page_h = max(595, logical_h*scale + 166)
        c.setPageSize((page_w,page_h))
        c.setFillColor(navy); c.setFont('Helvetica-Bold',18)
        c.drawString(38,page_h-36,f"{d['id']}  {d['title']}")
        c.setFont('Helvetica',10); c.setFillColor(muted)
        c.drawString(38,page_h-55,f"{d['ucs']}    |    {d['endpoints']}    |    {d['scope']}")
        cap = Paragraph(html.escape(d['caption']), ParagraphStyle('cap',parent=style,fontSize=10,leading=14))
        _,ch = cap.wrap(page_w-76,100)
        cap.drawOn(c,38,page_h-70-ch)
        draw_w,draw_h = logical_w*scale,logical_h*scale
        c.drawImage(ImageReader(str(path)),(page_w-draw_w)/2,48,
                    width=draw_w,height=draw_h,mask='auto')
        c.setStrokeColor(HexColor('#D5DFE8')); c.line(38,31,page_w-38,31)
        c.setFont('Helvetica',9); c.setFillColor(muted)
        c.drawString(38,18,'BuildGen | Planned behavior | Editable source: '+d['stem']+'.puml')
        c.drawRightString(page_w-38,18,str(page))
        c.bookmarkPage(d['id']); c.addOutlineEntry(d['id']+' '+d['title'],d['id'])
        c.showPage()
        dimensions.append(dict(id=d['id'],page=page,width_pt=page_w,height_pt=page_h))
    c.save()
    (ROOT/'_build'/'page-dimensions.json').write_text(json.dumps(dimensions,indent=2))
    print(f'Created PDF: {pdf.name}',flush=True)


def make_separate_pdfs():
    """Extract diagram-only collections, retaining page size and restarting numbering."""
    from io import BytesIO
    from pypdf import PdfReader, PdfWriter
    from reportlab.pdfgen import canvas
    from reportlab.lib.colors import HexColor

    combined = PdfReader(ROOT / 'BuildGen_Activity_and_Sequence_Diagrams.pdf')
    for prefix, kind in [('A', 'Activity'), ('S', 'Sequence')]:
        writer = PdfWriter()
        selected = [(i + 2, d) for i, d in enumerate(DIAGRAMS)
                    if d['id'].startswith(prefix)]
        for number, (source_page, d) in enumerate(selected, 1):
            page = combined.pages[source_page]
            width, height = float(page.mediabox.width), float(page.mediabox.height)
            overlay = BytesIO()
            c = canvas.Canvas(overlay, pagesize=(width, height))
            c.setFillColor(HexColor('#FFFFFF'))
            c.rect(width - 78, 11, 47, 16, fill=1, stroke=0)
            c.setFillColor(HexColor('#526579'))
            c.setFont('Helvetica', 9)
            c.drawRightString(width - 38, 18, str(number))
            c.save()
            overlay.seek(0)
            page.merge_page(PdfReader(overlay).pages[0])
            writer.add_page(page)
            writer.add_outline_item(d['id'] + ' ' + d['title'], number - 1)
        writer.add_metadata({'/Title': f'BuildGen {kind} Diagrams',
                             '/Author': 'BuildGen project documentation',
                             '/Subject': f'All {len(selected)} {kind.lower()} diagrams; updated SRS and proposal baseline'})
        output = ROOT / f'BuildGen_{kind}_Diagrams.pdf'
        with output.open('wb') as stream:
            writer.write(stream)
        check = PdfReader(output)
        assert len(check.pages) == len(selected)
        for i, (_, d) in enumerate(selected):
            assert d['id'] in check.pages[i].extract_text()
        print(f'Created {output.name}: {len(selected)} diagrams', flush=True)


def make_index():
    cards=[]
    for d in DIAGRAMS:
        stem=html.escape(d['stem']); id=d['id']
        cards.append(f'''<article id="{id}" data-kind="{id[0]}">
<h2>{id} {html.escape(d['title'])}</h2>
<p class="meta">{d['ucs']} &middot; {html.escape(d['scope'])} &middot; {d['endpoints']}</p>
<p>{html.escape(d['caption'])}</p>
<p class="links"><a href="svg/{stem}.svg">Open SVG</a><a href="png/{stem}.png">PNG</a><a href="sources/{stem}.puml" download>Editable PlantUML</a></p>
<a href="svg/{stem}.svg"><img loading="lazy" src="svg/{stem}.svg" alt="{id}: {html.escape(d['title'])}"></a></article>''')
    nav=''.join(f'<a href="#{d["id"]}">{d["id"]} {html.escape(d["title"])}</a>' for d in DIAGRAMS)
    template='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>BuildGen activity and sequence diagrams</title><style>
:root{font-family:Arial,sans-serif;color:#14283a;background:#edf2f6}body{margin:0}header,main{max-width:1440px;margin:auto;padding:32px}
header{padding-bottom:0}h1{font-size:32px;margin:0 0 12px}p{line-height:1.55}a{color:#1c5485}nav{display:flex;flex-wrap:wrap;gap:8px;margin:22px 0}
nav a,.links a{background:#e6edf4;border-radius:5px;padding:8px 12px;text-decoration:none;font-size:13px}.links{display:flex;gap:10px}
article{background:white;padding:26px;margin-bottom:26px;border:1px solid #d1dce5;border-radius:8px;scroll-margin-top:18px}
h2{font-size:22px;margin:0 0 10px}.meta{font-size:13px;color:#526579}article img{display:block;max-width:100%;height:auto;margin:24px auto 4px}
button{font:inherit;border:1px solid #a9bac9;border-radius:5px;background:white;padding:9px 16px;cursor:pointer;margin-right:8px}
button[aria-pressed=true]{color:white;background:#263c50} .note{background:white;border-left:4px solid #526579;padding:12px 18px}
@media print{header nav,button,.links{display:none}body{background:white}article{break-before:page;border:0;padding:0}main{padding:0}article img{max-height:90vh}}
</style><header><h1>BuildGen activity and sequence diagrams</h1>
<p>11 activity diagrams and 10 sequence diagrams. Revised against the updated SRS and proposal on 4 December 2026.</p>
<p class="note"><b>Documented target design.</b> Features are planned; FYP-I core / previews and FYP-II completion are labelled. The specifications use React / FastAPI / PostgreSQL.
The current Next.js / Supabase UI is a different implementation baseline. Modules shown inside the backend are in-process calls.</p>
<p><a href="BuildGen_Activity_and_Sequence_Diagrams.pdf">Download the complete PDF</a> &middot; <a href="README.md">Coverage, sources and editing notes</a> &middot; <a href="UPDATE_REVIEW.md">SRS and proposal update review</a></p>
<p><a href="BuildGen_Activity_Diagrams.pdf">Activity diagrams PDF</a> &middot; <a href="BuildGen_Sequence_Diagrams.pdf">Sequence diagrams PDF</a></p>
<p><a href="BuildGen_Activity_Diagrams.docx">Activity diagrams Word file</a> &middot; <a href="BuildGen_Sequence_Diagrams.docx">Sequence diagrams Word file</a></p>
<button aria-pressed="true" data-filter="all">All diagrams</button><button aria-pressed="false" data-filter="A">Activity</button><button aria-pressed="false" data-filter="S">Sequence</button>
<nav>__NAV__</nav></header><main>__CARDS__</main><script>
document.querySelectorAll('button').forEach(b=>b.onclick=()=>{document.querySelectorAll('button').forEach(x=>x.setAttribute('aria-pressed',String(x===b)));document.querySelectorAll('article').forEach(a=>a.hidden=b.dataset.filter!=='all'&&a.dataset.kind!==b.dataset.filter);});
</script></html>'''
    (ROOT/'index.html').write_text(template.replace('__NAV__',nav).replace('__CARDS__','\n'.join(cards)),encoding='utf-8')


if __name__ == '__main__':
    for path in ['sources','svg','png','_build']:
        (ROOT/path).mkdir(exist_ok=True)
    write_sources()
    render()
    make_pdf()
    make_separate_pdfs()
    make_index()
