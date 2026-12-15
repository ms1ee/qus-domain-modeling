"""Restrict a new PRD revision to source files supported by its parent KG."""
from collections import defaultdict
from pathlib import Path
import shutil

from artifacts import ArtifactIntegrityError, ResponseFormatError, snapshot_hashes, source_digest


def build_plan(edits, diagnostic, structure, protected):
    """Only test-free symbol references reach generation. One conflict edge can anchor a partner."""
    if diagnostic.source_hash != structure.source_hash:
        raise ArtifactIntegrityError('KG and regeneration source disagree')
    links=defaultdict(set)
    for path in diagnostic.paths:
        links[path['requirement_id']].add(path['symbol_id'])
    neighbors=defaultdict(set)
    for edge in diagnostic.conflict_evidence:
        if edge.get('hop')==1:
            a,b=edge['requirement_id'],edge['other_requirement_id']
            neighbors[a].add(b)
            neighbors[b].add(a)

    def file_for(sid):
        symbol=structure.symbols.get(sid)
        if symbol and symbol['path'].endswith('.py'):
            path='src/'+symbol['path']
            if path not in protected:
                return path

    selected, files, changes, unmapped=set(),set(),[],[]
    for edit in edits:
        rid=edit['target_id']
        anchors=[rid]
        if not links.get(rid) and rid in diagnostic.conflict_partners:
            anchors=sorted(neighbors[rid].intersection(diagnostic.selected))
        routes=[]
        for anchor in anchors:
            for sid in sorted(links.get(anchor,())):
                file=file_for(sid)
                if file:
                    files.add(file)
                    selected.add(sid)
                    routes.append({'requirement_id':anchor,'symbol':sid,'file':file})
        if not routes:
            unmapped.append(rid)
        changes.append({'target_id':rid,'op':edit['op'],'new_text':edit['new_text'],'links':routes})
    related={file_for(other) for a,b in structure.calls for sid,other in ((a,b),(b,a))
             if sid in selected and file_for(other)}
    return {'files':sorted(files),'changes':changes,'dependencies':sorted(related-files),
            'unmapped':unmapped,'parent_source_hash':structure.source_hash}


def copy_parent(regeneration, destination):
    source=Path(regeneration['parent_src'])
    plan=regeneration['plan']
    before=snapshot_hashes(source)
    if (not plan['files'] or plan['unmapped'] or source_digest(before)!=plan['parent_source_hash']
            or not set(plan['files']) <= {'src/'+p for p in before}):
        raise ArtifactIntegrityError('Unverified parent source or regeneration scope')
    shutil.copytree(source,destination,ignore=shutil.ignore_patterns('__pycache__','.pytest_cache'))
    if snapshot_hashes(destination)!=before:
        raise ArtifactIntegrityError('Parent source changed during copy')


def check_changes(plan, changes):
    if changes['deletes'] or set(changes['updates'])!=set(plan['files']):
        raise ResponseFormatError('Return one complete file block for each permitted file only. '
                                  'No additions or deletions. Required: '+', '.join(plan['files']))


def check_preserved(plan, parent, current, protected):
    """Verify the entire file set and all read-only bytes when reopening a result."""
    allowed=set(plan['files'])
    if (not allowed or plan['unmapped'] or source_digest(parent)!=plan['parent_source_hash']
            or parent.keys()!=current.keys() or allowed.intersection(protected)
            or not allowed <= {'src/'+p for p in parent if p.endswith('.py')}
            or any(parent[p]!=current[p] for p in parent if 'src/'+p not in allowed)):
        raise ArtifactIntegrityError('Regenerated source violates its recorded scope')
