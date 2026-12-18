## Modeling step: sees the PRD only. Domain model (classes, attributes, associations) as JSON.
MODELING_PROMPT = """Read the Product Requirements Document (PRD) below and build a domain model of it. Include:
1. Classes: name, and attributes with types.
2. Associations between classes: name, the two classes, and the multiplicity at each end.

Answer with a single JSON object in the following format, and nothing else:
{
  "classes": [
    {"name": "ClassName", "attributes": [{"name": "attributeName", "type": "type"}]}
  ],
  "associations": [
    {"name": "associationName", "source": "ClassName", "target": "ClassName",
     "source_multiplicity": "1", "target_multiplicity": "0..*"}
  ]
}

<PRD>
%s
</PRD>
"""

## Code generation step: PRD (+ domain model) + interface.
## %(packages)s: STDLIB_ONLY, or STDLIB_PLUS %% the task's allowed third-party packages (config BENCHMARKS "packages")
## %(modeling)s: "" (direct) or MODELING_SECTION (modeling)
CODEGEN_PROMPT = """Write the source code files of the Python program described in the Product Requirements Document (PRD) below.

Requirements:
- Python 3.10, %(packages)s.
- Put every file under src/.
- Implement every functional requirement in the PRD.
- Do not write test files.
- Follow the Interface section exactly for module paths, class and function names, signatures, and return values.
- Do not ask questions. Complete the whole program in this response.

Output each file in the following format, one block per file:
<file path="src/path/to/file.py">
file content
</file>

<PRD>
%(prd)s
</PRD>
%(modeling)s
<Interface>
%(interface)s
</Interface>
"""

STDLIB_ONLY = "standard library only"
STDLIB_PLUS = "standard library plus only these third-party packages: %s"

MODELING_SECTION = """
The following domain model was derived from the PRD. Use it as a reference for the structure of the project.
<DomainModel>
%s
</DomainModel>
"""

## Repair step (feedback level 1, 2, 3): user turn after each scored round. %s: FEEDBACK_L1, _L2 or _L3
REPAIR_PROMPT = """The program was run against hidden unit tests.
%s
You will not get more information about the tests than this. Do not ask questions.
Decide on the most likely cause and fix the program in this response.
Output only the files you change, each with its complete content, in the same <file path="src/..."> format. Files you do not output are kept as they are.
"""

## Level 1: how many items passed
FEEDBACK_L1 = "%d of %d test items passed."

## Level 2: level 1 + the titles of the failed items (no ids: they are not PRD section numbers)
FEEDBACK_L2 = """%d of %d test items passed.
Failed test items:
%s"""

## Level 3: level 2 + KG evidence (provenance/loop.py). Same failed item titles as level 2, then the
## trace from each failed item to the code its tests executed and the PRD statements that code links to.
## No metric ids, pytest node names or failure messages, so level 3 adds only the KG evidence.
## Wording agreed 2026-12-16. Changing it changes the prompt of the batch: commit and use a new outdir.
FEEDBACK_L3 = FEEDBACK_L2 + """

Trace from each failed item to the PRD, derived automatically from the code its tests executed
(it links by shared words and may be incomplete or wrong):
%s"""

## Level 3 when the trace could not be computed for a round (recorded in rounds/NN/kg/meta.json)
KG_UNAVAILABLE = "(not available for this round)"

## Repair step with the clarification channel (--clarify). DRAFT wording (clarify-draft-v1), not yet agreed.
## Differs from REPAIR_PROMPT only by the clarification paragraph; "Do not ask questions." is removed.
REPAIR_PROMPT_CLARIFY = """The program was run against hidden unit tests.
%s
You will not get more information about the tests than this.
If you conclude that a failure comes from the PRD itself (a missing, contradictory, or ambiguous requirement) rather than from your code, you may ask the product owner about that requirement instead of guessing:
<clarify section="2.3">your question about the requirement</clarify>
Use the PRD section number. One question per round is answered, together with the next test results. You may change files in the same response.
Otherwise, decide on the most likely cause and fix the program in this response.
Output only the files you change, each with its complete content, in the same <file path="src/..."> format. Files you do not output are kept as they are.
"""

## Oracle location (--oracle-loc, with feedback 2). DRAFT wording (oracle-loc-draft-v1), not yet agreed.
## Names, for each failed item that a defect edit targets, where in the PRD the defect is, without the intended
## requirement. A modified requirement is quoted as it stands in the PRD; a deleted one gives only its section.
ORACLE_LOC_HEADER = "The product owner marked the PRD requirements that may be defective for these failed items (location only, the intended requirement is not given):"
ORACLE_LOC_ITEM = '- %s: §%s "%s"'
ORACLE_LOC_SECTION = "- %s: somewhere in §%s"
