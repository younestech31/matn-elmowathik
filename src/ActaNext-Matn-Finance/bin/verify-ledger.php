<?php
/** Read-only cross-check of training data. Not a signature or a compliance attestation. */
require dirname(__DIR__) . '/vendor/autoload.php';
use App\Services\Db;
require __DIR__ . '/verify-money.php';
$db = new Db();
function sortedValue(mixed $x): mixed
{
    if (is_string($x)) {
        return Normalizer::normalize(str_replace(["\r\n", "\r"], "\n", $x));
    }
    if (!is_array($x)) {
        return $x;
    }
    if (!array_is_list($x)) {
        ksort($x);
    }
    return array_map('sortedValue', $x);
}
function ensure(bool $ok, string $where): void
{
    if (!$ok) {
        throw new RuntimeException('Verification failed in ' . $where);
    }
}
$stats = [
    'offices' => 0,
    'files' => 0,
    'events' => 0,
    'revisions' => 0,
    'reviewDecisions' => 0,
    'attachments' => 0,
    'word' => 0,
    'studioEvents' => 0,
    'published' => 0,
    'mandateVersions' => 0,
    'mandateChecks' => 0,
    'rules' => 0,
    'quotes' => 0,
    'postings' => 0,
    'payments' => 0,
    'payment_events' => 0,
    'money_journal' => 0,
    'moneyPrints' => 0,
];
$leaves = [];
$offices = array_column(
    $db->all('SELECT DISTINCT office_id FROM ax_auth.identities ORDER BY 1'),
    'office_id',
);
foreach ($offices as $o) {
    $db->tx(function () use ($db, $o, &$stats, &$leaves) {
        $db->q('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY');
        $db->tenant($o);
        $stats['offices']++;
        ensure(
            $db->val(
                "SELECT count(*) FROM audit_events e LEFT JOIN receipts r ON r.office_id=e.office_id AND r.command_id=e.details->'data'->>'command' AND e.actor_id=r.actor_id WHERE e.details->'data'->>'command' IS NOT NULL AND r.command_id IS NULL",
            ) === 0,
            'command reference',
        );
        $r = $db->one(
            'SELECT count(*) AS n,bool_or(e.event_id IS NULL OR b.event_id IS NULL OR e.action<>b.event_kind OR b.payload_ref<>e.aggregate_id) AS bad FROM audit_events e FULL JOIN outbox b USING(office_id,event_id)',
        );
        ensure(!$r['bad'], 'outbox');
        $stats['events'] += $r['n'];
        verifyMoney($db, $o, $stats, $leaves);
        $studio = [];
        $published = [];
        foreach (
            $db->all(
                'SELECT s.*,r.actor_id AS receipt_actor FROM studio_journal s JOIN receipts r USING(office_id,command_id) ORDER BY item_id,seq',
            )
            as $row
        ) {
            $entry = Db::arr($row['payload']);
            $k = $row['item_id'];
            $prior = $studio[$k] ?? null;
            ensure(
                $entry['seq'] === ($prior['seq'] ?? 0) + 1 &&
                    $entry['previous'] === ($prior['eventSha'] ?? null) &&
                    $entry['by'] === $row['receipt_actor'],
                'studio chain',
            );
            ensure(Db::rules('studioVerify', ['office' => $o, 'release' => $entry])['ok'], 'studio digests');
            $role = in_array($entry['action'], ['publish', 'return'], true) ? 'reviewer' : 'writer';
            $input = [
                'action' => $entry['action'],
                'expected' => $prior['seq'] ?? 0,
                'eventSha' => $prior['eventSha'] ?? null,
                'reason' => $entry['reason'],
            ];
            if ($entry['action'] === 'save') {
                $input['recipe'] = $entry['recipe'];
            }
            $replay = Db::rules('studioWrite', [
                'studio' => [
                    'id' => $k,
                    'current' => $prior,
                    'input' => $input,
                    'at' => $entry['at'],
                    'actor' => ['id' => $entry['by'], 'duty' => $role],
                    'space' => $o,
                    'command' => $entry['command'],
                ],
            ]);
            ensure(
                $replay['changed'] && $replay['entry']['eventSha'] === $entry['eventSha'],
                'studio replay',
            );
            if ($v = $entry['releaseId']) {
                $stats['published']++;
                $published[$v] = $entry;
                if ($entry['kind'] === 'template') {
                    ensure(
                        $db->val('SELECT source_sha FROM template_versions WHERE template_version_id=?', [
                            $v,
                        ]) === $entry['sourceSha'],
                        'template source',
                    );
                    $parts = $db->all(
                        'SELECT clause_version_id,source_sha FROM clause_versions WHERE template_version_id=? ORDER BY seq',
                        [$v],
                    );
                    ensure(count($parts) === count($entry['recipe']['clauses']), 'clause count');
                    foreach ($entry['recipe']['clauses'] as $i => $c) {
                        ensure(
                            $parts[$i]['clause_version_id'] === $v . '.n' . ($i + 1) &&
                                $parts[$i]['source_sha'] === hash('sha256', Db::js(sortedValue($c))),
                            'template clause',
                        );
                    }
                }
            }
            $studio[$k] = $entry;
            $leaves[] = $entry['eventSha'];
            $stats['studioEvents']++;
        }
        $checkRefs = [];
        $prev = [];
        foreach ($db->all('SELECT * FROM audit_events ORDER BY serial_no') as $e) {
            $id = $e['aggregate_id'];
            $more = Db::arr($e['details']);
            ensure(($prev[$id] ?? null) === $e['previous_sha'], 'chain');
            $sha = hash(
                'sha256',
                Db::js([
                    'eventId' => $e['event_id'],
                    'office' => $o,
                    'dossier' => $id,
                    'actor' => $e['actor_id'],
                    'action' => $e['action'],
                    'at' => $more['at'],
                    'data' => sortedValue($more['data']),
                    'previous' => $e['previous_sha'],
                ]),
            );
            ensure(
                $e['change_sha'] === $sha && strtotime($more['at']) === strtotime($e['recorded_at']),
                'event digest',
            );
            if (isset($more['data']['check'])) {
                $checkRefs[$more['data']['check']] = [$more['data'], $e['actor_id'], $e['action'], $id];
            }
            $prev[$id] = $sha;
            $leaves[] = $sha;
        }
        $stats['files'] += $db->val('SELECT count(*) FROM dossiers');
        ensure(count($prev) === $db->val('SELECT count(*) FROM dossiers'), 'file coverage');
        foreach ($db->all('SELECT * FROM acts ORDER BY act_id') as $a) {
            $n = 0;
            foreach (
                $db->all('SELECT * FROM revisions WHERE act_id=? ORDER BY ordinal', [$a['act_id']])
                as $r
            ) {
                $n++;
                $args = [$a['act_id'], $r['revision_id']];
                $doc = Db::arr($r['cdm']);
                $digest = Db::rules('read', ['doc' => $doc])['sha'];
                ensure($r['ordinal'] === $n && $r['content_sha'] === $digest, 'revision');
                ensure(
                    Db::rules('inspectRevision', [
                        'doc' => $doc,
                        'space' => $a['act_id'],
                        'sourceSha' => $digest,
                    ])['ok'],
                    'canonical snapshot',
                );
                $template = $doc['templateVersionId'];
                ensure($template === $r['template_version_id'], 'pinned version');
                if (isset($doc['edition'])) {
                    ensure(
                        $doc['edition']['sourceSha'] === ($published[$template]['sourceSha'] ?? null) &&
                            $doc['edition']['version'] === $published[$template]['version'],
                        'pinned template',
                    );
                }
                foreach ($doc['clauses'] as $c) {
                    $origin = $c['originVersionId'];
                    if ($origin && str_starts_with($origin, 'st_')) {
                        if (str_starts_with($origin, $template . '.n')) {
                            ensure(
                                (bool) $db->val(
                                    'SELECT true FROM clause_versions WHERE clause_version_id=? AND template_version_id=?',
                                    [$origin, $template],
                                ),
                                'template part',
                            );
                        } else {
                            ensure(($published[$origin]['kind'] ?? null) === 'clause', 'office clause');
                        }
                    }
                }
                $leaves[] = $digest;
                $expected = array_column($doc['roles'], 'partyVersionId', 'id');
                $actual = array_column(
                    $db->all(
                        'SELECT role_id,party_version_id FROM revision_roles WHERE act_id=? AND revision_id=?',
                        $args,
                    ),
                    'party_version_id',
                    'role_id',
                );
                ksort($actual);
                ksort($expected);
                ensure($expected === $actual, 'party links');
                $roles = array_column(
                    $db->all('SELECT * FROM revision_roles WHERE act_id=? AND revision_id=?', $args),
                    null,
                    'role_id',
                );
                foreach ($doc['roles'] as $role) {
                    $r2 = $roles[$role['id']];
                    ensure(
                        $r2['role_key'] === $role['role'] &&
                            $r2['capacity'] === $role['capacity'] &&
                            $r2['represents_role_id'] === $role['representsRoleId'] &&
                            $r2['mandate_version_id'] === $role['mandateVersionId'],
                        'role metadata',
                    );
                    if ($r2['mandate_version_id']) {
                        ensure(
                            (bool) $db->val(
                                'SELECT true FROM mandate_versions WHERE act_id=? AND mandate_version_id=? AND agent_party=? AND target_party=?',
                                [
                                    $a['act_id'],
                                    $r2['mandate_version_id'],
                                    $role['partyVersionId'],
                                    $expected[$role['representsRoleId']],
                                ],
                            ),
                            'mandate links',
                        );
                    }
                }
                ensure(
                    $doc['assets'][0]['assetVersionId'] ===
                        $db->val(
                            'SELECT asset_version_id FROM revision_assets WHERE act_id=? AND revision_id=?',
                            $args,
                        ),
                    'asset link',
                );
            }
            ensure($a['head_no'] === $n && $a['head_id'] === $r['revision_id'], 'latest head');
            $stats['revisions'] += $n;
        }
        $stats['mandateVersions'] += $db->val('SELECT count(*) FROM mandate_versions');
        foreach (
            $db->all(
                'SELECT m.*,r.content_sha,r.author_id FROM mandate_checks m JOIN revisions r USING(office_id,act_id,revision_id) ORDER BY m.sequence_no',
            )
            as $m
        ) {
            [$ev, $who, $kind, $did] = $checkRefs[$m['check_id']];
            ensure(
                $ev['sha'] === $m['content_sha'] &&
                    $m['reviewer_id'] === $who &&
                    $m['generation'] === $ev['generation'] &&
                    $did === $m['dossier_id'] &&
                    $ev['role'] === $m['target_id'] &&
                    $m['mandate_version_id'] === $ev['mandate'] &&
                    $m['author_id'] !== $who,
                'check decision',
            );
            ensure(
                $kind === ($m['verdict'] === 'verify' ? 'MandateChecked' : 'MandateRejected') &&
                    $ev['reasonSha'] === hash('sha256', $m['reason']) &&
                    $ev['evidence'] === $m['proof_id'] &&
                    $ev['register'] === $m['register_id'],
                'check evidence',
            );
            foreach (['mandate.' => $m['proof_id'], 'register.' => $m['register_id']] as $prefix => $id) {
                if ($id) {
                    ensure(
                        $db->val('SELECT kind FROM evidence WHERE dossier_id=? AND evidence_id=?', [
                            $did,
                            $id,
                        ]) ===
                            $prefix . $m['target_id'],
                        'proof role',
                    );
                }
            }
            unset($checkRefs[$m['check_id']]);
            $stats['mandateChecks']++;
        }
        ensure(!$checkRefs, 'check coverage');
        $stats['reviewDecisions'] += $db->val('SELECT count(*) FROM reviews');
        ensure(
            $db->val(
                "SELECT count(*) FROM reviews j JOIN revisions r USING(office_id,act_id,revision_id) WHERE j.decision='approve' AND r.author_id=j.reviewer_id",
            ) === 0,
            'approval separation',
        );
        foreach (
            $db->all("SELECT sha,encode(contents,'base64') AS body FROM evidence ORDER BY evidence_id")
            as $e
        ) {
            ensure(hash('sha256', base64_decode($e['body'], true)) === $e['sha'], 'attachment');
            $leaves[] = $e['sha'];
            $stats['attachments']++;
        }
        foreach (
            $db->all(
                "SELECT k.renderer_sha,k.content_sha,r.ordinal,r.cdm,a.bytes_sha,encode(a.contents,'base64') AS body FROM artifacts a JOIN render_jobs k USING(office_id,job_id) JOIN revisions r USING(office_id,act_id,revision_id) ORDER BY a.artifact_id",
            )
            as $j
        ) {
            $sha = hash('sha256', base64_decode($j['body'], true));
            ensure($sha === $j['bytes_sha'], 'artifact bytes');
            $new = Db::rules('render', [
                'doc' => Db::arr($j['cdm']),
                'sourceSha' => $j['content_sha'],
                'expectedRenderer' => $j['renderer_sha'],
                'ordinal' => $j['ordinal'],
            ]);
            ensure($sha === $new['sha'], 'renderer reproducibility');
            $leaves[] = $sha;
            $stats['word']++;
        }
        ensure(
            $db->val(
                "SELECT count(*) FROM jobs j LEFT JOIN artifacts a USING(office_id,job_id) WHERE (j.status='done')<>(a.artifact_id IS NOT NULL)",
            ) === 0,
            'job state',
        );
    });
}
ensure(count($offices) > 0, 'empty setup');
$stats['sha256OrderedLeaves'] = hash('sha256', implode('', $leaves));
echo Db::js($stats) . "\n";
