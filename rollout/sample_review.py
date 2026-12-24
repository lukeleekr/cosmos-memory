"""실제 GitHub 계정이나 비공개 원문을 사용하지 않는 검수 예제."""
import json
import review_event as ev

def sample(who):
    claude = who == 'Claude'
    num, head, request = (192, '9'*40, 120) if claude else ev.SIGNED_REQUEST
    base = '1'*40
    repo = dict(id=ev.RID, full_name=ev.REPO, fork=False, private=True, disabled=False, archived=False)
    p = dict(base=dict(repo=repo, ref='main', sha=base), head=dict(repo=repo, sha=head),
             draft=False, state='open', number=num, labels=[dict(name='needs-claude')])
    now='2024-01-02T12:00:00Z'
    issue=f'https://api.github.com/repos/{ev.REPO}/issues/{num}'
    owner=dict(login="sample-owner")
    if claude:
        dispatch=dict(id=request, event='labeled', actor=owner, label=p['labels'][0],
                      performed_via_github_app=None, created_at=now)
        record=dict(id=121, user=owner, state='COMMENTED', commit_id=head, submitted_at=now,
                    body=f'<!-- cosmos-review agent=claude target={ev.REPO}#{num} head={head} -->\nCheck the version and the test criteria.')
    else:
        dispatch=dict(id=request, user=owner, issue_url=issue, created_at=now, updated_at=now,
                      performed_via_github_app=dict(slug='claude'), body=ev.SIGNED_BODY)
        receipt=json.dumps(dict(code_review=dict(commit_sha=head,status='completed',has_any_findings=False)))
        record=dict(id=1234567890, user=dict(login='chatgpt-codex-connector[bot]'), issue_url=issue,
                    performed_via_github_app=dict(slug='chatgpt-codex-connector'),created_at=now,updated_at=now,
                    body='<!-- codex-pull-request-review-summary -->\n<!-- codex-review-state:v1 '+receipt+' -->')
    return dict(p=p,num=num,base=base,head=head,request_head=head,who=who,author='Codex' if claude else 'Claude',
                dispatch=dispatch,source=record['id'],record=record,current='',
                finding='P1 버전 혼동 P2 시험 기준 누락' if claude else '중대 결함 미발견')
