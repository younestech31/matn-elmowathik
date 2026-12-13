<?php
// Offline maintenance and replay. Reindex only after verifying the immutable log and byte hashes.
use App\Services\{Db, Office};
if (
    PHP_SAPI !== 'cli' ||
    getenv('AX_DEMO') !== '1' ||
    !in_array(array_slice($argv, 1), [[], ['--reindex']], true)
) {
    exit(2);
}
require dirname(__DIR__) . '/vendor/autoload.php';
function checkArc($ok, $reason)
{
    if (!$ok) {
        throw new RuntimeException('Archive mismatch: ' . $reason);
    }
}
$db = new Db();
$rebuild = count($argv) === 2;
$out = $db->tx(function () use ($db, $rebuild) {
    $db->q('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ' . ($rebuild ? '' : ', READ ONLY'));
    $stats = [
        'offices' => 0,
        'documents' => 0,
        'originalBytes' => 0,
        'events' => 0,
        'jobs' => 0,
        'readings' => 0,
        'storedPages' => 0,
        'pageTexts' => 0,
        'approved' => 0,
        'indexed' => 0,
        'pending' => 0,
    ];
    $leaves = [];
    foreach (['oran', 'tlemcen'] as $o) {
        $db->tenant($o);
        $stats['offices']++;
        $api = new Office($db, ['office' => $o, 'id' => 'reviewer', 'duty' => 'reviewer']);
        $docs = $db->all(
            "SELECT d.paper_id,d.dossier_id,d.raw_sha,f.intake_ref,encode(sha256(d.contents),'hex') AS actual,octet_length(d.contents) AS actual_length FROM scan_docs d JOIN dossiers f USING(office_id,dossier_id) ORDER BY d.paper_id",
        );
        $jobs = $reads = $events = 0;
        foreach ($docs as $d) {
            $id = $d['paper_id'];
            $file = $d['dossier_id'];
            $r = $api->arcLoad($file, $id);
            $m = $r['meta'];
            $source = $m['source'];
            $stats['documents']++;
            $stats['originalBytes'] += $d['actual_length'];
            checkArc(
                $m['id'] === $id &&
                    $m['folder'] === $file &&
                    $m['office'] === $o &&
                    $m['sha'] === $d['raw_sha'] &&
                    $m['sha'] === $d['actual'] &&
                    $m['ref'] === $d['intake_ref'] &&
                    $m['bytes'] === $d['actual_length'],
                'source',
            );
            if ($source['type'] === 'evidence') {
                checkArc(
                    $db->val('SELECT sha FROM evidence WHERE dossier_id=? AND evidence_id=? AND NOT sample', [
                        $file,
                        $source['key'],
                    ]) === $m['sha'],
                    'attachment',
                );
            }
            if (in_array($source['type'], ['work', 'refs'])) {
                checkArc(
                    $db->val(
                        'SELECT entry_sha FROM filings g JOIN acts a USING(office_id,act_id) WHERE a.dossier_id=? AND g.seq=?',
                        [$file, $source['key']],
                    ) === $source['pin'],
                    'tracking link',
                );
            }
            $audit = $db->all(
                'SELECT l.entry_sha,e.actor_id,e.action,e.details,e.aggregate_id,e.change_sha FROM scan_log l JOIN audit_events e ON l.office_id=e.office_id AND e.event_id=l.audit_id WHERE l.paper_id=? ORDER BY l.seq',
                [$id],
            );
            $leaves[] = $d['actual'];
            foreach ($r['events'] as $pos => $e) {
                $events++;
                $seq = $e['seq'];
                $op = $e['op'];
                $z = $audit[$pos];
                $a = Db::arr($z['details'])['data'];
                checkArc(
                    $a['entry'] === $e['sha'] &&
                        $a['seq'] === $seq &&
                        $a['step'] === $op &&
                        $a['paper'] === $id &&
                        $a['source'] === $m['sha'] &&
                        $z['aggregate_id'] === $file &&
                        $z['entry_sha'] === $e['sha'],
                    'event',
                );
                if ($e['role'] !== 'worker') {
                    checkArc(
                        $z['action'] === 'ArchiveEntry' &&
                            $z['actor_id'] === $e['by'] &&
                            $a['command'] === $e['command'],
                        'operator',
                    );
                    $rc = Db::arr(
                        $db->val('SELECT safe_response FROM receipts WHERE actor_id=? AND command_id=?', [
                            $e['by'],
                            $e['command'],
                        ]),
                    );
                    checkArc(
                        $rc['id'] === $id && $rc['n'] === $seq && $rc['tag'] === '"axr1.' . $e['sha'] . '"',
                        'receipt',
                    );
                } else {
                    checkArc(
                        $z['action'] === ($op === 'read' ? 'OcrCompleted' : 'OcrFailed') &&
                            $z['actor_id'] === $r['events'][$pos - 1]['by'],
                        'worker',
                    );
                }
                if (in_array($op, ['retry', 'add'])) {
                    $jobs++;
                    $j = $db->one('SELECT phase,member_id,attempts FROM scan_jobs WHERE paper_id=? AND seq=?', [
                        $id,
                        $seq,
                    ]);
                    $after = $r['events'][$pos + 1]['op'] ?? null;
                    checkArc(
                        $j &&
                            $j['member_id'] === $e['by'] &&
                            ($after
                                ? $j['phase'] ===
                                    (['read' => 'completed', 'fail' => 'failed', 'cancel' => 'cancelled'][
                                        $after
                                    ] ??
                                        false)
                                : in_array($j['phase'], ['waiting', 'running'])),
                        'queue',
                    );
                    if (!$after) {
                        $stats['pending']++;
                    }
                    $leaves[] = hash('sha256', Db::js($j));
                }
                if ($op === 'read') {
                    $reads++;
                    $images = array_column($e['data']['pages'], 'image');
                    $pics = Db::arr(
                        $db->val('SELECT pictures FROM scan_previews WHERE paper_id=? AND seq=?', [$id, $seq]),
                    );
                    $api->arcPictures(['images' => $images], $pics);
                    $stats['storedPages'] += count($pics);
                    array_push($leaves, ...$images);
                }
                array_push($leaves, $e['sha'], $z['change_sha']);
            }
            $state = Db::rules('archive', ['archive' => ['mode' => 'check', 'record' => $r]]);
            if ($rebuild) {
                $api->arcIndex($state);
            }
            $api->arcCheckIndex($state);
            if ($state['card']['state'] === 'approved') {
                $stats['approved']++;
            }
            if (count($state['grams'])) {
                $stats['indexed']++;
            }
            $stats['pageTexts'] += count($state['texts']);
            $leaves[] = hash('sha256', Db::js($state));
        }
        checkArc(
            $db->val('SELECT count(*) FROM scan_index') === count($docs) &&
                $db->val('SELECT count(*) FROM scan_log') === $events &&
                $db->val(
                    "SELECT count(*) FROM audit_events WHERE action IN('OcrCompleted','OcrFailed','ArchiveEntry')",
                ) === $events &&
                $db->val('SELECT count(*) FROM scan_previews') === $reads &&
                $db->val('SELECT count(*) FROM scan_jobs') === $jobs,
            'coverage',
        );
        $stats['jobs'] += $jobs;
        $stats['readings'] += $reads;
        $stats['events'] += $events;
    }
    return $stats + ['sha256OrderedLeaves' => hash('sha256', implode('', $leaves))];
});
echo Db::js($out) . "\n";
