"""Canonical JSON-only GoalState v1 snapshot.

This module defines state shape only. It does not persist, dispatch or mutate
runtime jobs. Global mutations belong to core_state_reducer.
"""
from __future__ import annotations

import copy
import json
import re

SCHEMA = 'goal_state.v1'
STATES = frozenset({'pending', 'running', 'waiting', 'paused', 'failed', 'done', 'cancelled'})
EXECUTION_MODES = frozenset({'fast', 'agent', 'durable'})
# `authority` marks, per GOALSTATE_CANONICAL_AUTHORITY_RFC_V1.md Karar 2, whether
# this job's lifecycle write authority is the legacy JSON journal ('legacy') or
# this canonical GoalState record itself ('canonical'). It is OPTIONAL and
# additive-only: a snapshot persisted before this field existed has no
# 'authority' key and is treated as 'legacy' by authority() below. This keeps
# the required-field schema check exact for every pre-existing snapshot.
AUTHORITY_VALUES = frozenset({'legacy', 'canonical'})
_OPTIONAL = frozenset({'authority', 'goal_intent', 'goal_plan'})
_TERMINAL = frozenset({'done', 'cancelled'})
_OWNER = re.compile(r'[\w-]{1,100}\Z')
_JOB_ID = re.compile(r'[a-zA-Z0-9_.-]{1,100}\Z')


def _json_only(value, message='GoalState JSON uyumlu değil.'):
    try:
        json.dumps(value, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError):
        raise ValueError(message) from None


def validate_goal_intent(intent):
    """Validate user intent only; executor plans and results do not belong here."""
    if not isinstance(intent, dict) or set(intent) != {'revision', 'additions', 'priority'}:
        raise ValueError('GoalState goal_intent şeması geçersiz.')
    def valid_text(value):
        return isinstance(value, str) and bool(value.strip()) and value == value.strip() and len(value) <= 2000
    if intent['revision'] is not None and not valid_text(intent['revision']):
        raise ValueError('GoalState revision geçersiz.')
    if not isinstance(intent['additions'], list) or any(not valid_text(v) for v in intent['additions']):
        raise ValueError('GoalState additions geçersiz.')
    priority = intent['priority']
    if not isinstance(priority, int) or isinstance(priority, bool) or priority < 0:
        raise ValueError('GoalState priority geçersiz.')
    return copy.deepcopy(intent)


def intent_history(state):
    """Read ordered Core-accepted user edits, separate from worker evidence.

    The aggregate intent remains compatible with older snapshots. New edits
    also retain their order: an addition before a revision is different from
    an addition after it. This view neither mutates nor grants execution.
    """
    appends = [row for row in state['audit'] if row['op'] == 'append_evidence']
    if len(appends) != len(state['evidence']):
        raise ValueError('Goal intent history evidence/audit mismatch.')
    history = []
    for audit, evidence in zip(appends, state['evidence']):
        if not isinstance(evidence, dict) or evidence.get('kind') != 'goal_intent_change':
            continue
        version = evidence.get('intent_version')
        if (audit['reason_code'] != 'USER_GOAL_INTENT_RECORDED'
                or type(version) is not int or audit['version'] != version + 1
                or not any(row['version'] == version and row['op'] == 'mutate_goal_intent'
                           and row['reason_code'] == 'USER_GOAL_INTENT' for row in state['audit'])
                or evidence.get('operation') not in ('revise', 'add_task')
                or not isinstance(evidence.get('text'), str) or not evidence['text'].strip()):
            raise ValueError('Goal intent history lacks Core acceptance.')
        history.append(copy.deepcopy(evidence))
    return history


def validate_goal_plan(plan):
    """Bounded canonical plan proposal, not execution state or worker authority."""
    if not isinstance(plan, dict) or set(plan) != {'plan_version', 'nodes'}:
        raise ValueError('GoalState goal_plan şeması geçersiz.')
    version = plan['plan_version']
    if type(version) is not int or version < 1:
        raise ValueError('GoalState plan_version geçersiz.')
    nodes = plan['nodes']
    if not isinstance(nodes, list) or not 1 <= len(nodes) <= 8:
        raise ValueError('GoalState plan node sayısı geçersiz.')
    seen = set()
    for node in nodes:
        # OFFICE_V42_PIN: additive, JSON-only, included in node digest.
        if not isinstance(node, dict) or set(node)-{'specialist'} != {
            'id', 'depends_on', 'capability_id', 'input', 'expected_output', 'acceptance',
        }:
            raise ValueError('GoalState plan node şeması geçersiz.')
        node_id = node['id']
        if not isinstance(node_id, str) or not _JOB_ID.fullmatch(node_id) or node_id in seen:
            raise ValueError('GoalState plan node kimliği geçersiz.')
        deps = node['depends_on']
        if (not isinstance(deps, list)
                or any(not isinstance(dep, str) for dep in deps)
                or len(deps) != len(set(deps))
                or any(dep not in seen for dep in deps)):
            raise ValueError('GoalState plan bağımlılığı geçersiz.')
        for field in ('capability_id', 'expected_output', 'acceptance'):
            value = node[field]
            if not isinstance(value, str) or not value.strip() or len(value) > 2000:
                raise ValueError('GoalState plan alanı geçersiz.')
        if not isinstance(node['input'], dict):
            raise ValueError('GoalState plan input geçersiz.')
        if 'specialist' in node:
            specialist=node['specialist']
            if (not isinstance(specialist,dict) or set(specialist)!={'id','name'}
                    or not isinstance(specialist['id'],str) or not re.fullmatch(r'[a-z][a-z0-9_-]{0,39}',specialist['id'])
                    or not isinstance(specialist['name'],str) or not specialist['name'].strip() or len(specialist['name'])>80):
                raise ValueError('GoalState plan uzman kimliği geçersiz.')
        _json_only(node['input'])
        seen.add(node_id)
    _json_only(plan)
    return copy.deepcopy(plan)


