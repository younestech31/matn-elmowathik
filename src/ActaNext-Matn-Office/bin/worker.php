<?php
// Database-backed document queue. A lease can be reclaimed; each job has at most one immutable artifact.
require (getenv('AX_VENDOR') ?: dirname(__DIR__) . '/vendor') . '/autoload.php';
use App\Services\{Db, Office, Problem};
$db = new Db();
$once = in_array('--once', $argv, true);
$loops = 0;
do {
    try {
        if ($loops++ % 100 === 0) {
            $offices = array_column(
                $db->all('SELECT DISTINCT office_id FROM ax_auth.identities'),
                'office_id',
            );
        }
        $busy = false;
        foreach ($offices as $office) {
            $j = $db->tx(function () use ($db, $office) {
                $db->tenant($office);
                $x = $db->one(
                    "SELECT j.job_id,j.member_id,k.renderer_sha,k.content_sha,r.cdm,r.ordinal,a.dossier_id,j.attempts FROM jobs j JOIN render_jobs k USING(office_id,job_id) JOIN revisions r USING(office_id,act_id,revision_id) JOIN acts a USING(office_id,act_id) WHERE j.status='pending' OR (j.status='running' AND j.started < now()-interval '35 seconds') ORDER BY j.created_at LIMIT 1 FOR UPDATE OF j SKIP LOCKED",
                );
                if (!$x) {
                    return null;
                }
                $db->q("UPDATE jobs SET status='running',attempts=attempts+1,started=now() WHERE job_id=?", [
                    $x['job_id'],
                ]);
                $x['permitted'] = $db->val(
                    'SELECT true FROM assignments f JOIN members m USING(office_id,member_id) WHERE f.dossier_id=? AND f.member_id=? AND m.enabled',
                    [$x['dossier_id'], $x['member_id']],
                );
                return $x;
            });
            if (!$j) {
                continue;
            }
            $busy = true;
            $error = null;
            try {
                if (!$j['permitted']) {
                    throw new RuntimeException('DENIED');
                }
                $out = Db::rules('render', [
                    'doc' => Db::arr($j['cdm']),
                    'sourceSha' => $j['content_sha'],
                    'expectedRenderer' => $j['renderer_sha'],
                    'ordinal' => $j['ordinal'],
                    'proofs' => [],
                ]);
                if (hash('sha256', base64_decode($out['data'], true)) !== $out['sha']) {
                    throw new RuntimeException('BAD_BYTES');
                }
            } catch (Throwable $ex) {
                $error = $ex instanceof Problem ? $ex->reason : 'DENIED';
                $out = null;
            }
            $db->tx(function () use ($db, $office, $j, $out, $error) {
                $db->tenant($office);
                $did = $j['dossier_id'];
                $jid = $j['job_id'];
                $mid = $j['member_id'];
                $db->q('SELECT dossier_id FROM dossiers WHERE dossier_id=? FOR UPDATE', [$did]);
                $cur = $db->one('SELECT status,attempts FROM jobs WHERE job_id=? FOR UPDATE', [$jid]);
                if ($cur['status'] !== 'running' || $cur['attempts'] !== $j['attempts'] + 1) {
                    return;
                }
                if (
                    !$db->val(
                        'SELECT true FROM assignments f JOIN members m USING(office_id,member_id) WHERE m.enabled AND f.member_id=? AND f.dossier_id=?',
                        [$mid, $did],
                    )
                ) {
                    $error = 'DENIED';
                }
                $api = new Office($db, ['office' => $office, 'id' => $mid, 'duty' => 'writer']);
                if ($error) {
                    $retry = $error === 'RULES_OFFLINE' && $cur['attempts'] < 3;
                    $db->q('UPDATE jobs SET status=?,error_code=? WHERE job_id=?', [
                        $retry ? 'pending' : 'failed',
                        $error,
                        $jid,
                    ]);
                    if (!$retry) {
                        $api->event($did, 'RenderFailed', ['job' => $jid]);
                    }
                    return;
                }
                $db->q(
                    "INSERT INTO artifacts(office_id,artifact_id,job_id,blob_ref,bytes_sha,contents) VALUES(?,?,?,?,?,decode(?,'base64'))",
                    [$office, Db::id('file'), $jid, 'pg:' . $jid, $out['sha'], $out['data']],
                );
                $db->q("UPDATE jobs SET status='done',error_code=NULL WHERE job_id=?", [$jid]);
                $api->event($did, 'WordCreated', [
                    'job' => $jid,
                    'revision' => $j['ordinal'],
                    'sha' => $out['sha'],
                ]);
            });
        }
        if (!$busy && !$once) {
            usleep(420000);
        }
    } catch (Throwable $e) {
        fwrite(STDERR, 'Worker error ' . get_class($e) . ' ' . $e->getCode() . ' on ' . $e->getLine() . "\n");
        if ($once) {
            throw $e;
        }
        sleep(2);
    }
} while (!$once);
