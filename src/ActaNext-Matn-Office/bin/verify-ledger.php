<?php
/** Read-only cross-check of training data. Not a signature or a compliance attestation. */
require dirname(__DIR__) . '/vendor/autoload.php';
use App\Services\Db;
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