def new(
    *, owner: str, job_id: str, goal: str, execution_mode: str = 'agent',
    authority: str = 'legacy',
) -> dict:
    """Create an immutable-identity, version-zero GoalState snapshot."""
    if not isinstance(owner, str) or not _OWNER.fullmatch(owner):
        raise ValueError('GoalState sahibi geçersiz.')
    if not isinstance(job_id, str) or not _JOB_ID.fullmatch(job_id):
        raise ValueError('GoalState job kimliği geçersiz.')
    if not isinstance(goal, str) or not goal.strip():
        raise ValueError('GoalState hedefi boş olamaz.')
    if execution_mode not in EXECUTION_MODES:
        raise ValueError('GoalState execution_mode geçersiz.')
    if authority not in AUTHORITY_VALUES:
        raise ValueError('GoalState authority geçersiz.')
    state = {
        'schema': SCHEMA,
        'owner': owner,
        'job_id': job_id,
        'goal': goal.strip(),
        'execution_mode': execution_mode,
        'version': 0,
        'state': 'pending',
        'evidence': [],
        'blocker': None,
        'audit': [{
            'version': 0,
            'op': 'create',
            'state': 'pending',
            'reason_code': 'CREATED',
        }],
        'authority': authority,
    }
    _json_only(state)
    return state


def validate(state: dict) -> dict:
    """Validate and return a defensive copy of one GoalState v1 snapshot."""
    if not isinstance(state, dict):
        raise ValueError('GoalState sözlük olmalı.')
    required = {
        'schema', 'owner', 'job_id', 'goal', 'execution_mode', 'version', 'state',
        'evidence', 'blocker', 'audit',
    }
    present = set(state)
    if not required.issubset(present) or present - required - _OPTIONAL:
        raise ValueError('GoalState şeması geçersiz.')
    if 'authority' in state and state['authority'] not in AUTHORITY_VALUES:
        raise ValueError('GoalState authority geçersiz.')
    if 'goal_intent' in state:
        validate_goal_intent(state['goal_intent'])
    if 'goal_plan' in state:
        validate_goal_plan(state['goal_plan'])
    if state.get('schema') != SCHEMA:
        raise ValueError('GoalState sürümü desteklenmiyor.')
    if not isinstance(state.get('owner'), str) or not _OWNER.fullmatch(state['owner']):
        raise ValueError('GoalState sahibi geçersiz.')
    if not isinstance(state.get('job_id'), str) or not _JOB_ID.fullmatch(state['job_id']):
        raise ValueError('GoalState job kimliği geçersiz.')
    if not isinstance(state.get('goal'), str) or not state['goal'].strip():
        raise ValueError('GoalState hedefi geçersiz.')
    if state.get('execution_mode') not in EXECUTION_MODES:
        raise ValueError('GoalState execution_mode geçersiz.')
    version = state.get('version')
    if not isinstance(version, int) or isinstance(version, bool) or version < 0:
        raise ValueError('GoalState version geçersiz.')
    if state.get('state') not in STATES:
        raise ValueError('GoalState state geçersiz.')
    if not isinstance(state.get('evidence'), list):
        raise ValueError('GoalState evidence liste olmalı.')
    if state.get('blocker') is not None and not isinstance(state['blocker'], dict):
        raise ValueError('GoalState blocker geçersiz.')
    audit = state.get('audit')
    if not isinstance(audit, list) or len(audit) != version + 1:
        raise ValueError('GoalState audit/version tutarsız.')
    for index, row in enumerate(audit):
        if not isinstance(row, dict) or set(row) != {'version', 'op', 'state', 'reason_code'}:
            raise ValueError(f'GoalState audit[{index}] şeması geçersiz.')
        if row.get('version') != index or row.get('state') not in STATES:
            raise ValueError(f'GoalState audit[{index}] sürümü/state geçersiz.')
        if not isinstance(row.get('op'), str) or not row['op']:
            raise ValueError(f'GoalState audit[{index}] op geçersiz.')
        if not isinstance(row.get('reason_code'), str) or not row['reason_code']:
            raise ValueError(f'GoalState audit[{index}] reason_code geçersiz.')
    if audit[-1]['state'] != state['state']:
        raise ValueError('GoalState son audit state ile eşleşmiyor.')
    _json_only(state)
    return copy.deepcopy(state)


def terminal(state: dict) -> bool:
    return validate(state)['state'] in _TERMINAL


def authority(state: dict) -> str:
    """Return this job's lifecycle write-authority side ('legacy'/'canonical').

    Per GOALSTATE_CANONICAL_AUTHORITY_RFC_V1.md Karar 2, a snapshot with no
    'authority' key predates this marker and is treated as 'legacy'.
    """
    return validate(state).get('authority', 'legacy')
